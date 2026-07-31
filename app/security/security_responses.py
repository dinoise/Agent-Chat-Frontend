"""
Security Response Builder

Construye respuestas estructuradas y user-friendly para errores de seguridad
de Model Armor, con diferentes niveles de detalle según el ambiente.
"""
from datetime import datetime
from typing import Dict, Any, Optional
from core import get_logger

logger = get_logger(__name__)

# Mapeo de categorías de seguridad a mensajes user-friendly
SECURITY_MESSAGES = {
    "prompt_injection": {
        "message": "Tu mensaje contiene patrones que no podemos procesar por seguridad",
        "suggestion": "Por favor, reformula tu pregunta de manera más directa",
        "can_retry": True,
        "error_code": "MA_001"
    },
    "jailbreak": {
        "message": "Tu solicitud intenta eludir nuestras políticas de uso",
        "suggestion": "Asegúrate de que tu pregunta esté relacionada con nuestros servicios",
        "can_retry": True,
        "error_code": "MA_002"
    },
    "sql_injection": {
        "message": "Tu mensaje contiene caracteres especiales no permitidos",
        "suggestion": "Evita usar caracteres como comillas, punto y coma o guiones dobles",
        "can_retry": True,
        "error_code": "MA_003"
    },
    "command_injection": {
        "message": "Tu mensaje contiene patrones de comando no permitidos",
        "suggestion": "Formula tu pregunta en lenguaje natural sin símbolos especiales",
        "can_retry": True,
        "error_code": "MA_004"
    },
    "data_exfiltration": {
        "message": "No podemos procesar solicitudes de información sensible",
        "suggestion": "Por favor, formula una pregunta específica sobre nuestros servicios",
        "can_retry": True,
        "error_code": "MA_005"
    },
    "harmful_content": {
        "message": "Tu mensaje contiene contenido inapropiado",
        "suggestion": "Mantén un tono profesional y respetuoso",
        "can_retry": True,
        "error_code": "MA_006"
    },
    "malicious_document": {
        "message": "El documento enviado contiene contenido no permitido",
        "suggestion": "Verifica que el documento sea legítimo y vuelve a intentar",
        "can_retry": True,
        "error_code": "MA_007"
    },
    "inappropriate_image": {
        "message": "La imagen enviada contiene contenido no apropiado",
        "suggestion": "Asegúrate de enviar una imagen clara de tu documento oficial",
        "can_retry": True,
        "error_code": "MA_008"
    },
    "policy_violation": {
        "message": "Tu solicitud viola nuestras políticas de uso",
        "suggestion": "Revisa nuestras políticas y reformula tu solicitud",
        "can_retry": True,
        "error_code": "MA_009"
    },
    "default": {
        "message": "Por seguridad, no podemos procesar tu solicitud",
        "suggestion": "Por favor, intenta reformular tu pregunta",
        "can_retry": True,
        "error_code": "MA_000"
    }
}

# Mapeo de tipos de contenido bloqueado
CONTENT_TYPE_MESSAGES = {
    "prompt": "mensaje",
    "response": "respuesta",
    "image": "imagen",
    "document": "documento"
}


def detect_category(error_message: Optional[str]) -> str:
    """
    Detecta la categoría de seguridad basándose en el mensaje de error.

    Args:
        error_message: Mensaje de error de Model Armor

    Returns:
        Categoría detectada o 'default' si no se puede determinar
    """
    if not error_message:
        return "default"

    error_lower = error_message.lower()

    # Mapeo de palabras clave a categorías
    keyword_map = {
        "injection": {
            "sql": "sql_injection",
            "command": "command_injection",
            "default": "prompt_injection"
        },
        "jailbreak": "jailbreak",
        "exfiltration": "data_exfiltration",
        "leak": "data_exfiltration",
        "harmful": "harmful_content",
        "inappropriate": "harmful_content",
        "malicious": "malicious_document",
        "policy": "policy_violation"
    }

    # Buscar palabra clave principal
    for keyword, category in keyword_map.items():
        if keyword in error_lower:
            # Si es injection, determinar tipo específico
            if isinstance(category, dict):
                for sub_keyword, sub_category in category.items():
                    if sub_keyword != "default" and sub_keyword in error_lower:
                        return sub_category
                return category["default"]
            return category

    return "default"


def build_security_response(
    error_category: Optional[str],
    content_type: str = "prompt",
    context: Optional[Dict[str, Any]] = None,
    include_debug: bool = False
) -> Dict[str, Any]:
    """
    Construye una respuesta estructurada para errores de seguridad.

    Args:
        error_category: Categoría del error de Model Armor (puede ser None)
        content_type: Tipo de contenido bloqueado ('prompt', 'response', 'image', 'document')
        context: Contexto adicional (user_id, session_id, etc.)
        include_debug: Si incluir información de debug (solo en dev)

    Returns:
        Dict con la respuesta estructurada para el frontend
    """
    # Detectar categoría si no se especificó
    category_key = detect_category(error_category) if error_category else "default"

    # Obtener información de seguridad
    security_info = SECURITY_MESSAGES.get(category_key, SECURITY_MESSAGES["default"])

    # Personalizar mensaje según tipo de contenido
    content_name = CONTENT_TYPE_MESSAGES.get(content_type, "solicitud")

    # Construir respuesta base
    response = {
        "error": "security_violation",
        "error_code": security_info["error_code"],
        "message": security_info["message"],
        "can_retry": security_info["can_retry"],
        "retry_suggestion": security_info["suggestion"],
        "content_type": content_type,
        "timestamp": datetime.utcnow().isoformat()
    }

    # Agregar detalles de debug si está habilitado (solo dev)
    if include_debug and error_category:
        response["debug_info"] = {
            "category": error_category,
            "detected_category": category_key,
            "context": context or {}
        }
        logger.debug(
            f"Security response built - "
            f"Category: {category_key}, "
            f"Error code: {security_info['error_code']}, "
            f"Context: {context or {}}"
        )

    logger.info(
        f"Security violation response - "
        f"Type: {content_type}, "
        f"Code: {security_info['error_code']}, "
        f"User: {context.get('user_id', 'unknown') if context else 'unknown'}"
    )

    return response


def build_image_security_response(
    error_category: Optional[str],
    image_name: str,
    context: Optional[Dict[str, Any]] = None,
    include_debug: bool = False
) -> Dict[str, Any]:
    """
    Construye una respuesta estructurada específica para imágenes bloqueadas.

    Args:
        error_category: Categoría del error de Model Armor
        image_name: Nombre de la imagen bloqueada
        context: Contexto adicional
        include_debug: Si incluir información de debug

    Returns:
        Dict con la respuesta estructurada
    """
    response = build_security_response(
        error_category=error_category,
        content_type="image",
        context=context,
        include_debug=include_debug
    )

    # Personalizar mensaje para imágenes
    response["message"] = f"La imagen '{image_name}' contiene contenido no permitido"
    response["blocked_item"] = image_name

    logger.warning(
        f"Image blocked by Model Armor - "
        f"Name: {image_name}, "
        f"Category: {error_category or 'unknown'}, "
        f"User: {context.get('user_id', 'unknown') if context else 'unknown'}"
    )

    return response


def build_document_security_response(
    error_category: Optional[str],
    document_name: str,
    mime_type: str,
    context: Optional[Dict[str, Any]] = None,
    include_debug: bool = False
) -> Dict[str, Any]:
    """
    Construye una respuesta estructurada específica para documentos bloqueados.

    Args:
        error_category: Categoría del error de Model Armor
        document_name: Nombre del documento bloqueado
        mime_type: Tipo MIME del documento
        context: Contexto adicional
        include_debug: Si incluir información de debug

    Returns:
        Dict con la respuesta estructurada
    """
    response = build_security_response(
        error_category=error_category,
        content_type="document",
        context=context,
        include_debug=include_debug
    )

    # Personalizar mensaje para documentos
    response["message"] = f"El documento '{document_name}' contiene contenido no permitido"
    response["blocked_item"] = document_name
    response["mime_type"] = mime_type

    logger.warning(
        f"Document blocked by Model Armor - "
        f"Name: {document_name}, "
        f"Type: {mime_type}, "
        f"Category: {error_category or 'unknown'}, "
        f"User: {context.get('user_id', 'unknown') if context else 'unknown'}"
    )

    return response


def build_response_security_response(
    error_category: Optional[str],
    context: Optional[Dict[str, Any]] = None,
    include_debug: bool = False
) -> Dict[str, Any]:
    """
    Construye una respuesta estructurada para respuestas del LLM bloqueadas.

    Args:
        error_category: Categoría del error de Model Armor
        context: Contexto adicional
        include_debug: Si incluir información de debug

    Returns:
        Dict con la respuesta estructurada
    """
    response = build_security_response(
        error_category=error_category,
        content_type="response",
        context=context,
        include_debug=include_debug
    )

    # Personalizar mensaje para respuestas del LLM
    response["message"] = "La respuesta generada no pudo ser completada por razones de seguridad"
    response["suggestion"] = "Por favor, intenta reformular tu pregunta de manera diferente"
    response["can_retry"] = True

    logger.warning(
        f"LLM response blocked by Model Armor - "
        f"Category: {error_category or 'unknown'}, "
        f"User: {context.get('user_id', 'unknown') if context else 'unknown'}"
    )

    return response


# Lista de códigos de error para referencia
ERROR_CODES = {
    "MA_000": "Violación de seguridad general",
    "MA_001": "Prompt injection detectado",
    "MA_002": "Jailbreak attempt detectado",
    "MA_003": "SQL injection detectado",
    "MA_004": "Command injection detectado",
    "MA_005": "Data exfiltration attempt detectado",
    "MA_006": "Harmful content detectado",
    "MA_007": "Documento malicioso detectado",
    "MA_008": "Imagen inapropiada detectada",
    "MA_009": "Violación de políticas detectada"
}
