<?php

/**
 * @package     com_webgclientpreview
 * @copyright   (C) 2026 Marco Galassi / WebG
 * @license     GNU General Public License version 2 or later
 */

namespace WebG\Component\Webgclientpreview\Administrator\Dispatcher;

\defined('_JEXEC') or die;

use Joomla\CMS\Access\Exception\NotAllowed;
use Joomla\CMS\Dispatcher\ComponentDispatcher;
use Joomla\CMS\Language\Text;

/**
 * The per-article window (view=link, link.generate, link.revoke and link.reveal) is open to every backend user: each action
 * checks the edit right on THAT article. The overview of all links needs core.manage.
 */
class Dispatcher extends ComponentDispatcher
{
    protected function checkAccess(): void
    {
        $view = $this->app->getInput()->getCmd('view', 'links');
        $task = $this->app->getInput()->getCmd('task', '');

        // Only the window of one article and its two actions skip core.manage; everything else (the overview,
        // link.display, link.revokeFromOverview, any other task) goes through the normal check.
        $perArticle = ($view === 'link' && \in_array($task, ['', 'display'], true))
            || \in_array($task, ['link.generate', 'link.revoke', 'link.reveal', 'link.recover'], true);

        if ($perArticle) {
            if ($this->app->getIdentity()->guest) {
                throw new NotAllowed(Text::_('JERROR_ALERTNOAUTHOR'), 403);
            }

            return;
        }

        parent::checkAccess();
    }
}
