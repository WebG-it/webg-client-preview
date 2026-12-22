<?php

/**
 * @package     com_webganteprima
 * @copyright   (C) 2026 Marco Galassi / WebG
 * @license     GNU General Public License version 2 or later
 *
 * Storage and checks for the customer preview links.
 *
 * Security model:
 *  - a token is 32 bytes from random_bytes() written as base64url (43 characters);
 *  - only its SHA-256 is stored, the token itself is shown once, when it is generated;
 *  - a token is bound to ONE article id (the lookup always carries both);
 *  - the expiry is checked in the SQL query, on the server clock (UTC);
 *  - the Joomla site secret is never used: tokens are random, not signed.
 */

namespace WebG\Component\Webganteprima\Administrator\Service;

\defined('_JEXEC') or die;

use Joomla\CMS\Factory;
use Joomla\Database\DatabaseInterface;
use Joomla\Database\ParameterType;

final class LinkStore
{
    /** Name of the query-string parameter that carries the token. */
    public const PARAM = 'wgp';

    /** Upper bound of active links per article. */
    public const MAX_ACTIVE_PER_ARTICLE = 50;

    private const TOKEN_PATTERN = '/^[A-Za-z0-9_-]{43}$/D';

    public function __construct(private readonly DatabaseInterface $db)
    {
    }

    /** True when $token has the exact shape of a token we generate. */
    public static function isWellFormed(string $token): bool
    {
        return (bool) preg_match(self::TOKEN_PATTERN, $token);
    }

    public static function generateToken(): string
    {
        return rtrim(strtr(base64_encode(random_bytes(32)), '+/', '-_'), '=');
    }

    public static function hash(string $token): string
    {
        return hash('sha256', $token);
    }

    /**
     * Create a link. Returns the plain token (the only time it exists), or null when the article already
     * has too many active links.
     */
    public function create(int $articleId, int $days, int $userId, string $label): ?string
    {
        $this->purgeExpired();

        if ($this->countActive($articleId) >= self::MAX_ACTIVE_PER_ARTICLE) {
            return null;
        }

        $token   = self::generateToken();
        $hash    = self::hash($token);
        $enc     = TokenVault::encrypt($articleId, $token);
        $seed    = bin2hex(random_bytes(16));
        $created = Factory::getDate()->toSql();
        $expires = Factory::getDate('+' . max(1, $days) . ' days')->toSql();
        $label   = mb_substr(trim($label), 0, 190);

        $query = $this->db->createQuery()
            ->insert($this->db->quoteName('#__webganteprima_links'))
            ->columns($this->db->quoteName(['article_id', 'token_hash', 'token_enc', 'label', 'created', 'created_by', 'expires', 'csrf_seed']))
            ->values(':article, :hash, :enc, :label, :created, :user, :expires, :seed')
            ->bind(':article', $articleId, ParameterType::INTEGER)
            ->bind(':hash', $hash)
            ->bind(':enc', $enc, ParameterType::STRING)
            ->bind(':label', $label)
            ->bind(':created', $created)
            ->bind(':user', $userId, ParameterType::INTEGER)
            ->bind(':expires', $expires)
            ->bind(':seed', $seed);
        $this->db->setQuery($query)->execute();

        return $token;
    }

    /**
     * The row of a valid (right article, not expired) link, or null. Never tells why it failed.
     */
    public function findValid(int $articleId, string $token): ?object
    {
        if ($articleId < 1 || !self::isWellFormed($token)) {
            return null;
        }

        $hash = self::hash($token);
        $now  = Factory::getDate()->toSql();

        $query = $this->db->createQuery()
            ->select($this->db->quoteName(['id', 'article_id', 'token_hash', 'expires']))
            ->from($this->db->quoteName('#__webganteprima_links'))
            ->where($this->db->quoteName('token_hash') . ' = :hash')
            ->where($this->db->quoteName('article_id') . ' = :article')
            ->where($this->db->quoteName('expires') . ' > :now')
            ->bind(':hash', $hash)
            ->bind(':article', $articleId, ParameterType::INTEGER)
            ->bind(':now', $now);
        $row = $this->db->setQuery($query, 0, 1)->loadObject();

        if (!$row || !hash_equals((string) $row->token_hash, $hash) || (int) $row->article_id !== $articleId) {
            return null;
        }

        return $row;
    }

    /**
     * "Recover a link already sent" (links made by 0.1.0 have no encrypted copy): whoever holds the token proves the link is
     * theirs. The row is found by the SHA-256 of what was pasted AND the article; if it has no copy yet, one is stored.
     * Returns true when the link exists and can now be copied again; false (always the same answer) otherwise.
     */
    public function recover(int $articleId, string $pasted): bool
    {
        $token = self::extractToken($pasted);

        if ($token === null) {
            return false;
        }

        $row = $this->findValid($articleId, $token);

        if ($row === null) {
            return false;
        }

        $enc = TokenVault::encrypt($articleId, $token);

        if ($enc === null) {
            return false;
        }

        $query = $this->db->createQuery()
            ->update($this->db->quoteName('#__webganteprima_links'))
            ->set($this->db->quoteName('token_enc') . ' = :enc')
            ->where($this->db->quoteName('id') . ' = :id')
            ->where($this->db->quoteName('article_id') . ' = :article')
            ->bind(':enc', $enc)
            ->bind(':id', $row->id, ParameterType::INTEGER)
            ->bind(':article', $articleId, ParameterType::INTEGER);
        $this->db->setQuery($query)->execute();

        return true;
    }

    /** The token from a pasted full URL (query parameter wgp) or from the bare token; null when it is neither. */
    public static function extractToken(string $pasted): ?string
    {
        $pasted = trim($pasted);

        if (self::isWellFormed($pasted)) {
            return $pasted;
        }

        $query = parse_url($pasted, PHP_URL_QUERY);

        if (!\is_string($query)) {
            return null;
        }

        parse_str(str_replace('&amp;', '&', $query), $params);
        $value = $params[self::PARAM] ?? null;

        return (\is_string($value) && self::isWellFormed($value)) ? $value : null;
    }

    public function touch(int $id): void
    {
        $now   = Factory::getDate()->toSql();
        $query = $this->db->createQuery()
            ->update($this->db->quoteName('#__webganteprima_links'))
            ->set($this->db->quoteName('last_used') . ' = :now')
            ->set($this->db->quoteName('uses') . ' = ' . $this->db->quoteName('uses') . ' + 1')
            ->where($this->db->quoteName('id') . ' = :id')
            ->bind(':now', $now)
            ->bind(':id', $id, ParameterType::INTEGER);
        $this->db->setQuery($query)->execute();
    }

    /** Active links of one article (no token, no hash: they are not recoverable). */
    public function listForArticle(int $articleId): array
    {
        $now   = Factory::getDate()->toSql();
        $query = $this->db->createQuery()
            ->select($this->db->quoteName(['id', 'label', 'created', 'created_by', 'expires', 'last_used', 'uses', 'approval_status', 'approval_comment', 'approval_at']))
            ->select('(' . $this->db->quoteName('token_enc') . ' IS NOT NULL) AS ' . $this->db->quoteName('copyable'))
            ->from($this->db->quoteName('#__webganteprima_links'))
            ->where($this->db->quoteName('article_id') . ' = :article')
            ->where($this->db->quoteName('expires') . ' > :now')
            ->order($this->db->quoteName('expires') . ' ASC')
            ->bind(':article', $articleId, ParameterType::INTEGER)
            ->bind(':now', $now);

        return $this->db->setQuery($query)->loadObjectList() ?: [];
    }

    /**
     * The encrypted copy of one ACTIVE link, looked up by the pair (link id, article id). Null when the pair does not
     * match, the link expired, or it was created without a copy (0.1.0). The ciphertext is never sent to a browser.
     */
    public function getEncrypted(int $linkId, int $articleId): ?object
    {
        $now   = Factory::getDate()->toSql();
        $query = $this->db->createQuery()
            ->select($this->db->quoteName(['id', 'article_id', 'token_hash', 'token_enc']))
            ->from($this->db->quoteName('#__webganteprima_links'))
            ->where($this->db->quoteName('id') . ' = :id')
            ->where($this->db->quoteName('article_id') . ' = :article')
            ->where($this->db->quoteName('expires') . ' > :now')
            ->where($this->db->quoteName('token_enc') . ' IS NOT NULL')
            ->bind(':id', $linkId, ParameterType::INTEGER)
            ->bind(':article', $articleId, ParameterType::INTEGER)
            ->bind(':now', $now);

        return $this->db->setQuery($query, 0, 1)->loadObject() ?: null;
    }

    /** Active links of all articles, with the article title. */
    public function listAll(): array
    {
        $now   = Factory::getDate()->toSql();
        $query = $this->db->createQuery()
            ->select(
                [
                    $this->db->quoteName('l.id'),
                    $this->db->quoteName('l.article_id'),
                    $this->db->quoteName('l.label'),
                    $this->db->quoteName('l.created'),
                    $this->db->quoteName('l.expires'),
                    $this->db->quoteName('l.last_used'),
                    $this->db->quoteName('l.uses'),
                    $this->db->quoteName('l.approval_status'),
                    $this->db->quoteName('l.approval_at'),
                    $this->db->quoteName('l.approval_comment'),
                    $this->db->quoteName('c.title', 'article_title'),
                    $this->db->quoteName('u.name', 'creator'),
                ]
            )
            ->from($this->db->quoteName('#__webganteprima_links', 'l'))
            ->join('LEFT', $this->db->quoteName('#__content', 'c'), $this->db->quoteName('c.id') . ' = ' . $this->db->quoteName('l.article_id'))
            ->join('LEFT', $this->db->quoteName('#__users', 'u'), $this->db->quoteName('u.id') . ' = ' . $this->db->quoteName('l.created_by'))
            ->where($this->db->quoteName('l.expires') . ' > :now')
            ->order($this->db->quoteName('l.expires') . ' ASC')
            ->bind(':now', $now);

        return $this->db->setQuery($query)->loadObjectList() ?: [];
    }

    public function countActive(int $articleId): int
    {
        $now   = Factory::getDate()->toSql();
        $query = $this->db->createQuery()
            ->select('COUNT(*)')
            ->from($this->db->quoteName('#__webganteprima_links'))
            ->where($this->db->quoteName('article_id') . ' = :article')
            ->where($this->db->quoteName('expires') . ' > :now')
            ->bind(':article', $articleId, ParameterType::INTEGER)
            ->bind(':now', $now);

        return (int) $this->db->setQuery($query)->loadResult();
    }

    /** Revoke one link of an article. The article id in the condition stops cross-article revocation. */
    public function revoke(int $linkId, int $articleId): bool
    {
        $query = $this->db->createQuery()
            ->delete($this->db->quoteName('#__webganteprima_links'))
            ->where($this->db->quoteName('id') . ' = :id')
            ->where($this->db->quoteName('article_id') . ' = :article')
            ->bind(':id', $linkId, ParameterType::INTEGER)
            ->bind(':article', $articleId, ParameterType::INTEGER);
        $this->db->setQuery($query)->execute();
        $done = $this->db->getAffectedRows() > 0;
        $this->cleanupResponses();

        return $done;
    }

    public function revokeAllForArticle(int $articleId): void
    {
        $query = $this->db->createQuery()
            ->delete($this->db->quoteName('#__webganteprima_links'))
            ->where($this->db->quoteName('article_id') . ' = :article')
            ->bind(':article', $articleId, ParameterType::INTEGER);
        $this->db->setQuery($query)->execute();
        $this->cleanupResponses();
    }

    /** The answers of customers belong to a link: when the link goes (revoked, expired, article deleted) they go with it. */
    public function cleanupResponses(): void
    {
        $this->db->setQuery(
            'DELETE FROM ' . $this->db->quoteName('#__webganteprima_responses')
            . ' WHERE ' . $this->db->quoteName('link_id') . ' NOT IN (SELECT ' . $this->db->quoteName('id') . ' FROM ' . $this->db->quoteName('#__webganteprima_links') . ')'
        )->execute();
    }

    /** Delete the expired links. Returns how many. */
    public function purgeExpired(): int
    {
        $now   = Factory::getDate()->toSql();
        $query = $this->db->createQuery()
            ->delete($this->db->quoteName('#__webganteprima_links'))
            ->where($this->db->quoteName('expires') . ' <= :now')
            ->bind(':now', $now);
        $this->db->setQuery($query)->execute();
        $count = $this->db->getAffectedRows();

        if ($count > 0) {
            $this->cleanupResponses();
        }

        return $count;
    }
}
