"""
Model Armor Handler

Provides security validation for user inputs and model responses using Google Cloud Model Armor.
Protects against prompt injection, jailbreak attempts, harmful content, and sensitive data leakage.
"""
import base64
from logging import Logger
from typing import Tuple, Optional, Dict, Any

from core import get_logger
from google.cloud import modelarmor_v1
from google.api_core.client_options import ClientOptions
from google.api_core.exceptions import GoogleAPIError


logger: Logger = get_logger(__name__)


class ModelArmorHandler:
    """
    Handler for Google Cloud Model Armor integration.

    Provides methods to sanitize user prompts, model responses, and documents/images
    to protect against security threats and policy violations.
    """

    def __init__(
        self,
        project_id: str,
        location: str,
        template_id: str,
        fail_closed: bool = True
    ):
        """
        Initialize Model Armor client.

        Args:
            project_id: Google Cloud project ID
            location: Google Cloud region (e.g., 'us-central1')
            template_id: Model Armor template ID for filtering rules
            fail_closed: If True, block requests when Model Armor fails.
                        If False, allow requests on error (fail-open).
        """
        self.project_id = project_id
        self.location = location
        self.template_id = template_id
        self.fail_closed = fail_closed

        # Initialize Model Armor client with regional endpoint
        self.client = modelarmor_v1.ModelArmorClient(
            transport="rest",
            client_options=ClientOptions(
                api_endpoint=f"modelarmor.{location}.rep.googleapis.com"
            )
        )

        # Build template resource name
        self.template_name = (
            f"projects/{project_id}/locations/{location}/templates/{template_id}"
        )

        logger.info(
            f"Model Armor initialized - Project: {project_id}, "
            f"Location: {location}, Template: {template_id}, "
            f"Fail mode: {'closed' if fail_closed else 'open'}"
        )

    def sanitize_prompt(self, prompt: str, context: Optional[Dict[str, Any]] = None) -> Tuple[bool, str, Optional[str]]:
        """
        Sanitize user prompt before sending to LLM.

        Checks for:
        - Prompt injection attacks
        - Jailbreak attempts
        - Malicious content
        - Policy violations
        - Sensitive data exposure

        Args:
            prompt: User input text to validate
            context: Optional context information (user_id, session_id, etc.)

        Returns:
            Tuple of (is_safe, sanitized_text, error_category):
            - is_safe: True if content is safe, False if blocked
            - sanitized_text: Sanitized version of the prompt (may be modified)
            - error_category: Error message if unsafe, None if safe
        """
        logger.debug(
            f"Sanitizing prompt - Length: {len(prompt) if prompt else 0}, "
            f"Context: {context or {}}"
        )

        if not prompt or not prompt.strip():
            logger.debug("Empty prompt, skipping validation")
            return True, prompt, None

        try:
            logger.debug(f"Sending prompt to Model Armor API - Template: {self.template_name}")
            # Create data item with text
            user_prompt_data = modelarmor_v1.DataItem(text=prompt)

            # Build request
            request = modelarmor_v1.SanitizeUserPromptRequest(
                name=self.template_name,
                user_prompt_data=user_prompt_data
            )

            # Call Model Armor API
            response: modelarmor_v1.SanitizeUserPromptResponse = self.client.sanitize_user_prompt(request)
            logger.debug(f"Received response from Model Armor API")

            # Get sanitization result from response
            sanitization_result = response.sanitization_result
            logger.debug(
                f"Sanitization result - "
                f"Match state: {sanitization_result.filter_match_state}, "
                f"Has metadata: {bool(sanitization_result.sanitization_metadata)}"
            )

            # Check if content was flagged
            is_safe: bool = sanitization_result.filter_match_state != modelarmor_v1.FilterMatchState.MATCH_FOUND
            logger.debug(f"Content safety check - Is safe: {is_safe}")

            # Get sanitized text (may be modified by Model Armor)
            sanitized_text = prompt  # Default to original prompt
            if hasattr(response, 'sanitized_user_prompt_data') and response.sanitized_user_prompt_data:
                sanitized_text = response.sanitized_user_prompt_data.text

            # Extract error category if content was blocked
            error_category = None
            if not is_safe:
                if sanitization_result.sanitization_metadata:
                    error_category = sanitization_result.sanitization_metadata.error_message
                else:
                    error_category = "Content blocked by security policy"

                logger.warning(
                    f"Model Armor blocked prompt - Category: {error_category}, "
                    f"Context: {context or {}}"
                )

            # Log if content was modified
            if sanitized_text != prompt:
                logger.info(
                    f"Model Armor sanitized prompt - "
                    f"Original length: {len(prompt)}, "
                    f"Sanitized length: {len(sanitized_text)}"
                )
                logger.debug(
                    f"Prompt modification details - "
                    f"Original preview: {prompt[:100]}..., "
                    f"Sanitized preview: {sanitized_text[:100]}..."
                )

            logger.debug(
                f"Prompt validation complete - "
                f"Safe: {is_safe}, "
                f"Modified: {sanitized_text != prompt}, "
                f"Error: {error_category or 'None'}"
            )

            return is_safe, sanitized_text, error_category

        except GoogleAPIError as e:
            logger.error(
                f"Model Armor API error - "
                f"Type: {type(e).__name__}, "
                f"Message: {str(e)}, "
                f"Context: {context or {}}",
                exc_info=True
            )

            # Fail closed: block request on error
            if self.fail_closed:
                logger.debug(f"Fail-closed mode: Blocking request due to API error")
                return False, "", f"Security validation error: {str(e)}"

            # Fail open: allow request on error
            logger.warning(
                f"Model Armor failed but continuing (fail-open mode) - "
                f"Context: {context or {}}"
            )
            return True, prompt, None

        except Exception as e:
            logger.error(
                f"Unexpected error in Model Armor sanitize_prompt - "
                f"Type: {type(e).__name__}, "
                f"Message: {str(e)}, "
                f"Context: {context or {}}",
                exc_info=True
            )

            # Apply fail-closed/open policy
            if self.fail_closed:
                logger.debug(f"Fail-closed mode: Blocking request due to unexpected error")
                return False, "", "Security validation error"

            logger.warning(f"Fail-open mode: Allowing request despite error")
            return True, prompt, None

    def sanitize_response(self, response_text: str) -> Tuple[bool, str, Optional[str]]:
        """
        Sanitize LLM response before returning to user.

        Checks for:
        - Data leakage
        - Harmful content generation
        - Policy violations
        - Sensitive information exposure

        Args:
            response_text: LLM output text to validate

        Returns:
            Tuple of (is_safe, sanitized_text, error_category):
            - is_safe: True if content is safe, False if blocked
            - sanitized_text: Sanitized version of the response
            - error_category: Error message if unsafe, None if safe
        """
        logger.debug(f"Sanitizing model response - Length: {len(response_text) if response_text else 0}")

        if not response_text or not response_text.strip():
            logger.debug("Empty response, skipping validation")
            return True, response_text, None

        try:
            logger.debug(f"Sending response to Model Armor API - Template: {self.template_name}")
            # Create data item with response text
            model_response_data = modelarmor_v1.DataItem(text=response_text)

            # Build request
            request = modelarmor_v1.SanitizeModelResponseRequest(
                name=self.template_name,
                model_response_data=model_response_data
            )

            # Call Model Armor API
            response = self.client.sanitize_model_response(request)
            logger.debug(f"Received response from Model Armor API")

            # Get sanitization result from response
            sanitization_result = response.sanitization_result
            logger.debug(
                f"Sanitization result - "
                f"Match state: {sanitization_result.filter_match_state}, "
                f"Has metadata: {bool(sanitization_result.sanitization_metadata)}"
            )

            # Check if content was flagged
            is_safe = sanitization_result.filter_match_state != modelarmor_v1.FilterMatchState.MATCH_FOUND
            logger.debug(f"Response safety check - Is safe: {is_safe}")

            # Get sanitized text
            sanitized_text = response_text  # Default to original response
            if hasattr(response, 'sanitized_model_response_data') and response.sanitized_model_response_data:
                sanitized_text = response.sanitized_model_response_data.text

            # Extract error category if blocked
            error_category = None
            if not is_safe:
                if sanitization_result.sanitization_metadata:
                    error_category = sanitization_result.sanitization_metadata.error_message
                else:
                    error_category = "Response blocked by security policy"

                logger.warning(f"Model Armor blocked response - Category: {error_category}")

            # Log if content was modified
            if sanitized_text != response_text:
                logger.info(
                    f"Model Armor sanitized response - "
                    f"Original length: {len(response_text)}, "
                    f"Sanitized length: {len(sanitized_text)}"
                )
                logger.debug(
                    f"Response modification details - "
                    f"Original preview: {response_text[:100]}..., "
                    f"Sanitized preview: {sanitized_text[:100]}..."
                )

            logger.debug(
                f"Response validation complete - "
                f"Safe: {is_safe}, "
                f"Modified: {sanitized_text != response_text}, "
                f"Error: {error_category or 'None'}"
            )

            return is_safe, sanitized_text, error_category

        except GoogleAPIError as e:
            logger.error(
                f"Model Armor API error in sanitize_response - "
                f"Type: {type(e).__name__}, "
                f"Message: {str(e)}",
                exc_info=True
            )

            if self.fail_closed:
                logger.debug(f"Fail-closed mode: Blocking response due to API error")
                return False, "", f"Security validation error: {str(e)}"

            logger.warning("Model Armor failed but continuing (fail-open mode)")
            return True, response_text, None

        except Exception as e:
            logger.error(
                f"Unexpected error in Model Armor sanitize_response - "
                f"Type: {type(e).__name__}, "
                f"Message: {str(e)}",
                exc_info=True
            )

            if self.fail_closed:
                logger.debug(f"Fail-closed mode: Blocking response due to unexpected error")
                return False, "", "Security validation error"

            logger.warning(f"Fail-open mode: Allowing response despite error")
            return True, response_text, None

    def sanitize_document(
        self,
        file_data: bytes,
        mime_type: str,
        display_name: str = "document"
    ) -> Tuple[bool, Optional[bytes], Optional[str]]:
        """
        Sanitize documents/images (PDF, JPG, PNG, etc.)

        Checks for:
        - Malicious file content
        - Embedded threats
        - Policy violations in documents

        Args:
            file_data: Raw bytes of the file
            mime_type: MIME type (e.g., 'image/jpeg', 'application/pdf')
            display_name: Display name for the file

        Returns:
            Tuple of (is_safe, sanitized_data, error_category):
            - is_safe: True if file is safe, False if blocked
            - sanitized_data: Sanitized file bytes (if modified)
            - error_category: Error message if unsafe, None if safe
        """
        logger.debug(
            f"Sanitizing document - "
            f"Name: {display_name}, "
            f"Type: {mime_type}, "
            f"Size: {len(file_data) if file_data else 0} bytes"
        )

        if not file_data:
            logger.debug("Empty file data, skipping validation")
            return True, None, None

        try:
            # Map MIME types to Model Armor byte data types
            byte_data_type_map = {
                "application/pdf": "PDF",
                "image/jpeg": "IMAGE",
                "image/jpg": "IMAGE",
                "image/png": "IMAGE",
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "WORD_DOCUMENT",
                "text/csv": "CSV",
            }

            byte_data_type = byte_data_type_map.get(mime_type, "UNSPECIFIED")
            logger.debug(f"Mapped MIME type '{mime_type}' to byte_data_type '{byte_data_type}'")

            if byte_data_type == "UNSPECIFIED":
                logger.warning(
                    f"Unknown MIME type for Model Armor: {mime_type} - "
                    f"Document: {display_name}"
                )

            # Encode file to base64
            file_content = base64.b64encode(file_data).decode()
            logger.debug(f"Encoded document to base64 - Length: {len(file_content)} chars")

            # Create byte item
            byte_item = modelarmor_v1.ByteItem(
                byte_data=file_content,
                byte_data_type=byte_data_type
            )

            # Create data item with byte content
            document_data = modelarmor_v1.DataItem(byte_item=byte_item)

            # Build request (use SanitizeUserPromptRequest for documents)
            request = modelarmor_v1.SanitizeUserPromptRequest(
                name=self.template_name,
                user_prompt_data=document_data
            )

            logger.debug(
                f"Sending document to Model Armor API - "
                f"Template: {self.template_name}, "
                f"Document: {display_name}"
            )

            # Call Model Armor API
            response = self.client.sanitize_user_prompt(request)
            logger.debug(f"Received response from Model Armor API for document: {display_name}")

            # Get sanitization result from response
            sanitization_result = response.sanitization_result
            logger.debug(
                f"Document sanitization result - "
                f"Match state: {sanitization_result.filter_match_state}, "
                f"Has metadata: {bool(sanitization_result.sanitization_metadata)}"
            )

            # Check if content was flagged
            is_safe = sanitization_result.filter_match_state != modelarmor_v1.FilterMatchState.MATCH_FOUND
            logger.debug(f"Document safety check - Is safe: {is_safe}, Document: {display_name}")

            # Get sanitized document bytes if modified
            sanitized_data = None
            if hasattr(response, 'sanitized_user_prompt_data') and response.sanitized_user_prompt_data:
                if hasattr(response.sanitized_user_prompt_data, 'byte_item') and response.sanitized_user_prompt_data.byte_item:
                    sanitized_base64 = response.sanitized_user_prompt_data.byte_item.byte_data
                    sanitized_data = base64.b64decode(sanitized_base64)

            # Extract error category if blocked
            error_category = None
            if not is_safe:
                if sanitization_result.sanitization_metadata:
                    error_category = sanitization_result.sanitization_metadata.error_message
                else:
                    error_category = "Document blocked by security policy"

                logger.warning(
                    f"Model Armor blocked document - "
                    f"Type: {mime_type}, "
                    f"Name: {display_name}, "
                    f"Category: {error_category}"
                )

            # Log if document was modified
            if sanitized_data and sanitized_data != file_data:
                logger.info(
                    f"Model Armor sanitized document - "
                    f"Name: {display_name}, "
                    f"Type: {mime_type}, "
                    f"Original size: {len(file_data)} bytes, "
                    f"Sanitized size: {len(sanitized_data)} bytes"
                )
                logger.debug(
                    f"Document modification - "
                    f"Size change: {len(sanitized_data) - len(file_data)} bytes, "
                    f"Percentage: {((len(sanitized_data) / len(file_data)) * 100):.2f}%"
                )

            logger.debug(
                f"Document validation complete - "
                f"Name: {display_name}, "
                f"Safe: {is_safe}, "
                f"Modified: {bool(sanitized_data and sanitized_data != file_data)}, "
                f"Error: {error_category or 'None'}"
            )

            return is_safe, sanitized_data, error_category

        except GoogleAPIError as e:
            logger.error(
                f"Model Armor API error in sanitize_document - "
                f"Type: {type(e).__name__}, "
                f"Message: {str(e)}, "
                f"Document: {display_name}, "
                f"MIME: {mime_type}",
                exc_info=True
            )

            if self.fail_closed:
                logger.debug(f"Fail-closed mode: Blocking document '{display_name}' due to API error")
                return False, None, f"Security validation error: {str(e)}"

            logger.warning(
                f"Model Armor failed but continuing (fail-open mode) - "
                f"Document: {display_name}"
            )
            return True, None, None

        except Exception as e:
            logger.error(
                f"Unexpected error in Model Armor sanitize_document - "
                f"Type: {type(e).__name__}, "
                f"Message: {str(e)}, "
                f"Document: {display_name}, "
                f"MIME: {mime_type}",
                exc_info=True
            )

            if self.fail_closed:
                logger.debug(f"Fail-closed mode: Blocking document '{display_name}' due to unexpected error")
                return False, None, "Security validation error"

            logger.warning(f"Fail-open mode: Allowing document '{display_name}' despite error")
            return True, None, None
