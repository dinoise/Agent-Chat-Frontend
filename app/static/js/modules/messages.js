/**
 * Messages Module
 *
 * Handles message rendering, markdown parsing,
 * and message state management
 */

import { escapeHtml, scrollToBottom } from './utils.js';

// Current AI message state for streaming
let currentAiMessageDiv = null;
let currentAiContentDiv = null;
let currentMessageContent = '';

/**
 * Get current AI message state
 * @returns {Object} Current message state
 */
export function getCurrentMessageState() {
    return {
        messageDiv: currentAiMessageDiv,
        contentDiv: currentAiContentDiv,
        content: currentMessageContent
    };
}

/**
 * Finalize AI message after streaming completes
 */
export function finalizeAiMessage() {
    if (currentAiContentDiv && currentMessageContent) {
        // Ensure final Markdown rendering
        const textDiv = currentAiContentDiv.querySelector('div');
        if (textDiv) {
            textDiv.innerHTML = marked.parse(escapeHtml(currentMessageContent));
        }
    }
    currentAiMessageDiv = null;
    currentAiContentDiv = null;
    currentMessageContent = '';
}

/**
 * Add image to current AI message
 * @param {string} imageData - Base64 image data
 * @param {string} caption - Image caption
 * @param {HTMLElement} chatMain - Chat container element
 */
export function addImageToMessage(imageData, caption, chatMain) {
    if (currentAiContentDiv) {
        // Remove typing indicator if it exists
        const typingIndicator = currentAiContentDiv.querySelector('.typing-indicator');
        if (typingIndicator) {
            typingIndicator.remove();
        }

        const imgContainer = document.createElement('div');
        imgContainer.className = 'my-4';

        const img = document.createElement('img');
        img.src = `data:image/png;base64,${imageData}`;
        img.alt = 'Generated image';
        img.className = 'max-w-full rounded-lg shadow-soft dark:shadow-soft-dark';

        if (caption) {
            const captionDiv = document.createElement('div');
            captionDiv.className = 'mt-2 italic text-gray-600 dark:text-gray-400';
            captionDiv.textContent = caption;
            imgContainer.appendChild(captionDiv);
        }

        imgContainer.appendChild(img);
        currentAiContentDiv.appendChild(imgContainer);
        scrollToBottom(chatMain);
    }
}

/**
 * Add message to chat UI with Markdown support
 * @param {string} sender - 'human' or 'ai'
 * @param {string} content - Message content
 * @param {Array|null} images - Array of images
 * @param {Object} options - Additional options
 * @param {HTMLElement} chatMessages - Chat messages container
 * @param {HTMLElement} loadingIndicator - Loading indicator element
 * @param {HTMLElement} chatMain - Chat container element
 */
export function addMessageToUI(sender, content, images = null, options = {}, chatMessages, loadingIndicator, chatMain) {
    const {
        eventId = null,           // ID del evento (para historial)
        insertPosition = 'end',   // 'end' (nuevos mensajes) o 'start' (historial)
        createNewMessage = true   // Si es false, actualiza el mensaje actual (streaming)
    } = options;

    const isAi = sender === 'ai';

    // Si es un mensaje del AI en modo streaming y ya existe un mensaje en progreso
    // Y NO se solicita crear un nuevo mensaje
    if (isAi && !eventId && !createNewMessage && currentAiMessageDiv && currentAiContentDiv) {
        // Actualizar el contenido acumulado
        currentMessageContent += content;
        // Actualizar el div con el contenido parcial
        const textDiv = currentAiContentDiv.querySelector('div');
        if (textDiv) {
            textDiv.innerHTML = marked.parse(escapeHtml(currentMessageContent));
        }
        scrollToBottom(chatMain);
        return; // No crear un nuevo mensaje
    }

    const messageDiv = document.createElement('div');

    // Tailwind classes for message container (with animation)
    messageDiv.className = `message flex gap-3 max-w-[90%] ${isAi ? 'self-start' : 'self-end flex-row-reverse'}`;

    // Agregar event_id si existe (para historial)
    if (eventId) {
        messageDiv.dataset.eventId = eventId;
    }

    // Avatar
    const avatarDiv = document.createElement('div');
    if (isAi) {
        avatarDiv.className = 'w-10 h-10 rounded-full bg-primary-light dark:bg-accent/20 text-primary dark:text-accent flex items-center justify-center flex-shrink-0 mt-1';
    } else {
        avatarDiv.className = 'w-10 h-10 rounded-full bg-gray-300 dark:bg-gray-700 text-gray-700 dark:text-gray-300 flex items-center justify-center flex-shrink-0 mt-1';
    }

    const icon = document.createElement('span');
    icon.className = 'material-icons-round text-2xl';
    icon.textContent = isAi ? 'smart_toy' : 'person';
    avatarDiv.appendChild(icon);

    // Message content
    const contentDiv = document.createElement('div');
    if (isAi) {
        contentDiv.className = 'message-content px-4 py-3 rounded-message leading-relaxed text-[15px] shadow-soft dark:shadow-soft-dark break-words max-w-full bg-gray-100 dark:bg-gray-800 text-gray-900 dark:text-white rounded-bl-sm';
    } else {
        contentDiv.className = 'message-content px-4 py-3 rounded-message leading-relaxed text-[15px] shadow-soft dark:shadow-soft-dark break-words max-w-full bg-primary dark:bg-accent text-white dark:text-gray-900 rounded-br-sm';
    }

    // Add images if present
    if (images && images.length > 0) {
        const imagesContainer = document.createElement('div');
        imagesContainer.className = 'flex flex-wrap gap-2 mb-2';

        images.forEach(image => {
            const imgDiv = document.createElement('div');
            imgDiv.className = 'inline-block';

            const img = document.createElement('img');
            img.className = 'max-w-[200px] rounded-lg shadow-soft dark:shadow-soft-dark';

            // Diferentes formatos de imagen
            if (image.dataUrl) {
                // Formato: imagen subida en tiempo real
                img.src = image.dataUrl;
                img.alt = image.name || 'Uploaded image';
            } else if (image.data && image.mime_type) {
                // Formato: imagen del historial (base64)
                img.src = `data:${image.mime_type};base64,${image.data}`;
                img.alt = 'Image';
            }

            imgDiv.appendChild(img);
            imagesContainer.appendChild(imgDiv);
        });

        contentDiv.appendChild(imagesContainer);
    }

    // Add text content if present
    if (content) {
        const textDiv = document.createElement('div');

        // Parse Markdown if message is from AI, otherwise display as-is
        if (sender === 'ai') {
            textDiv.innerHTML = marked.parse(escapeHtml(content));
        } else {
            textDiv.textContent = content;
        }

        contentDiv.appendChild(textDiv);
    }

    // Build message
    messageDiv.appendChild(avatarDiv);
    messageDiv.appendChild(contentDiv);

    // Add to chat - diferentes posiciones según el caso
    if (insertPosition === 'start') {
        // Insertar al inicio (para historial)
        const loadMoreBtn = document.getElementById('loadMoreButton');
        if (loadMoreBtn && loadMoreBtn.parentNode === chatMessages) {
            chatMessages.insertBefore(messageDiv, loadMoreBtn.nextSibling);
        } else {
            chatMessages.insertBefore(messageDiv, chatMessages.firstChild);
        }
    } else {
        // Insertar al final (para nuevos mensajes)
        if (loadingIndicator && loadingIndicator.parentNode === chatMessages) {
            chatMessages.insertBefore(messageDiv, loadingIndicator);
        } else {
            chatMessages.appendChild(messageDiv);
        }

        // Scroll to bottom solo para nuevos mensajes
        scrollToBottom(chatMain);
    }

    // Si es un mensaje del AI nuevo (no historial) y queremos crear un nuevo mensaje
    // NO guardamos referencias para que cada chunk sea independiente
    if (isAi && !eventId && createNewMessage) {
        // Finalizar el mensaje anterior si existe
        if (currentAiMessageDiv) {
            finalizeAiMessage();
        }
        // Para mensajes independientes, no guardamos referencias
        currentAiMessageDiv = null;
        currentAiContentDiv = null;
        currentMessageContent = '';
    } else if (isAi && !eventId && !createNewMessage) {
        // Si NO queremos crear un nuevo mensaje (modo acumulativo)
        currentAiMessageDiv = messageDiv;
        currentAiContentDiv = contentDiv;
        currentMessageContent = content || '';
    }
}
