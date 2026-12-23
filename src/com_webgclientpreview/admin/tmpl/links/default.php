<?php

/**
 * @package     com_webgclientpreview
 * @copyright   (C) 2026 Marco Galassi / WebG
 * @license     GNU General Public License version 2 or later
 */

\defined('_JEXEC') or die;

use Joomla\CMS\HTML\HTMLHelper;
use Joomla\CMS\Language\Text;
use Joomla\CMS\Layout\LayoutHelper;
use Joomla\CMS\Router\Route;

/** @var \WebG\Component\Webgclientpreview\Administrator\View\Links\HtmlView $this */

$action    = Route::_('index.php?option=com_webgclientpreview&view=links', false);
$fmt       = Text::_('DATE_FORMAT_LC5');
$listOrder = htmlspecialchars((string) $this->state->get('list.ordering'), ENT_QUOTES, 'UTF-8');
$listDirn  = htmlspecialchars((string) $this->state->get('list.direction'), ENT_QUOTES, 'UTF-8');
$e         = static fn (string $t): string => htmlspecialchars($t, ENT_QUOTES, 'UTF-8');
$stateKey  = ['active' => 'ACTIVE', 'expired' => 'EXPIRED', 'revoked' => 'REVOKED', 'trashed' => 'TRASHED', 'deleted' => 'DELETED'];
$stateCss  = ['active' => 'bg-primary', 'expired' => 'bg-secondary', 'revoked' => 'bg-dark', 'trashed' => 'bg-dark', 'deleted' => 'bg-dark'];
?>
<form action="<?php echo $action; ?>" method="post" name="adminForm" id="adminForm">
    <div class="p-2">
        <input type="hidden" name="task" value="">
        <input type="hidden" name="boxchecked" value="0">
        <p><?php echo Text::sprintf('COM_WEBGCLIENTPREVIEW_OVERVIEW_INTRO', (int) $this->historyMonths, (int) $this->limits['default'], (int) $this->limits['max']); ?></p>
        <?php echo LayoutHelper::render('joomla.searchtools.default', ['view' => $this]); ?>
        <?php if (!$this->items) : ?>
            <div class="alert alert-info"><?php echo Text::_('COM_WEBGCLIENTPREVIEW_NO_RESULTS'); ?></div>
        <?php else : ?>
            <table class="table" id="wgpLinksList">
                <thead>
                    <tr>
                        <th scope="col"><?php echo HTMLHelper::_('searchtools.sort', 'COM_WEBGCLIENTPREVIEW_COL_ARTICLE', 'article_title', $listDirn, $listOrder); ?></th>
                        <th scope="col"><?php echo Text::_('COM_WEBGCLIENTPREVIEW_COL_LINK'); ?></th>
                        <th scope="col"><?php echo HTMLHelper::_('searchtools.sort', 'COM_WEBGCLIENTPREVIEW_COL_CREATED', 'l.created', $listDirn, $listOrder); ?></th>
                        <th scope="col"><?php echo HTMLHelper::_('searchtools.sort', 'COM_WEBGCLIENTPREVIEW_COL_EXPIRES', 'l.expires', $listDirn, $listOrder); ?></th>
                        <th scope="col"><?php echo Text::_('COM_WEBGCLIENTPREVIEW_COL_LAST_USED'); ?></th>
                        <th scope="col"><?php echo HTMLHelper::_('searchtools.sort', 'COM_WEBGCLIENTPREVIEW_COL_ANSWER', 'l.approval_at', $listDirn, $listOrder); ?></th>
                        <th scope="col"></th>
                    </tr>
                </thead>
                <tbody>
                <?php foreach ($this->items as $item) : ?>
                    <?php $ls = (string) $item->link_state; ?>
                    <tr>
                        <td>
                            <?php if ((int) $item->article_exists === 1) : ?>
                                <a href="<?php echo Route::_('index.php?option=com_content&task=article.edit&id=' . (int) $item->article_id, false); ?>"><?php echo $e((string) ($item->article_title ?: ('#' . $item->article_id))); ?></a>
                            <?php else : ?>
                                <?php echo $e((string) ($item->article_title ?: ('#' . $item->article_id))); ?>
                                <div class="small text-muted"><?php echo Text::_('COM_WEBGCLIENTPREVIEW_ARTICLE_GONE'); ?></div>
                            <?php endif; ?>
                            <?php if ((string) $item->label !== '') : ?>
                                <div class="small text-muted"><?php echo $e((string) $item->label); ?></div>
                            <?php endif; ?>
                        </td>
                        <td>
                            <span class="badge <?php echo $stateCss[$ls] ?? 'bg-secondary'; ?>"><?php echo Text::_('COM_WEBGCLIENTPREVIEW_LINKSTATE_' . ($stateKey[$ls] ?? 'EXPIRED')); ?></span>
                            <?php if ($ls !== 'active' && $item->ended) : ?>
                                <div class="small text-muted"><?php echo HTMLHelper::_('date', $item->ended ?: $item->expires, $fmt); ?></div>
                            <?php endif; ?>
                        </td>
                        <td>
                            <?php echo HTMLHelper::_('date', $item->created, $fmt); ?>
                            <div class="small text-muted"><?php echo $e((string) ($item->creator ?? '')); ?></div>
                        </td>
                        <td><?php echo HTMLHelper::_('date', $item->expires, $fmt); ?></td>
                        <td><?php echo $item->last_used ? HTMLHelper::_('date', $item->last_used, $fmt) . ' (' . (int) $item->uses . ')' : Text::_('COM_WEBGCLIENTPREVIEW_NEVER'); ?></td>
                        <td>
                            <?php
                            $link    = $item;
                            $hist    = $item->history;
                            $pending = ($ls === 'active');
                            $closedNoAnswer = ($ls !== 'active');
                            include __DIR__ . '/default_answer.php';
                            ?>
                        </td>
                        <td class="text-end">
                            <?php if ($ls === 'active') : ?>
                                <button type="submit" class="btn btn-sm btn-outline-danger" name="task" value="link.revokeFromOverview" formaction="<?php echo $e(Route::_('index.php?option=com_webgclientpreview&link_id=' . (int) $item->id . '&article_id=' . (int) $item->article_id, false)); ?>"><?php echo Text::_('COM_WEBGCLIENTPREVIEW_REVOKE'); ?></button>
                            <?php endif; ?>
                        </td>
                    </tr>
                <?php endforeach; ?>
                </tbody>
            </table>
            <?php echo $this->pagination->getListFooter(); ?>
        <?php endif; ?>
        <?php echo HTMLHelper::_('form.token'); ?>
    </div>
</form>
