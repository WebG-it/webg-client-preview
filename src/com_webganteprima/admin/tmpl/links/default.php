<?php

/**
 * @package     com_webganteprima
 * @copyright   (C) 2026 Marco Galassi / WebG
 * @license     GNU General Public License version 2 or later
 */

\defined('_JEXEC') or die;

use Joomla\CMS\HTML\HTMLHelper;
use Joomla\CMS\Language\Text;
use Joomla\CMS\Router\Route;

/** @var \WebG\Component\Webganteprima\Administrator\View\Links\HtmlView $this */

$action = Route::_('index.php?option=com_webganteprima', false);
$fmt    = Text::_('DATE_FORMAT_LC5');
?>
<div class="p-2">
    <p><?php echo Text::sprintf('COM_WEBGANTEPRIMA_OVERVIEW_INTRO', (int) $this->limits['default'], (int) $this->limits['max']); ?></p>
    <?php if (!$this->items) : ?>
        <div class="alert alert-info"><?php echo Text::_('COM_WEBGANTEPRIMA_NO_LINKS'); ?></div>
    <?php else : ?>
        <table class="table">
            <thead>
                <tr>
                    <th><?php echo Text::_('COM_WEBGANTEPRIMA_COL_ARTICLE'); ?></th>
                    <th><?php echo Text::_('COM_WEBGANTEPRIMA_COL_LABEL'); ?></th>
                    <th><?php echo Text::_('COM_WEBGANTEPRIMA_COL_CREATED_BY'); ?></th>
                    <th><?php echo Text::_('COM_WEBGANTEPRIMA_COL_EXPIRES'); ?></th>
                    <th><?php echo Text::_('COM_WEBGANTEPRIMA_COL_LAST_USED'); ?></th>
                    <th><?php echo Text::_('COM_WEBGANTEPRIMA_COL_ANSWER'); ?></th>
                    <th></th>
                </tr>
            </thead>
            <tbody>
            <?php foreach ($this->items as $item) : ?>
                <tr>
                    <td>
                        <a href="<?php echo Route::_('index.php?option=com_content&task=article.edit&id=' . (int) $item->article_id, false); ?>">
                            <?php echo htmlspecialchars((string) ($item->article_title ?? ('#' . $item->article_id)), ENT_QUOTES, 'UTF-8'); ?>
                        </a>
                    </td>
                    <td><?php echo htmlspecialchars((string) $item->label, ENT_QUOTES, 'UTF-8'); ?></td>
                    <td><?php echo htmlspecialchars((string) ($item->creator ?? ''), ENT_QUOTES, 'UTF-8'); ?></td>
                    <td><?php echo HTMLHelper::_('date', $item->expires, $fmt); ?></td>
                    <td><?php echo $item->last_used ? HTMLHelper::_('date', $item->last_used, $fmt) . ' (' . (int) $item->uses . ')' : Text::_('COM_WEBGANTEPRIMA_NEVER'); ?></td>
                    <td>
                        <?php $st = (string) ($item->approval_status ?? 'pending'); ?>
                        <?php if ($st === 'approved' || $st === 'changes') : ?>
                            <span class="badge <?php echo $st === 'approved' ? 'bg-success' : 'bg-warning text-dark'; ?>"><?php echo Text::_($st === 'approved' ? 'COM_WEBGANTEPRIMA_STATUS_APPROVED' : 'COM_WEBGANTEPRIMA_STATUS_CHANGES'); ?></span>
                            <div class="small text-muted"><?php echo HTMLHelper::_('date', $item->approval_at, $fmt); ?></div>
                            <?php $c = (string) ($item->approval_comment ?? ''); ?>
                            <?php if ($c !== '') : ?>
                                <?php if (mb_strlen($c) > 120) : ?>
                                    <details class="small">
                                        <summary><?php echo htmlspecialchars(mb_substr($c, 0, 120), ENT_QUOTES, 'UTF-8'); ?>&hellip;</summary>
                                        <div style="white-space:pre-wrap"><?php echo htmlspecialchars($c, ENT_QUOTES, 'UTF-8'); ?></div>
                                    </details>
                                <?php else : ?>
                                    <div class="small" style="white-space:pre-wrap"><?php echo htmlspecialchars($c, ENT_QUOTES, 'UTF-8'); ?></div>
                                <?php endif; ?>
                            <?php endif; ?>
                        <?php else : ?>
                            <span class="badge bg-secondary"><?php echo Text::_('COM_WEBGANTEPRIMA_STATUS_PENDING'); ?></span>
                        <?php endif; ?>
                    </td>
                    <td class="text-end">
                        <form action="<?php echo $action; ?>" method="post" class="d-inline">
                            <input type="hidden" name="task" value="link.revokeFromOverview">
                            <input type="hidden" name="article_id" value="<?php echo (int) $item->article_id; ?>">
                            <input type="hidden" name="link_id" value="<?php echo (int) $item->id; ?>">
                            <button type="submit" class="btn btn-sm btn-outline-danger"><?php echo Text::_('COM_WEBGANTEPRIMA_REVOKE'); ?></button>
                            <?php echo HTMLHelper::_('form.token'); ?>
                        </form>
                    </td>
                </tr>
            <?php endforeach; ?>
            </tbody>
        </table>
    <?php endif; ?>
</div>
