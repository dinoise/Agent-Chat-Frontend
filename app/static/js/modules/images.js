/**
 * Image Handling Module
 *
 * Handles image selection, preview, and management
 */

// Store selected images
let selectedImages = [];

/**
 * Get selected images
 * @returns {Array} Array of selected images
 */
export function getSelectedImages() {
    return selectedImages;
}

/**
 * Clear all selected images
 */
export function clearAllImages() {
    selectedImages = [];
    updateImagePreviews();
}

/**
 * Handle image selection from file input
 * @param {Event} event - File input change event
 */
export function handleImageSelect(event) {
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

/**
 * Update image previews in UI
 */
function updateImagePreviews() {
    const imagePreviews = document.getElementById('imagePreviews');
    const imagePreviewContainer = document.getElementById('imagePreviewContainer');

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

/**
 * Remove image at index
 * @param {number} index - Index of image to remove
 */
function removeImage(index) {
    selectedImages.splice(index, 1);
    updateImagePreviews();
}

/**
 * Setup image button click handlers
 * @param {HTMLButtonElement} imageButton - Image upload button
 * @param {HTMLInputElement} imageInput - Hidden file input
 * @param {HTMLButtonElement} clearImagesButton - Clear images button
 */
export function setupImageHandlers(imageButton, imageInput, clearImagesButton) {
    imageButton.addEventListener('click', () => {
        imageInput.click();
    });

    imageInput.addEventListener('change', handleImageSelect);

    clearImagesButton.addEventListener('click', clearAllImages);
}
