<?php

/**
 * @package     com_webgclientpreview
 * @copyright   (C) 2026 Marco Galassi / WebG
 * @license     GNU General Public License version 2 or later
 *
 * What the customer answered on one link, for the overview and for the window of one article. Expects:
 *   $link     the link row (approval_status, approval_at, approval_comment)
 *   $hist     every answer of the link, newest first (status, comment, created)
 *   $fmt      date format
 *   $pending  true to show "waiting for the customer" when nothing was answered (an active link)
 *   $closedNoAnswer  true to show "No answer" when nothing was answered and the link is closed
 *
 * Shows: the CURRENT outcome with its date and its reason, how many answers there are, the last reason for changes (also after the
 * customer approved), and the whole history in a collapsible block.
 */

\defined('_JEXEC') or die;

use Joomla\CMS\HTML\HTMLHelper;
use Joomla\CMS\Language\Text;
use WebG\Component\Webgclientpreview\Administrator\Service\ApprovalStore;

/** @var object $link */
/** @var array $hist */

$e    = static fn (string $t): string => htmlspecialchars($t, ENT_QUOTES, 'UTF-8');
$st   = (string) ($link->approval_status ?? 'pending');
$info = ApprovalStore::describe($hist);
$text = static function (string $c) use ($e): string {
    if (mb_strlen($c) > 120) {
        return '<details class="small"><summary>' . $e(mb_substr($c, 0, 120)) . '&hellip;</summary><div style="white-space:pre-wrap">' . $e($c) . '</div></details>';
    }

    return '<div class="small" style="white-space:pre-wrap">' . $e($c) . '</div>';
};
?>
<?php if ($st === 'approved' || $st === 'changes') : ?>
    <span class="badge <?php echo $st === 'approved' ? 'bg-success' : 'bg-warning text-dark'; ?>"><?php echo Text::_($st === 'approved' ? 'COM_WEBGCLIENTPREVIEW_STATUS_APPROVED' : 'COM_WEBGCLIENTPREVIEW_STATUS_CHANGES'); ?></span>
    <span class="small text-muted"><?php echo HTMLHelper::_('date', $link->approval_at, $fmt); ?></span>
    <?php $c = trim((string) ($link->approval_comment ?? '')); ?>
    <div class="small fw-bold"><?php echo Text::_('COM_WEBGCLIENTPREVIEW_REASON'); ?></div>
    <?php if ($c !== '') : ?>
        <?php echo $text($c); ?>
    <?php else : ?>
        <div class="small text-muted"><?php echo Text::_('COM_WEBGCLIENTPREVIEW_NO_REASON'); ?></div>
    <?php endif; ?>
<?php elseif (!empty($pending)) : ?>
    <span class="badge bg-secondary"><?php echo Text::_('COM_WEBGCLIENTPREVIEW_STATUS_PENDING'); ?></span>
<?php elseif (!empty($closedNoAnswer)) : ?>
    <span class="badge bg-light text-dark border"><?php echo Text::_('COM_WEBGCLIENTPREVIEW_NO_ANSWER'); ?></span>
<?php endif; ?>
<?php if ($info['count'] > 0) : ?>
    <div class="small text-muted"><?php echo $info['count'] === 1 ? Text::_('COM_WEBGCLIENTPREVIEW_ANSWER_COUNT_ONE') : Text::sprintf('COM_WEBGCLIENTPREVIEW_ANSWER_COUNT_MORE', $info['count']); ?></div>
<?php endif; ?>
<?php if ($info['lastChanges'] !== null && $st !== 'changes') : ?>
    <details class="small mt-1">
        <summary><?php echo Text::_('COM_WEBGCLIENTPREVIEW_LAST_CHANGES_REASON'); ?> (<?php echo HTMLHelper::_('date', $info['lastChanges']->created, $fmt); ?>)</summary>
        <div style="white-space:pre-wrap"><?php echo $e((string) $info['lastChanges']->comment); ?></div>
    </details>
<?php endif; ?>
<?php if ($info['count'] > 1) : ?>
    <details class="small mt-1">
        <summary><?php echo Text::_('COM_WEBGCLIENTPREVIEW_ANSWER_HISTORY'); ?> (<?php echo (int) $info['count']; ?>)</summary>
        <?php foreach ($hist as $h) : ?>
            <div class="border-top pt-1 mt-1">
                <strong><?php echo Text::_($h->status === 'approved' ? 'COM_WEBGCLIENTPREVIEW_STATUS_APPROVED' : 'COM_WEBGCLIENTPREVIEW_STATUS_CHANGES'); ?></strong>
                <span class="text-muted"><?php echo HTMLHelper::_('date', $h->created, $fmt); ?></span>
                <?php if ((string) $h->comment !== '') : ?>
                    <div style="white-space:pre-wrap"><?php echo $e((string) $h->comment); ?></div>
                <?php endif; ?>
            </div>
        <?php endforeach; ?>
    </details>
<?php endif; ?>
