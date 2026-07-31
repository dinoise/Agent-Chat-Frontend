/**
 * Security Module
 *
 * Handles security notifications when Model Armor blocks content
 */

import { scrollToBottom } from './utils.js';

/**
 * Show security notification when content is blocked by Model Armor
 * @param {Object} securityData - Security violation data
 * @param {HTMLElement} chatMessages - Chat messages container
 * @param {HTMLElement} loadingIndicator - Loading indicator element
 * @param {HTMLElement} chatMain - Chat container element
 */
export function showSecurityNotification(securityData, chatMessages, loadingIndicator, chatMain) {
    const {
        type,           // 'input' or 'response'
        message,        // User-friendly message
        suggestion,     // Suggestion to fix
        errorCode,      // Error code (MA_001, etc.)
        canRetry,       // Boolean
        contentType,    // 'prompt', 'image', 'document', or 'response'
        blockedItem,    // For images/documents
        category        // For response blocks
    } = securityData;

    // Create notification container
    const notificationDiv = document.createElement('div');
    notificationDiv.className = 'security-notification flex gap-3 max-w-[90%] self-center my-4 p-5 bg-orange-50 dark:bg-orange-900/20 border-l-4 border-orange-500 rounded-lg shadow-soft dark:shadow-soft-dark animate-slide-in';

    // Icon
    const iconDiv = document.createElement('div');
    iconDiv.className = 'flex-shrink-0 text-orange-500 dark:text-orange-400';
    const icon = document.createElement('span');
    icon.className = 'material-icons-round text-3xl';
    icon.textContent = 'shield';
    iconDiv.appendChild(icon);

    // Content
    const contentDiv = document.createElement('div');
    contentDiv.className = 'flex-1';

    // Title
    const titleDiv = document.createElement('div');
    titleDiv.className = 'font-semibold text-orange-800 dark:text-orange-300 text-lg mb-2 flex items-center gap-2';

    const titleIcon = document.createElement('span');
    titleIcon.className = 'material-icons-round text-xl';
    titleIcon.textContent = 'warning';

    const titleText = document.createElement('span');
    if (type === 'input') {
        titleText.textContent = 'Contenido Bloqueado';
    } else {
        titleText.textContent = 'Respuesta Bloqueada por Seguridad';
    }

    titleDiv.appendChild(titleIcon);
    titleDiv.appendChild(titleText);

    // Message
    const messageDiv = document.createElement('div');
    messageDiv.className = 'text-orange-700 dark:text-orange-200 mb-3';
    messageDiv.textContent = message;

    // Additional info for blocked items
    if (blockedItem) {
        const itemDiv = document.createElement('div');
        itemDiv.className = 'text-sm text-orange-600 dark:text-orange-300 mb-2 italic';
        itemDiv.textContent = `Elemento bloqueado: ${blockedItem}`;
        messageDiv.appendChild(itemDiv);
    }

    // Suggestion box
    const suggestionDiv = document.createElement('div');
    suggestionDiv.className = 'bg-white dark:bg-gray-800 p-3 rounded-md border border-orange-200 dark:border-orange-800 mb-3';

    const suggestionTitle = document.createElement('div');
    suggestionTitle.className = 'font-medium text-orange-800 dark:text-orange-300 mb-1 flex items-center gap-1';
    const bulbIcon = document.createElement('span');
    bulbIcon.className = 'material-icons-round text-sm';
    bulbIcon.textContent = 'lightbulb';
    suggestionTitle.appendChild(bulbIcon);
    suggestionTitle.appendChild(document.createTextNode('Sugerencia'));

    const suggestionText = document.createElement('div');
    suggestionText.className = 'text-orange-700 dark:text-orange-200 text-sm';
    suggestionText.textContent = suggestion || 'Por favor, reformula tu solicitud de manera diferente';

    suggestionDiv.appendChild(suggestionTitle);
    suggestionDiv.appendChild(suggestionText);

    // Close button
    const closeButton = document.createElement('button');
    closeButton.className = 'px-4 py-2 bg-orange-500 hover:bg-orange-600 dark:bg-orange-600 dark:hover:bg-orange-700 text-white rounded-lg transition-colors duration-200 font-medium text-sm flex items-center gap-1';
    const closeIcon = document.createElement('span');
    closeIcon.className = 'material-icons-round text-sm';
    closeIcon.textContent = 'close';
    closeButton.appendChild(closeIcon);
    closeButton.appendChild(document.createTextNode('Cerrar'));
    closeButton.onclick = () => {
        notificationDiv.classList.add('animate-fade-out');
        setTimeout(() => notificationDiv.remove(), 300);
    };

    // Footer with error code
    const footerDiv = document.createElement('div');
    footerDiv.className = 'text-xs text-orange-600 dark:text-orange-400 mt-2 flex items-center gap-2';

    if (errorCode) {
        const codeSpan = document.createElement('span');
        codeSpan.className = 'font-mono bg-orange-100 dark:bg-orange-900/40 px-2 py-1 rounded';
        codeSpan.textContent = `Código: ${errorCode}`;
        footerDiv.appendChild(codeSpan);
    }

    const timestamp = document.createElement('span');
    timestamp.textContent = new Date().toLocaleTimeString();
    footerDiv.appendChild(timestamp);

    // Build notification
    contentDiv.appendChild(titleDiv);
    contentDiv.appendChild(messageDiv);
    contentDiv.appendChild(suggestionDiv);
    contentDiv.appendChild(closeButton);
    contentDiv.appendChild(footerDiv);

    notificationDiv.appendChild(iconDiv);
    notificationDiv.appendChild(contentDiv);

    // Add to chat
    if (loadingIndicator && loadingIndicator.parentNode === chatMessages) {
        chatMessages.insertBefore(notificationDiv, loadingIndicator);
    } else {
        chatMessages.appendChild(notificationDiv);
    }

    scrollToBottom(chatMain);

    // Auto-dismiss after 10 seconds
    setTimeout(() => {
        if (notificationDiv.parentNode) {
            notificationDiv.classList.add('animate-fade-out');
            setTimeout(() => notificationDiv.remove(), 300);
        }
    }, 10000);

    // Track analytics (if available)
    if (typeof gtag !== 'undefined') {
        gtag('event', 'security_violation', {
            'event_category': 'Security',
            'event_label': errorCode || 'unknown',
            'value': type === 'input' ? 1 : 2
        });
    }

    console.warn('Security violation detected:', {
        type,
        errorCode,
        contentType,
        category,
        timestamp: new Date().toISOString()
    });
}
