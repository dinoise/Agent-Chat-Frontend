// Selectores actualizados para nuestro diseño
const sendButton = document.getElementById('sendButton');
const messageInput = document.getElementById('messageInput');
const resetButton = document.getElementById('resetButton');
const toggleButton = document.getElementById('darkModeToggle');
const chatMessages = document.getElementById('chatMessages');
const chatMain = document.getElementById('chatMain');
const loadingIndicator = document.getElementById('loadingIndicator');
const pageLoadingScreen = document.getElementById('pageLoadingScreen');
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
let currentStreamId = 0; // ID único para cada stream
let currentAiMessageDiv = null;
let currentAiContentDiv = null;
let currentMessageContent = '';

// Variables para manejo de imágenes
let selectedImages = [];

// Variables para paginación del historial
let isLoadingHistory = false;
let hasMoreHistory = false;
let oldestEventId = null;

// Function to disable input controls while agent is responding
function disableInputControls() {
    sendButton.disabled = true;
    imageButton.disabled = true;

    // Visual feedback for disabled state - only buttons, not input
    sendButton.classList.add('opacity-50', 'cursor-not-allowed', 'pointer-events-none');
    imageButton.classList.add('opacity-50', 'cursor-not-allowed', 'pointer-events-none');
}

// Function to enable input controls after agent finishes responding
function enableInputControls() {
    sendButton.disabled = false;
    imageButton.disabled = false;

    // Remove visual feedback
    sendButton.classList.remove('opacity-50', 'cursor-not-allowed', 'pointer-events-none');
    imageButton.classList.remove('opacity-50', 'cursor-not-allowed', 'pointer-events-none');
}

// Check if the user has a saved preference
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

// Handling Prompt Samples

// Toggle Prompt Samples visibility based on message count
// Call without arguments to auto-detect, or pass true/false to force show/hide
function togglePromptSamples() {
    // Auto-detect based on message count
    const messages = document.querySelectorAll('.message');
    const hasMessages = messages.length > 0;

    if (hasMessages) {
        promptSamplesContainer.classList.add('hidden');
    } else {
        promptSamplesContainer.classList.remove('hidden');
    }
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
    // Only submit if button is not disabled
    if (!sendButton.disabled && (messageInput.value.trim() !== '' || selectedImages.length > 0)) {
        await submitMessage();
    }
});

// Submit chat message via enter
messageInput.addEventListener('keypress', async (e) => {
    if (e.key === 'Enter' && (messageInput.value.trim() !== '' || selectedImages.length > 0)) {
        // Only submit if controls are enabled (button is not disabled)
        if (!sendButton.disabled) {
            await submitMessage();
        } else {
            // Prevent default behavior and give visual feedback that action is blocked
            e.preventDefault();
        }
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

    // Disable input controls while agent is responding
    disableInputControls();

    // Show loading indicator
    showLoading(true);

    try {
        // Cancel any ongoing stream
        if (currentStream) {
            console.info('Previous stream cancelled');
            currentStream.cancel();
            currentStream = null;

            // Remove partial AI message from UI if it exists
            if (currentAiMessageDiv && currentAiMessageDiv.parentNode) {
                currentAiMessageDiv.remove();
            }

            // Clean up previous message state
            currentAiMessageDiv = null;
            currentAiContentDiv = null;
            currentMessageContent = '';
        }

        // Create new stream ID
        currentStreamId++;
        const thisStreamId = currentStreamId;

        // Start streaming response
        await askQuestionStream(msg, imagesToSend,
            // onChunk callback
            (chunk) => {
                // Ignorar chunks si no es el stream actual
                if (thisStreamId !== currentStreamId) {
                    console.log('Ignoring chunk from old stream');
                    return;
                }

                if (chunk.type === 'text_chunk' && chunk.content) {
                    // Crear un nuevo mensaje para cada chunk (distintos divs)
                    addMessageToUI("ai", chunk.content, null, { createNewMessage: true });
                } else if (chunk.type === 'image' && chunk.image) {
                    // Handle image response
                    addImageToMessage(chunk.image, chunk.content || '');
                }
            },
            // onComplete callback
            () => {
                // Ignorar si no es el stream actual
                if (thisStreamId !== currentStreamId) {
                    console.log('Ignoring complete from old stream');
                    return;
                }

                // console.info('Stream completado');
                finalizeAiMessage();
                showLoading(false);
                enableInputControls(); // Re-enable input controls
            },
            // onError callback
            (error) => {
                // Ignorar si no es el stream actual
                if (thisStreamId !== currentStreamId) {
                    console.log('Ignoring error from old stream');
                    return;
                }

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
                enableInputControls(); // Re-enable input controls even on error
            }
        );
        
    } catch (err) {
        console.error("Error submitting question:", err);
        addMessageToUI("ai", "Lo siento, hubo un error al procesar tu solicitud. Por favor intenta nuevamente.");
        showLoading(false);
        enableInputControls(); // Re-enable input controls on catch error
    }
}

// Finalize AI message after streaming completes
function finalizeAiMessage() {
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
        scrollToBottom();
    }
}

// Add message to chat UI with Markdown support
function addMessageToUI(sender, content, images = null, options = {}) {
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
        scrollToBottom();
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
        scrollToBottom();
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

    // Hide prompt samples if showing
    togglePromptSamples();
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

// Show/hide loading indicator (typing dots - solo para respuestas del agente)
function showLoading(show) {
    if (show) {
        loadingIndicator.classList.remove('hidden');
        loadingIndicator.classList.add('flex');
        scrollToBottom();
    } else {
        loadingIndicator.classList.add('hidden');
        loadingIndicator.classList.remove('flex');
    }
}

// Show/hide page loading screen (spinner - para cargas de página/historial/reset)
function showPageLoading(show) {
    if (show) {
        pageLoadingScreen.classList.remove('hidden');
        pageLoadingScreen.classList.add('flex');
    } else {
        pageLoadingScreen.classList.add('hidden');
        pageLoadingScreen.classList.remove('flex');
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
        // Obtener user_id y session_id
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
                        });

                        // Enable controls so user can retry
                        enableInputControls();
                        showLoading(false);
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

                    // Capturar el evento de creación de sesión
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
                        });

                        // Stop streaming and enable controls
                        onComplete();
                        break;
                    }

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
        // No llamar onError si fue un AbortError (cancelación)
        if (error.name !== 'AbortError') {
            onError(error.message);
        }
    } finally {
        currentStream = null;
    }
}

// Reset conversation
async function resetConversation() {
    showPageLoading(true);
    try {
        // Cancel any ongoing stream
        if (currentStream) {
            currentStream.cancel();
            currentStream = null;
        }

        // Reset streaming variables
        currentStreamId++;  // Invalidar streams antiguos
        currentAiMessageDiv = null;
        currentAiContentDiv = null;
        currentMessageContent = '';

        // Reset pagination variables
        isLoadingHistory = false;
        hasMoreHistory = false;
        oldestEventId = null;

        // Obtener user_id y session_id
        const userId = getUserId();
        const sessionId = getSessionId();

        if (!userId) {
            console.error("No user ID found for reset");
            showPageLoading(false);
            return;
        }

        if (!sessionId) {
            console.error("No session ID found for reset");
            showPageLoading(false);
            return;
        }

        // Llamar al endpoint de reset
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

        // Actualizar URL con el nuevo session_id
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
        togglePromptSamples();
    } catch (err) {
        console.error("Error resetting conversation:", err);
        // Mostrar mensaje de error al usuario
        addMessageToUI("ai", "Error al reiniciar la conversación. Por favor, recarga la página.");
    } finally {
        showPageLoading(false);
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

// Helper function to get current user_id from URL
function getUserId() {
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

// Helper function to get current session_id from URL (numeric ID from Vertex AI)
function getSessionId() {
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

// Función para guardar user_id y session_id
function setSessionInfo(userId, sessionId) {
    window.userId = userId;
    window.sessionId = sessionId;
    sessionStorage.setItem('userId', userId);
    if (sessionId) {
        sessionStorage.setItem('sessionId', sessionId);
    }
}

// Función para actualizar la URL con el nuevo session_id
function updateUrlWithSessionId(sessionId) {
    const userId = getUserId();
    if (userId && sessionId) {
        const newUrl = `/chat/${userId}/${sessionId}`;
        window.history.pushState({}, '', newUrl);
        setSessionInfo(userId, sessionId);
        console.log("URL updated with session_id:", sessionId);
    }
}

// Llamar esta función cuando la página cargue para capturar los IDs
async function initializeSession() {
    const userId = getUserId();
    const sessionId = getSessionId();

    if (userId) {
        setSessionInfo(userId, sessionId);
        console.log("Session initialized - user_id:", userId, "session_id:", sessionId || "none (will be created)");

        // Cargar historial si existe session_id
        if (sessionId) {
            await loadConversationHistory();
        }
    } else {
        console.warn("No user_id found in URL");
    }
}

// Cargar historial de conversación con paginación
async function loadConversationHistory(beforeEventId = null) {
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

    // Mostrar indicador de carga
    if (!beforeEventId) {
        // Primera carga: mostrar page loading screen
        showPageLoading(true);
    } else {
        // Cargar más mensajes: mostrar spinner en el botón
        showLoadMoreButtonLoading(true);
    }

    try {
        // Construir URL con parámetros de paginación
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
        
        // Actualizar estado de paginación
        hasMoreHistory = data.has_more;

        // Renderizar mensajes en el UI
        if (data.messages.length > 0) {
            // Guardar posición actual del scroll
            const previousScrollHeight = chatMain.scrollHeight;

            // Agregar mensajes al chat en orden inverso (para que aparezcan cronológicamente)
            // Los mensajes vienen ordenados [más antiguo -> más reciente]
            // Los insertamos de atrás hacia adelante para mantener el orden correcto
            for (let i = data.messages.length - 1; i >= 0; i--) {
                const msg = data.messages[i];
                const role = msg.role === 'user' ? 'human' : 'ai';
                const content = msg.content || '';
                const images = msg.images || [];

                // Usar addMessageToUI con insertPosition='start' para historial
                addMessageToUI(role, content, images, {
                    eventId: msg.event_id,
                    insertPosition: 'start'
                });
            }

            // El mensaje más antiguo es el primero del array
            oldestEventId = data.messages[0].event_id;

            // Mantener la posición del scroll si estamos cargando más mensajes
            if (beforeEventId) {
                // Calcular cuánto creció el contenedor
                const newScrollHeight = chatMain.scrollHeight;
                const scrollDelta = newScrollHeight - previousScrollHeight;

                // Ajustar scroll para mantener la vista en el mismo lugar
                chatMain.scrollTop = scrollDelta;
            } else {
                // Primera carga: hacer scroll al final
                scrollToBottom();
            }

            // Mostrar/ocultar botón "Cargar más"
            updateLoadMoreButton();
        }

        // Ocultar prompt samples si hay mensajes
        togglePromptSamples();

    } catch (error) {
        console.error("Error cargando historial:", error);
    } finally {
        isLoadingHistory = false;
        if (!beforeEventId) {
            showPageLoading(false);
        } else {
            showLoadMoreButtonLoading(false);
        }
    }
}

// Actualizar visibilidad del botón "Cargar más"
function updateLoadMoreButton() {
    let loadMoreBtn = document.getElementById('loadMoreButton');

    if (hasMoreHistory && !loadMoreBtn) {
        // Crear botón si no existe
        loadMoreBtn = document.createElement('button');
        loadMoreBtn.id = 'loadMoreButton';
        loadMoreBtn.className = 'bg-gray-50 dark:bg-gray-900 text-gray-900 dark:text-gray-100 border border-gray-200 dark:border-gray-700 rounded-full px-5 py-2.5 my-4 mx-auto flex items-center justify-center gap-2 cursor-pointer text-sm font-medium transition-all duration-200 hover:bg-primary hover:text-white dark:hover:bg-accent dark:hover:text-gray-900 hover:border-primary dark:hover:border-accent active:scale-95';

        // Crear contenido del botón
        const buttonText = document.createElement('span');
        buttonText.id = 'loadMoreButtonText';
        buttonText.textContent = 'Cargar mensajes anteriores';

        // Crear spinner (inicialmente oculto)
        const spinner = document.createElement('div');
        spinner.id = 'loadMoreButtonSpinner';
        spinner.className = 'hidden w-4 h-4 border-2 border-gray-200 dark:border-gray-600 border-t-primary dark:border-t-white rounded-full animate-spin';

        loadMoreBtn.appendChild(spinner);
        loadMoreBtn.appendChild(buttonText);
        loadMoreBtn.onclick = () => loadConversationHistory(oldestEventId);

        // Agregar al inicio del chat
        chatMessages.insertBefore(loadMoreBtn, chatMessages.firstChild);
    } else if (!hasMoreHistory && loadMoreBtn) {
        // Remover botón si no hay más mensajes
        loadMoreBtn.remove();
    }
}

// Mostrar/ocultar spinner en el botón "Cargar más"
function showLoadMoreButtonLoading(show) {
    const loadMoreBtn = document.getElementById('loadMoreButton');
    const buttonText = document.getElementById('loadMoreButtonText');
    const spinner = document.getElementById('loadMoreButtonSpinner');

    if (!loadMoreBtn || !buttonText || !spinner) return;

    if (show) {
        // Mostrar spinner y cambiar texto
        spinner.classList.remove('hidden');
        buttonText.textContent = 'Cargando...';
        loadMoreBtn.disabled = true;
        loadMoreBtn.classList.add('opacity-75', 'cursor-not-allowed');
        loadMoreBtn.classList.remove('hover:bg-primary', 'dark:hover:bg-accent', 'active:scale-95');
    } else {
        // Ocultar spinner y restaurar texto
        spinner.classList.add('hidden');
        buttonText.textContent = 'Cargar mensajes anteriores';
        loadMoreBtn.disabled = false;
        loadMoreBtn.classList.remove('opacity-75', 'cursor-not-allowed');
        loadMoreBtn.classList.add('hover:bg-primary', 'dark:hover:bg-accent', 'active:scale-95');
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
        previewDiv.className = 'relative w-20 h-20 rounded-lg overflow-hidden border-2 border-primary-light dark:border-accent';

        const img = document.createElement('img');
        img.src = image.dataUrl;
        img.alt = image.name;
        img.className = 'w-full h-full object-cover';

        const removeBtn = document.createElement('button');
        removeBtn.className = 'absolute -top-2 -right-2 bg-red-600 text-white rounded-full w-5 h-5 flex items-center justify-center cursor-pointer text-xs leading-none hover:bg-red-700 transition-colors';
        removeBtn.innerHTML = '×';
        removeBtn.onclick = () => removeImage(index);

        previewDiv.appendChild(img);
        previewDiv.appendChild(removeBtn);
        imagePreviews.appendChild(previewDiv);
    });

    // Show/hide preview container
    if (selectedImages.length > 0) {
        imagePreviewContainer.classList.remove('hidden');
    } else {
        imagePreviewContainer.classList.add('hidden');
    }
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

// Show security notification when content is blocked by Model Armor
function showSecurityNotification(securityData) {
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

    scrollToBottom();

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
