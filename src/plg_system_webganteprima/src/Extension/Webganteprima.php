<?php

/**
 * @package     plg_system_webganteprima
 * @copyright   (C) 2026 Marco Galassi / WebG
 * @license     GNU General Public License version 2 or later
 *
 * Customer preview links.
 *
 * Frontend: a request for com_content article ID that carries a valid token for THAT id, for an article that
 * is not visible to the public, is served by the normal article view (real template, real layout). Only the
 * state/date filter of the article model is lifted, for that id, in that request. The page is never cached,
 * is noindex, sends no referrer, and shows a small banner. Every other request, with a wrong, expired, revoked
 * or foreign token, is untouched and gets the standard answer (no oracle).
 *
 * Backend: a toolbar button on the article edit screen, only for an article that is not visible.
 */

namespace WebG\Plugin\System\Webganteprima\Extension;

\defined('_JEXEC') or die;

use Joomla\CMS\Component\ComponentHelper;
use Joomla\CMS\Event\Application\AfterRenderEvent;
use Joomla\CMS\Event\Application\AfterRouteEvent;
use Joomla\CMS\Event\Application\BeforeRespondEvent;
use Joomla\CMS\Event\Application\BeforeCompileHeadEvent;
use Joomla\CMS\Event\Content\BeforeDisplayEvent;
use Joomla\CMS\Event\Model\AfterChangeStateEvent;
use Joomla\CMS\Event\Model\AfterDeleteEvent;
use Joomla\CMS\Event\Model\AfterSaveEvent;
use Joomla\CMS\Event\View\DisplayEvent;
use Joomla\CMS\HTML\HTMLHelper;
use Joomla\CMS\Language\Text;
use Joomla\CMS\Plugin\CMSPlugin;
use Joomla\CMS\Router\Route;
use Joomla\CMS\Toolbar\Button\SeparatorButton;
use Joomla\Database\DatabaseAwareTrait;
use Joomla\Event\Priority;
use Joomla\Event\SubscriberInterface;
use WebG\Component\Webganteprima\Administrator\Service\Access;
use WebG\Component\Webganteprima\Administrator\Service\LinkStore;
use WebG\Plugin\System\Webganteprima\Security\PreviewUser;

final class Webganteprima extends CMSPlugin implements SubscriberInterface
{
    use DatabaseAwareTrait;

    protected $autoloadLanguage = true;

    /** Set only in the request that carries a valid token: [article row, link row]. */
    private ?array $grant = null;

    public static function getSubscribedEvents(): array
    {
        return [
            'onAfterRoute'          => 'onAfterRoute',
            'onBeforeCompileHead'   => 'onBeforeCompileHead',
            // lowest priority: our banner and the clean-up of the metadata come after every other onAfterRender handler
            'onAfterRender'         => ['onAfterRender', Priority::MIN],
            'onBeforeRespond'       => ['onBeforeRespond', Priority::MIN],
            'onBeforeDisplay'       => 'onBeforeDisplay',
            'onContentAfterDelete'  => 'onContentAfterDelete',
            'onContentAfterSave'    => 'onContentAfterSave',
            'onContentChangeState'  => 'onContentChangeState',
            // Before "Content - Page Navigation": with the right granted on this article it would list its neighbours,
            // drafts included.
            'onContentBeforeDisplay' => ['onContentBeforeDisplay', Priority::HIGH],
        ];
    }

    private function componentReady(): bool
    {
        return class_exists(LinkStore::class) && ComponentHelper::isEnabled('com_webganteprima');
    }

    /* ------------------------------------------------------------------ frontend */

    public function onAfterRoute(AfterRouteEvent $event): void
    {
        $app = $this->getApplication();

        if (!$app->isClient('site') || !$this->componentReady()) {
            return;
        }

        $input = $app->getInput();
        $token = $input->get->get(LinkStore::PARAM, '', 'raw');

        // Only a plain string of the exact token shape is considered (an array or anything else is ignored).
        if (!\is_string($token) || !LinkStore::isWellFormed($token)) {
            return;
        }

        if (
            $input->getMethod() !== 'GET'
            || $input->getCmd('option') !== 'com_content'
            || $input->getCmd('view') !== 'article'
            || $input->getCmd('task', '') !== ''
            || $input->getCmd('format', 'html') !== 'html'
        ) {
            return;
        }

        $articleId = $input->getInt('id', 0);
        $db        = $this->getDatabase();
        $store     = new LinkStore($db);
        $link      = $store->findValid($articleId, $token);

        if ($link === null) {
            return;
        }

        $article = (new Access($db))->getArticle($articleId);

        // Already visible (the token is not needed) or in the Trash: nothing is granted.
        if ($article === null || !Access::canPreview($article)) {
            return;
        }

        $this->grant = [$article, $link];

        // Only the article model's "published only" filter is lifted, for this id, in this request.
        $app->loadIdentity(PreviewUser::forArticle($app->getIdentity(), $articleId));

        // Never cached: page cache is handled by the pagecache plugin, here the conservative/progressive cache.
        $app->allowCache(false);
        $app->set('caching', 0);

        // A preview is not a visit.
        ComponentHelper::getParams('com_content')->set('record_hits', 0);

        $app->setHeader('Cache-Control', 'no-store, no-cache, private, max-age=0', true);
        $app->setHeader('Referrer-Policy', 'no-referrer', true);
        $app->setHeader('X-Robots-Tag', 'noindex, nofollow, noarchive', true);

        $store->touch((int) $link->id);
    }

    public function onBeforeCompileHead(BeforeCompileHeadEvent $event): void
    {
        if ($this->grant === null) {
            return;
        }

        $doc = $this->getApplication()->getDocument();

        $doc->setMetaData('robots', 'noindex, nofollow, noarchive');
        $doc->setMetaData('referrer', 'no-referrer');
    }

    public function onAfterRender(AfterRenderEvent $event): void
    {
        if ($this->grant === null) {
            return;
        }

        $app  = $this->getApplication();
        $body = $app->getBody();
        $pos  = strripos($body, '</body>');

        if ($pos === false) {
            return;
        }

        [, $link] = $this->grant;

        $until = HTMLHelper::_('date', $link->expires, Text::_('DATE_FORMAT_LC4'));
        $text  = Text::sprintf('PLG_SYSTEM_WEBGANTEPRIMA_BANNER', $until);
        $style = 'position:fixed;left:0;right:0;bottom:0;z-index:2147483000;margin:0;padding:6px 12px;'
            . 'background:rgba(32,32,32,.92);color:#fff;font:13px/1.4 system-ui,-apple-system,sans-serif;text-align:center;';
        $html  = '<div id="wgp-banner" role="status" style="' . $style . '">'
            . htmlspecialchars($text, ENT_QUOTES, 'UTF-8') . '</div>';

        $app->setBody(substr($body, 0, $pos) . $html . substr($body, $pos));
        $this->cleanBody();
    }

    /**
     * Last look at the page, right before the body is sent: an SEO extension may write its JSON-LD or Open Graph tags in
     * its own onAfterRender, even after ours at the lowest priority.
     */
    public function onBeforeRespond(BeforeRespondEvent $event): void
    {
        $this->cleanBody();
    }

    private function cleanBody(): void
    {
        if ($this->grant === null) {
            return;
        }

        $app  = $this->getApplication();
        $body = $app->getBody();

        if ($body !== '') {
            $app->setBody($this->stripTokenFromMetadata($body));
        }
    }

    /**
     * The page address with the token is the visitor's own; copies of it written in the page metadata (og:url, twitter:url,
     * the "url" of the JSON-LD of an SEO extension) are meant for others, so the parameter is taken out of those places only.
     * The form actions and the return addresses of the page itself stay as they are.
     */
    private function stripTokenFromMetadata(string $body): string
    {
        $body = preg_replace_callback(
            '#<meta\b[^>]*\b(?:property|name)\s*=\s*["\'](?:og:url|twitter:url)["\'][^>]*>#i',
            fn (array $m): string => self::stripToken($m[0]),
            $body
        ) ?? $body;

        return preg_replace_callback(
            '#<script\b[^>]*\btype\s*=\s*["\']application/ld\+json["\'][^>]*>.*?</script>#is',
            fn (array $m): string => self::stripToken($m[0]),
            $body
        ) ?? $body;
    }

    /**
     * Remove "wgp=<token>" from the query string forms found in a piece of HTML or JSON. No separator is left behind
     * (also when wgp was the last parameter) and the "?" goes when it was the only one.
     */
    public static function stripToken(string $text): string
    {
        $t   = LinkStore::PARAM . '=[A-Za-z0-9_-]{43}';
        // The separator may be written &, &amp;, %26, \\u0026 or \\u0026amp; (JSON of an address that was HTML-escaped): longest first.
        $sep = '(?:\\\\u0026amp;|\\\\u0026|&amp;|&|%26)';

        // &wgp=..., any separator written as & , &amp; , \u0026
        $text = preg_replace('#' . $sep . $t . '#', '', $text) ?? $text;
        // ?wgp=..&other  ->  ?other
        $text = preg_replace('#\?' . $t . $sep . '#', '?', $text) ?? $text;

        // ?wgp=.. alone
        return preg_replace('#\?' . $t . '#', '', $text) ?? $text;
    }

    /** Article deleted: its links go with it. */
    public function onContentAfterDelete(AfterDeleteEvent $event): void
    {
        if ($event->getContext() !== 'com_content.article' || !$this->componentReady()) {
            return;
        }

        $item = $event->getItem();

        if (!empty($item->id)) {
            (new LinkStore($this->getDatabase()))->revokeAllForArticle((int) $item->id);
        }
    }

    /** A preview shows ONE article: no previous/next links (they would name other drafts of the category). */
    public function onContentBeforeDisplay(BeforeDisplayEvent $event): void
    {
        if ($this->grant === null || $event->getContext() !== 'com_content.article') {
            return;
        }

        $event->getParams()->set('show_item_navigation', 0);

        $item = $event->getItem();

        if (isset($item->params) && $item->params instanceof \Joomla\Registry\Registry) {
            $item->params->set('show_item_navigation', 0);
        }
    }

    /** Article moved to the Trash from the list: its links are revoked. */
    public function onContentChangeState(AfterChangeStateEvent $event): void
    {
        if ($event->getContext() !== 'com_content.article' || (int) $event->getValue() !== -2 || !$this->componentReady()) {
            return;
        }

        $store = new LinkStore($this->getDatabase());

        foreach ($event->getPks() as $pk) {
            $store->revokeAllForArticle((int) $pk);
        }
    }

    /** Article saved with the Trash state: its links are revoked. */
    public function onContentAfterSave(AfterSaveEvent $event): void
    {
        if ($event->getContext() !== 'com_content.article' || !$this->componentReady()) {
            return;
        }

        $item = $event->getItem();

        if (!empty($item->id) && (int) ($item->state ?? 0) === -2) {
            (new LinkStore($this->getDatabase()))->revokeAllForArticle((int) $item->id);
        }
    }

    /* ------------------------------------------------------------------ backend */

    /** Toolbar of the article edit screen: button between the accessibility check and the help. */
    public function onBeforeDisplay(DisplayEvent $event): void
    {
        $app = $this->getApplication();

        if (
            !$app->isClient('administrator')
            || $event->getArgument('extension') !== 'com_content.article'
            || !$this->componentReady()
        ) {
            return;
        }

        $input = $app->getInput();
        $id    = $input->getInt('id', 0);

        if ($input->getCmd('layout') !== 'edit' || $id < 1) {
            return;
        }

        $access = new Access($this->getDatabase());

        if (!$access->canEditArticle($app->getIdentity(), $id)) {
            return;
        }

        $article = $access->getArticle($id);

        // Same rule as the server: only for an article that is not visible to the public right now (and not trashed).
        if ($article === null || !Access::canPreview($article)) {
            return;
        }

        $toolbar = $app->getDocument()->getToolbar();
        $url     = Route::_('index.php?option=com_webganteprima&view=link&tmpl=component&article_id=' . $id, false);

        $toolbar->popupButton('webganteprima', 'PLG_SYSTEM_WEBGANTEPRIMA_BUTTON')
            ->url($url)
            ->icon('icon-link')
            ->iframeWidth(900)
            ->iframeHeight(600)
            ->bodyHeight(70)
            ->modalWidth(60);

        // Move it before the last divider, i.e. before the help buttons.
        $items = $toolbar->getItems();
        $ours  = array_pop($items);
        $pos   = null;

        foreach ($items as $i => $item) {
            if ($item instanceof SeparatorButton) {
                $pos = $i;
            }
        }

        if ($pos === null) {
            $items[] = $ours;
        } else {
            array_splice($items, $pos, 0, [$ours]);
        }

        $toolbar->setItems($items);
    }
}
