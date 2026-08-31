// static/js/cropper.js
document.addEventListener('DOMContentLoaded', function() {
    const fileInput = document.getElementById('avatar-upload');
    const image = document.getElementById('avatar-image');
    const zoomInput = document.getElementById('avatar-zoom');
    const modalElement = document.getElementById('avatarModal');
    const resetBtn = document.getElementById('reset-avatar');
    
    if (!modalElement) return;

    const modal = new bootstrap.Modal(modalElement);
    let cropper;
    let fitScale = 1; // Храним правильно вычисленный начальный масштаб

    function getCookie(name) {
        let cookieValue = null;
        if (document.cookie && document.cookie !== '') {
            const cookies = document.cookie.split(';');
            for (let i = 0; i < cookies.length; i++) {
                const cookie = cookies[i].trim();
                if (cookie.substring(0, name.length + 1) === (name + '=')) {
                    cookieValue = decodeURIComponent(cookie.substring(name.length + 1));
                    break;
                }
            }
        }
        return cookieValue;
    }
    const csrftoken = getCookie('csrftoken');

    fileInput.addEventListener('change', function(event) {
        const file = event.target.files[0];
        if (!file) return;
        const reader = new FileReader();
        reader.onload = function(e) {
            image.src = e.target.result;
            modal.show();
        };
        reader.readAsDataURL(file);
    });

    // Ждем полного открытия модального окна
    modalElement.addEventListener('shown.bs.modal', function () {
        if (cropper) { cropper.destroy(); }

        cropper = new Cropper(image, {
            aspectRatio: 1,
            viewMode: 1, // Фото не выходит за границы
            dragMode: 'move', // Двигаем фото, а не рамку
            autoCropArea: 1,
            guides: false,
            highlight: false,
            background: false,
            cropBoxMovable: false,
            cropBoxResizable: false,
            toggleDragModeOnDblclick: false,
            zoomOnWheel: false,
            ready: function() {
                // ПРАВИЛЬНО ВЫЧИСЛЯЕМ НАЧАЛЬНЫЙ МАСШТАБ
                var containerData = cropper.getContainerData(); // 400x400
                var imageData = cropper.getImageData(); // реальные размеры фото
                
                // Вычисляем коэффициент, чтобы фото целиком поместилось в 400x400
                var widthRatio = containerData.width / imageData.naturalWidth;
                var heightRatio = containerData.height / imageData.naturalHeight;
                fitScale = Math.min(widthRatio, heightRatio);
                
                // Устанавливаем начальный зум (фото вписано полностью)
                cropper.zoomTo(fitScale);
                
                // Ставим ползунок на "1"
                zoomInput.value = 1;
            }
        });
    });

    // Ползунок: множитель от 1 до 4, где 1 = вписанное фото
    zoomInput.addEventListener('input', function() {
        if (cropper) {
            var multiplier = parseFloat(this.value);
            cropper.zoomTo(fitScale * multiplier);
        }
    });

    // Кнопка сброса
    if (resetBtn) {
        resetBtn.addEventListener('click', function() {
            if (cropper) {
                cropper.zoomTo(fitScale);
                zoomInput.value = 1;
            }
        });
    }

    document.getElementById('save-avatar').addEventListener('click', function() {
        if (!cropper) return;
        cropper.getCroppedCanvas({
            width: 400,
            height: 400,
            imageSmoothingEnabled: true,
            imageSmoothingQuality: 'high'
        }).toBlob(function(blob) {
            const formData = new FormData();
            formData.append('avatar', blob, 'avatar.jpg');
            const url = document.getElementById('save-avatar').dataset.url;
            fetch(url, {
                method: 'POST',
                headers: { 'X-CSRFToken': csrftoken },
                body: formData
            })
            .then(response => response.json())
            .then(data => {
                if (data.status === 'success') {
                    const preview = document.getElementById('avatar-preview');
                    if (preview) { preview.src = data.url; }
                    modal.hide();
                    fileInput.value = '';
                } else { alert('Ошибка при загрузке фото'); }
            })
            .catch(error => console.error('Ошибка:', error));
        }, 'image/jpeg');
    });
});