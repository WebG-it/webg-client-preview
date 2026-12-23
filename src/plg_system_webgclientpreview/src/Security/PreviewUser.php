<?php

/**
 * @package     plg_system_webgclientpreview
 * @copyright   (C) 2026 Marco Galassi / WebG
 * @license     GNU General Public License version 2 or later
 */

namespace WebG\Plugin\System\Webgclientpreview\Security;

\defined('_JEXEC') or die;

use Joomla\CMS\User\User;

/**
 * The visitor of a valid preview link, for ONE request.
 *
 * It is the same user as before (a guest stays a guest: same id, same groups, same view levels) with a single
 * extra right: "core.edit.state" on the asset of the ONE article the token belongs to. That right is the one the
 * core article model looks at to skip its "published only" filter. Any other action or asset goes to the core
 * check unchanged, so nothing else on the site is opened, and the object is never stored in the session.
 */
final class PreviewUser extends User
{
    private int $grantedArticle = 0;

    public static function forArticle(User $current, int $articleId): self
    {
        $user                 = new self((int) $current->id);
        $user->grantedArticle = $articleId;

        return $user;
    }

    public function authorise($action, $assetname = null)
    {
        if (
            $this->grantedArticle > 0
            && $action === 'core.edit.state'
            && $assetname === 'com_content.article.' . $this->grantedArticle
        ) {
            return true;
        }

        return parent::authorise($action, $assetname);
    }
}
