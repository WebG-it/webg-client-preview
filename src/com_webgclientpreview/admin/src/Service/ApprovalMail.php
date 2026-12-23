<?php

/**
 * @package     com_webgclientpreview
 * @copyright   (C) 2026 Marco Galassi / WebG
 * @license     GNU General Public License version 2 or later
 *
 * The mail that tells who made the link what the customer answered. Plain text only; nothing typed by the customer
 * reaches a header (the subject carries the article title only, with line breaks removed).
 */

namespace WebG\Component\Webgclientpreview\Administrator\Service;

\defined('_JEXEC') or die;

use Joomla\CMS\Factory;
use Joomla\CMS\Language\Text;
use Joomla\CMS\Log\Log;
use Joomla\CMS\Mail\MailerFactoryInterface;
use Joomla\Database\DatabaseInterface;
use Joomla\Database\ParameterType;

final class ApprovalMail
{
    /**
     * Address of the article in the administration for the mail. NEVER built from the Host header of the request (a forged Host
     * would put an address of the attacker in a mail to the administrators): it comes from live_site of the Joomla configuration, or
     * is empty.
     */
    public static function adminUrl(int $articleId): ?string
    {
        $live = trim((string) Factory::getApplication()->get('live_site', ''));

        if ($live === '' || !preg_match('#^https?://[A-Za-z0-9.-]+(:\d+)?(/[A-Za-z0-9._~/-]*)?$#D', $live)) {
            return null;
        }

        return rtrim($live, '/') . '/administrator/index.php?option=com_content&task=article.edit&id=' . $articleId;
    }

    /** The domain to put in Message-ID: the one of the sender, and only when the mailer is not SMTP; null means "leave it as it is". */
    public static function messageIdHost(string $mailerType, string $fromAddress): ?string
    {
        if (strtolower($mailerType) === 'smtp') {
            return null;
        }

        $domain = substr((string) strrchr($fromAddress, '@'), 1);

        return ($domain !== '' && preg_match('/^[A-Za-z0-9.-]+$/D', $domain)) ? $domain : null;
    }

    /** A path and query that is safe to send back as Location: one leading slash, no backslash, no control character; otherwise "/". */
    public static function safeRelative(string $self): string
    {
        $ok = $self !== '' && $self[0] === '/' && !str_starts_with($self, '//') && !preg_match('/[\\\\[:cntrl:]]/', $self);

        return $ok ? $self : '/';
    }

    /** One line, no control characters (so no header injection through the title), bounded. */
    public static function oneLine(string $text, int $max = 150): string
    {
        $text = preg_replace('/[\p{C}\s]+/u', ' ', strip_tags($text)) ?? '';

        return mb_substr(trim($text), 0, $max);
    }

    /** @return array{subject:string, body:string} */
    public static function compose(string $articleTitle, string $status, string $comment, ?string $editUrl, string $when, int $articleId = 0): array
    {
        $title  = self::oneLine($articleTitle);
        $label  = Text::_($status === ApprovalStore::APPROVED ? 'COM_WEBGCLIENTPREVIEW_STATUS_APPROVED' : 'COM_WEBGCLIENTPREVIEW_STATUS_CHANGES');
        $body   = Text::sprintf('COM_WEBGCLIENTPREVIEW_MAIL_INTRO', $title) . "\n\n"
            . Text::_('COM_WEBGCLIENTPREVIEW_MAIL_ANSWER') . ': ' . $label . "\n"
            . Text::_('COM_WEBGCLIENTPREVIEW_MAIL_WHEN') . ': ' . self::oneLine($when) . "\n";

        if ($comment !== '') {
            $body .= "\n" . Text::_('COM_WEBGCLIENTPREVIEW_MAIL_COMMENT') . ":\n" . ApprovalStore::cleanComment($comment) . "\n";
        }

        if ($editUrl !== null && $editUrl !== '') {
            $body .= "\n" . Text::_('COM_WEBGCLIENTPREVIEW_MAIL_OPEN') . ":\n" . $editUrl . "\n";
        } else {
            // No address we can trust (see adminUrl): the title and the number are enough to find the article.
            $body .= "\n" . Text::sprintf('COM_WEBGCLIENTPREVIEW_MAIL_NO_URL', $articleId) . "\n";
        }

        return ['subject' => Text::sprintf('COM_WEBGCLIENTPREVIEW_MAIL_SUBJECT', $label, $title), 'body' => $body];
    }

    /**
     * The people to tell, worked out at every send (so it follows the administrators of the site as they change):
     *  - the active (not blocked) users who are Super Users (group with core.admin) and have "Receive system emails" (sendEmail = 1),
     *    the Joomla convention for administrative notices;
     *  - when nobody has it, every active Super User;
     *  - plus the extra addresses of the options.
     * Valid addresses only, once each. Whoever made the link is NOT a recipient any more.
     */
    public static function recipients(DatabaseInterface $db, array $extra): array
    {
        $out = [];

        foreach (self::adminEmails($db) as $mail) {
            $out[strtolower($mail)] = $mail;
        }

        foreach ($extra as $mail) {
            $mail = trim((string) $mail);

            if ($mail !== '' && !preg_match('/[\r\n]/', $mail) && filter_var($mail, FILTER_VALIDATE_EMAIL)) {
                $out[strtolower($mail)] = $mail;
            }
        }

        return array_values($out);
    }

    /** @return string[] */
    public static function adminEmails(DatabaseInterface $db): array
    {
        $groups = (array) $db->setQuery($db->createQuery()->select($db->quoteName('id'))->from($db->quoteName('#__usergroups')))->loadColumn();
        $ids    = [];

        foreach ($groups as $group) {
            if (\Joomla\CMS\Access\Access::checkGroup((int) $group, 'core.admin')) {
                foreach (\Joomla\CMS\Access\Access::getUsersByGroup((int) $group, false) as $userId) {
                    $ids[(int) $userId] = true;
                }
            }
        }

        if (!$ids) {
            return [];
        }

        $query = $db->createQuery()
            ->select($db->quoteName(['email', 'sendEmail']))
            ->from($db->quoteName('#__users'))
            ->whereIn($db->quoteName('id'), array_keys($ids))
            ->where($db->quoteName('block') . ' = 0');
        $rows  = $db->setQuery($query)->loadObjectList() ?: [];
        $valid = static fn (object $r): bool => $r->email !== '' && !preg_match('/[\r\n]/', (string) $r->email) && filter_var($r->email, FILTER_VALIDATE_EMAIL);
        $rows  = array_values(array_filter($rows, $valid));
        $want  = array_values(array_filter($rows, static fn (object $r): bool => (int) $r->sendEmail === 1));

        return array_map(static fn (object $r): string => (string) $r->email, $want ?: $rows);
    }

    /**
     * The headers that tell mail systems this is a machine message: no out-of-office or vacation reply, no bounce loop.
     *
     * @return array<string, string>
     */
    public static function autoHeaders(): array
    {
        return [
            'Auto-Submitted'            => 'auto-generated',
            'Precedence'                => 'bulk',
            'X-Auto-Response-Suppress'  => 'All',
        ];
    }

    /**
     * Send; never throws and never blocks the answer of the customer.
     *
     * The sender is the one of the options (both fields optional; an empty one means the sender of the site). A Reply-To is never
     * added, not even the one of the site configuration: a reply must not reach the customer's mailbox or the site's.
     *
     * @param array{from_email?:string, from_name?:string} $sender
     */
    public static function send(array $recipients, string $subject, string $body, array $sender = []): bool
    {
        if (!$recipients) {
            return false;
        }

        // One message for each person: the addresses of the administrators are never shown to each other.
        $all = true;

        foreach ($recipients as $to) {
            $all = self::sendOne((string) $to, $subject, $body, $sender) && $all;
        }

        return $all;
    }

    private static function sendOne(string $to, string $subject, string $body, array $sender): bool
    {
        @set_time_limit(30);

        try {
            $mailer = Factory::getContainer()->get(MailerFactoryInterface::class)->createMailer();
            $mailer->Timeout = 10;   // seconds: a slow mail server must not hold anything for long
            $mailer->isHtml(false);

            $fromEmail = (string) ($sender['from_email'] ?? '');
            $fromName  = (string) ($sender['from_name'] ?? '');

            if ($fromEmail !== '' || $fromName !== '') {
                $app   = Factory::getApplication();
                $email = $fromEmail !== '' ? $fromEmail : (string) $app->get('mailfrom');
                $name  = $fromName !== '' ? $fromName : (string) $app->get('fromname');

                if (ApprovalStore::validSenderEmail($email)) {
                    $mailer->setSender([$email, self::oneLine($name, 100)]);

                    // The envelope sender follows: otherwise the bounces would still go to the mailbox of the site.
                    if ($fromEmail !== '') {
                        $mailer->Sender = $email;
                    }
                }
            }

            // The domain of the Message-ID: PHPMailer takes it from SERVER_NAME, which follows the Host header of the request. It is the
            // domain of the sender instead (never with SMTP: there Hostname is also the EHLO, and it stays as Joomla has it).
            $host = self::messageIdHost((string) $mailer->Mailer, (string) $mailer->From);

            if ($host !== null) {
                $mailer->Hostname = $host;
            }

            $mailer->clearReplyTos();

            foreach (self::autoHeaders() as $header => $value) {
                $mailer->addCustomHeader($header, $value);
            }

            $mailer->setSubject($subject);
            $mailer->setBody($body);

            $mailer->addRecipient($to);

            if ($mailer->Send() === true) {
                return true;
            }

            self::log(Text::sprintf('COM_WEBGCLIENTPREVIEW_LOG_MAIL_FAILED', self::oneLine((string) ($mailer->ErrorInfo ?? ''), 200)));

            return false;
        } catch (\Throwable $e) {
            self::log(Text::sprintf('COM_WEBGCLIENTPREVIEW_LOG_MAIL_FAILED', self::oneLine($e->getMessage(), 200)));

            return false;
        }
    }

    /** Write to the log of the component (administrator/logs/com_webgclientpreview.php), never anything typed by the customer. */
    public static function log(string $message): void
    {
        static $registered = false;

        try {
            if (!$registered) {
                Log::addLogger(['text_file' => 'com_webgclientpreview.php'], Log::ALL, ['com_webgclientpreview']);
                $registered = true;
            }

            Log::add($message, Log::WARNING, 'com_webgclientpreview');
        } catch (\Throwable $e) {
            // a log that cannot be written must never get in the way
        }
    }
}
