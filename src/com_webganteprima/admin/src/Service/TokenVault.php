<?php

/**
 * @package     com_webganteprima
 * @copyright   (C) 2026 Marco Galassi / WebG
 * @license     GNU General Public License version 2 or later
 *
 * Encrypted copy of a token, for the "Copy again" button. libsodium secretbox, a new random nonce for every row.
 * The plaintext is "<article id>|<token>": a column moved to another row or article does not open. The SHA-256 in
 * the table stays the only thing the lookup of a visitor uses.
 */

namespace WebG\Component\Webganteprima\Administrator\Service;

\defined('_JEXEC') or die;

final class TokenVault
{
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

        $nonce  = random_bytes(SODIUM_CRYPTO_SECRETBOX_NONCEBYTES);
        $cipher = sodium_crypto_secretbox($articleId . '|' . $token, $nonce, $key);

        sodium_memzero($key);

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

        if ($key === null || $raw === false || \strlen($raw) <= SODIUM_CRYPTO_SECRETBOX_NONCEBYTES) {
            return null;
        }

        $nonce = substr($raw, 0, SODIUM_CRYPTO_SECRETBOX_NONCEBYTES);
        $plain = sodium_crypto_secretbox_open(substr($raw, SODIUM_CRYPTO_SECRETBOX_NONCEBYTES), $nonce, $key);

        sodium_memzero($key);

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
