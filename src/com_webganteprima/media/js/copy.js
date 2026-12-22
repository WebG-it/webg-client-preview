/**
 * @package     com_webganteprima
 * @copyright   (C) 2026 Marco Galassi / WebG
 * @license     GNU General Public License version 2 or later
 *
 * Copy button for the freshly generated preview link.
 */
document.addEventListener('DOMContentLoaded', () => {
    document.querySelectorAll('[data-wgp-copy]').forEach((button) => {
        button.addEventListener('click', () => {
            const field = document.getElementById(button.getAttribute('data-wgp-copy'));

            if (!field) {
                return;
            }

            field.focus();
            field.select();

            const done = () => {
                const label = button.getAttribute('data-wgp-done');

                if (label) {
                    button.textContent = label;
                }
            };

            if (navigator.clipboard && window.isSecureContext) {
                navigator.clipboard.writeText(field.value).then(done, () => {
                    document.execCommand('copy');
                    done();
                });
            } else {
                document.execCommand('copy');
                done();
            }
        });
    });
});
