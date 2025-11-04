/**
 * Streaming Module
 *
 * Handles SSE streaming, question submission, and conversation reset
 */

import { getUserId, getSessionId, updateUrlWithSessionId } from './session.js';
import { arrayBufferToBase64 } from './utils.js';
import { showSecurityNotification } from './security.js';
import { enableInputControls, showLoading, showPageLoading } from './ui.js';
import { resetHistoryState } from './history.js';

// Stream state
let currentStream = null;
let currentStreamId = 0;

/**
 * Get current stream ID
 * @returns {number} Current stream ID
 */
export function getCurrentStreamId() {
    return currentStreamId;
}

/**
 * Cancel current stream if exists
 */
export function cancelCurrentStream() {
    if (currentStream) {
        console.info('Stream cancelled');
        currentStream.cancel();
        currentStream = null;
    }
}

/**
 * Increment stream ID (to invalidate old streams)
 */
export function incrementStreamId() {
    currentStreamId++;
    return currentStreamId;
}

/**
 * Stream request to backend with SSE
 * @param {string} prompt - User prompt
 * @param {Array} images - Array of images
 * @param {Function} onChunk - Callback for each chunk
 * @param {Function} onComplete - Callback when stream completes
 * @param {Function} onError - Callback for errors
 * @param {HTMLElement} chatMessages - Chat messages container
 * @param {HTMLElement} loadingIndicator - Loading indicator element
 * @param {HTMLElement} chatMain - Chat container element
 * @param {HTMLButtonElement} sendButton - Send button element
 * @param {HTMLButtonElement} imageButton - Image button element
 * @returns {Promise<void>}
 */
export async function askQuestionStream(prompt, images, onChunk, onComplete, onError, chatMessages, loadingIndicator, chatMain, sendButton, imageButton) {
    try {
        // Get user_id and session_id
        const userId = getUserId();
        const sessionId = getSessionId();

        if (!userId) {
            onError("No user ID found. Please refresh the page.");
            return;
        }

        // Prepare request body
        const requestBody = {
            prompt,
            user_id: userId
        };

        // Add session_id if exists (optional - will be created if not)
        if (sessionId) {
            requestBody.session_id = sessionId;
        }

        // Add images if present
        if (images && images.length > 0) {
            requestBody.images = images.map(image => ({
                data: arrayBufferToBase64(image.arrayBuffer),
                mime_type: image.type,
                display_name: image.name
            }));
        }

        const response = await fetch(`/api/llm/call`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'Accept': 'text/event-stream'
            },
            body: JSON.stringify(requestBody),
        });

        if (!response.ok) {
            // Handle input security violations (prompt/images blocked before processing)
            if (response.status === 422) { // UNPROCESSABLE_ENTITY
                try {
                    const data = await response.json();

                    if (data.error === 'security_violation') {
                        // Show security notification for input violation
                        showSecurityNotification({
                            type: 'input',
                            message: data.message,
                            suggestion: data.retry_suggestion,
                            errorCode: data.error_code,
                            canRetry: data.can_retry,
                            contentType: data.content_type,
                            blockedItem: data.blocked_item
                        }, chatMessages, loadingIndicator, chatMain);

                        // Enable controls so user can retry
                        enableInputControls(sendButton, imageButton);
                        showLoading(false, loadingIndicator, chatMain);
                        return; // Don't throw error, just return
                    }
                } catch (jsonError) {
                    console.error('Error parsing security response:', jsonError);
                }
            }

            throw new Error(`HTTP error! status: ${response.status}`);
        }

        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        currentStream = { cancel: () => reader.cancel() };

        let buffer = '';

        while (true) {
            const { value, done } = await reader.read();
            if (done) break;

            // Decode and add to buffer
            buffer += decoder.decode(value, { stream: true });

            // Process complete lines
            const lines = buffer.split('\n');

            // Keep last incomplete line in buffer
            buffer = lines.pop() || '';

            for (const line of lines) {
                if (line.trim() === '') continue; // Empty line

                if (!line.startsWith('data: ')) continue; // Validate SSE format

                try {
                    const jsonStr = line.substring(6).trim();
                    const data = JSON.parse(jsonStr);

                    // Handle session creation event
                    if (data.type === 'session_created') {
                        const newSessionId = data.metadata?.session_id;
                        if (newSessionId) {
                            console.log("New session created:", newSessionId);
                            updateUrlWithSessionId(newSessionId);
                        }
                        continue;
                    }

                    // Handle security_error event (LLM response blocked)
                    if (data.type === 'security_error') {
                        showSecurityNotification({
                            type: 'response',
                            message: data.content,
                            suggestion: data.metadata?.retry_suggestion,
                            errorCode: data.metadata?.error_code,
                            canRetry: data.metadata?.can_retry,
                            category: data.metadata?.category
                        }, chatMessages, loadingIndicator, chatMain);

                        // Stop streaming and enable controls
                        onComplete();
                        break;
                    }

                    // Handle end event
                    if (data.type === 'end') {
                        onComplete();
                        continue;
                    }

                    // Handle error event
                    if (data.type === 'error') {
                        onError(data.content || data.message);
                        break;
                    }

                    // Pass chunk to callback
                    onChunk(data);
                } catch (e) {
                    console.error('Error parsing SSE data:', e, 'Line:', line);
                }
            }
        }

        // Process any remaining data in buffer
        if (buffer.trim() !== '') {
            console.warn('Unprocessed buffer content:', buffer);
        }

    } catch (error) {
        // Don't call onError if it was an AbortError (cancellation)
        if (error.name !== 'AbortError') {
            onError(error.message);
        }
    } finally {
        currentStream = null;
    }
}

/**
 * Reset conversation
 * @param {HTMLElement} chatMessages - Chat messages container
 * @param {HTMLElement} pageLoadingScreen - Page loading screen element
 * @param {HTMLButtonElement} sendButton - Send button element
 * @param {HTMLButtonElement} imageButton - Image button element
 * @param {Function} togglePromptSamplesCallback - Callback to toggle prompt samples
 * @param {Function} finalizeMessageCallback - Callback to finalize current message
 * @returns {Promise<void>}
 */
export async function resetConversation(chatMessages, pageLoadingScreen, sendButton, imageButton, togglePromptSamplesCallback, finalizeMessageCallback) {
    showPageLoading(true, pageLoadingScreen);
    try {
        // Cancel any ongoing stream
        cancelCurrentStream();

        // Reset streaming variables
        incrementStreamId();

        // Finalize current message if exists
        if (finalizeMessageCallback) {
            finalizeMessageCallback();
        }

        // Reset pagination variables
        resetHistoryState();

        // Get user_id and session_id
        const userId = getUserId();
        const sessionId = getSessionId();

        if (!userId) {
            console.error("No user ID found for reset");
            showPageLoading(false, pageLoadingScreen);
            return;
        }

        if (!sessionId) {
            console.error("No session ID found for reset");
            showPageLoading(false, pageLoadingScreen);
            return;
        }

        // Call reset endpoint
        const response = await fetch(`/api/llm/reset`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                user_id: userId,
                session_id: sessionId
            })
        });

        if (!response.ok) {
            throw new Error(`HTTP error! status: ${response.status}`);
        }

        const result = await response.json();
        console.log("Reset result:", result);

        // Update URL with new session_id
        if (result.new_session_id) {
            updateUrlWithSessionId(result.new_session_id);
        }

        // Clear chat UI (remove all messages)
        const messages = document.querySelectorAll('.message');
        messages.forEach(msg => {
            msg.remove();
        });

        // Remove load more button if exists
        const loadMoreBtn = document.getElementById('loadMoreButton');
        if (loadMoreBtn) {
            loadMoreBtn.remove();
        }

        // Show prompt samples
        if (togglePromptSamplesCallback) {
            togglePromptSamplesCallback();
        }
    } catch (err) {
        console.error("Error resetting conversation:", err);
        // Show error message
        const addMessageCallback = window.addMessageToUI;
        if (addMessageCallback) {
            addMessageCallback("ai", "Error al reiniciar la conversación. Por favor, recarga la página.");
        }
    } finally {
        showPageLoading(false, pageLoadingScreen);
    }
}
