<?php

/**
 * @package     com_webgclientpreview
 * @copyright   (C) 2026 Marco Galassi / WebG
 * @license     GNU General Public License version 2 or later
 */

namespace WebG\Component\Webgclientpreview\Administrator\Service;

\defined('_JEXEC') or die;

use Joomla\CMS\Router\Route;
use Joomla\Component\Content\Site\Helper\RouteHelper;

final class LinkHelper
{
    /** Absolute frontend URL of the article with the token. */
    public static function build(object $article, string $token): string
    {
        $route = RouteHelper::getArticleRoute(
            (int) $article->id . ':' . $article->alias,
            (int) $article->catid,
            $article->language
        );
        $url = Route::link('site', $route, false, Route::TLS_IGNORE, true);

        return $url . (str_contains($url, '?') ? '&' : '?') . LinkStore::PARAM . '=' . rawurlencode($token);
    }
}
