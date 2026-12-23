<?php

/**
 * @package     com_webgclientpreview
 * @copyright   (C) 2026 Marco Galassi / WebG
 * @license     GNU General Public License version 2 or later
 */

namespace WebG\Component\Webgclientpreview\Administrator\View\Links;

\defined('_JEXEC') or die;

use Joomla\CMS\Access\Exception\NotAllowed;
use Joomla\CMS\Factory;
use Joomla\CMS\Language\Text;
use Joomla\CMS\MVC\View\HtmlView as BaseHtmlView;
use Joomla\CMS\Toolbar\ToolbarHelper;
use Joomla\Database\DatabaseInterface;
use WebG\Component\Webgclientpreview\Administrator\Service\Access;
use WebG\Component\Webgclientpreview\Administrator\Service\LinkStore;

/** History of every preview link, with the answers of the customers (core.manage). */
class HtmlView extends BaseHtmlView
{
    public array $items = [];
    public array $limits = [];
    public int $historyMonths = LinkStore::HISTORY_MONTHS;
    public $pagination;
    public $state;
    public $filterForm;
    public array $activeFilters = [];

    public function display($tpl = null): void
    {
        $user = Factory::getApplication()->getIdentity();

        // The overview shows every article's links: core.manage, whatever way the view was reached.
        if (!$user->authorise('core.manage', 'com_webgclientpreview')) {
            throw new NotAllowed(Text::_('JERROR_ALERTNOAUTHOR'), 403);
        }

        // Links whose date has passed end here, for good (the token is destroyed, the answers stay); the history older than the
        // months of the options goes. The scheduled task does the same; this keeps a site without the task clean.
        $store = new LinkStore(Factory::getContainer()->get(DatabaseInterface::class));
        $store->purgeHistory();

        $model = $this->getModel();

        $this->items         = $model->getItems();
        $this->pagination    = $model->getPagination();
        $this->state         = $model->getState();
        $this->filterForm    = $model->getFilterForm();
        $this->activeFilters = $model->getActiveFilters();
        $this->limits        = Access::durations();
        $this->historyMonths = LinkStore::historyMonths();

        ToolbarHelper::title(Text::_('COM_WEBGCLIENTPREVIEW_OVERVIEW_TITLE'), 'eye');

        if ($user->authorise('core.admin', 'com_webgclientpreview') || $user->authorise('core.options', 'com_webgclientpreview')) {
            ToolbarHelper::preferences('com_webgclientpreview');
        }

        parent::display($tpl);
    }
}
