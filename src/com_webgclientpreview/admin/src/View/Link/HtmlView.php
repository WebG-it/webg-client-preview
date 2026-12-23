<?php

/**
 * @package     com_webgclientpreview
 * @copyright   (C) 2026 Marco Galassi / WebG
 * @license     GNU General Public License version 2 or later
 */

namespace WebG\Component\Webgclientpreview\Administrator\View\Link;

\defined('_JEXEC') or die;

use Joomla\CMS\Access\Access as JoomlaAccess;
use Joomla\CMS\Access\Exception\NotAllowed;
use Joomla\CMS\Factory;
use Joomla\CMS\Language\Text;
use Joomla\CMS\MVC\View\HtmlView as BaseHtmlView;
use Joomla\Database\DatabaseInterface;
use WebG\Component\Webgclientpreview\Administrator\Service\Access;
use WebG\Component\Webgclientpreview\Administrator\Service\ApprovalStore;
use WebG\Component\Webgclientpreview\Administrator\Service\LinkStore;
use WebG\Component\Webgclientpreview\Administrator\Service\TokenVault;

/** The window opened from the article toolbar. */
class HtmlView extends BaseHtmlView
{
    public ?object $article = null;
    public array $links = [];
    public array $limits = [];
    public bool $canPreview = false;
    public bool $trashed = false;
    public bool $publicAccess = true;
    public bool $categoryPublished = true;
    public ?array $newLink = null;
    public bool $keyAvailable = false;
    public bool $approvalEnabled = false;
    public array $history = [];
    public bool $canOverview = false;

    public function display($tpl = null): void
    {
        $app       = Factory::getApplication();
        $db        = Factory::getContainer()->get(DatabaseInterface::class);
        $access    = new Access($db);
        $articleId = $app->getInput()->getInt('article_id', 0);

        if (!$access->canEditArticle($app->getIdentity(), $articleId)) {
            throw new NotAllowed(Text::_('JERROR_ALERTNOAUTHOR'), 403);
        }

        $this->article           = $access->getArticle($articleId);
        $this->canPreview        = Access::canPreview($this->article);
        $this->trashed           = (int) $this->article->state === -2;
        $this->limits            = Access::durations();
        $this->links             = (new LinkStore($db))->listForArticle($articleId);
        $this->publicAccess      = \in_array((int) $this->article->access, JoomlaAccess::getAuthorisedViewLevels(0), true);
        $this->categoryPublished = (int) $this->article->cat_published > 0;

        $this->keyAvailable = TokenVault::available();
        $this->canOverview  = $app->getIdentity()->authorise('core.manage', 'com_webgclientpreview');

        $answers               = new ApprovalStore($db);
        $this->approvalEnabled = ApprovalStore::options()['enabled'];
        $this->history         = $answers->history(array_map(static fn ($l) => (int) $l->id, $this->links));

        $key           = 'com_webgclientpreview.newlink.' . $articleId;
        $this->newLink = $app->getUserState($key) ?: null;
        $app->setUserState($key, null);

        // The words of the copy buttons for media/com_webgclientpreview/js/copy.js (Joomla.Text._)
        Text::script('COM_WEBGCLIENTPREVIEW_COPIED');
        Text::script('COM_WEBGCLIENTPREVIEW_COPY_MANUAL');
        Text::script('COM_WEBGCLIENTPREVIEW_COPY_AGAIN_ERROR');

        // media/com_webgclientpreview/js/copy.js, registered in media/com_webgclientpreview/joomla.asset.json
        $this->getDocument()->getWebAssetManager()->useScript('com_webgclientpreview.copy');

        parent::display($tpl);
    }
}
