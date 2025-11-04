/**
 * Session Management Module
 *
 * Handles user_id and session_id retrieval,
 * URL updates, and session initialization
 */

/**
 * Get current user_id from URL
 * @returns {string|null} User ID or null if not found
 */
export function getUserId() {
    // URL format: /chat/user_id or /chat/user_id/session_id
    const pathParts = window.location.pathname.split('/').filter(p => p);

    // pathParts[0] should be 'chat'
    // pathParts[1] should be user_id
    if (pathParts.length >= 2 && pathParts[0] === 'chat') {
        return pathParts[1];
    }

    // Fallback to sessionStorage
    return window.userId || sessionStorage.getItem('userId');
}

/**
 * Get current session_id from URL (numeric ID from Vertex AI)
 * @returns {string|null} Session ID or null if not found
 */
export function getSessionId() {
    // URL format: /chat/user_id/session_id
    const pathParts = window.location.pathname.split('/').filter(p => p);

    // pathParts[0] should be 'chat'
    // pathParts[1] should be user_id
    // pathParts[2] should be session_id (if exists)
    if (pathParts.length >= 3 && pathParts[0] === 'chat') {
        return pathParts[2];
    }

    // Fallback to sessionStorage
    return window.sessionId || sessionStorage.getItem('sessionId');
}

/**
 * Save user_id and session_id
 * @param {string} userId - User ID
 * @param {string} sessionId - Session ID
 */
export function setSessionInfo(userId, sessionId) {
    window.userId = userId;
    window.sessionId = sessionId;
    sessionStorage.setItem('userId', userId);
    if (sessionId) {
        sessionStorage.setItem('sessionId', sessionId);
    }
}

/**
 * Update URL with new session_id
 * @param {string} sessionId - New session ID
 */
export function updateUrlWithSessionId(sessionId) {
    const userId = getUserId();
    if (userId && sessionId) {
        const newUrl = `/chat/${userId}/${sessionId}`;
        window.history.pushState({}, '', newUrl);
        setSessionInfo(userId, sessionId);
        console.log("URL updated with session_id:", sessionId);
    }
}

/**
 * Initialize session on page load
 * @param {Function} loadHistoryCallback - Callback to load conversation history
 * @returns {Promise<void>}
 */
export async function initializeSession(loadHistoryCallback) {
    const userId = getUserId();
    const sessionId = getSessionId();

    if (userId) {
        setSessionInfo(userId, sessionId);
        console.log("Session initialized - user_id:", userId, "session_id:", sessionId || "none (will be created)");

        // Load history if session_id exists
        if (sessionId && loadHistoryCallback) {
            await loadHistoryCallback();
        }
    } else {
        console.warn("No user_id found in URL");
    }
}
