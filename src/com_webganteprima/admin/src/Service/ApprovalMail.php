<?php

/**
 * @package     com_webganteprima
 * @copyright   (C) 2026 Marco Galassi / WebG
 * @license     GNU General Public License version 2 or later
 *
 * The mail that tells who made the link what the customer answered. Plain text only; nothing typed by the customer
 * reaches a header (the subject carries the article title only, with line breaks removed).
 */

namespace WebG\Component\Webganteprima\Administrator\Service;

\defined('_JEXEC') or die;

use Joomla\CMS\Factory;
use Joomla\CMS\Language\Text;
use Joomla\CMS\Log\Log;
use Joomla\CMS\Mail\MailerFactoryInterface;
use Joomla\Database\DatabaseInterface;
use Joomla\Database\ParameterType;

final class ApprovalMail
{
    /** One line, no control characters (so no header injection through the title), bounded. */
    public static function oneLine(string $text, int $max = 150): string
    {
        $text = preg_replace('/[\p{C}\s]+/u', ' ', strip_tags($text)) ?? '';

        return mb_substr(trim($text), 0, $max);
    }

    /** @return array{subject:string, body:string} */
    public static function compose(string $articleTitle, string $status, string $comment, string $editUrl, string $when): array
    {
        $title  = self::oneLine($articleTitle);
        $label  = Text::_($status === ApprovalStore::APPROVED ? 'COM_WEBGANTEPRIMA_STATUS_APPROVED' : 'COM_WEBGANTEPRIMA_STATUS_CHANGES');
        $body   = Text::sprintf('COM_WEBGANTEPRIMA_MAIL_INTRO', $title) . "\n\n"
            . Text::_('COM_WEBGANTEPRIMA_MAIL_ANSWER') . ': ' . $label . "\n"
            . Text::_('COM_WEBGANTEPRIMA_MAIL_WHEN') . ': ' . self::oneLine($when) . "\n";

        if ($comment !== '') {
            $body .= "\n" . Text::_('COM_WEBGANTEPRIMA_MAIL_COMMENT') . ":\n" . ApprovalStore::cleanComment($comment) . "\n";
        }

        $body .= "\n" . Text::_('COM_WEBGANTEPRIMA_MAIL_OPEN') . ":\n" . $editUrl . "\n";

        return ['subject' => Text::sprintf('COM_WEBGANTEPRIMA_MAIL_SUBJECT', $label, $title), 'body' => $body];
    }

    /** The people to tell: whoever made the link, plus the extra addresses of the options. Valid addresses only. */
    public static function recipients(DatabaseInterface $db, int $creatorId, array $extra): array
    {
        $list = [];

        if ($creatorId > 0) {
            $query = $db->createQuery()
                ->select($db->quoteName('email'))
                ->from($db->quoteName('#__users'))
                ->where($db->quoteName('id') . ' = :id')
                ->where($db->quoteName('block') . ' = 0')
                ->bind(':id', $creatorId, ParameterType::INTEGER);
            $mail = (string) $db->setQuery($query)->loadResult();

            if ($mail !== '') {
                $list[] = $mail;
            }
        }

        foreach (array_merge($list, $extra) as $mail) {
            $mail = trim((string) $mail);

            if ($mail !== '' && !preg_match('/[\r\n]/', $mail) && filter_var($mail, FILTER_VALIDATE_EMAIL)) {
                $out[strtolower($mail)] = $mail;
            }
        }

        return array_values($out ?? []);
    }

    /** Send; never throws and never blocks the answer of the customer. */
    public static function send(array $recipients, string $subject, string $body): bool
    {
        if (!$recipients) {
            return false;
        }

        try {
            $mailer = Factory::getContainer()->get(MailerFactoryInterface::class)->createMailer();
            $mailer->Timeout = 10;   // seconds: a slow mail server must not hold anything for long
            $mailer->isHtml(false);
            $mailer->setSubject($subject);
            $mailer->setBody($body);

            foreach ($recipients as $to) {
                $mailer->addRecipient($to);
            }

            if ($mailer->Send() === true) {
                return true;
            }

            self::log(Text::sprintf('COM_WEBGANTEPRIMA_LOG_MAIL_FAILED', self::oneLine((string) ($mailer->ErrorInfo ?? ''), 200)));

            return false;
        } catch (\Throwable $e) {
            self::log(Text::sprintf('COM_WEBGANTEPRIMA_LOG_MAIL_FAILED', self::oneLine($e->getMessage(), 200)));

            return false;
        }
    }

    /** Write to the log of the component (administrator/logs/com_webganteprima.php), never anything typed by the customer. */
    private static function log(string $message): void
    {
        static $registered = false;

        try {
            if (!$registered) {
                Log::addLogger(['text_file' => 'com_webganteprima.php'], Log::ALL, ['com_webganteprima']);
                $registered = true;
            }

            Log::add($message, Log::WARNING, 'com_webganteprima');
        } catch (\Throwable $e) {
            // a log that cannot be written must never get in the way
        }
    }
}
