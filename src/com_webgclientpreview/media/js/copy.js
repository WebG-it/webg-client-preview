/**
 * @package     com_webgclientpreview
 * @copyright   (C) 2026 Marco Galassi / WebG
 * @license     GNU General Public License version 2 or later
 *
 * Copy button of the preview link window. One delegated listener on the document, installed at once (the window
 * is an iframe and the script can run before or after DOMContentLoaded). Inside the click, i.e. inside the user
 * gesture, the text is copied synchronously through a temporary off-screen textarea and execCommand('copy'),
 * which works in an iframe without any permission. Only if that fails the asynchronous Clipboard API is tried.
 * The button says "Copied" only when the copy really happened, otherwise the field is selected and the button
 * asks for Ctrl+C.
 *
 * "Copy link" in the list of active links ([data-wgp-reveal]): the link is asked to the server with a POST (form
 * token, article and link ids) and is never in the page. It is copied the same way; if the browser refuses, it is put
 * in a read-only field, selected, for Ctrl+C.
 */
(() => {
    'use strict';

    const copySync = (text) => {
        const active = document.activeElement;
        const area = document.createElement('textarea');

        area.value = text;
        area.setAttribute('readonly', '');
        area.setAttribute('aria-hidden', 'true');
        area.style.cssText = 'position:fixed;top:-1000px;left:-1000px;width:1px;height:1px;opacity:0;';
        document.body.appendChild(area);
        area.focus();
        area.select();
        area.setSelectionRange(0, text.length);

        let ok = false;

        try {
            ok = document.execCommand('copy') === true;
        } catch (e) {
            ok = false;
        }

        document.body.removeChild(area);

        if (active && typeof active.focus === 'function') {
            active.focus();
        }

        return ok;
    };

    // The words come from the language files: Text::script() in the view, Joomla.Text._() here.
    const word = (key) => (window.Joomla && Joomla.Text && Joomla.Text._ ? Joomla.Text._(key) : '');

    const say = (button, key) => {
        const original = button.getAttribute('data-wgp-label') || button.textContent;
        const text = word(key);

        button.setAttribute('data-wgp-label', original);

        if (text) {
            button.textContent = text;
            window.setTimeout(() => {
                button.textContent = original;
            }, 3000);
        }
    };

    const reveal = (button) => {
        const body = new FormData();

        body.append('task', 'link.reveal');
        body.append('article_id', button.getAttribute('data-wgp-article'));
        body.append('link_id', button.getAttribute('data-wgp-link'));
        body.append(button.getAttribute('data-wgp-csrf'), '1');

        button.disabled = true;

        const finish = (key) => {
            button.disabled = false;
            say(button, key);
        };

        fetch(button.getAttribute('data-wgp-action'), {
            method: 'POST',
            body,
            credentials: 'same-origin',
            headers: {'X-Requested-With': 'XMLHttpRequest'}
        }).then((response) => (response.ok ? response.json() : null)).then((data) => {
            const url = data && typeof data.url === 'string' ? data.url : '';

            if (!url) {
                finish('COM_WEBGCLIENTPREVIEW_COPY_AGAIN_ERROR');

                return;
            }

            const manual = () => {
                const field = document.getElementById('wgp-reveal-field');

                if (field) {
                    field.classList.remove('d-none');
                    field.value = url;
                    field.focus();
                    field.select();
                }

                finish('COM_WEBGCLIENTPREVIEW_COPY_MANUAL');
            };

            if (copySync(url)) {
                finish('COM_WEBGCLIENTPREVIEW_COPIED');
            } else if (navigator.clipboard && typeof navigator.clipboard.writeText === 'function') {
                navigator.clipboard.writeText(url).then(() => finish('COM_WEBGCLIENTPREVIEW_COPIED'), manual);
            } else {
                manual();
            }
        }).catch(() => finish('COM_WEBGCLIENTPREVIEW_COPY_AGAIN_ERROR'));
    };

    document.addEventListener('click', (event) => {
        const target = event.target instanceof Element ? event.target : null;
        const again = target ? target.closest('[data-wgp-reveal]') : null;

        if (again) {
            event.preventDefault();
            reveal(again);

            return;
        }

        const button = target ? target.closest('[data-wgp-copy]') : null;

        if (!button) {
            return;
        }

        event.preventDefault();

        const field = document.getElementById(button.getAttribute('data-wgp-copy'));

        if (!field) {
            return;
        }

        const text = field.value;
        const success = () => say(button, 'COM_WEBGCLIENTPREVIEW_COPIED');
        const failure = () => {
            field.focus();
            field.select();
            say(button, 'COM_WEBGCLIENTPREVIEW_COPY_MANUAL');
        };

        if (copySync(text)) {
            success();

            return;
        }

        if (navigator.clipboard && typeof navigator.clipboard.writeText === 'function') {
            navigator.clipboard.writeText(text).then(success, failure);

            return;
        }

        failure();
    });
})();
