<?php

/**
 * @package     com_webgclientpreview
 * @copyright   (C) 2026 Marco Galassi / WebG
 * @license     GNU General Public License version 2 or later
 *
 * Storage and checks for the customer preview links.
 *
 * Security model:
 *  - a token is 32 bytes from random_bytes() written as base64url (43 characters);
 *  - only its SHA-256 is stored; the token is shown when it is generated, and the "Copy link" button of the window gives it
 *    back later from an encrypted copy (see TokenVault);
 *  - a token is bound to ONE article id (the lookup always carries both);
 *  - the expiry is checked in the SQL query, on the server clock (UTC);
 *  - the Joomla site secret is never used: tokens are random, not signed;
 *  - a link that ends (revoked, expired, article trashed or deleted) is NOT deleted: its row stays as a record of what the customer
 *    answered, but its hash is replaced by a value nobody can match and its encrypted copy is removed, so the old token can never
 *    open anything again; every lookup by token also asks for state = active and an expiry in the future. Ended rows are deleted
 *    only by purgeHistory(), after the number of months of the options.
 */

namespace WebG\Component\Webgclientpreview\Administrator\Service;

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

    public const ACTIVE  = 'active';
    public const REVOKED = 'revoked';
    public const EXPIRED = 'expired';
    public const TRASHED = 'trashed';
    public const DELETED = 'deleted';

    /** Months an ended link (with its answers) is kept, when the options say nothing. */
    public const HISTORY_MONTHS = 24;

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
     * Run a write and try again, a few times, when the database answers "deadlock found" (1213) or "lock wait timeout" (1205): two
     * requests that touch the same rows at the same moment must not turn into an error page for a customer.
     *
     * @template T
     * @param callable():T $fn
     * @return T
     */
    public static function retry(callable $fn)
    {
        for ($attempt = 1; ; $attempt++) {
            try {
                return $fn();
            } catch (\Throwable $e) {
                $busy = \in_array((int) $e->getCode(), [1213, 1205], true)
                    || stripos($e->getMessage(), 'deadlock') !== false
                    || stripos($e->getMessage(), 'lock wait timeout') !== false;

                if (!$busy || $attempt >= 3) {
                    throw $e;
                }

                usleep(60000 * $attempt + random_int(0, 40000));
            }
        }
    }

    /**
     * Create a link. Returns the plain token (the only time it exists), or null when the article already
     * has too many active links.
     */
    public function create(int $articleId, int $days, int $userId, string $label, string $articleTitle = '', string $creatorName = ''): ?string
    {
        try {
            $this->closeExpired();
        } catch (\Throwable $e) {
            // Closing old links is housekeeping: a database that is busy must not stop a new link from being made.
        }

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
        $title   = mb_substr(ApprovalMail::oneLine($articleTitle, 255), 0, 255);
        $creator = mb_substr(ApprovalMail::oneLine($creatorName, 190), 0, 190);

        $query = $this->db->createQuery()
            ->insert($this->db->quoteName('#__webgclientpreview_links'))
            ->columns($this->db->quoteName(['article_id', 'token_hash', 'token_enc', 'label', 'created', 'created_by', 'expires', 'csrf_seed', 'article_title', 'creator_name']))
            ->values(':article, :hash, :enc, :label, :created, :user, :expires, :seed, :title, :creator')
            ->bind(':article', $articleId, ParameterType::INTEGER)
            ->bind(':hash', $hash)
            ->bind(':enc', $enc, ParameterType::STRING)
            ->bind(':label', $label)
            ->bind(':created', $created)
            ->bind(':user', $userId, ParameterType::INTEGER)
            ->bind(':expires', $expires)
            ->bind(':seed', $seed)
            ->bind(':title', $title)
            ->bind(':creator', $creator);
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
            ->from($this->db->quoteName('#__webgclientpreview_links'))
            ->where($this->db->quoteName('token_hash') . ' = :hash')
            ->where($this->db->quoteName('article_id') . ' = :article')
            ->where($this->db->quoteName('expires') . ' > :now')
            ->where($this->db->quoteName('state') . ' = ' . $this->db->quote(self::ACTIVE))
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
            ->update($this->db->quoteName('#__webgclientpreview_links'))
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

    /**
     * Count one opening. At most one write a minute per link (a customer who reloads, or sixteen visitors on the same link, do not
     * make sixteen writes on the same row), and a failure is never shown to the visitor: the counter is a convenience.
     */
    public function touch(int $id): void
    {
        try {
            $now = Factory::getDate()->toSql();
            $cut = Factory::getDate('-60 seconds')->toSql();

            self::retry(function () use ($id, $now, $cut): void {
                $query = $this->db->createQuery()
                    ->update($this->db->quoteName('#__webgclientpreview_links'))
                    ->set($this->db->quoteName('last_used') . ' = :now')
                    ->set($this->db->quoteName('uses') . ' = ' . $this->db->quoteName('uses') . ' + 1')
                    ->where($this->db->quoteName('id') . ' = :id')
                    ->where('(' . $this->db->quoteName('last_used') . ' IS NULL OR ' . $this->db->quoteName('last_used') . ' < :cut)')
                    ->bind(':now', $now)
                    ->bind(':id', $id, ParameterType::INTEGER)
                    ->bind(':cut', $cut);
                $this->db->setQuery($query)->execute();
            });
        } catch (\Throwable $e) {
            // never an error page for a customer
        }
    }

    /** Active links of one article (no token, no hash: they are not recoverable). */
    public function listForArticle(int $articleId): array
    {
        $now   = Factory::getDate()->toSql();
        $query = $this->db->createQuery()
            ->select($this->db->quoteName(['id', 'label', 'created', 'created_by', 'expires', 'last_used', 'uses', 'approval_status', 'approval_comment', 'approval_at']))
            ->select('(' . $this->db->quoteName('token_enc') . ' IS NOT NULL) AS ' . $this->db->quoteName('copyable'))
            ->from($this->db->quoteName('#__webgclientpreview_links'))
            ->where($this->db->quoteName('article_id') . ' = :article')
            ->where($this->db->quoteName('expires') . ' > :now')
            ->where($this->db->quoteName('state') . ' = ' . $this->db->quote(self::ACTIVE))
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
            ->from($this->db->quoteName('#__webgclientpreview_links'))
            ->where($this->db->quoteName('id') . ' = :id')
            ->where($this->db->quoteName('article_id') . ' = :article')
            ->where($this->db->quoteName('expires') . ' > :now')
            ->where($this->db->quoteName('state') . ' = ' . $this->db->quote(self::ACTIVE))
            ->where($this->db->quoteName('token_enc') . ' IS NOT NULL')
            ->bind(':id', $linkId, ParameterType::INTEGER)
            ->bind(':article', $articleId, ParameterType::INTEGER)
            ->bind(':now', $now);

        return $this->db->setQuery($query, 0, 1)->loadObject() ?: null;
    }

    public function countActive(int $articleId): int
    {
        $now   = Factory::getDate()->toSql();
        $query = $this->db->createQuery()
            ->select('COUNT(*)')
            ->from($this->db->quoteName('#__webgclientpreview_links'))
            ->where($this->db->quoteName('article_id') . ' = :article')
            ->where($this->db->quoteName('expires') . ' > :now')
            ->where($this->db->quoteName('state') . ' = ' . $this->db->quote(self::ACTIVE))
            ->bind(':article', $articleId, ParameterType::INTEGER)
            ->bind(':now', $now);

        return (int) $this->db->setQuery($query)->loadResult();
    }

    /* ----------------------------------------------------------------- ending a link: the row stays, the token dies */

    /**
     * The assignments that kill a link: new state, end date, a hash nobody can match (random, never the hash of a token), no
     * encrypted copy, and the title of the article as it is now (kept for the day the article is deleted).
     *
     * @param string $endedSql SQL expression of the end date (already quoted)
     * @param string $titleSql SQL expression of the title to keep (already quoted), or '' to read it from the article
     */
    private function endAssignments(string $state, string $endedSql, string $titleSql = ''): array
    {
        $db    = $this->db;
        $links = $db->quoteName('#__webgclientpreview_links');

        if ($titleSql === '') {
            $titleSql = 'COALESCE((SELECT LEFT(c.' . $db->quoteName('title') . ', 255) FROM ' . $db->quoteName('#__content') . ' AS c WHERE c.' . $db->quoteName('id') . ' = ' . $links . '.' . $db->quoteName('article_id') . '), ' . $db->quoteName('article_title') . ')';
        }

        return [
            $db->quoteName('state') . ' = ' . $db->quote($state),
            $db->quoteName('ended') . ' = ' . $endedSql,
            $db->quoteName('token_hash') . " = CONCAT('dead', SUBSTR(SHA2(CONCAT(UUID(), '-', " . $db->quoteName('id') . '), 256), 1, 60))',
            $db->quoteName('token_enc') . ' = NULL',
            $db->quoteName('article_title') . ' = ' . $titleSql,
        ];
    }

    /** Revoke one ACTIVE link of an article (the article id in the condition stops cross-article revocation). The row stays as history. */
    public function revoke(int $linkId, int $articleId): bool
    {
        $now   = Factory::getDate()->toSql();
        $query = $this->db->createQuery()
            ->update($this->db->quoteName('#__webgclientpreview_links'))
            ->set($this->endAssignments(self::REVOKED, $this->db->quote($now)))
            ->where($this->db->quoteName('id') . ' = :id')
            ->where($this->db->quoteName('article_id') . ' = :article')
            ->where($this->db->quoteName('state') . ' = ' . $this->db->quote(self::ACTIVE))
            ->where($this->db->quoteName('expires') . ' > :now')
            ->bind(':id', $linkId, ParameterType::INTEGER)
            ->bind(':article', $articleId, ParameterType::INTEGER)
            ->bind(':now', $now);
        $this->db->setQuery($query)->execute();

        return $this->db->getAffectedRows() > 0;
    }

    /**
     * Every active link of an article ends at once (the article went to the Trash or was deleted). $state is TRASHED or DELETED;
     * $title is the title of the article when the caller still knows it (after a deletion it is no longer in the database).
     */
    public function endForArticle(int $articleId, string $state = self::REVOKED, ?string $title = null): int
    {
        $now    = Factory::getDate()->toSql();
        $titleQ = '';

        if ($title !== null && trim($title) !== '') {
            $titleQ = $this->db->quote(mb_substr(ApprovalMail::oneLine($title, 255), 0, 255));
        }

        $query = $this->db->createQuery()
            ->update($this->db->quoteName('#__webgclientpreview_links'))
            ->set($this->endAssignments($state, $this->db->quote($now), $titleQ))
            ->where($this->db->quoteName('article_id') . ' = :article')
            // An article deleted for good also closes the links it already had in the Trash ("trashed" becomes "deleted").
            ->where($this->db->quoteName('state') . ' IN (' . implode(',', array_map([$this->db, 'quote'], $state === self::DELETED ? [self::ACTIVE, self::TRASHED] : [self::ACTIVE])) . ')')
            ->bind(':article', $articleId, ParameterType::INTEGER);

        return self::retry(function () use ($query): int {
            $this->db->setQuery($query)->execute();

            return (int) $this->db->getAffectedRows();
        });
    }

    /** Keep the stored title of the ACTIVE links of an article equal to the article's (one UPDATE per save of the article). */
    public function refreshTitle(int $articleId, string $title): void
    {
        try {
            $title = mb_substr(ApprovalMail::oneLine($title, 255), 0, 255);
            self::retry(function () use ($articleId, $title): void {
                $query = $this->db->createQuery()
                    ->update($this->db->quoteName('#__webgclientpreview_links'))
                    ->set($this->db->quoteName('article_title') . ' = :title')
                    ->where($this->db->quoteName('article_id') . ' = :article')
                    ->where($this->db->quoteName('state') . ' = ' . $this->db->quote(self::ACTIVE))
                    ->bind(':title', $title)
                    ->bind(':article', $articleId, ParameterType::INTEGER);
                $this->db->setQuery($query)->execute();
            });
        } catch (\Throwable $e) {
            // only a record for the history: never an error for whoever saves the article
        }
    }

    /**
     * Active links whose date has passed become "expired": the row and the answers stay, the token is destroyed. (An expired link
     * is already refused by every lookup, because they all ask for an expiry in the future: this only makes it final.)
     * Returns how many.
     */
    public function closeExpired(): int
    {
        $now   = Factory::getDate()->toSql();
        $total = 0;

        // The ids are read first (a plain read, no lock) and only those rows are updated, by primary key: an UPDATE whose condition
        // is state + date would scan, and lock, every active link of the site, and make the visitors who are opening a preview wait
        // (or deadlock with them) while a link is created or revoked.
        for ($round = 0; $round < 20; $round++) {
            $select = $this->db->createQuery()
                ->select($this->db->quoteName('id'))
                ->from($this->db->quoteName('#__webgclientpreview_links'))
                ->where($this->db->quoteName('state') . ' = ' . $this->db->quote(self::ACTIVE))
                ->where($this->db->quoteName('expires') . ' <= :now')
                ->bind(':now', $now);
            $ids = $this->db->setQuery($select, 0, 200)->loadColumn();

            if (!$ids) {
                break;
            }

            $query = $this->db->createQuery()
                ->update($this->db->quoteName('#__webgclientpreview_links'))
                ->set($this->endAssignments(self::EXPIRED, $this->db->quoteName('expires')))
                ->whereIn($this->db->quoteName('id'), array_map('intval', $ids))
                ->where($this->db->quoteName('state') . ' = ' . $this->db->quote(self::ACTIVE))
                ->where($this->db->quoteName('expires') . ' <= :now2')
                ->bind(':now2', $now);
            $total += self::retry(function () use ($query): int {
                $this->db->setQuery($query)->execute();

                return (int) $this->db->getAffectedRows();
            });

            if (\count($ids) < 200) {
                break;
            }
        }

        return $total;
    }

    /** Months of history from the options (sane when never saved). */
    public static function historyMonths(): int
    {
        $params = \Joomla\CMS\Component\ComponentHelper::getParams('com_webgclientpreview');

        return max(1, min(120, (int) $params->get('history_months', self::HISTORY_MONTHS)));
    }

    /**
     * The only place where history is deleted: ended links (and their answers) older than $months months. Returns how many links.
     */
    public function purgeHistory(?int $months = null): int
    {
        $months = $months ?? self::historyMonths();
        $months = max(1, min(120, $months));
        $this->closeExpired();

        $limit = Factory::getDate('-' . $months . ' months')->toSql();
        $count = 0;

        // Same as closeExpired(): ids first, then a delete by primary key.
        for ($round = 0; $round < 50; $round++) {
            $select = $this->db->createQuery()
                ->select($this->db->quoteName('id'))
                ->from($this->db->quoteName('#__webgclientpreview_links'))
                ->where($this->db->quoteName('state') . ' <> ' . $this->db->quote(self::ACTIVE))
                ->where('COALESCE(' . $this->db->quoteName('ended') . ', ' . $this->db->quoteName('expires') . ') < :limit')
                ->bind(':limit', $limit);
            $ids = $this->db->setQuery($select, 0, 200)->loadColumn();

            if (!$ids) {
                break;
            }

            $query = $this->db->createQuery()
                ->delete($this->db->quoteName('#__webgclientpreview_links'))
                ->whereIn($this->db->quoteName('id'), array_map('intval', $ids))
                ->where($this->db->quoteName('state') . ' <> ' . $this->db->quote(self::ACTIVE));
            $count += self::retry(function () use ($query): int {
                $this->db->setQuery($query)->execute();

                return (int) $this->db->getAffectedRows();
            });

            if (\count($ids) < 200) {
                break;
            }
        }

        // Answers whose link is gone.
        if ($count > 0) {
            $this->cleanupResponses();
        }

        return $count;
    }

    /** Answers that belong to no link (their link was deleted by purgeHistory). */
    public function cleanupResponses(): void
    {
        $this->db->setQuery(
            'DELETE FROM ' . $this->db->quoteName('#__webgclientpreview_responses')
            . ' WHERE ' . $this->db->quoteName('link_id') . ' NOT IN (SELECT ' . $this->db->quoteName('id') . ' FROM ' . $this->db->quoteName('#__webgclientpreview_links') . ')'
        )->execute();
    }
}
