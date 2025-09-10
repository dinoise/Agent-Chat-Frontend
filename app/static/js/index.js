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

// Variables para el streaming
let currentStream = null;
let currentAiMessageDiv = null;
let currentAiContentDiv = null;
let currentMessageContent = '';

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
        // Cancel any ongoing stream
        if (currentStream) {
            currentStream.cancel();
        }
                
        // Start streaming response
        await askQuestionStream(msg, 
            // onChunk callback
            (chunk) => {
                if (chunk.type === 'text_chunk' && chunk.content) {
                    addMessageToUI("ai", chunk.content);
                } else if (chunk.type === 'image' && chunk.image) {
                    // Handle image response
                    addImageToMessage(chunk.image, chunk.content || '');
                }
            },
            // onComplete callback
            () => {
                // console.info('Stream completado');
                finalizeAiMessage();
                showLoading(false);
            },
            // onError callback
            (error) => {
                console.error('Error en stream:', error);
                addMessageToUI("ai", "Lo siento, hubo un error al procesar tu solicitud. Por favor intenta nuevamente.");
                showLoading(false);
            }
        );
        
    } catch (err) {
        console.error("Error submitting question:", err);
        addMessageToUI("ai", "Lo siento, hubo un error al procesar tu solicitud. Por favor intenta nuevamente.");
        showLoading(false);
    }
}

// Create AI message container for streaming
function createAiMessageContainer() {
    currentAiMessageDiv = document.createElement('div');
    currentAiMessageDiv.className = 'message ai';
    
    // Avatar
    const avatarDiv = document.createElement('div');
    avatarDiv.className = 'avatar ai-avatar';
    
    const icon = document.createElement('span');
    icon.className = 'material-icons-round';
    icon.textContent = 'smart_toy';
    avatarDiv.appendChild(icon);
    
    // Message content
    currentAiContentDiv = document.createElement('div');
    currentAiContentDiv.className = 'message-content';
        
    // Build message
    currentAiMessageDiv.appendChild(avatarDiv);
    currentAiMessageDiv.appendChild(currentAiContentDiv);
    
    // Add to chat
    if (loadingIndicator && loadingIndicator.parentNode === chatMessages) {
        chatMessages.insertBefore(currentAiMessageDiv, loadingIndicator);
    } else {
        chatMessages.appendChild(currentAiMessageDiv);
    }
    
    currentMessageContent = '';
    scrollToBottom();
}

// Finalize AI message after streaming completes
function finalizeAiMessage() {
    if (currentAiContentDiv && currentMessageContent) {
        // Ensure final Markdown rendering
        currentAiContentDiv.innerHTML = marked.parse(escapeHtml(currentMessageContent));
    }
    currentAiMessageDiv = null;
    currentAiContentDiv = null;
    currentMessageContent = '';
    
    // Hide prompt samples if showing
    togglePromptSamples();
}

// Add image to message
function addImageToMessage(imageData, caption) {
    if (currentAiContentDiv) {
        // Remove typing indicator if it exists
        const typingIndicator = currentAiContentDiv.querySelector('.typing-indicator');
        if (typingIndicator) {
            typingIndicator.remove();
        }
        
        const imgContainer = document.createElement('div');
        imgContainer.className = 'image-message';
        
        const img = document.createElement('img');
        img.src = `data:image/png;base64,${imageData}`;
        img.alt = 'Generated image';
        
        if (caption) {
            const captionDiv = document.createElement('div');
            captionDiv.className = 'image-caption';
            captionDiv.textContent = caption;
            imgContainer.appendChild(captionDiv);
        }
        
        imgContainer.appendChild(img);
        currentAiContentDiv.appendChild(imgContainer);
        scrollToBottom();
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

// Stream request to backend
async function askQuestionStream(prompt, onChunk, onComplete, onError) {
    try {
        const response = await fetch('/api/llm/call', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'Accept': 'text/event-stream'
            },
            body: JSON.stringify({ prompt }),
        });
        
        if (!response.ok) {
            throw new Error(`HTTP error! status: ${response.status}`);
        }
        
        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        currentStream = { cancel: () => reader.cancel() };
        
        while (true) {
            const { value, done } = await reader.read();
            if (done) break;
            
            const chunk = decoder.decode(value);
            const lines = chunk.split('\n');
            
            for (const line of lines) {
                if (!line.startsWith('data: ')) {
                    continue
                }

                try {
                    const data = JSON.parse(line.substring(6));
                    
                    if (data.type === 'end') {
                        onComplete();
                        break;
                    }
                    if (data.type === 'error') {
                        onError(data.content || data.message);
                        break;
                    }  
                    
                    onChunk(data);
                } catch (e) {
                    console.error('Error parsing SSE data:', e);
                }
            }
        }
        
    } catch (error) {
        if (error.name !== 'AbortError') {
            onError(error.message);
        }
    } finally {
        currentStream = null;
    }
}

// Reset conversation
async function resetConversation() {
    showLoading(true);
    try {
        // Cancel any ongoing stream
        if (currentStream) {
            currentStream.cancel();
            currentStream = null;
        }
        
        // Reset streaming variables
        currentAiMessageDiv = null;
        currentAiContentDiv = null;
        currentMessageContent = '';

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

// Keep the original askQuestion function for compatibility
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