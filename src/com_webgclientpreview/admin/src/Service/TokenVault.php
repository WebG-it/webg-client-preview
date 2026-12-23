<?php

/**
 * @package     com_webgclientpreview
 * @copyright   (C) 2026 Marco Galassi / WebG
 * @license     GNU General Public License version 2 or later
 *
 * Encrypted copy of a token, for the "Copy again" button. libsodium secretbox, a new random nonce for every row.
 * The plaintext is "<article id>|<token>": a column moved to another row or article does not open. The SHA-256 in
 * the table stays the only thing the lookup of a visitor uses.
 */

namespace WebG\Component\Webgclientpreview\Administrator\Service;

\defined('_JEXEC') or die;

final class TokenVault
{
    /** secretbox sizes (XSalsa20-Poly1305): fixed by the algorithm, written here so no constant of the PHP extension is needed. */
    private const KEY_BYTES   = 32;
    private const NONCE_BYTES = 24;

    /**
     * Works with the native libsodium extension AND with the sodium_compat library that Joomla loads when the extension is
     * missing (some hostings): the functions have the same names. Only the memory wipe differs: sodium_compat refuses to run
     * sodium_memzero (it cannot wipe PHP memory), so it is called only with the native extension.
     */
    private static function wipe(string &$secret): void
    {
        if (\extension_loaded('sodium') && \function_exists('sodium_memzero')) {
            sodium_memzero($secret);
        } else {
            $secret = str_repeat("\0", \strlen($secret));
        }

        unset($secret);
    }

    /** True when a key exists, i.e. links can be copied again. */
    public static function available(): bool
    {
        return \function_exists('sodium_crypto_secretbox') && KeyStore::load() !== null;
    }

    /** base64(nonce . ciphertext), or null when there is no key (the link is then not recoverable). */
    public static function encrypt(int $articleId, string $token): ?string
    {
        if (!\function_exists('sodium_crypto_secretbox')) {
            return null;
        }

        $key = KeyStore::loadOrCreate();

        if ($key === null) {
            return null;
        }

        try {
            $nonce  = random_bytes(self::NONCE_BYTES);
            $cipher = sodium_crypto_secretbox($articleId . '|' . $token, $nonce, $key);
        } catch (\Throwable $e) {
            // Any failure of the crypto layer: the link is simply created without a copy; it is never half written.
            return null;
        } finally {
            self::wipe($key);
        }

        return base64_encode($nonce . $cipher);
    }

    /**
     * The token, only if the box opens with the current key, belongs to this article and hashes to $expectedHash.
     */
    public static function decrypt(int $articleId, ?string $stored, string $expectedHash): ?string
    {
        if ($stored === null || $stored === '' || !\function_exists('sodium_crypto_secretbox_open')) {
            return null;
        }

        $key = KeyStore::load();
        $raw = base64_decode($stored, true);

        if ($key === null || $raw === false || \strlen($raw) <= self::NONCE_BYTES) {
            return null;
        }

        try {
            $nonce = substr($raw, 0, self::NONCE_BYTES);
            $plain = sodium_crypto_secretbox_open(substr($raw, self::NONCE_BYTES), $nonce, $key);
        } catch (\Throwable $e) {
            return null;
        } finally {
            self::wipe($key);
        }

        if ($plain === false) {
            return null;
        }

        [$id, $token] = array_pad(explode('|', $plain, 2), 2, '');

        if ((int) $id !== $articleId || !LinkStore::isWellFormed($token) || !hash_equals($expectedHash, LinkStore::hash($token))) {
            return null;
        }

        return $token;
    }
}
