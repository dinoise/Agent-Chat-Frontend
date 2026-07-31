/**
 * History Module
 *
 * Handles conversation history loading and pagination
 */

import { addMessageToUI } from './messages.js';
import { getUserId, getSessionId } from './session.js';

// Pagination state
let isLoadingHistory = false;
let hasMoreHistory = false;
let oldestEventId = null;

/**
 * Get history loading state
 * @returns {Object} History state
 */
export function getHistoryState() {
    return {
        isLoading: isLoadingHistory,
        hasMore: hasMoreHistory,
        oldestEventId: oldestEventId
    };
}

/**
 * Reset history pagination state
 */
export function resetHistoryState() {
    isLoadingHistory = false;
    hasMoreHistory = false;
    oldestEventId = null;
}

/**
 * Load conversation history with pagination
 * @param {string|null} beforeEventId - Load messages before this event ID
 * @param {HTMLElement} chatMessages - Chat messages container
 * @param {HTMLElement} chatMain - Chat container element
 * @param {HTMLElement} loadingIndicator - Loading indicator element
 * @param {Function} showPageLoadingCallback - Callback to show page loading
 * @returns {Promise<void>}
 */
export async function loadConversationHistory(beforeEventId = null, chatMessages, chatMain, loadingIndicator, showPageLoadingCallback) {
    if (isLoadingHistory) {
        console.warn("Ya se está cargando el historial");
        return;
    }

    const userId = getUserId();
    const sessionId = getSessionId();

    if (!userId || !sessionId) {
        console.warn("No hay sesión para cargar historial");
        return;
    }

    isLoadingHistory = true;

    // Show loading indicator
    if (!beforeEventId) {
        // First load: show page loading screen
        showPageLoadingCallback(true);
    } else {
        // Load more: show spinner in button
        showLoadMoreButtonLoading(true);
    }

    try {
        // Build URL with pagination params
        let url = `/api/llm/history/${userId}/${sessionId}?limit=20`;
        if (beforeEventId) {
            url += `&before_event_id=${beforeEventId}`;
        }

        const response = await fetch(url, {
            method: 'GET',
            headers: {
                'Content-Type': 'application/json'
            }
        });

        if (!response.ok) {
            throw new Error(`HTTP error! status: ${response.status}`);
        }

        const data = await response.json();
        console.info(`Cargados ${data.messages.length} mensajes del historial`);

        // Update pagination state
        hasMoreHistory = data.has_more;

        // Render messages in UI
        if (data.messages.length > 0) {
            // Save current scroll position
            const previousScrollHeight = chatMain.scrollHeight;

            // Add messages in reverse order (to maintain chronological order)
            for (let i = data.messages.length - 1; i >= 0; i--) {
                const msg = data.messages[i];
                const role = msg.role === 'user' ? 'human' : 'ai';
                const content = msg.content || '';
                const images = msg.images || [];

                // Use addMessageToUI with insertPosition='start' for history
                addMessageToUI(role, content, images, {
                    eventId: msg.event_id,
                    insertPosition: 'start'
                }, chatMessages, loadingIndicator, chatMain);
            }

            // The oldest message is the first in the array
            oldestEventId = data.messages[0].event_id;

            // Maintain scroll position if loading more messages
            if (beforeEventId) {
                // Calculate how much the container grew
                const newScrollHeight = chatMain.scrollHeight;
                const scrollDelta = newScrollHeight - previousScrollHeight;

                // Adjust scroll to keep view in same place
                chatMain.scrollTop = scrollDelta;
            } else {
                // First load: scroll to bottom
                requestAnimationFrame(() => {
                    chatMain.scrollTop = chatMain.scrollHeight;
                });
            }

            // Show/hide "Load more" button
            updateLoadMoreButton(chatMessages);
        }

    } catch (error) {
        console.error("Error cargando historial:", error);
    } finally {
        isLoadingHistory = false;
        if (!beforeEventId) {
            showPageLoadingCallback(false);
        } else {
            showLoadMoreButtonLoading(false);
        }
    }
}

/**
 * Update "Load more" button visibility
 * @param {HTMLElement} chatMessages - Chat messages container
 */
function updateLoadMoreButton(chatMessages) {
    let loadMoreBtn = document.getElementById('loadMoreButton');

    if (hasMoreHistory && !loadMoreBtn) {
        // Create button if doesn't exist
        loadMoreBtn = document.createElement('button');
        loadMoreBtn.id = 'loadMoreButton';
        loadMoreBtn.className = 'bg-gray-50 dark:bg-gray-900 text-gray-900 dark:text-gray-100 border border-gray-200 dark:border-gray-700 rounded-full px-5 py-2.5 my-4 mx-auto flex items-center justify-center gap-2 cursor-pointer text-sm font-medium transition-all duration-200 hover:bg-primary hover:text-white dark:hover:bg-accent dark:hover:text-gray-900 hover:border-primary dark:hover:border-accent active:scale-95';

        // Create button content
        const buttonText = document.createElement('span');
        buttonText.id = 'loadMoreButtonText';
        buttonText.textContent = 'Cargar mensajes anteriores';

        // Create spinner (initially hidden)
        const spinner = document.createElement('div');
        spinner.id = 'loadMoreButtonSpinner';
        spinner.className = 'hidden w-4 h-4 border-2 border-gray-200 dark:border-gray-600 border-t-primary dark:border-t-white rounded-full animate-spin';

        loadMoreBtn.appendChild(spinner);
        loadMoreBtn.appendChild(buttonText);

        // Add click handler (will be set by index.js)
        loadMoreBtn.dataset.needsHandler = 'true';

        // Add to beginning of chat
        chatMessages.insertBefore(loadMoreBtn, chatMessages.firstChild);
    } else if (!hasMoreHistory && loadMoreBtn) {
        // Remove button if no more messages
        loadMoreBtn.remove();
    }
}

/**
 * Show/hide loading spinner in "Load more" button
 * @param {boolean} show - Whether to show spinner
 */
function showLoadMoreButtonLoading(show) {
    const loadMoreBtn = document.getElementById('loadMoreButton');
    const buttonText = document.getElementById('loadMoreButtonText');
    const spinner = document.getElementById('loadMoreButtonSpinner');

    if (!loadMoreBtn || !buttonText || !spinner) return;

    if (show) {
        // Show spinner and change text
        spinner.classList.remove('hidden');
        buttonText.textContent = 'Cargando...';
        loadMoreBtn.disabled = true;
        loadMoreBtn.classList.add('opacity-75', 'cursor-not-allowed');
        loadMoreBtn.classList.remove('hover:bg-primary', 'dark:hover:bg-accent', 'active:scale-95');
    } else {
        // Hide spinner and restore text
        spinner.classList.add('hidden');
        buttonText.textContent = 'Cargar mensajes anteriores';
        loadMoreBtn.disabled = false;
        loadMoreBtn.classList.remove('opacity-75', 'cursor-not-allowed');
        loadMoreBtn.classList.add('hover:bg-primary', 'dark:hover:bg-accent', 'active:scale-95');
    }
}

/**
 * Setup load more button click handler
 * @param {Function} loadHistoryCallback - Callback to load history
 */
export function setupLoadMoreButton(loadHistoryCallback) {
    // Use event delegation for dynamically created button
    document.addEventListener('click', (e) => {
        const loadMoreBtn = e.target.closest('#loadMoreButton');
        if (loadMoreBtn && !loadMoreBtn.disabled) {
            loadHistoryCallback(oldestEventId);
        }
    });
}
