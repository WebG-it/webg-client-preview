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

/** @var \WebG\Component\Webganteprima\Administrator\View\Link\HtmlView $this */

$article = $this->article;
$action  = Route::_('index.php?option=com_webganteprima&tmpl=component', false);
$fmt     = Text::_('DATE_FORMAT_LC5');
$revealUrl = Route::_('index.php?option=com_webganteprima&tmpl=component', false);
$csrf      = \Joomla\CMS\Session\Session::getFormToken();
?>
<div class="container-fluid p-3">
    <h1 class="h4"><?php echo Text::_('COM_WEBGANTEPRIMA_LINK_TITLE'); ?></h1>
    <p class="text-muted"><?php echo htmlspecialchars((string) $article->title, ENT_QUOTES, 'UTF-8'); ?></p>

    <?php if (!$this->canPreview) : ?>
        <?php if ($this->trashed) : ?>
            <div class="alert alert-warning"><?php echo Text::_('COM_WEBGANTEPRIMA_TRASHED'); ?></div>
        <?php else : ?>
            <div class="alert alert-info"><?php echo Text::_('COM_WEBGANTEPRIMA_ALREADY_VISIBLE'); ?></div>
        <?php endif; ?>
    <?php else : ?>
        <?php if (!$this->categoryPublished) : ?>
            <div class="alert alert-warning"><?php echo Text::_('COM_WEBGANTEPRIMA_WARN_CATEGORY'); ?></div>
        <?php endif; ?>
        <?php if (!$this->publicAccess) : ?>
            <div class="alert alert-warning"><?php echo Text::_('COM_WEBGANTEPRIMA_WARN_ACCESS'); ?></div>
        <?php endif; ?>

        <?php if ($this->newLink) : ?>
            <div class="card mb-4 border-success">
                <div class="card-body">
                    <h2 class="h5"><?php echo Text::_('COM_WEBGANTEPRIMA_NEW_LINK'); ?></h2>
                    <div class="input-group mb-2">
                        <input type="text" id="wgp-new-link" class="form-control" readonly
                               value="<?php echo htmlspecialchars((string) $this->newLink['url'], ENT_QUOTES, 'UTF-8'); ?>">
                        <button type="button" class="btn btn-success" data-wgp-copy="wgp-new-link">
                            <?php echo Text::_('COM_WEBGANTEPRIMA_COPY'); ?>
                        </button>
                    </div>
                    <p class="small mb-0"><?php echo Text::sprintf('COM_WEBGANTEPRIMA_NEW_LINK_HELP', (int) $this->newLink['days']); ?></p>
                </div>
            </div>
        <?php endif; ?>

        <form action="<?php echo $action; ?>" method="post" class="mb-4">
            <input type="hidden" name="task" value="link.generate">
            <input type="hidden" name="article_id" value="<?php echo (int) $article->id; ?>">
            <div class="row g-3 align-items-end">
                <div class="col-sm-3">
                    <label for="wgp-days" class="form-label"><?php echo Text::_('COM_WEBGANTEPRIMA_DAYS'); ?></label>
                    <input type="number" id="wgp-days" name="days" class="form-control" required
                           min="1" max="<?php echo (int) $this->limits['max']; ?>" step="1"
                           value="<?php echo (int) $this->limits['default']; ?>">
                </div>
                <div class="col-sm-6">
                    <label for="wgp-label" class="form-label"><?php echo Text::_('COM_WEBGANTEPRIMA_LABEL'); ?></label>
                    <input type="text" id="wgp-label" name="label" class="form-control" maxlength="190"
                           placeholder="<?php echo htmlspecialchars(Text::_('COM_WEBGANTEPRIMA_LABEL_HINT'), ENT_QUOTES, 'UTF-8'); ?>">
                </div>
                <div class="col-sm-3">
                    <button type="submit" class="btn btn-primary w-100"><?php echo Text::_('COM_WEBGANTEPRIMA_GENERATE'); ?></button>
                </div>
            </div>
            <p class="form-text"><?php echo Text::sprintf('COM_WEBGANTEPRIMA_DAYS_HELP', (int) $this->limits['max']); ?></p>
            <?php echo HTMLHelper::_('form.token'); ?>
        </form>
    <?php endif; ?>

    <h2 class="h5"><?php echo Text::_('COM_WEBGANTEPRIMA_ACTIVE_LINKS'); ?></h2>
    <details class="mb-3">
        <summary><?php echo Text::_('COM_WEBGANTEPRIMA_RECOVER'); ?></summary>
        <form action="<?php echo $action; ?>" method="post" class="mt-2">
            <input type="hidden" name="task" value="link.recover">
            <input type="hidden" name="article_id" value="<?php echo (int) $article->id; ?>">
            <div class="input-group">
                <input type="text" name="pasted" class="form-control" required maxlength="4096" autocomplete="off"
                       placeholder="<?php echo htmlspecialchars(Text::_('COM_WEBGANTEPRIMA_RECOVER_HINT'), ENT_QUOTES, 'UTF-8'); ?>"
                       aria-label="<?php echo htmlspecialchars(Text::_('COM_WEBGANTEPRIMA_RECOVER'), ENT_QUOTES, 'UTF-8'); ?>">
                <button type="submit" class="btn btn-outline-primary"><?php echo Text::_('COM_WEBGANTEPRIMA_RECOVER_BUTTON'); ?></button>
            </div>
            <div class="form-text"><?php echo Text::_('COM_WEBGANTEPRIMA_RECOVER_HELP'); ?></div>
            <?php echo HTMLHelper::_('form.token'); ?>
        </form>
    </details>
    <?php if (!$this->links) : ?>
        <p class="text-muted"><?php echo Text::_('COM_WEBGANTEPRIMA_NO_LINKS'); ?></p>
    <?php else : ?>
        <div class="table-responsive">
            <table class="table table-sm align-middle">
                <thead>
                    <tr>
                        <th><?php echo Text::_('COM_WEBGANTEPRIMA_COL_LABEL'); ?></th>
                        <th><?php echo Text::_('COM_WEBGANTEPRIMA_COL_CREATED'); ?></th>
                        <th><?php echo Text::_('COM_WEBGANTEPRIMA_COL_EXPIRES'); ?></th>
                        <th><?php echo Text::_('COM_WEBGANTEPRIMA_COL_LAST_USED'); ?></th>
                        <th><?php echo Text::_('COM_WEBGANTEPRIMA_COL_ANSWER'); ?></th>
                        <th></th>
                        <th></th>
                    </tr>
                </thead>
                <tbody>
                <?php foreach ($this->links as $link) : ?>
                    <tr>
                        <td><?php echo htmlspecialchars((string) $link->label, ENT_QUOTES, 'UTF-8'); ?></td>
                        <td><?php echo HTMLHelper::_('date', $link->created, $fmt); ?></td>
                        <td><?php echo HTMLHelper::_('date', $link->expires, $fmt); ?></td>
                        <td>
                            <?php if ($link->last_used) : ?>
                                <?php echo HTMLHelper::_('date', $link->last_used, $fmt); ?> (<?php echo (int) $link->uses; ?>)
                            <?php else : ?>
                                <?php echo Text::_('COM_WEBGANTEPRIMA_NEVER'); ?>
                            <?php endif; ?>
                        </td>
                        <td>
                            <?php
                            $st = (string) $link->approval_status;
                            $badge = ['approved' => 'bg-success', 'changes' => 'bg-warning text-dark'][$st] ?? 'bg-secondary';
                            $hist = $this->history[(int) $link->id] ?? [];
                            if ($st === 'approved' || $st === 'changes') : ?>
                                <span class="badge <?php echo $badge; ?>"><?php echo Text::_($st === 'approved' ? 'COM_WEBGANTEPRIMA_STATUS_APPROVED' : 'COM_WEBGANTEPRIMA_STATUS_CHANGES'); ?></span>
                                <div class="small text-muted"><?php echo HTMLHelper::_('date', $link->approval_at, $fmt); ?></div>
                                <?php if ((string) $link->approval_comment !== '') : ?>
                                    <div class="small" style="white-space:pre-wrap"><?php echo htmlspecialchars((string) $link->approval_comment, ENT_QUOTES, 'UTF-8'); ?></div>
                                <?php endif; ?>
                            <?php elseif ($this->approvalEnabled) : ?>
                                <span class="badge bg-secondary"><?php echo Text::_('COM_WEBGANTEPRIMA_STATUS_PENDING'); ?></span>
                            <?php endif; ?>
                            <?php if (count($hist) > 1) : ?>
                                <details class="small mt-1">
                                    <summary><?php echo Text::_('COM_WEBGANTEPRIMA_ANSWER_HISTORY'); ?> (<?php echo count($hist); ?>)</summary>
                                    <?php foreach ($hist as $h) : ?>
                                        <div class="border-top pt-1 mt-1">
                                            <strong><?php echo Text::_($h->status === 'approved' ? 'COM_WEBGANTEPRIMA_STATUS_APPROVED' : 'COM_WEBGANTEPRIMA_STATUS_CHANGES'); ?></strong>
                                            <span class="text-muted"><?php echo HTMLHelper::_('date', $h->created, $fmt); ?></span>
                                            <?php if ((string) $h->comment !== '') : ?>
                                                <div style="white-space:pre-wrap"><?php echo htmlspecialchars((string) $h->comment, ENT_QUOTES, 'UTF-8'); ?></div>
                                            <?php endif; ?>
                                        </div>
                                    <?php endforeach; ?>
                                </details>
                            <?php endif; ?>
                        </td>
                        <td class="text-end">
                            <?php if ((!empty($link->copyable)) && $this->keyAvailable) : ?>
                                <button type="button" class="btn btn-sm btn-outline-primary"
                                        data-wgp-reveal="1"
                                        data-wgp-action="<?php echo htmlspecialchars($revealUrl, ENT_QUOTES, 'UTF-8'); ?>"
                                        data-wgp-article="<?php echo (int) $article->id; ?>"
                                        data-wgp-link="<?php echo (int) $link->id; ?>"
                                        data-wgp-csrf="<?php echo htmlspecialchars($csrf, ENT_QUOTES, 'UTF-8'); ?>">
                                    <?php echo Text::_('COM_WEBGANTEPRIMA_COPY_AGAIN'); ?>
                                </button>
                            <?php else : ?>
                                <span title="<?php echo htmlspecialchars(Text::_(!empty($link->copyable) ? 'COM_WEBGANTEPRIMA_COPY_AGAIN_NOKEY' : 'COM_WEBGANTEPRIMA_COPY_AGAIN_OLD'), ENT_QUOTES, 'UTF-8'); ?>">
                                    <button type="button" class="btn btn-sm btn-outline-secondary" disabled><?php echo Text::_('COM_WEBGANTEPRIMA_COPY_AGAIN'); ?></button>
                                </span>
                            <?php endif; ?>
                        </td>
                        <td class="text-end">
                            <form action="<?php echo $action; ?>" method="post" class="d-inline">
                                <input type="hidden" name="task" value="link.revoke">
                                <input type="hidden" name="article_id" value="<?php echo (int) $article->id; ?>">
                                <input type="hidden" name="link_id" value="<?php echo (int) $link->id; ?>">
                                <button type="submit" class="btn btn-sm btn-outline-danger"><?php echo Text::_('COM_WEBGANTEPRIMA_REVOKE'); ?></button>
                                <?php echo HTMLHelper::_('form.token'); ?>
                            </form>
                        </td>
                    </tr>
                <?php endforeach; ?>
                </tbody>
            </table>
        </div>
        <input type="text" id="wgp-reveal-field" class="form-control mb-2 d-none" readonly aria-label="<?php echo htmlspecialchars(Text::_('COM_WEBGANTEPRIMA_NEW_LINK'), ENT_QUOTES, 'UTF-8'); ?>">
        <p class="small text-muted"><?php echo Text::_('COM_WEBGANTEPRIMA_NO_RECOVER'); ?></p>
    <?php endif; ?>
</div>
