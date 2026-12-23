<?php

/**
 * @package     plg_pagecache_webgclientpreview
 * @copyright   (C) 2026 Marco Galassi / WebG
 * @license     GNU General Public License version 2 or later
 *
 * Tells "System - Page Cache" never to serve or store a page whose URL carries the preview parameter,
 * whatever the token is. A cached copy would outlive the revocation or the expiry of the link.
 */

namespace WebG\Plugin\PageCache\Webgclientpreview\Extension;

\defined('_JEXEC') or die;

use Joomla\CMS\Event\PageCache\SetCachingEvent;
use Joomla\CMS\Plugin\CMSPlugin;
use Joomla\Event\SubscriberInterface;

final class Webgclientpreview extends CMSPlugin implements SubscriberInterface
{
    /** Same name as LinkStore::PARAM; repeated so this plugin does not depend on the component. */
    private const PARAM = 'wgp';

    public static function getSubscribedEvents(): array
    {
        return ['onPageCacheSetCaching' => 'onPageCacheSetCaching'];
    }

    public function onPageCacheSetCaching(SetCachingEvent $event): void
    {
        if (!$this->getApplication()->getInput()->get->exists(self::PARAM)) {
            return;
        }

        $event->addResult(false);
    }
}
