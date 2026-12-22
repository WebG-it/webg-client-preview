<?php

/**
 * @package     com_webganteprima
 * @copyright   (C) 2026 Marco Galassi / WebG
 * @license     GNU General Public License version 2 or later
 */

namespace WebG\Component\Webganteprima\Administrator\Controller;

\defined('_JEXEC') or die;

use Joomla\CMS\Access\Exception\NotAllowed;
use Joomla\CMS\Factory;
use Joomla\CMS\Language\Text;
use Joomla\CMS\MVC\Controller\BaseController;
use Joomla\CMS\Router\Route;
use Joomla\Database\DatabaseInterface;
use WebG\Component\Webganteprima\Administrator\Service\Access;
use WebG\Component\Webganteprima\Administrator\Service\LinkHelper;
use WebG\Component\Webganteprima\Administrator\Service\LinkStore;

/** Create and revoke the preview links of ONE article. Every task: POST, form token, edit right on the article. */
class LinkController extends BaseController
{
    /** Common gate. Returns [article id, access service, store]. */
    private function gate(): array
    {
        if ($this->app->getInput()->getMethod() !== 'POST') {
            throw new NotAllowed(Text::_('JERROR_ALERTNOAUTHOR'), 403);
        }

        $this->checkToken('post');

        $db        = Factory::getContainer()->get(DatabaseInterface::class);
        $access    = new Access($db);
        $articleId = $this->app->getInput()->post->getInt('article_id', 0);

        if (!$access->canEditArticle($this->app->getIdentity(), $articleId)) {
            throw new NotAllowed(Text::_('JERROR_ALERTNOAUTHOR'), 403);
        }

        return [$articleId, $access, new LinkStore($db)];
    }

    private function back(int $articleId): void
    {
        $this->setRedirect(
            Route::_('index.php?option=com_webganteprima&view=link&tmpl=component&article_id=' . $articleId, false)
        );
    }

    public function generate(): void
    {
        [$articleId, $access, $store] = $this->gate();

        $article = $access->getArticle($articleId);

        if ($article === null || Access::isPubliclyVisible($article)) {
            $this->setMessage(Text::_('COM_WEBGANTEPRIMA_ERROR_ALREADY_VISIBLE'), 'warning');
            $this->back($articleId);

            return;
        }

        $limits = Access::durations();
        $days   = $this->app->getInput()->post->getInt('days', $limits['default']);
        $days   = max(1, min($limits['max'], $days));
        $label  = $this->app->getInput()->post->getString('label', '');

        $token = $store->create($articleId, $days, (int) $this->app->getIdentity()->id, $label);

        if ($token === null) {
            $this->setMessage(Text::sprintf('COM_WEBGANTEPRIMA_ERROR_TOO_MANY', LinkStore::MAX_ACTIVE_PER_ARTICLE), 'warning');
            $this->back($articleId);

            return;
        }

        // Shown once on the next screen, from the server-side session state, never in the URL.
        $this->app->setUserState('com_webganteprima.newlink.' . $articleId, [
            'url'  => LinkHelper::build($article, $token),
            'days' => $days,
        ]);
        $this->setMessage(Text::_('COM_WEBGANTEPRIMA_LINK_CREATED'));
        $this->back($articleId);
    }

    public function revoke(): void
    {
        [$articleId, , $store] = $this->gate();

        $linkId = $this->app->getInput()->post->getInt('link_id', 0);

        if ($linkId > 0 && $store->revoke($linkId, $articleId)) {
            $this->setMessage(Text::_('COM_WEBGANTEPRIMA_LINK_REVOKED'));
        } else {
            $this->setMessage(Text::_('COM_WEBGANTEPRIMA_LINK_NOT_FOUND'), 'warning');
        }

        $this->back($articleId);
    }

    /** Overview screen: revoke any link (needs core.manage, enforced by the dispatcher on view=links). */
    public function revokeFromOverview(): void
    {
        if ($this->app->getInput()->getMethod() !== 'POST') {
            throw new NotAllowed(Text::_('JERROR_ALERTNOAUTHOR'), 403);
        }

        $this->checkToken('post');

        if (!$this->app->getIdentity()->authorise('core.manage', 'com_webganteprima')) {
            throw new NotAllowed(Text::_('JERROR_ALERTNOAUTHOR'), 403);
        }

        $db     = Factory::getContainer()->get(DatabaseInterface::class);
        $store  = new LinkStore($db);
        $linkId = $this->app->getInput()->post->getInt('link_id', 0);
        $artId  = $this->app->getInput()->post->getInt('article_id', 0);

        if ($linkId > 0 && $artId > 0 && $store->revoke($linkId, $artId)) {
            $this->setMessage(Text::_('COM_WEBGANTEPRIMA_LINK_REVOKED'));
        }

        $this->setRedirect(Route::_('index.php?option=com_webganteprima&view=links', false));
    }
}
