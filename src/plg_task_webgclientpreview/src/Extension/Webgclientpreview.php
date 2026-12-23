<?php

/**
 * @package     plg_task_webgclientpreview
 * @copyright   (C) 2026 Marco Galassi / WebG
 * @license     GNU General Public License version 2 or later
 *
 * Task Scheduler routine: closes the expired preview links for good (token destroyed, answers kept) and deletes the history
 * older than the months of the options. (An expired link is already refused on its own.)
 */

namespace WebG\Plugin\Task\Webgclientpreview\Extension;

\defined('_JEXEC') or die;

use Joomla\CMS\Language\Text;
use Joomla\CMS\Plugin\CMSPlugin;
use Joomla\Component\Scheduler\Administrator\Event\ExecuteTaskEvent;
use Joomla\Component\Scheduler\Administrator\Task\Status as TaskStatus;
use Joomla\Component\Scheduler\Administrator\Traits\TaskPluginTrait;
use Joomla\Database\DatabaseAwareTrait;
use Joomla\Event\SubscriberInterface;
use WebG\Component\Webgclientpreview\Administrator\Service\ActionLog;
use WebG\Component\Webgclientpreview\Administrator\Service\LinkStore;

final class Webgclientpreview extends CMSPlugin implements SubscriberInterface
{
    use DatabaseAwareTrait;
    use TaskPluginTrait;

    public const ROUTINE = 'plg_task_webgclientpreview_cleanup';

    /** @var string[] */
    protected const TASKS_MAP = [
        self::ROUTINE => [
            'langConstPrefix' => 'PLG_TASK_WEBGCLIENTPREVIEW_TASK',
            'method'          => 'cleanup',
        ],
    ];

    protected $autoloadLanguage = true;

    public static function getSubscribedEvents(): array
    {
        return [
            'onTaskOptionsList' => 'advertiseRoutines',
            'onExecuteTask'     => 'standardRoutineHandler',
        ];
    }

    protected function cleanup(ExecuteTaskEvent $event): int
    {
        try {
            if (!class_exists(LinkStore::class)) {
                $this->logTask(Text::_('PLG_TASK_WEBGCLIENTPREVIEW_LOG_NOCOMPONENT'), 'warning');

                return TaskStatus::OK;
            }

            $store  = new LinkStore($this->getDatabase());
            $months = LinkStore::historyMonths();
            $closed = $store->closeExpired();
            $purged = $store->purgeHistory($months);
            $this->logTask(Text::sprintf('PLG_TASK_WEBGCLIENTPREVIEW_LOG_DONE', $closed, $months, $purged));

            // One summary line per run in the User Actions Log, only when the run changed something.
            if ($closed + $purged > 0) {
                ActionLog::add('COM_WEBGCLIENTPREVIEW_LOG_TASK_CLEANUP', ['closed' => $closed, 'purged' => $purged, 'months' => $months]);
            }

            return TaskStatus::OK;
        } catch (\Throwable $e) {
            $this->logTask(Text::sprintf('PLG_TASK_WEBGCLIENTPREVIEW_LOG_FAILED', $e->getMessage()), 'error');

            return TaskStatus::KNOCKOUT;
        }
    }
}
