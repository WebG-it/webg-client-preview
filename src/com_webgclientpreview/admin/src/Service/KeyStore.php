<?php

/**
 * @package     com_webgclientpreview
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

namespace WebG\Component\Webgclientpreview\Administrator\Service;

\defined('_JEXEC') or die;

final class KeyStore
{
    /** Size of a secretbox key; written here so the constant of the PHP sodium extension is not needed (sodium_compat hostings). */
    private const KEY_BYTES = 32;

    public static function path(): string
    {
        return JPATH_ADMINISTRATOR . '/components/com_webgclientpreview/key.php';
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

        return ($key !== false && \strlen($key) === self::KEY_BYTES) ? $key : null;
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

        // A file that exists is never overwritten: if it holds a valid key it is used, otherwise the feature stays off.
        if (is_file($file)) {
            return self::load();
        }

        // The key of the old installation (pkg_webganteprima) is still there: the move to this one is not finished, and it brings
        // that key here. No new key until then (the copies of the links already sent need the old one).
        if (is_file(JPATH_ADMINISTRATOR . '/components/com_webganteprima/key.php')) {
            return null;
        }

        if (!is_dir(\dirname($file)) || !is_writable(\dirname($file))) {
            return null;
        }

        $code = "<?php\n\\defined('_JEXEC') or die;\n\nreturn '" . base64_encode(random_bytes(self::KEY_BYTES)) . "';\n";

        return self::publish($file, $code) ? self::load() : null;
    }

    /**
     * Put $code in $file WITHOUT ever replacing a file that is already there (two requests creating the key at the
     * same time end up with the key of whoever came first). The content is written to a private temporary file (umask
     * 0077, so it is never readable by others, not even for an instant) and then linked in place: link() fails if the
     * target exists. Where hard links are not available the target is created exclusively ('x') instead.
     */
    private static function publish(string $file, string $code): bool
    {
        $old = umask(0077);

        try {
            $tmp    = $file . '.' . bin2hex(random_bytes(6)) . '.tmp';
            $handle = @fopen($tmp, 'xb');

            if ($handle === false) {
                return false;
            }

            $written = fwrite($handle, $code);
            fclose($handle);

            if ($written !== \strlen($code)) {
                @unlink($tmp);

                return false;
            }

            $linked = @link($tmp, $file);
            @unlink($tmp);

            if ($linked || is_file($file)) {
                // Ours, or created meanwhile by someone else: either way the file is there, never overwritten.
                return true;
            }

            $handle = @fopen($file, 'xb');

            if ($handle === false) {
                return is_file($file);
            }

            $written = fwrite($handle, $code);
            fclose($handle);

            return $written === \strlen($code);
        } finally {
            umask($old);
        }
    }
}
