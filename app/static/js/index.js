// Selectores actualizados para nuestro diseño
const sendButton = document.getElementById('sendButton');
const messageInput = document.getElementById('messageInput');
const resetButton = document.getElementById('resetButton');
const toggleButton = document.getElementById('darkModeToggle');
const chatMessages = document.getElementById('chatMessages');
const chatMain = document.getElementById('chatMain');
const loadingIndicator = document.getElementById('loadingIndicator');
const promptSamplesContainer = document.getElementById('promptSamples');
const promptSamples = document.querySelectorAll('.prompt-sample');

// Check if the user has a saved preference
if (localStorage.getItem('theme') === 'dark') {
    document.body.classList.add('dark-mode');
} else {
    document.body.classList.remove('dark-mode');
}

toggleButton.addEventListener('click', () => {
    document.body.classList.toggle('dark-mode');

    // Save preference in localStorage
    if (document.body.classList.contains('dark-mode')) {
        localStorage.setItem('theme', 'dark');
    } else {
        localStorage.setItem('theme', 'light');
    }
});

// Handling Prompt Samples 

// Show Prompt Samples
function togglePromptSamples() {
    const messages = document.querySelectorAll('.message')
    
    // Initially there is a element in the message, the loading indicator.
    // So I validate if there is more than one element
    const hasMessages = messages.length > 1;

    promptSamplesContainer.style.display = hasMessages ? 'none' : 'block';
}

// Initialize prompt samples visibility
togglePromptSamples();

// Add click event to all prompt samples
promptSamples.forEach(sample => {
    sample.addEventListener('click', async () => {
        const prompt = sample.getAttribute('data-prompt');
        messageInput.value = prompt;
        await submitMessage();
        togglePromptSamples();
    });
});

// Submit chat message via click
sendButton.addEventListener('click', async (e) => {
    if (messageInput.value.trim() !== '') {
        await submitMessage();
    }
});

// Submit chat message via enter
messageInput.addEventListener('keypress', async (e) => {
    if (e.key === 'Enter' && messageInput.value.trim() !== '') {
        await submitMessage();
    }
});

// Reset conversation
resetButton.addEventListener('click', async (e) => {
    if (confirm('¿Estás seguro de que quieres reiniciar la conversación?')) {
        await resetConversation();
    }
});

async function submitMessage() {
    const msg = messageInput.value.trim();
    
    // Add message to UI
    addMessageToUI("human", msg);
    
    // Clear input
    messageInput.value = '';
    
    // Show loading indicator
    showLoading(true);
    
    try {
        // Prompt LLM
        const answer = await askQuestion(msg);
        
        // Add response to UI
        addMessageToUI(answer.type, answer.content);
    } catch (err) {
        console.error("Error submitting question:", err);
        addMessageToUI("ai", "Lo siento, hubo un error al procesar tu solicitud. Por favor intenta nuevamente.");
    } finally {
        // Hide loading indicator
        showLoading(false);
    }
}

// Add message to chat UI with Markdown support
function addMessageToUI(sender, content) {
    const messageDiv = document.createElement('div');
    messageDiv.className = `message ${sender}`;
    
    // Avatar
    const avatarDiv = document.createElement('div');
    avatarDiv.className = `avatar ${sender}-avatar`;
    
    const icon = document.createElement('span');
    icon.className = 'material-icons-round';
    icon.textContent = sender === 'ai' ? 'smart_toy' : 'person';
    avatarDiv.appendChild(icon);
    
    // Message content
    const contentDiv = document.createElement('div');
    contentDiv.className = 'message-content';
    
    // Parse Markdown if message is from AI, otherwise display as-is
    if (sender === 'ai') {
        contentDiv.innerHTML = marked.parse(escapeHtml(content));
    } else {
        contentDiv.textContent = content;
    }
    
    // Build message
    messageDiv.appendChild(avatarDiv);
    messageDiv.appendChild(contentDiv);
    
    // Add to chat
    if (loadingIndicator && loadingIndicator.parentNode === chatMessages) {
        chatMessages.insertBefore(messageDiv, loadingIndicator);
    } else {
        chatMessages.appendChild(messageDiv);
    }
    
    // Hide prompt samples if showing
    togglePromptSamples();
    
    // Scroll to bottom
    scrollToBottom();
}

// Helper function to escape HTML (security)
function escapeHtml(unsafe) {
    return unsafe
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#039;");
}

// Show/hide loading indicator
function showLoading(show) {
    loadingIndicator.style.display = show ? 'flex' : 'none';
    if (show) {
        scrollToBottom();
    }
}

// Scroll chat to bottom
function scrollToBottom() {
    requestAnimationFrame(() => {
        chatMain.scrollTop = chatMain.scrollHeight;
    });
}

// Send request to backend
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

// Reset conversation
async function resetConversation() {
    showLoading(true);
    try {
        // In the future, i need to create a new session. Right now im just removing the messages from the UI

        // const response = await fetch('/api/llm/reset', {
        //     method: 'POST',
        //     headers: {
        //         'Content-Type': 'application/json'
        //     }
        // }).then(() => {
        //     window.location.reload()
        // });
        
        // if (!response.ok) {
        //     throw new Error(`HTTP error! status: ${response.status}`);
        // }

        // Clear chat UI
        // The last element is the loading indicator, thats why I dont remove it.
        const messages = document.querySelectorAll('.message');
        messages.forEach((msg, index) => {
            if (index !== messages.length - 1) {
                msg.remove();
            }
        });

        // Show prompt samples
        togglePromptSamples();
    } catch (err) {
        console.error("Error resetting conversation:", err);
    } finally {
        showLoading(false);
    }
}
