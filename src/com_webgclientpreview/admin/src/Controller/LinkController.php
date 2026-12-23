<?php

/**
 * @package     com_webgclientpreview
 * @copyright   (C) 2026 Marco Galassi / WebG
 * @license     GNU General Public License version 2 or later
 */

namespace WebG\Component\Webgclientpreview\Administrator\Controller;

\defined('_JEXEC') or die;

use Joomla\CMS\Access\Exception\NotAllowed;
use Joomla\CMS\Factory;
use Joomla\CMS\Language\Text;
use Joomla\CMS\MVC\Controller\BaseController;
use Joomla\CMS\Router\Route;
use Joomla\CMS\Session\Session;
use Joomla\Database\DatabaseInterface;
use WebG\Component\Webgclientpreview\Administrator\Service\Access;
use WebG\Component\Webgclientpreview\Administrator\Service\ActionLog;
use WebG\Component\Webgclientpreview\Administrator\Service\LinkHelper;
use WebG\Component\Webgclientpreview\Administrator\Service\LinkStore;
use WebG\Component\Webgclientpreview\Administrator\Service\TokenVault;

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
            Route::_('index.php?option=com_webgclientpreview&view=link&tmpl=component&article_id=' . $articleId, false)
        );
    }

    public function generate(): void
    {
        [$articleId, $access, $store] = $this->gate();

        $article = $access->getArticle($articleId);

        if ($article === null || !Access::canPreview($article)) {
            $this->setMessage(Text::_('COM_WEBGCLIENTPREVIEW_ERROR_ALREADY_VISIBLE'), 'warning');
            $this->back($articleId);

            return;
        }

        $limits = Access::durations();
        $days   = $this->app->getInput()->post->getInt('days', $limits['default']);
        $days   = max(1, min($limits['max'], $days));
        $label  = $this->app->getInput()->post->getString('label', '');

        $token = $store->create($articleId, $days, (int) $this->app->getIdentity()->id, $label, (string) $article->title, (string) $this->app->getIdentity()->name);

        if ($token === null) {
            $this->setMessage(Text::sprintf('COM_WEBGCLIENTPREVIEW_ERROR_TOO_MANY', LinkStore::MAX_ACTIVE_PER_ARTICLE), 'warning');
            $this->back($articleId);

            return;
        }

        // Shown once on the next screen, from the server-side session state, never in the URL.
        $this->app->setUserState('com_webgclientpreview.newlink.' . $articleId, [
            'url'  => LinkHelper::build($article, $token),
            'days' => $days,
        ]);
        ActionLog::add('COM_WEBGCLIENTPREVIEW_LOG_GENERATED', ['title' => (string) $article->title, 'days' => $days], $this->app->getIdentity(), $articleId);
        $this->setMessage(Text::_('COM_WEBGCLIENTPREVIEW_LINK_CREATED'));
        $this->back($articleId);
    }

    public function revoke(): void
    {
        [$articleId, $access, $store] = $this->gate();

        $linkId = $this->app->getInput()->post->getInt('link_id', 0);

        if ($linkId > 0 && $store->revoke($linkId, $articleId)) {
            $this->logArticle('COM_WEBGCLIENTPREVIEW_LOG_REVOKED', $access, $articleId);
            $this->setMessage(Text::_('COM_WEBGCLIENTPREVIEW_LINK_REVOKED'));
        } else {
            $this->setMessage(Text::_('COM_WEBGCLIENTPREVIEW_LINK_NOT_FOUND'), 'warning');
        }

        $this->back($articleId);
    }

    /** "Recover a link already sent": paste the URL (or the token) of a link made before copies were kept. */
    public function recover(): void
    {
        [$articleId, $access, $store] = $this->gate();

        $pasted = (string) $this->app->getInput()->post->get('pasted', '', 'raw');

        if (\strlen($pasted) <= 4096 && $store->recover($articleId, $pasted)) {
            $this->logArticle('COM_WEBGCLIENTPREVIEW_LOG_RECOVERED', $access, $articleId);
            $this->setMessage(Text::_('COM_WEBGCLIENTPREVIEW_RECOVER_OK'));
        } else {
            // One answer for every failure: not a link, wrong article, expired, revoked, no key.
            $this->setMessage(Text::_('COM_WEBGCLIENTPREVIEW_RECOVER_FAILED'), 'warning');
        }

        $this->back($articleId);
    }

    /**
     * "Copy link" in the list: the plain link, only to a backend user who may edit THAT article, by POST with the form
     * token, for the pair (link, article). JSON answer; the link is never written in the HTML of the list.
     */
    public function reveal(): void
    {
        $fail = function (int $code, string $key): void {
            $this->json($code, ['error' => Text::_($key)]);
        };

        $input = $this->app->getInput();

        if ($input->getMethod() !== 'POST' || !Session::checkToken('post')) {
            $fail(403, 'JINVALID_TOKEN_NOTICE');

            return;
        }

        $db        = Factory::getContainer()->get(DatabaseInterface::class);
        $access    = new Access($db);
        $articleId = $input->post->getInt('article_id', 0);
        $linkId    = $input->post->getInt('link_id', 0);

        if (!$access->canEditArticle($this->app->getIdentity(), $articleId)) {
            $fail(403, 'JERROR_ALERTNOAUTHOR');

            return;
        }

        $row = (new LinkStore($db))->getEncrypted($linkId, $articleId);

        if ($row === null) {
            $fail(404, 'COM_WEBGCLIENTPREVIEW_REVEAL_NOT_FOUND');

            return;
        }

        $token   = TokenVault::decrypt($articleId, $row->token_enc, $row->token_hash);
        $article = $access->getArticle($articleId);

        if ($token === null || $article === null) {
            $fail(410, 'COM_WEBGCLIENTPREVIEW_REVEAL_FAILED');

            return;
        }

        ActionLog::add('COM_WEBGCLIENTPREVIEW_LOG_COPIED', ['title' => (string) $article->title], $this->app->getIdentity(), $articleId);
        $this->json(200, ['url' => LinkHelper::build($article, $token)]);
    }

    /** A line of the User Actions Log about a link of this article (title only: never the token or the link). */
    private function logArticle(string $key, Access $access, int $articleId): void
    {
        $article = $access->getArticle($articleId);
        ActionLog::add($key, ['title' => $article !== null ? (string) $article->title : ('#' . $articleId)], $this->app->getIdentity(), $articleId);
    }

    private function json(int $code, array $data): void
    {
        $this->app->setHeader('status', (string) $code, true);
        $this->app->setHeader('Content-Type', 'application/json; charset=utf-8', true);
        $this->app->setHeader('Cache-Control', 'no-store, no-cache, private', true);
        $this->app->sendHeaders();
        echo json_encode($data, JSON_UNESCAPED_SLASHES);
        $this->app->close();
    }

    /** Overview screen: revoke any link (needs core.manage, enforced by the dispatcher on view=links). */
    public function revokeFromOverview(): void
    {
        if ($this->app->getInput()->getMethod() !== 'POST') {
            throw new NotAllowed(Text::_('JERROR_ALERTNOAUTHOR'), 403);
        }

        $this->checkToken('post');

        if (!$this->app->getIdentity()->authorise('core.manage', 'com_webgclientpreview')) {
            throw new NotAllowed(Text::_('JERROR_ALERTNOAUTHOR'), 403);
        }

        $db     = Factory::getContainer()->get(DatabaseInterface::class);
        $store  = new LinkStore($db);
        // The ids come with the button of the row (query string of its formaction) or in the body of the form.
        $linkId = $this->app->getInput()->getInt('link_id', 0);
        $artId  = $this->app->getInput()->getInt('article_id', 0);

        if ($linkId > 0 && $artId > 0 && $store->revoke($linkId, $artId)) {
            $this->logArticle('COM_WEBGCLIENTPREVIEW_LOG_REVOKED', new Access($db), $artId);
            $this->setMessage(Text::_('COM_WEBGCLIENTPREVIEW_LINK_REVOKED'));
        }

        $this->setRedirect(Route::_('index.php?option=com_webgclientpreview&view=links', false));
    }
}
