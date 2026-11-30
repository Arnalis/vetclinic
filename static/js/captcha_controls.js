// static/js/captcha_controls.js
// Кнопки «Обновить» и «Озвучить» для капчи django-simple-captcha.
// Работает с блоком <div data-captcha-root> (см. templates/account/_captcha.html).
document.addEventListener('DOMContentLoaded', function () {
    document.querySelectorAll('[data-captcha-root]').forEach(initCaptcha);

    function initCaptcha(root) {
        var keyInput = root.querySelector('input[type="hidden"][name$="_0"]');
        var textInput = root.querySelector('input[type="text"][name$="_1"]');
        var img = root.querySelector('img');
        if (!keyInput || !textInput || !img) { return; }

        var refreshUrl = root.dataset.refreshUrl || '/captcha/refresh/';
        var audioBase = root.dataset.audioBase || '/captcha/audio/';
        var audioEnabled = root.dataset.audio === '1';
        var audio = null;

        // Убираем встроенные ссылки библиотеки (если есть), чтобы не было дублей
        root.querySelectorAll('a').forEach(function (a) { a.remove(); });

        function makeButton(iconClass, label, title) {
            var btn = document.createElement('button');
            btn.type = 'button';                       // не отправляет форму
            btn.className = 'btn btn-outline-secondary btn-sm';
            btn.title = title;
            btn.setAttribute('aria-label', title);
            var icon = document.createElement('i');
            icon.className = iconClass;
            btn.appendChild(icon);
            if (label) {
                btn.appendChild(document.createTextNode(' ' + label));
            }
            return { btn: btn, icon: icon };
        }

        var controls = document.createElement('div');
        controls.className = 'd-flex align-items-center gap-2 mt-2';

        var refresh = makeButton('fa-solid fa-rotate-right', '', 'Обновить картинку');
        controls.appendChild(refresh.btn);

        var listen = null;
        if (audioEnabled) {
            listen = makeButton('fa-solid fa-volume-high', 'Озвучить', 'Прослушать код');
            controls.appendChild(listen.btn);
        }

        var status = document.createElement('div');
        status.className = 'small text-muted mt-1';
        status.setAttribute('role', 'status');
        status.setAttribute('aria-live', 'polite');

        img.insertAdjacentElement('afterend', controls);
        controls.insertAdjacentElement('afterend', status);

        function setStatus(text) { status.textContent = text || ''; }

        function stopAudio() {
            if (audio) { audio.pause(); audio = null; }
        }

        // ---- Обновление капчи ----
        refresh.btn.addEventListener('click', function () {
            refresh.btn.disabled = true;
            refresh.icon.classList.add('fa-spin');
            setStatus('');
            stopAudio();

            fetch(refreshUrl, {
                headers: { 'X-Requested-With': 'XMLHttpRequest' },  // библиотека требует этот заголовок
                cache: 'no-store'
            })
                .then(function (r) {
                    if (!r.ok) { throw new Error('http ' + r.status); }
                    return r.json();
                })
                .then(function (data) {
                    keyInput.value = data.key;
                    img.src = data.image_url || ('/captcha/image/' + data.key + '/');
                    textInput.value = '';
                    textInput.focus();
                })
                .catch(function () {
                    setStatus('Не удалось обновить картинку. Попробуйте ещё раз.');
                })
                .finally(function () {
                    refresh.btn.disabled = false;
                    refresh.icon.classList.remove('fa-spin');
                });
        });

        // ---- Озвучивание капчи ----
        if (listen) {
            listen.btn.addEventListener('click', function () {
                stopAudio();
                setStatus('');
                audio = new Audio(audioBase + encodeURIComponent(keyInput.value) + '.wav');
                audio.addEventListener('error', function () {
                    setStatus('Озвучка сейчас недоступна.');
                });
                audio.play().catch(function () {
                    setStatus('Не удалось воспроизвести звук.');
                });
            });
        }
    }
});
