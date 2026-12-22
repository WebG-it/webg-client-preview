<?php

/**
 * @package     com_webganteprima
 * @copyright   (C) 2026 Marco Galassi / WebG
 * @license     GNU General Public License version 2 or later
 */

namespace WebG\Component\Webganteprima\Administrator\View\Links;

\defined('_JEXEC') or die;

use Joomla\CMS\Access\Exception\NotAllowed;
use Joomla\CMS\Factory;
use Joomla\CMS\Language\Text;
use Joomla\CMS\MVC\View\HtmlView as BaseHtmlView;
use Joomla\CMS\Toolbar\ToolbarHelper;
use Joomla\Database\DatabaseInterface;
use WebG\Component\Webganteprima\Administrator\Service\Access;
use WebG\Component\Webganteprima\Administrator\Service\LinkStore;

/** Overview of every active preview link (core.manage). */
class HtmlView extends BaseHtmlView
{
    public array $items = [];
    public array $limits = [];

    public function display($tpl = null): void
    {
        $user = Factory::getApplication()->getIdentity();
        $db   = Factory::getContainer()->get(DatabaseInterface::class);

        // The overview shows every article's links: core.manage, whatever way the view was reached.
        if (!$user->authorise('core.manage', 'com_webganteprima')) {
            throw new NotAllowed(Text::_('JERROR_ALERTNOAUTHOR'), 403);
        }

        $store = new LinkStore($db);
        $store->purgeExpired();

        $this->items  = $store->listAll();
        $this->limits = Access::durations();

        ToolbarHelper::title(Text::_('COM_WEBGANTEPRIMA'), 'eye');

        if ($user->authorise('core.admin', 'com_webganteprima') || $user->authorise('core.options', 'com_webganteprima')) {
            ToolbarHelper::preferences('com_webganteprima');
        }

        parent::display($tpl);
    }
}
