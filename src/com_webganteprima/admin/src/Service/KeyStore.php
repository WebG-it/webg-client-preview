<?php

/**
 * @package     com_webganteprima
 * @copyright   (C) 2026 Marco Galassi / WebG
 * @license     GNU General Public License version 2 or later
 *
 * The key that encrypts the copy of each link kept for the "Copy again" button.
 *
 * It is NOT the Joomla secret and it is NOT in the database: 32 random bytes, generated at install time, in a
 * PHP file of the component folder that the manifest does not list, so updates and reinstalls neither delete nor
 * overwrite it. The file refuses to run outside Joomla. It is created only when it is missing; in that case links
 * created before cannot be copied again, but they keep working (the lookup uses the SHA-256, not this key).
 */

namespace WebG\Component\Webganteprima\Administrator\Service;

\defined('_JEXEC') or die;

final class KeyStore
{
    public static function path(): string
    {
        return JPATH_ADMINISTRATOR . '/components/com_webganteprima/key.php';
    }

    /** The 32-byte key, or null when the file is missing or damaged. Never creates anything. */
    public static function load(): ?string
    {
        $file = self::path();

        if (!is_file($file) || !is_readable($file)) {
            return null;
        }

        // The file is read as text, not included: no opcache copy can serve an old key after it was replaced.
        $code = @file_get_contents($file);

        if (!\is_string($code) || !preg_match("/return '([A-Za-z0-9+\\/=]+)';/", $code, $m)) {
            return null;
        }

        $value = $m[1];

        $key = base64_decode($value, true);

        return ($key !== false && \strlen($key) === SODIUM_CRYPTO_SECRETBOX_KEYBYTES) ? $key : null;
    }

    /** The key, created only if missing. Null when it cannot be written (the feature then stays off). */
    public static function loadOrCreate(): ?string
    {
        $key = self::load();

        if ($key !== null) {
            return $key;
        }

        return self::create();
    }

    private static function create(): ?string
    {
        $file = self::path();

        // A file that exists but does not hold a valid key is never overwritten silently: the feature stays off.
        if (is_file($file) || !is_dir(\dirname($file)) || !is_writable(\dirname($file))) {
            return null;
        }

        $key  = random_bytes(SODIUM_CRYPTO_SECRETBOX_KEYBYTES);
        $code = "<?php\n\\defined('_JEXEC') or die;\n\nreturn '" . base64_encode($key) . "';\n";
        $tmp  = $file . '.' . bin2hex(random_bytes(4)) . '.tmp';

        if (@file_put_contents($tmp, $code, LOCK_EX) === false) {
            return null;
        }

        @chmod($tmp, 0600);

        // If another request created the key meanwhile, ours is dropped and theirs is used.
        if (is_file($file)) {
            @unlink($tmp);

            return self::load();
        }

        if (!@rename($tmp, $file)) {
            @unlink($tmp);

            return null;
        }

        return self::load();
    }
}
