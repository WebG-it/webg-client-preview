<?php

/**
 * @package     plg_task_webganteprima
 * @copyright   (C) 2026 Marco Galassi / WebG
 * @license     GNU General Public License version 2 or later
 *
 * Task Scheduler routine: closes the expired preview links for good (token destroyed, answers kept) and deletes the history
 * older than the months of the options. (An expired link is already refused on its own.)
 */

namespace WebG\Plugin\Task\Webganteprima\Extension;

\defined('_JEXEC') or die;

use Joomla\CMS\Language\Text;
use Joomla\CMS\Plugin\CMSPlugin;
use Joomla\Component\Scheduler\Administrator\Event\ExecuteTaskEvent;
use Joomla\Component\Scheduler\Administrator\Task\Status as TaskStatus;
use Joomla\Component\Scheduler\Administrator\Traits\TaskPluginTrait;
use Joomla\Database\DatabaseAwareTrait;
use Joomla\Event\SubscriberInterface;
use WebG\Component\Webganteprima\Administrator\Service\LinkStore;

final class Webganteprima extends CMSPlugin implements SubscriberInterface
{
    use DatabaseAwareTrait;
    use TaskPluginTrait;

    public const ROUTINE = 'plg_task_webganteprima_cleanup';

    /** @var string[] */
    protected const TASKS_MAP = [
        self::ROUTINE => [
            'langConstPrefix' => 'PLG_TASK_WEBGANTEPRIMA_TASK',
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
                $this->logTask(Text::_('PLG_TASK_WEBGANTEPRIMA_LOG_NOCOMPONENT'), 'warning');

                return TaskStatus::OK;
            }

            $store  = new LinkStore($this->getDatabase());
            $months = LinkStore::historyMonths();
            $closed = $store->closeExpired();
            $purged = $store->purgeHistory($months);
            $this->logTask(Text::sprintf('PLG_TASK_WEBGANTEPRIMA_LOG_DONE', $closed, $months, $purged));

            return TaskStatus::OK;
        } catch (\Throwable $e) {
            $this->logTask(Text::sprintf('PLG_TASK_WEBGANTEPRIMA_LOG_FAILED', $e->getMessage()), 'error');

            return TaskStatus::KNOCKOUT;
        }
    }
}
