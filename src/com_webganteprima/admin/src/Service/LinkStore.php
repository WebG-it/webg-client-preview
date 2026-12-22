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
        $created = Factory::getDate()->toSql();
        $expires = Factory::getDate('+' . max(1, $days) . ' days')->toSql();
        $label   = mb_substr(trim($label), 0, 190);

        $query = $this->db->createQuery()
            ->insert($this->db->quoteName('#__webganteprima_links'))
            ->columns($this->db->quoteName(['article_id', 'token_hash', 'label', 'created', 'created_by', 'expires']))
            ->values(':article, :hash, :label, :created, :user, :expires')
            ->bind(':article', $articleId, ParameterType::INTEGER)
            ->bind(':hash', $hash)
            ->bind(':label', $label)
            ->bind(':created', $created)
            ->bind(':user', $userId, ParameterType::INTEGER)
            ->bind(':expires', $expires);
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
            ->select($this->db->quoteName(['id', 'label', 'created', 'created_by', 'expires', 'last_used', 'uses']))
            ->from($this->db->quoteName('#__webganteprima_links'))
            ->where($this->db->quoteName('article_id') . ' = :article')
            ->where($this->db->quoteName('expires') . ' > :now')
            ->order($this->db->quoteName('expires') . ' ASC')
            ->bind(':article', $articleId, ParameterType::INTEGER)
            ->bind(':now', $now);

        return $this->db->setQuery($query)->loadObjectList() ?: [];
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

        return $this->db->getAffectedRows() > 0;
    }

    public function revokeAllForArticle(int $articleId): void
    {
        $query = $this->db->createQuery()
            ->delete($this->db->quoteName('#__webganteprima_links'))
            ->where($this->db->quoteName('article_id') . ' = :article')
            ->bind(':article', $articleId, ParameterType::INTEGER);
        $this->db->setQuery($query)->execute();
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

        return $this->db->getAffectedRows();
    }
}
