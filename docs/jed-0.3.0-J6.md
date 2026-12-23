# JED Checker report: WebG Client Preview 0.3.0

Checker: joomla-extensions/jedchecker develop, commit 3feba61 (14 rules). Joomla 6.2.1, PHP 8.3.37. Package: pkg_webgclientpreview-0.3.0.zip.

**0 errors, 6 warnings, 0 compatibility notes, 0 rule exceptions.**

- warning [encoding] /packages/com_webgclientpreview/admin/src/Service/KeyStore.php:48 You've used encoding in this file. This is not an error, but a JED editor will have to review this file.
- warning [encoding] /packages/com_webgclientpreview/admin/src/Service/KeyStore.php:84 You've used encoding in this file. This is not an error, but a JED editor will have to review this file.
- warning [encoding] /packages/com_webgclientpreview/admin/src/Service/LinkStore.php:62 You've used encoding in this file. This is not an error, but a JED editor will have to review this file.
- warning [encoding] /packages/com_webgclientpreview/admin/src/Service/TokenVault.php:68 You've used encoding in this file. This is not an error, but a JED editor will have to review this file.
- warning [encoding] /packages/com_webgclientpreview/admin/src/Service/TokenVault.php:81 You've used encoding in this file. This is not an error, but a JED editor will have to review this file.
- warning [encoding] /script.php:995 You've used encoding in this file. This is not an error, but a JED editor will have to review this file.

Note on the 6 warnings (not blocking): `[encoding]` flags every `base64_encode` / `base64_decode`. Here they encode the random
key of "Copy link" (`KeyStore.php`, `script.php`), the random 32-byte token in URL-safe form (`LinkStore.php`) and the
nonce + ciphertext of the encrypted copy (`TokenVault.php`). No code is encoded or decoded and nothing is executed from it.
