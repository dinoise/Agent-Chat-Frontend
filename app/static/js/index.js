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

// Selectores para manejo de imágenes
const imageButton = document.getElementById('imageButton');
const imageInput = document.getElementById('imageInput');
const imagePreviewContainer = document.getElementById('imagePreviewContainer');
const imagePreviews = document.getElementById('imagePreviews');
const clearImagesButton = document.getElementById('clearImages');

// Variables para el streaming
let currentStream = null;
let currentAiMessageDiv = null;
let currentAiContentDiv = null;
let currentMessageContent = '';

// Variables para manejo de imágenes
let selectedImages = [];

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

// Init the session
document.addEventListener('DOMContentLoaded', function() {
    initializeSession();
});

// Submit chat message via click
sendButton.addEventListener('click', async (e) => {
    if (messageInput.value.trim() !== '' || selectedImages.length > 0) {
        await submitMessage();
    }
});

// Submit chat message via enter
messageInput.addEventListener('keypress', async (e) => {
    if (e.key === 'Enter' && (messageInput.value.trim() !== '' || selectedImages.length > 0)) {

        // console.log( selectedImages )
        await submitMessage();
    }
});

// Reset conversation
resetButton.addEventListener('click', async (e) => {
    if (confirm('¿Estás seguro de que quieres reiniciar la conversación?')) {
        await resetConversation();
    }
});

// Image upload event listeners
imageButton.addEventListener('click', () => {
    imageInput.click();
});

imageInput.addEventListener('change', handleImageSelect);

clearImagesButton.addEventListener('click', clearAllImages);

async function submitMessage() {
    const msg = messageInput.value.trim();

    // Validate that we have either text or images
    if (!msg && selectedImages.length === 0) {
        return;
    }

    // Add message to UI (including images if any)
    addMessageToUI("human", msg, selectedImages);

    // Clear input and images
    messageInput.value = '';
    const imagesToSend = [...selectedImages]; // Copy before clearing
    clearAllImages();

    // Show loading indicator
    showLoading(true);

    try {
        // Cancel any ongoing stream
        if (currentStream) {
            currentStream.cancel();
        }

        // Start streaming response
        await askQuestionStream(msg, imagesToSend, 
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
                
                // Manejar error de sesión expirada específicamente
                if (error.includes('session') || error.includes('Session')) {
                    addMessageToUI("ai", "Tu sesión ha expirado. Recargando la página...");
                    setTimeout(() => {
                        window.location.reload();
                    }, 2000);
                } else {
                    addMessageToUI("ai", "Lo siento, hubo un error al procesar tu solicitud. Por favor intenta nuevamente.");
                }
                
                showLoading(false);
            }
        );
        
    } catch (err) {
        console.error("Error submitting question:", err);
        addMessageToUI("ai", "Lo siento, hubo un error al procesar tu solicitud. Por favor intenta nuevamente.");
        showLoading(false);
    }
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
function addMessageToUI(sender, content, images = null) {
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

    // Add images if present (for human messages)
    if (sender === 'human' && images && images.length > 0) {
        const imagesContainer = document.createElement('div');
        imagesContainer.className = 'user-images-container';

        images.forEach(image => {
            const imgDiv = document.createElement('div');
            imgDiv.className = 'user-image';

            const img = document.createElement('img');
            img.src = image.dataUrl;
            img.alt = image.name;
            img.style.maxWidth = '200px';
            img.style.borderRadius = '8px';
            img.style.margin = '4px';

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
async function askQuestionStream(prompt, images = [], onChunk, onComplete, onError) {
    try {
        // Obtener el session_id de la URL o de la variable global
        const sessionId = getCurrentSessionId();

        if (!sessionId) {
            onError("No session ID found. Please refresh the page.");
            return;
        }

        // Prepare request body
        const requestBody = { prompt };

        // Add images if present
        if (images && images.length > 0) {
            requestBody.images = images.map(image => ({
                data: arrayBufferToBase64(image.arrayBuffer),
                mime_type: image.type,
                display_name: image.name
            }));
        }

        const response = await fetch(`/api/llm/call?session_id=${encodeURIComponent(sessionId)}`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'Accept': 'text/event-stream'
            },
            body: JSON.stringify(requestBody),
        });
        
        if (!response.ok) {
            throw new Error(`HTTP error! status: ${response.status}`);
        }
        
        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        currentStream = { cancel: () => reader.cancel() };
        
        let buffer = '';
        
        while (true) {
            const { value, done } = await reader.read();
            if (done) break;
            
            // Decodificar y agregar al buffer
            buffer += decoder.decode(value, { stream: true });
            
            // Procesar líneas completas
            const lines = buffer.split('\n');
            
            // Mantener la última línea incompleta en el buffer
            buffer = lines.pop() || '';
            
            // console.log("----------")

            for (const line of lines) {
                if (line.trim() === '') continue; // Línea vacía
                
                if (!line.startsWith('data: ')) continue; // Validar que tenga el indetificador
                
                try {
                    const jsonStr = line.substring(6).trim();
                    const data = JSON.parse(jsonStr);
                    
                    // console.log( data )
                    // console.log( data.type )

                    // Verificar si es el evento de finalización
                    if (data.type === 'end') {
                        onComplete();
                        continue;
                    }  

                    if (data.type === 'error') {
                        onError(data.content || data.message);
                        break;
                    }  
                    
                    onChunk(data);
                } catch (e) {
                    console.error('Error parsing SSE data:', e, 'Line:', line);
                
                }
            }
        }
        
        // Procesar cualquier dato restante en el buffer
        if (buffer.trim() !== '') {
            console.warn('Unprocessed buffer content:', buffer);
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

        // Obtener el session_id actual
        const sessionId = getCurrentSessionId();
        
        if (!sessionId) {
            console.error("No session ID found for reset");
            showLoading(false);
            return;
        }

        // Llamar al endpoint de reset
        const response = await fetch(`/api/llm/reset?session_id=${encodeURIComponent(sessionId)}`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            }
        });

        if (!response.ok) {
            throw new Error(`HTTP error! status: ${response.status}`);
        }

        const result = await response.json();
        console.log("Reset result:", result);

        // Clear chat UI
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
        // Mostrar mensaje de error al usuario
        addMessageToUI("ai", "Error al reiniciar la conversación. Por favor, recarga la página.");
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

// Utils

// Helper function to get current session ID from URL
function getCurrentSessionId() {
    // Intentar obtener de la URL primero (ej: /chat/550e8400-e29b-41d4-a716-446655440000)
    const pathParts = window.location.pathname.split('/');
    const sessionIdFromUrl = pathParts[pathParts.length - 1];
    
    // Verificar si es un UUID válido (formato simplificado)
    const uuidRegex = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
    
    if (uuidRegex.test(sessionIdFromUrl)) {
        return sessionIdFromUrl;
    }
    
    // Si no hay en la URL, intentar de sessionStorage o variable global
    return window.currentSessionId || sessionStorage.getItem('currentSessionId');
}

// Función para guardar el session ID (opcional, para redundancia)
function setCurrentSessionId(sessionId) {
    window.currentSessionId = sessionId;
    sessionStorage.setItem('currentSessionId', sessionId);
}

// Llamar esta función cuando la página cargue para capturar el session ID
function initializeSession() {
    const sessionId = getCurrentSessionId();
    if (sessionId) {
        setCurrentSessionId(sessionId);
        console.log("Session ID initialized:", sessionId);
    } else {
        console.warn("No session ID found in URL");
    }
}

// Image handling functions
function handleImageSelect(event) {
    const files = Array.from(event.target.files);

    files.forEach(file => {
        if (file.type.startsWith('image/')) {
            // Check if image already exists
            const exists = selectedImages.some(img =>
                img.name === file.name && img.size === file.size
            );

            if (!exists) {
                const reader = new FileReader();
                reader.onload = (e) => {
                    const imageData = {
                        file: file,
                        name: file.name,
                        size: file.size,
                        type: file.type,
                        dataUrl: e.target.result,
                        arrayBuffer: null
                    };

                    // Read as ArrayBuffer for backend
                    const arrayBufferReader = new FileReader();
                    arrayBufferReader.onload = (e2) => {
                        imageData.arrayBuffer = e2.target.result;
                        selectedImages.push(imageData);
                        updateImagePreviews();
                    };
                    arrayBufferReader.readAsArrayBuffer(file);
                };
                reader.readAsDataURL(file);
            }
        }
    });

    // Clear the input
    event.target.value = '';
}

function updateImagePreviews() {
    imagePreviews.innerHTML = '';

    selectedImages.forEach((image, index) => {
        const previewDiv = document.createElement('div');
        previewDiv.className = 'image-preview';

        const img = document.createElement('img');
        img.src = image.dataUrl;
        img.alt = image.name;

        const removeBtn = document.createElement('button');
        removeBtn.className = 'image-preview-remove';
        removeBtn.innerHTML = '×';
        removeBtn.onclick = () => removeImage(index);

        previewDiv.appendChild(img);
        previewDiv.appendChild(removeBtn);
        imagePreviews.appendChild(previewDiv);
    });

    // Show/hide preview container
    imagePreviewContainer.style.display = selectedImages.length > 0 ? 'block' : 'none';
}

function removeImage(index) {
    selectedImages.splice(index, 1);
    updateImagePreviews();
}

function clearAllImages() {
    selectedImages = [];
    updateImagePreviews();
}

// Convert ArrayBuffer to base64
function arrayBufferToBase64(buffer) {
    let binary = '';
    const bytes = new Uint8Array(buffer);
    const len = bytes.byteLength;
    for (let i = 0; i < len; i++) {
        binary += String.fromCharCode(bytes[i]);
    }
    return btoa(binary);
}
