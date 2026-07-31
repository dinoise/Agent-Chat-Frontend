/**
 * Main Application Entry Point
 *
 * Orchestrates all modules and handles user interactions
 */

// Import modules
import { setupDarkMode, disableInputControls, enableInputControls, showLoading, showPageLoading, togglePromptSamples, setupPromptSamples } from './modules/ui.js';
import { initializeSession } from './modules/session.js';
import { setupImageHandlers, getSelectedImages, clearAllImages } from './modules/images.js';
import { addMessageToUI, finalizeAiMessage, addImageToMessage } from './modules/messages.js';
import { loadConversationHistory, setupLoadMoreButton } from './modules/history.js';
import { askQuestionStream, resetConversation, cancelCurrentStream, getCurrentStreamId, incrementStreamId } from './modules/streaming.js';

// ==================== DOM Elements ====================
const sendButton = document.getElementById('sendButton');
const messageInput = document.getElementById('messageInput');
const resetButton = document.getElementById('resetButton');
const chatMessages = document.getElementById('chatMessages');
const chatMain = document.getElementById('chatMain');
const loadingIndicator = document.getElementById('loadingIndicator');
const pageLoadingScreen = document.getElementById('pageLoadingScreen');
const promptSamplesContainer = document.getElementById('promptSamples');
const promptSamples = document.querySelectorAll('.prompt-sample');

// Image handling elements
const imageButton = document.getElementById('imageButton');
const imageInput = document.getElementById('imageInput');

// ==================== Initialization ====================

// Setup dark mode
setupDarkMode();

// Setup image handlers
setupImageHandlers(imageButton, imageInput, document.getElementById('clearImages'));

// Setup load more button handler
setupLoadMoreButton((beforeEventId) => {
    loadConversationHistory(
        beforeEventId,
        chatMessages,
        chatMain,
        loadingIndicator,
        (show) => showPageLoading(show, pageLoadingScreen)
    );
});

// Setup prompt samples (but don't toggle visibility yet)
setupPromptSamples(promptSamples, messageInput, submitMessage, promptSamplesContainer);

// Initialize session on page load
document.addEventListener('DOMContentLoaded', async function() {
    await initializeSession(async () => {
        await loadConversationHistory(
            null,
            chatMessages,
            chatMain,
            loadingIndicator,
            (show) => showPageLoading(show, pageLoadingScreen)
        );
    });

    // Toggle prompt samples AFTER history is loaded
    togglePromptSamples(promptSamplesContainer);
});

// ==================== Event Listeners ====================

// Submit message via click
sendButton.addEventListener('click', async (e) => {
    if (!sendButton.disabled && (messageInput.value.trim() !== '' || getSelectedImages().length > 0)) {
        await submitMessage();
    }
});

// Submit message via Enter key
messageInput.addEventListener('keypress', async (e) => {
    if (e.key === 'Enter' && (messageInput.value.trim() !== '' || getSelectedImages().length > 0)) {
        if (!sendButton.disabled) {
            await submitMessage();
        } else {
            e.preventDefault();
        }
    }
});

// Reset conversation
resetButton.addEventListener('click', async (e) => {
    if (confirm('¿Estás seguro de que quieres reiniciar la conversación?')) {
        await resetConversation(
            chatMessages,
            pageLoadingScreen,
            sendButton,
            imageButton,
            () => togglePromptSamples(promptSamplesContainer),
            finalizeAiMessage
        );
    }
});

// ==================== Main Functions ====================

/**
 * Submit message to backend
 */
async function submitMessage() {
    const msg = messageInput.value.trim();

    // Validate that we have either text or images
    if (!msg && getSelectedImages().length === 0) {
        return;
    }

    // Add message to UI (including images if any)
    addMessageToUI("human", msg, getSelectedImages(), {}, chatMessages, loadingIndicator, chatMain);

    // Hide prompt samples when user sends first message
    togglePromptSamples(promptSamplesContainer);

    // Clear input and images
    messageInput.value = '';
    const imagesToSend = [...getSelectedImages()]; // Copy before clearing
    clearAllImages();

    // Disable input controls while agent is responding
    disableInputControls(sendButton, imageButton);

    // Show loading indicator
    showLoading(true, loadingIndicator, chatMain);

    try {
        // Cancel any ongoing stream
        cancelCurrentStream();

        // Remove partial AI message from UI if it exists
        const partialMessage = document.querySelector('.message[data-partial="true"]');
        if (partialMessage) {
            partialMessage.remove();
        }

        // Clean up previous message state
        finalizeAiMessage();

        // Create new stream ID
        const thisStreamId = incrementStreamId();

        // Start streaming response
        await askQuestionStream(
            msg,
            imagesToSend,
            // onChunk callback
            (chunk) => {
                // Ignore chunks from old streams
                if (thisStreamId !== getCurrentStreamId()) {
                    console.log('Ignoring chunk from old stream');
                    return;
                }

                if (chunk.type === 'text_chunk' && chunk.content) {
                    // Create new message for each chunk
                    addMessageToUI("ai", chunk.content, null, { createNewMessage: true }, chatMessages, loadingIndicator, chatMain);
                } else if (chunk.type === 'image' && chunk.image) {
                    // Handle image response
                    addImageToMessage(chunk.image, chunk.content || '', chatMain);
                }
            },
            // onComplete callback
            () => {
                // Ignore if not current stream
                if (thisStreamId !== getCurrentStreamId()) {
                    console.log('Ignoring complete from old stream');
                    return;
                }

                finalizeAiMessage();
                showLoading(false, loadingIndicator, chatMain);
                enableInputControls(sendButton, imageButton);
                togglePromptSamples(promptSamplesContainer);
            },
            // onError callback
            (error) => {
                // Ignore if not current stream
                if (thisStreamId !== getCurrentStreamId()) {
                    console.log('Ignoring error from old stream');
                    return;
                }

                console.error('Error en stream:', error);

                // Handle expired session
                if (error.includes('session') || error.includes('Session')) {
                    addMessageToUI("ai", "Tu sesión ha expirado. Recargando la página...", null, {}, chatMessages, loadingIndicator, chatMain);
                    setTimeout(() => {
                        window.location.reload();
                    }, 2000);
                } else {
                    addMessageToUI("ai", "Lo siento, hubo un error al procesar tu solicitud. Por favor intenta nuevamente.", null, {}, chatMessages, loadingIndicator, chatMain);
                }

                showLoading(false, loadingIndicator, chatMain);
                enableInputControls(sendButton, imageButton);
            },
            chatMessages,
            loadingIndicator,
            chatMain,
            sendButton,
            imageButton
        );

    } catch (err) {
        console.error("Error submitting question:", err);
        addMessageToUI("ai", "Lo siento, hubo un error al procesar tu solicitud. Por favor intenta nuevamente.", null, {}, chatMessages, loadingIndicator, chatMain);
        showLoading(false, loadingIndicator, chatMain);
        enableInputControls(sendButton, imageButton);
    }
}

// ==================== Compatibility ====================

// Keep original askQuestion function for compatibility
async function askQuestion(prompt) {
    const response = await fetch('/api/llm/call', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
            'Accept': 'application/json'
        },
        body: JSON.stringify({ prompt }),
    });

    if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
    }

    return await response.json();
}

// Export for potential external use
window.askQuestion = askQuestion;
