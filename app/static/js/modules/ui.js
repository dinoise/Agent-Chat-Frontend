/**
 * UI Controls Module
 *
 * Handles UI state, dark mode, loading indicators,
 * and input controls (enable/disable)
 */

/**
 * Disable input controls while agent is responding
 * @param {HTMLButtonElement} sendButton - Send button element
 * @param {HTMLButtonElement} imageButton - Image button element
 */
export function disableInputControls(sendButton, imageButton) {
    sendButton.disabled = true;
    imageButton.disabled = true;

    // Visual feedback for disabled state
    sendButton.classList.add('opacity-50', 'cursor-not-allowed', 'pointer-events-none');
    imageButton.classList.add('opacity-50', 'cursor-not-allowed', 'pointer-events-none');
}

/**
 * Enable input controls after agent finishes responding
 * @param {HTMLButtonElement} sendButton - Send button element
 * @param {HTMLButtonElement} imageButton - Image button element
 */
export function enableInputControls(sendButton, imageButton) {
    sendButton.disabled = false;
    imageButton.disabled = false;

    // Remove visual feedback
    sendButton.classList.remove('opacity-50', 'cursor-not-allowed', 'pointer-events-none');
    imageButton.classList.remove('opacity-50', 'cursor-not-allowed', 'pointer-events-none');
}

/**
 * Show/hide loading indicator (typing dots)
 * @param {boolean} show - Whether to show or hide
 * @param {HTMLElement} loadingIndicator - Loading indicator element
 * @param {HTMLElement} chatMain - Chat container element
 */
export function showLoading(show, loadingIndicator, chatMain) {
    if (show) {
        loadingIndicator.classList.remove('hidden');
        loadingIndicator.classList.add('flex');
        // Scroll to bottom
        requestAnimationFrame(() => {
            chatMain.scrollTop = chatMain.scrollHeight;
        });
    } else {
        loadingIndicator.classList.add('hidden');
        loadingIndicator.classList.remove('flex');
    }
}

/**
 * Show/hide page loading screen (spinner)
 * @param {boolean} show - Whether to show or hide
 * @param {HTMLElement} pageLoadingScreen - Page loading screen element
 */
export function showPageLoading(show, pageLoadingScreen) {
    if (show) {
        pageLoadingScreen.classList.remove('hidden');
        pageLoadingScreen.classList.add('flex');
    } else {
        pageLoadingScreen.classList.add('hidden');
        pageLoadingScreen.classList.remove('flex');
    }
}

/**
 * Toggle dark mode
 */
export function setupDarkMode() {
    const toggleButton = document.getElementById('darkModeToggle');

    // Check if user has saved preference
    if (localStorage.getItem('theme') === 'dark') {
        document.body.classList.add('dark');
    } else {
        document.body.classList.remove('dark');
    }

    toggleButton.addEventListener('click', () => {
        document.body.classList.toggle('dark');

        // Save preference in localStorage
        if (document.body.classList.contains('dark')) {
            localStorage.setItem('theme', 'dark');
        } else {
            localStorage.setItem('theme', 'light');
        }
    });
}

/**
 * Toggle prompt samples visibility based on message count
 * @param {HTMLElement} promptSamplesContainer - Prompt samples container
 */
export function togglePromptSamples(promptSamplesContainer) {
    const messages = document.querySelectorAll('.message');
    const hasMessages = messages.length > 0;

    if (hasMessages) {
        promptSamplesContainer.classList.add('hidden');
    } else {
        promptSamplesContainer.classList.remove('hidden');
    }
}

/**
 * Setup prompt samples click handlers
 * @param {NodeList} promptSamples - Prompt sample elements
 * @param {HTMLInputElement} messageInput - Message input element
 * @param {Function} submitMessageCallback - Callback to submit message
 * @param {HTMLElement} promptSamplesContainer - Prompt samples container
 */
export function setupPromptSamples(promptSamples, messageInput, submitMessageCallback, promptSamplesContainer) {
    promptSamples.forEach(sample => {
        sample.addEventListener('click', async () => {
            const prompt = sample.getAttribute('data-prompt');
            messageInput.value = prompt;
            await submitMessageCallback();
            togglePromptSamples(promptSamplesContainer);
        });
    });
}
