<?php

/**
 * @package     com_webgclientpreview
 * @copyright   (C) 2026 Marco Galassi / WebG
 * @license     GNU General Public License version 2 or later
 *
 * Lines in Users > User Actions Log (com_actionlogs), the way the core extensions write them. A line is written only when the
 * core log is on for this extension (com_actionlogs enabled and com_webgclientpreview in its "Events To Log" option): switching
 * it off in the options of the User Actions Log switches these lines off too.
 *
 * Never in a line: the token, the link, the key, the text of a customer comment or any data of the customer.
 * A failure here never stops the action that is being logged.
 */

namespace WebG\Component\Webgclientpreview\Administrator\Service;

\defined('_JEXEC') or die;

use Joomla\CMS\Component\ComponentHelper;
use Joomla\CMS\Factory;
use Joomla\CMS\User\User;
use Joomla\Database\DatabaseInterface;
use Joomla\Utilities\IpHelper;

final class ActionLog
{
    public const EXTENSION = 'com_webgclientpreview';
    public const CONTEXT   = 'com_webgclientpreview.link';

    /** True when the core log is on for this extension. */
    public static function enabled(): bool
    {
        try {
            if (!ComponentHelper::isEnabled('com_actionlogs')) {
                return false;
            }

            $list = (array) ComponentHelper::getParams('com_actionlogs')->get('loggable_extensions', []);

            return \in_array(self::EXTENSION, $list, true);
        } catch (\Throwable $e) {
            return false;
        }
    }

    /**
     * A line with no author: the customer of a preview link or the scheduled task. ActionlogModel::addLog() with user 0 takes the
     * user of the request (an administrator answering from a preview he opened himself, or whose visit started the task, would be
     * written as the author), so the row is written here with user_id 0, with the same fields and the same IP rule as the core.
     */
    private static function addAnonymous(array $message, string $key): void
    {
        $params = ComponentHelper::getParams('com_actionlogs');
        $ip     = 'COM_ACTIONLOGS_DISABLED';

        if ($params->get('ip_logging', 0)) {
            $ip = IpHelper::getIp();

            if (!filter_var($ip, FILTER_VALIDATE_IP)) {
                $ip = 'COM_ACTIONLOGS_IP_INVALID';
            }
        }

        $row = (object) [
            'message_language_key' => $key,
            'message'              => json_encode($message),
            'log_date'             => (string) Factory::getDate(),
            'extension'            => self::CONTEXT,
            'user_id'              => 0,
            'item_id'              => isset($message['id']) ? (int) $message['id'] : 0,
            'ip_address'           => $ip,
        ];

        Factory::getContainer()->get(DatabaseInterface::class)->insertObject('#__action_logs', $row);
    }

    /**
     * One line. $key is the language key of the message (COM_WEBGCLIENTPREVIEW_LOG_*), $data its placeholders; $user the person who
     * acted, null for the customer of a preview link or for the scheduled task (logged as a guest, user id 0).
     */
    public static function add(string $key, array $data, ?User $user = null, int $articleId = 0): void
    {
        if (!self::enabled()) {
            return;
        }

        try {
            $message = ['action' => strtolower(substr($key, \strlen('COM_WEBGCLIENTPREVIEW_LOG_'))), 'type' => 'COM_WEBGCLIENTPREVIEW_LOG_TYPE_LINK'];

            if ($user !== null && (int) $user->id > 0) {
                $message['userid']      = (int) $user->id;
                $message['username']    = (string) $user->username;
                $message['accountlink'] = 'index.php?option=com_users&task=user.edit&id=' . (int) $user->id;
            }

            if ($articleId > 0) {
                $message['id']       = $articleId;
                $message['itemlink'] = 'index.php?option=com_content&task=article.edit&id=' . $articleId;
            }

            foreach ($data as $name => $value) {
                $message[$name] = \is_scalar($value) ? (string) $value : '';
            }

            if ($user === null || (int) $user->id < 1) {
                self::addAnonymous($message, $key);

                return;
            }

            $model = Factory::getApplication()->bootComponent('com_actionlogs')->getMVCFactory()
                ->createModel('Actionlog', 'Administrator', ['ignore_request' => true]);

            if ($model !== null) {
                $model->addLog([$message], $key, self::CONTEXT, (int) $user->id);
            }
        } catch (\Throwable $e) {
            // The log is a record: the action itself has already been done and must not fail because of it.
        }
    }
}
