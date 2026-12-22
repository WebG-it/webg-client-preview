<?php

/**
 * @package     com_webganteprima
 * @copyright   (C) 2026 Marco Galassi / WebG
 * @license     GNU General Public License version 2 or later
 */

namespace WebG\Component\Webganteprima\Administrator\Dispatcher;

\defined('_JEXEC') or die;

use Joomla\CMS\Access\Exception\NotAllowed;
use Joomla\CMS\Dispatcher\ComponentDispatcher;
use Joomla\CMS\Language\Text;

/**
 * The per-article window (view=link and the link.* tasks) is open to every backend user: each action
 * checks the edit right on THAT article. The overview of all links needs core.manage.
 */
class Dispatcher extends ComponentDispatcher
{
    protected function checkAccess(): void
    {
        $view = $this->app->getInput()->getCmd('view', 'links');
        $task = $this->app->getInput()->getCmd('task', '');

        if ($view === 'link' || str_starts_with($task, 'link.')) {
            if ($this->app->getIdentity()->guest) {
                throw new NotAllowed(Text::_('JERROR_ALERTNOAUTHOR'), 403);
            }

            return;
        }

        parent::checkAccess();
    }
}
