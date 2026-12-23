<?php

/**
 * @package     com_webgclientpreview
 * @copyright   (C) 2026 Marco Galassi / WebG
 * @license     GNU General Public License version 2 or later
 *
 * The customer's answer to a preview ("Approve" / "Ask for changes"): the last answer lives on the link, every answer is kept
 * in the history table. The public form is protected by the link token itself, a stateless anti-CSRF value bound to that token
 * and a limit of answers per link per hour.
 */

namespace WebG\Component\Webgclientpreview\Administrator\Service;

\defined('_JEXEC') or die;

use Joomla\CMS\Factory;
use Joomla\Database\DatabaseInterface;
use Joomla\Database\ParameterType;

final class ApprovalStore
{
    public const PENDING  = 'pending';
    public const APPROVED = 'approved';
    public const CHANGES  = 'changes';

    /** Longest comment kept, in characters. */
    public const COMMENT_MAX = 1500;

    /** Answers kept in the history of one link: beyond this the oldest go. */
    public const HISTORY_MAX = 100;

    public const RECORDED  = 'recorded';
    public const TOO_MANY  = 'too_many';
    public const FAILED    = 'failed';

    public function __construct(private readonly DatabaseInterface $db)
    {
    }

    /** The address shape accepted for the sender of the notification mails: no leading hyphen, ASCII only, a real top level. */
    public static function validSenderEmail(string $mail): bool
    {
        return \strlen($mail) <= 254 && (bool) preg_match('/^(?!-)[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$/D', $mail);
    }

    /** Mails the site may send in an hour for all the links together (the answers are saved anyway). */
    public const SITE_MAILS_PER_HOUR = 30;

    /**
     * True when the answers saved in the last hour, on every link of the site, do not exceed $cap (the one just saved included):
     * the mail of an answer over the cap is not sent.
     */
    public function siteMailAllowed(int $cap): bool
    {
        $since = Factory::getDate('-1 hour')->toSql();
        $query = $this->db->createQuery()
            ->select('COUNT(*)')
            ->from($this->db->quoteName('#__webgclientpreview_responses'))
            ->where($this->db->quoteName('created') . ' > :since')
            ->bind(':since', $since);

        return (int) $this->db->setQuery($query)->loadResult() <= $cap;
    }

    /** Options of the component for the answers (sane when never saved: off). */
    public static function options(): array
    {
        $params = \Joomla\CMS\Component\ComponentHelper::getParams('com_webgclientpreview');
        $extra  = [];

        foreach (preg_split('/[\s,;]+/', (string) $params->get('approval_extra_emails', ''), -1, PREG_SPLIT_NO_EMPTY) ?: [] as $mail) {
            $mail = trim($mail);

            if (filter_var($mail, FILTER_VALIDATE_EMAIL) && !preg_match('/[\r\n]/', $mail)) {
                $extra[] = $mail;
            }
        }

        // The sender of the notification mails: two optional fields; empty (or an invalid address) means the sender of the site.
        $fromEmail = trim((string) $params->get('notify_from_email', ''));
        $fromEmail = self::validSenderEmail($fromEmail) ? $fromEmail : '';
        $fromName  = ApprovalMail::oneLine((string) $params->get('notify_from_name', ''), 100);

        return [
            'enabled'  => (int) $params->get('approval_enabled', 0) === 1,
            'from_email' => $fromEmail,
            'from_name'  => $fromName,
            'extra'    => array_values(array_unique($extra)),
            'per_hour' => max(1, min(60, (int) $params->get('approval_per_hour', 5))),
            'site_mails_per_hour' => max(1, min(500, (int) $params->get('site_mails_per_hour', self::SITE_MAILS_PER_HOUR))),
            // Button labels: a language constant (the default) or any text typed in the options; empty means the default.
            'text_approve' => self::buttonText((string) $params->get('approval_text_approve', ''), 'APPROVE'),
            'text_changes' => self::buttonText((string) $params->get('approval_text_changes', ''), 'CHANGES'),
        ];
    }

    public static function normaliseStatus(string $status): string
    {
        return \in_array($status, [self::APPROVED, self::CHANGES], true) ? $status : self::PENDING;
    }

    /** Plain text only, no control characters, one line break at most between paragraphs, bounded length. */
    public static function cleanComment(string $comment): string
    {
        $comment = str_replace(["\r\n", "\r"], "\n", $comment);
        $comment = strip_tags($comment);
        $comment = preg_replace('/[^\P{C}\n]+/u', '', $comment) ?? '';
        $comment = preg_replace("/[ \t]+/u", ' ', $comment) ?? '';
        $comment = preg_replace("/\n{3,}/", "\n\n", $comment) ?? '';

        return mb_substr(trim($comment), 0, self::COMMENT_MAX);
    }

    /* ----------------------------------------------------------------- anti-CSRF, stateless */

    private static function window(int $offset = 0): int
    {
        return (int) floor(time() / 3600) + $offset;
    }

    /** The value of the hidden field: bound to the token of the link, to the seed of that link and to the hour. */
    /**
     * The text of a customer button: the own text of the options, or (empty, or the default key saved as a value by an older
     * release) the language key of the plugin, translated for each language and changeable with the language overrides.
     */
    private static function buttonText(string $value, string $which): string
    {
        $value = trim($value);

        if ($value === '' || preg_match('/^PLG_SYSTEM_WEBG(?:ANTEPRIMA|CLIENTPREVIEW)_(?:APPROVE|CHANGES)$/', $value)) {
            return 'PLG_SYSTEM_WEBGCLIENTPREVIEW_' . $which;
        }

        return $value;
    }

    public static function csrf(string $seed, string $token, int $offset = 0): string
    {
        return hash_hmac('sha256', 'wgp-answer|' . $token . '|' . self::window($offset), $seed);
    }

    public static function csrfValid(string $seed, string $token, string $given): bool
    {
        if ($seed === '' || $given === '') {
            return false;
        }

        // The current hour and the one before: a form left open for a while still works.
        return hash_equals(self::csrf($seed, $token, 0), $given) || hash_equals(self::csrf($seed, $token, -1), $given);
    }

    /* ----------------------------------------------------------------- data */

    /** The active link with the fields the answer needs, only for the right article and token. */
    public function linkFor(int $articleId, string $token): ?object
    {
        if ($articleId < 1 || !LinkStore::isWellFormed($token)) {
            return null;
        }

        $hash  = LinkStore::hash($token);
        $now   = Factory::getDate()->toSql();
        $query = $this->db->createQuery()
            ->select($this->db->quoteName(['id', 'article_id', 'token_hash', 'expires', 'created_by', 'csrf_seed', 'approval_status', 'approval_comment', 'approval_at']))
            ->from($this->db->quoteName('#__webgclientpreview_links'))
            ->where($this->db->quoteName('token_hash') . ' = :hash')
            ->where($this->db->quoteName('article_id') . ' = :article')
            ->where($this->db->quoteName('expires') . ' > :now')
            ->where($this->db->quoteName('state') . ' = ' . $this->db->quote(LinkStore::ACTIVE))
            ->bind(':hash', $hash)
            ->bind(':article', $articleId, ParameterType::INTEGER)
            ->bind(':now', $now);
        $row = $this->db->setQuery($query, 0, 1)->loadObject();

        if (!$row || !hash_equals((string) $row->token_hash, $hash)) {
            return null;
        }

        if ((string) $row->csrf_seed === '') {
            // A link made before the answers existed: its seed is created the first time it is needed.
            $row->csrf_seed = bin2hex(random_bytes(16));
            $update = $this->db->createQuery()
                ->update($this->db->quoteName('#__webgclientpreview_links'))
                ->set($this->db->quoteName('csrf_seed') . ' = :seed')
                ->where($this->db->quoteName('id') . ' = :id')
                ->where($this->db->quoteName('csrf_seed') . ' = ' . $this->db->quote(''))
                ->bind(':seed', $row->csrf_seed)
                ->bind(':id', $row->id, ParameterType::INTEGER);
            $this->db->setQuery($update)->execute();

            // Another request may have set it first: read what is really stored.
            $row->csrf_seed = (string) $this->db->setQuery(
                $this->db->createQuery()->select($this->db->quoteName('csrf_seed'))->from($this->db->quoteName('#__webgclientpreview_links'))
                    ->where($this->db->quoteName('id') . ' = :id')->bind(':id', $row->id, ParameterType::INTEGER)
            )->loadResult();
        }

        return $row;
    }

    public function recentCount(int $linkId): int
    {
        $since = Factory::getDate('-1 hour')->toSql();
        $query = $this->db->createQuery()
            ->select('COUNT(*)')
            ->from($this->db->quoteName('#__webgclientpreview_responses'))
            ->where($this->db->quoteName('link_id') . ' = :id')
            ->where($this->db->quoteName('created') . ' > :since')
            ->bind(':id', $linkId, ParameterType::INTEGER)
            ->bind(':since', $since);

        return (int) $this->db->setQuery($query)->loadResult();
    }

    /**
     * Keep an answer, ATOMICALLY, if the link is under its limit of answers in the last hour.
     *
     * One transaction: the row of the link is locked first (SELECT ... FOR UPDATE), so two answers of the same link wait for each
     * other; then the answers of the last hour are counted, the history gets a row, the link gets the last answer, the history of
     * the link is cut to HISTORY_MAX rows. Fifty simultaneous answers give exactly the limit, never more.
     *
     * @return string RECORDED, TOO_MANY (limit reached) or FAILED (the link is gone or the database refused)
     */
    public function tryRecord(int $linkId, int $articleId, string $status, string $comment, int $perHour): string
    {
        $status = self::normaliseStatus($status);
        $now    = Factory::getDate()->toSql();
        $since  = Factory::getDate('-1 hour')->toSql();
        $db     = $this->db;

        try {
            $db->transactionStart();

            // The lock. Joomla's query builder has no FOR UPDATE: the id is an integer, written as such.
            $locked = (int) $db->setQuery(
                'SELECT ' . $db->quoteName('id') . ' FROM ' . $db->quoteName('#__webgclientpreview_links') . ' WHERE ' . $db->quoteName('id') . ' = ' . (int) $linkId . ' FOR UPDATE'
            )->loadResult();

            if ($locked !== $linkId) {
                $db->transactionRollback();

                return self::FAILED;
            }

            $count = $db->createQuery()
                ->select('COUNT(*)')
                ->from($db->quoteName('#__webgclientpreview_responses'))
                ->where($db->quoteName('link_id') . ' = :id')
                ->where($db->quoteName('created') . ' > :since')
                ->bind(':id', $linkId, ParameterType::INTEGER)
                ->bind(':since', $since);

            if ((int) $db->setQuery($count)->loadResult() >= $perHour) {
                $db->transactionRollback();

                return self::TOO_MANY;
            }

            $insert = $db->createQuery()
                ->insert($db->quoteName('#__webgclientpreview_responses'))
                ->columns($db->quoteName(['link_id', 'article_id', 'status', 'comment', 'created']))
                ->values(':link, :article, :status, :comment, :now')
                ->bind(':link', $linkId, ParameterType::INTEGER)
                ->bind(':article', $articleId, ParameterType::INTEGER)
                ->bind(':status', $status)
                ->bind(':comment', $comment)
                ->bind(':now', $now);
            $db->setQuery($insert)->execute();

            if ($db->getAffectedRows() !== 1) {
                $db->transactionRollback();

                return self::FAILED;
            }

            $update = $db->createQuery()
                ->update($db->quoteName('#__webgclientpreview_links'))
                ->set($db->quoteName('approval_status') . ' = :status')
                ->set($db->quoteName('approval_comment') . ' = :comment')
                ->set($db->quoteName('approval_at') . ' = :now')
                ->where($db->quoteName('id') . ' = :id')
                ->bind(':status', $status)
                ->bind(':comment', $comment)
                ->bind(':now', $now)
                ->bind(':id', $linkId, ParameterType::INTEGER);
            $db->setQuery($update)->execute();

            // Hard ceiling of the history of one link: the oldest answers beyond HISTORY_MAX are deleted.
            $keep = $db->createQuery()
                ->select($db->quoteName('id'))
                ->from($db->quoteName('#__webgclientpreview_responses'))
                ->where($db->quoteName('link_id') . ' = :id')
                ->order($db->quoteName('id') . ' DESC')
                ->bind(':id', $linkId, ParameterType::INTEGER);
            $keepIds = $db->setQuery($keep, 0, self::HISTORY_MAX)->loadColumn();

            if (\count($keepIds) >= self::HISTORY_MAX) {
                $oldest = (int) min($keepIds);
                $cut    = $db->createQuery()
                    ->delete($db->quoteName('#__webgclientpreview_responses'))
                    ->where($db->quoteName('link_id') . ' = :id')
                    ->where($db->quoteName('id') . ' < :oldest')
                    ->bind(':id', $linkId, ParameterType::INTEGER)
                    ->bind(':oldest', $oldest, ParameterType::INTEGER);
                $db->setQuery($cut)->execute();
            }

            $db->transactionCommit();

            return self::RECORDED;
        } catch (\Throwable $e) {
            try {
                $db->transactionRollback();
            } catch (\Throwable $ignored) {
                // nothing more to undo
            }

            return self::FAILED;
        }
    }

    /** Every answer of the given links, newest first, grouped by link id. */
    public function history(array $linkIds): array
    {
        $linkIds = array_values(array_filter(array_map('intval', $linkIds)));

        if (!$linkIds) {
            return [];
        }

        $query = $this->db->createQuery()
            ->select($this->db->quoteName(['link_id', 'status', 'comment', 'created']))
            ->from($this->db->quoteName('#__webgclientpreview_responses'))
            ->whereIn($this->db->quoteName('link_id'), $linkIds)
            ->order($this->db->quoteName('id') . ' DESC');
        $out = [];

        foreach ($this->db->setQuery($query)->loadObjectList() ?: [] as $row) {
            $out[(int) $row->link_id][] = $row;
        }

        return $out;
    }

    /**
     * What the screens show about the answers of one link, from its history (newest first): how many answers, the last one, and the
     * last "changes requested" that has a reason (which stays visible after the customer approves).
     *
     * @return array{count:int, last:?object, lastChanges:?object}
     */
    public static function describe(array $rows): array
    {
        $lastChanges = null;

        foreach ($rows as $row) {
            if ($row->status === self::CHANGES && trim((string) $row->comment) !== '') {
                $lastChanges = $row;
                break;
            }
        }

        return ['count' => \count($rows), 'last' => $rows[0] ?? null, 'lastChanges' => $lastChanges];
    }

    /**
     * One query for a whole page of the article list: per article, how many active links and what the customers answered.
     * @return array<int, array{active:int, approved:int, changes:int}>
     */
    public function summaryFor(array $articleIds): array
    {
        $articleIds = array_values(array_unique(array_filter(array_map('intval', $articleIds))));

        if (!$articleIds) {
            return [];
        }

        $now   = Factory::getDate()->toSql();
        $query = $this->db->createQuery()
            ->select(
                [
                    $this->db->quoteName('article_id'),
                    'COUNT(*) AS ' . $this->db->quoteName('active'),
                    'SUM(' . $this->db->quoteName('approval_status') . ' = ' . $this->db->quote(self::APPROVED) . ') AS ' . $this->db->quoteName('approved'),
                    'SUM(' . $this->db->quoteName('approval_status') . ' = ' . $this->db->quote(self::CHANGES) . ') AS ' . $this->db->quoteName('changes'),
                ]
            )
            ->from($this->db->quoteName('#__webgclientpreview_links'))
            ->whereIn($this->db->quoteName('article_id'), $articleIds)
            ->where($this->db->quoteName('expires') . ' > :now')
            ->where($this->db->quoteName('state') . ' = ' . $this->db->quote(LinkStore::ACTIVE))
            ->group($this->db->quoteName('article_id'))
            ->bind(':now', $now);
        $out = [];

        foreach ($this->db->setQuery($query)->loadObjectList() ?: [] as $row) {
            $out[(int) $row->article_id] = ['active' => (int) $row->active, 'approved' => (int) $row->approved, 'changes' => (int) $row->changes];
        }

        return $out;
    }
}
