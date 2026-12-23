<?php

/**
 * @package     plg_system_webgclientpreview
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

namespace WebG\Plugin\System\Webgclientpreview\Extension;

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
use Joomla\CMS\Uri\Uri;
use Joomla\Module\Quickicon\Administrator\Event\QuickIconsEvent;
use WebG\Component\Webgclientpreview\Administrator\Service\Access;
use WebG\Component\Webgclientpreview\Administrator\Service\ActionLog;
use WebG\Component\Webgclientpreview\Administrator\Service\ApprovalMail;
use WebG\Component\Webgclientpreview\Administrator\Service\ApprovalStore;
use WebG\Component\Webgclientpreview\Administrator\Service\LinkStore;
use WebG\Plugin\System\Webgclientpreview\Security\PreviewUser;

final class Webgclientpreview extends CMSPlugin implements SubscriberInterface
{
    use DatabaseAwareTrait;

    protected $autoloadLanguage = true;

    /** Set only in the request that carries a valid token: [article row, link row]. */
    private ?array $grant = null;

    /** The token of this request (only with a grant), the link row with the answer fields (only when answers are on), a notice for the banner. */
    private string $token = '';
    private ?object $answerLink = null;
    private string $notice = '';

    /** True on the article list of the backend when the icon column is on: the icons are added at the end of the page. */
    private bool $listIcons = false;

    public static function getSubscribedEvents(): array
    {
        return [
            'onAfterRoute'          => 'onAfterRoute',
            'onGetIcons'            => 'onGetIcons',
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
        return class_exists(LinkStore::class) && ComponentHelper::isEnabled('com_webgclientpreview');
    }

    /* ------------------------------------------------------------------ frontend */

    public function onAfterRoute(AfterRouteEvent $event): void
    {
        $app = $this->getApplication();

        if ($app->isClient('administrator')) {
            $this->redirectOldAdminUrl();

            return;
        }

        if (!$app->isClient('site') || !$this->componentReady()) {
            return;
        }

        $input = $app->getInput();
        $token = $input->get->get(LinkStore::PARAM, '', 'raw');

        // Only a plain string of the exact token shape is considered (an array or anything else is ignored).
        if (!\is_string($token) || !LinkStore::isWellFormed($token)) {
            return;
        }

        $method = $input->getMethod();

        if (
            !\in_array($method, ['GET', 'POST'], true)
            || $input->getCmd('option') !== 'com_content'
            || $input->getCmd('view') !== 'article'
            || $input->getCmd('task', '') !== ''
            || $input->getCmd('format', 'html') !== 'html'
        ) {
            return;
        }

        $answers = ApprovalStore::options();

        // A POST means something only when the customer answers (and only if answers are on): otherwise the request is left alone.
        if ($method === 'POST' && !$answers['enabled']) {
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
        $this->token = $token;

        if ($answers['enabled']) {
            $this->answerLink = (new ApprovalStore($db))->linkFor($articleId, $token);
        }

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

        if ($method === 'POST') {
            $this->processAnswer($article, $answers);

            return;
        }

        $store->touch((int) $link->id);
    }

    /**
     * The customer answers from the preview: "approve" or "ask for changes" (comment required). Everything is checked here, on the
     * server: the token of the link (already valid at this point), the anti-CSRF value bound to that token, the action, the
     * length and the text of the comment, the number of answers of this link in the last hour. Nothing typed reaches a mail header.
     */
    private function processAnswer(object $article, array $answers): void
    {
        // A customer who closes the page the moment he presses the button must still get his answer saved and the mail sent.
        ignore_user_abort(true);

        $app  = $this->getApplication();
        $post = $app->getInput()->post;
        $link = $this->answerLink;

        if ($link === null) {
            return;
        }

        $do      = $post->get('wgp_do', '', 'raw');
        $csrf    = $post->get('wgp_csrf', '', 'raw');
        $comment = $post->get('wgp_comment', '', 'raw');

        if (!\is_string($do) || !\is_string($csrf) || !\is_string($comment) || !\in_array($do, ['approve', 'changes'], true)) {
            $this->notice = 'invalid';

            return;
        }

        if (!ApprovalStore::csrfValid((string) $link->csrf_seed, $this->token, $csrf)) {
            $this->notice = 'csrf';

            return;
        }

        $comment = $do === 'changes' ? ApprovalStore::cleanComment($comment) : '';

        if ($do === 'changes' && mb_strlen($comment) < 3) {
            $this->notice = 'comment';

            return;
        }

        $store  = new ApprovalStore($this->getDatabase());
        $status = $do === 'approve' ? ApprovalStore::APPROVED : ApprovalStore::CHANGES;

        // The limit and the recording are one atomic step: simultaneous answers cannot go over the limit.
        $result = $store->tryRecord((int) $link->id, (int) $article->id, $status, $comment, $answers['per_hour']);

        if ($result === ApprovalStore::TOO_MANY) {
            $this->notice = 'rate';

            return;
        }

        if ($result !== ApprovalStore::RECORDED) {
            // Not the form (expired, wrong) and not the limit: the answer could not be saved.
            $this->notice = 'failed';

            return;
        }

        // The customer gets the page back at once (Post/Redirect/Get, empty body); the mail is sent after that.
        $app->getLanguage()->load('com_webgclientpreview', JPATH_ADMINISTRATOR);

        $mail = null;

        try {
            $mail = ApprovalMail::compose(
                (string) $article->title,
                $status,
                $comment,
                ApprovalMail::adminUrl((int) $article->id),
                HTMLHelper::_('date', 'now', Text::_('DATE_FORMAT_LC5')),
                (int) $article->id
            );
            $to = ApprovalMail::recipients($this->getDatabase(), $answers['extra']);

            // A cap for the whole site: the answer is saved, the mail is not sent, a line goes to the log.
            if ($to && !$store->siteMailAllowed($answers['site_mails_per_hour'])) {
                ApprovalMail::log(Text::sprintf('COM_WEBGCLIENTPREVIEW_LOG_MAIL_CAP', $answers['site_mails_per_hour']));
                $to = [];
            }
        } catch (\Throwable $e) {
            $to = [];
        }

        $log = [$status === ApprovalStore::APPROVED ? 'COM_WEBGCLIENTPREVIEW_LOG_ANSWER_APPROVED' : 'COM_WEBGCLIENTPREVIEW_LOG_ANSWER_CHANGES', (string) $article->title, (int) $article->id];

        $this->redirectThenMail($this->relativeSelf(), $to, $mail, ['from_email' => $answers['from_email'], 'from_name' => $answers['from_name']], $log);
    }

    /** Where the customer goes back to: this same page, as a path and a query (never an address built from the Host header). */
    private function relativeSelf(): string
    {
        return ApprovalMail::safeRelative(Uri::getInstance()->toString(['path', 'query']));
    }

    /**
     * Send the 303 and end the response FIRST (empty body, Content-Length 0, connection closed; fastcgi_finish_request when the
     * server has it), then send the mail: a slow mail server never makes the customer wait. Nothing here can break the answer.
     */
    private function redirectThenMail(string $url, array $recipients, ?array $mail, array $sender = [], array $log = []): void
    {
        $app = $this->getApplication();

        $app->setHeader('status', '303', true);
        $app->setHeader('Location', $url, true);
        $app->setHeader('Content-Length', '0', true);
        $app->setHeader('Connection', 'close', true);
        $app->setBody('');
        $app->sendHeaders();

        if (\function_exists('fastcgi_finish_request')) {
            fastcgi_finish_request();
        } elseif (\function_exists('litespeed_finish_request')) {
            litespeed_finish_request();
        } else {
            while (ob_get_level() > 0) {
                @ob_end_flush();
            }

            flush();
        }

        ignore_user_abort(true);

        try {
            if ($mail !== null && $recipients) {
                @set_time_limit(30);
                ApprovalMail::send($recipients, $mail['subject'], $mail['body'], $sender);
            }
        } catch (\Throwable $e) {
            // The answer is kept even if the mail cannot be sent.
        }

        // The User Actions Log: the customer is not a user (user id 0); only the outcome and the article, never the comment or the token.
        if ($log) {
            ActionLog::add($log[0], ['title' => $log[1]], null, $log[2]);
        }

        $app->close();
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
        if ($this->listIcons) {
            $this->injectListIcons();

            return;
        }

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
        $text  = Text::sprintf('PLG_SYSTEM_WEBGCLIENTPREVIEW_BANNER', $until);
        $style = 'position:fixed;left:0;right:0;bottom:0;z-index:2147483000;margin:0;padding:6px 12px;'
            . 'background:rgba(32,32,32,.92);color:#fff;font:13px/1.4 system-ui,-apple-system,sans-serif;text-align:center;';
        $html  = '<div id="wgp-banner" role="status" style="' . $style . '">'
            . htmlspecialchars($text, ENT_QUOTES, 'UTF-8') . $this->answerHtml() . '</div>';

        $app->setBody(substr($body, 0, $pos) . $html . substr($body, $pos));
        $this->cleanBody();
    }

    /**
     * One small icon (no text) after the title of each article of the list that is not visible to the public and that the user
     * may edit. The colour tells the state: no link / active link / approved / changes asked. Two queries for the whole page,
     * never one per row; no core file is touched.
     */
    private function injectListIcons(): void
    {
        $app  = $this->getApplication();
        $body = $app->getBody();
        $user = $app->getIdentity();

        if (!preg_match_all('#<a\b[^>]*\bhref="[^"]*task=article\.edit(?:&amp;|&)id=(\d+)[^"]*"[^>]*>.*?</a>#s', $body, $found, PREG_OFFSET_CAPTURE | PREG_SET_ORDER)) {
            return;
        }

        $ids = [];

        foreach ($found as $m) {
            $ids[(int) $m[1][0]] = true;
        }

        $ids = array_keys($ids);
        $db  = $this->getDatabase();

        $query = $db->createQuery()
            ->select($db->quoteName(['id', 'created_by', 'state', 'publish_up', 'publish_down']))
            ->from($db->quoteName('#__content'))
            ->whereIn($db->quoteName('id'), $ids);
        $rows = [];

        foreach ($db->setQuery($query)->loadObjectList() ?: [] as $row) {
            $rows[(int) $row->id] = $row;
        }

        $summary = (new ApprovalStore($db))->summaryFor($ids);
        $e       = static fn (string $t): string => htmlspecialchars($t, ENT_QUOTES, 'UTF-8');
        $done    = [];

        // From the end of the page to the start, so the offsets of the earlier anchors do not move.
        foreach (array_reverse($found) as $m) {
            $id = (int) $m[1][0];

            if (isset($done[$id]) || !isset($rows[$id])) {
                continue;
            }

            $row   = $rows[$id];
            $asset = 'com_content.article.' . $id;
            $can   = $user->authorise('core.edit', $asset) || ($user->authorise('core.edit.own', $asset) && (int) $row->created_by === (int) $user->id);

            if (!$can || !Access::canPreview($row)) {
                continue;
            }

            $sum = $summary[$id] ?? ['active' => 0, 'approved' => 0, 'changes' => 0];

            if ($sum['changes'] > 0) {
                [$state, $color] = ['CHANGES', '#fd7e14'];
            } elseif ($sum['approved'] > 0) {
                [$state, $color] = ['APPROVED', '#198754'];
            } elseif ($sum['active'] > 0) {
                [$state, $color] = ['ACTIVE', '#0d6efd'];
            } else {
                [$state, $color] = ['NONE', '#6c757d'];
            }

            $label  = Text::_('PLG_SYSTEM_WEBGCLIENTPREVIEW_LIST_' . $state);
            $src    = Route::_('index.php?option=com_webgclientpreview&view=link&tmpl=component&article_id=' . $id, false);
            $config = json_encode(['popupType' => 'iframe', 'src' => $src, 'width' => '900px', 'height' => '650px', 'textHeader' => Text::_('PLG_SYSTEM_WEBGCLIENTPREVIEW_BUTTON')], JSON_UNESCAPED_SLASHES);
            $icon   = ' <a class="wgp-list-icon" href="' . $e($src) . '" data-joomla-dialog=\'' . $e($config) . '\''
                . ' title="' . $e($label) . '" aria-label="' . $e($label) . '" style="text-decoration:none;color:' . $color . '">'
                . '<span class="icon-link" aria-hidden="true"></span></a>';

            $end  = $m[0][1] + \strlen($m[0][0]);
            $body = substr($body, 0, $end) . $icon . substr($body, $end);
            $done[$id] = true;
        }

        $app->setBody($body);
    }

    /** The answer part of the banner: the last answer, a notice, and the two forms. Empty when answers are off. */
    private function answerHtml(): string
    {
        $link = $this->answerLink;

        if ($link === null) {
            return '';
        }

        $e   = static fn (string $t): string => htmlspecialchars($t, ENT_QUOTES, 'UTF-8');
        $btn = 'cursor:pointer;border:0;border-radius:3px;padding:4px 12px;margin:0 4px;font:inherit;color:#fff;';
        $csrf = ApprovalStore::csrf((string) $link->csrf_seed, $this->token);
        $out  = ' <span style="margin-left:12px">';

        $current = (string) $link->approval_status;

        if (\in_array($current, [ApprovalStore::APPROVED, ApprovalStore::CHANGES], true) && $link->approval_at) {
            $when = HTMLHelper::_('date', $link->approval_at, Text::_('DATE_FORMAT_LC5'));
            $out .= $e(Text::sprintf($current === ApprovalStore::APPROVED ? 'PLG_SYSTEM_WEBGCLIENTPREVIEW_ANSWERED_APPROVED' : 'PLG_SYSTEM_WEBGCLIENTPREVIEW_ANSWERED_CHANGES', $when)) . ' ';
        }

        if ($this->notice !== '') {
            $key = ['csrf' => 'EXPIRED', 'comment' => 'COMMENT_NEEDED', 'rate' => 'TOO_MANY', 'invalid' => 'EXPIRED', 'failed' => 'FAILED'][$this->notice] ?? 'EXPIRED';
            $out .= '<strong>' . $e(Text::_('PLG_SYSTEM_WEBGCLIENTPREVIEW_NOTICE_' . $key)) . '</strong> ';
        }

        $out .= '</span>';

        // Approve
        $out .= '<form method="post" style="display:inline-block;margin:0">'
            . '<input type="hidden" name="wgp_do" value="approve"><input type="hidden" name="wgp_csrf" value="' . $e($csrf) . '">'
            . '<button type="submit" style="' . $btn . 'background:#2e7d32">' . $e(Text::_(ApprovalStore::options()['text_approve'])) . '</button></form>';

        // Ask for changes: a comment is required
        $out .= '<details style="display:inline-block;position:relative;margin:0 4px"' . ($this->notice === 'comment' ? ' open' : '') . '><summary style="' . $btn . 'background:#b26a00;display:inline-block;list-style:none">'
            . $e(Text::_(ApprovalStore::options()['text_changes'])) . '</summary>'
            . '<form method="post" style="position:absolute;right:0;bottom:calc(100% + 8px);width:min(420px,90vw);background:#222;padding:10px;border-radius:4px;text-align:left">'
            . '<input type="hidden" name="wgp_do" value="changes"><input type="hidden" name="wgp_csrf" value="' . $e($csrf) . '">'
            . '<label style="display:block;margin-bottom:4px">' . $e(Text::_('PLG_SYSTEM_WEBGCLIENTPREVIEW_COMMENT_LABEL')) . '</label>'
            . '<textarea name="wgp_comment" required minlength="3" maxlength="' . ApprovalStore::COMMENT_MAX . '" rows="5" style="width:100%;box-sizing:border-box;font:inherit;color:#000"></textarea>'
            . '<button type="submit" style="' . $btn . 'background:#b26a00;margin:6px 0 0 0">' . $e(Text::_('PLG_SYSTEM_WEBGCLIENTPREVIEW_CHANGES_SEND')) . '</button></form></details>';

        return $out;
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

    /** Article deleted: its links stop working at once; the answers stay in the history (with the title of the article). */
    public function onContentAfterDelete(AfterDeleteEvent $event): void
    {
        if ($event->getContext() !== 'com_content.article' || !$this->componentReady()) {
            return;
        }

        $item = $event->getItem();

        if (!empty($item->id)) {
            $n = (new LinkStore($this->getDatabase()))->endForArticle((int) $item->id, LinkStore::DELETED, isset($item->title) ? (string) $item->title : null);
            $this->logEnded('COM_WEBGCLIENTPREVIEW_LOG_CLOSED_DELETED', $n, (int) $item->id, isset($item->title) ? (string) $item->title : '');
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

    /** Article moved to the Trash from the list: its links stop working at once (the answers stay in the history). */
    public function onContentChangeState(AfterChangeStateEvent $event): void
    {
        if ($event->getContext() !== 'com_content.article' || (int) $event->getValue() !== -2 || !$this->componentReady()) {
            return;
        }

        $store = new LinkStore($this->getDatabase());

        foreach ($event->getPks() as $pk) {
            $this->logEnded('COM_WEBGCLIENTPREVIEW_LOG_CLOSED_TRASHED', $store->endForArticle((int) $pk, LinkStore::TRASHED), (int) $pk);
        }
    }

    /** One line of the User Actions Log when the links of an article were closed with it (trash, delete), with how many. */
    private function logEnded(string $key, int $count, int $articleId, string $title = ''): void
    {
        if ($count < 1) {
            return;
        }

        if ($title === '') {
            $article = (new Access($this->getDatabase()))->getArticle($articleId);
            $title   = $article !== null ? (string) $article->title : ('#' . $articleId);
        }

        ActionLog::add($key, ['title' => $title, 'count' => $count], $this->getApplication()->getIdentity(), $articleId);
    }

    /** Article saved with the Trash state: its links end; saved with any other state: the stored title of its links follows. */
    public function onContentAfterSave(AfterSaveEvent $event): void
    {
        if ($event->getContext() !== 'com_content.article' || !$this->componentReady()) {
            return;
        }

        $item = $event->getItem();

        if (empty($item->id)) {
            return;
        }

        $store = new LinkStore($this->getDatabase());

        if ((int) ($item->state ?? 0) === -2) {
            $this->logEnded('COM_WEBGCLIENTPREVIEW_LOG_CLOSED_TRASHED', $store->endForArticle((int) $item->id, LinkStore::TRASHED), (int) $item->id, (string) ($item->title ?? ''));

            return;
        }

        try {
            if (!empty($item->title)) {
                $store->refreshTitle((int) $item->id, (string) $item->title);
            }
        } catch (\Throwable $e) {
            // The stored title is only a record for the history: saving the article must never fail because of it.
        }
    }

    /* ------------------------------------------------------------------ backend */

    /** Old name of the component (0.2.2 and earlier): its addresses (bookmarks, the "Open" link of mails already sent) still work. */
    private const OLD_OPTION = 'com_webganteprima';

    /** Tasks of the component that a page opened before the update may still post to the old address. */
    private const TASKS = ['link.generate', 'link.revoke', 'link.recover', 'link.reveal', 'link.revokeFromOverview'];

    /**
     * index.php?option=com_webganteprima... in the administrator, once the old component is gone: the same page of the new
     * component, for a logged-in administrator only (a guest gets the login form of Joomla as for any page). The target is always
     * this site's index.php with a short list of known parameters (never a URL from the request): no open redirect. A GET goes
     * with 303; a POST (a form left open from before the update) with 307, so the browser sends it again to the new address, where
     * the component checks its form token and the rights as always.
     */
    private function redirectOldAdminUrl(): void
    {
        $app   = $this->getApplication();
        $input = $app->getInput();

        if ($input->getCmd('option') !== self::OLD_OPTION || ComponentHelper::isInstalled(self::OLD_OPTION) || !$this->componentReady()) {
            return;
        }

        $user = $app->getIdentity();

        if ($user === null || $user->guest || !$user->authorise('core.login.admin')) {
            return;
        }

        $query = ['option' => 'com_webgclientpreview'];
        $view  = $input->getCmd('view', '');

        if (\in_array($view, ['links', 'link'], true)) {
            $query['view'] = $view;
        }

        if ($input->getCmd('tmpl', '') === 'component') {
            $query['tmpl'] = 'component';
        }

        foreach (['article_id', 'link_id'] as $name) {
            $value = $input->getInt($name, 0);

            if ($value > 0) {
                $query[$name] = $value;
            }
        }

        $post = $input->getMethod() === 'POST';
        $task = $input->getCmd('task', '');

        if ($post && \in_array($task, self::TASKS, true)) {
            $query['task'] = $task;
        }

        if (!isset($query['view']) && !isset($query['task'])) {
            $query['view'] = 'links';
        }

        $app->redirect(Route::_('index.php?' . http_build_query($query), false), $post ? 307 : 303);
    }

    /** The overview of every link and every answer, for who may open it (permission to manage the component). */
    private function canOpenOverview(): bool
    {
        $user = $this->getApplication()->getIdentity();

        return $user !== null && !$user->guest && $user->authorise('core.manage', 'com_webgclientpreview');
    }

    /** Control panel, "Site" block (next to Articles): an icon for the overview; it can be switched off in the options. */
    public function onGetIcons(QuickIconsEvent $event): void
    {
        $app = $this->getApplication();

        if (
            !$app->isClient('administrator')
            || $event->getContext() !== 'site_quickicon'
            || !$this->componentReady()
            || (int) ComponentHelper::getParams('com_webgclientpreview')->get('quickicon_enabled', 1) !== 1
            || !$this->canOpenOverview()
        ) {
            return;
        }

        $this->loadLanguage();

        $result   = $event->getArgument('result', []);
        $result[] = [[
            'link'  => Route::_('index.php?option=com_webgclientpreview&view=links', false),
            'image' => 'icon-link',
            'icon'  => '',
            'text'  => Text::_('PLG_SYSTEM_WEBGCLIENTPREVIEW_OVERVIEW'),
            'id'    => 'plg_system_webgclientpreview_overview',
            'group' => 'MOD_QUICKICON_SITE',
        ]];
        $event->setArgument('result', $result);
    }

    /** Puts a toolbar button just before the last divider (the help buttons) or, without dividers, before Options and Help. */
    private static function placeButton(array $items): array
    {
        $ours = array_pop($items);
        $pos  = null;

        foreach ($items as $i => $item) {
            if ($item instanceof SeparatorButton) {
                $pos = $i;
            }
        }

        if ($pos === null) {
            foreach ($items as $i => $item) {
                if (\in_array(strtolower((string) $item->getName()), ['options', 'help'], true)) {
                    $pos = $i;
                    break;
                }
            }
        }

        if ($pos === null) {
            $items[] = $ours;
        } else {
            array_splice($items, $pos, 0, [$ours]);
        }

        return $items;
    }

    /** Toolbar of the article edit screen: button between the accessibility check and the help. */
    public function onBeforeDisplay(DisplayEvent $event): void
    {
        $app = $this->getApplication();

        if (!$app->isClient('administrator') || !$this->componentReady()) {
            return;
        }

        // Article list: a small icon next to the title of the articles that are not visible (added in onAfterRender).
        if ($event->getArgument('extension') === 'com_content.articles') {
            if ((int) ComponentHelper::getParams('com_webgclientpreview')->get('list_icon_enabled', 1) === 1 && $app->getInput()->getCmd('tmpl') !== 'component') {
                $this->listIcons = true;
                $app->getDocument()->getWebAssetManager()->useScript('joomla.dialog-autocreate');
            }

            // A button to the overview of every link and every answer, where the articles are.
            if ($app->getInput()->getCmd('tmpl') !== 'component' && $this->canOpenOverview()) {
                $toolbar = $app->getDocument()->getToolbar();
                $toolbar->linkButton('webgclientpreview-overview', 'PLG_SYSTEM_WEBGCLIENTPREVIEW_OVERVIEW')
                    ->url(Route::_('index.php?option=com_webgclientpreview&view=links', false))
                    ->icon('icon-link');
                $toolbar->setItems(self::placeButton($toolbar->getItems()));
            }

            return;
        }

        if ($event->getArgument('extension') !== 'com_content.article') {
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
        $url     = Route::_('index.php?option=com_webgclientpreview&view=link&tmpl=component&article_id=' . $id, false);

        $toolbar->popupButton('webgclientpreview', 'PLG_SYSTEM_WEBGCLIENTPREVIEW_BUTTON')
            ->url($url)
            ->icon('icon-link')
            ->iframeWidth(900)
            ->iframeHeight(600)
            ->bodyHeight(70)
            ->modalWidth(60);

        // Move it before the last divider, i.e. before the help buttons.
        $toolbar->setItems(self::placeButton($toolbar->getItems()));
    }
}
