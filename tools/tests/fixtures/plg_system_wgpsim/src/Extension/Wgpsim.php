<?php

namespace WebG\Test\Wgpsim\Extension;

\defined('_JEXEC') or die;

use Joomla\CMS\Event\Application\AfterRenderEvent;
use Joomla\CMS\Plugin\CMSPlugin;
use Joomla\Event\SubscriberInterface;

/** TEST ONLY: what 4SEO does, written after the preview plugin has run (priority -100, below Priority::MIN). */
final class Wgpsim extends CMSPlugin implements SubscriberInterface
{
    public static function getSubscribedEvents(): array
    {
        return ['onAfterRender' => ['onAfterRender', -100]];
    }

    public function onAfterRender(AfterRenderEvent $event): void
    {
        $app = $this->getApplication();

        if (!$app->isClient('site') || !$app->getInput()->get->exists('wgpsim')) {
            return;
        }

        $uri   = \Joomla\CMS\Uri\Uri::getInstance()->toString();            // the very address of the page, token included
        $json  = str_replace('/', '\\/', $uri);                                 // json_encode style, escaped slashes
        $block = '<script type="application/ld+json" class="4SEO_structured_data_page">{"@context":"https:\\/\\/schema.org","@graph":'
            . '[{"@type":"WebPage","@id":"' . $json . '","url":"' . $json . '"},{"@type":"Article","url":"' . $json . '"}]}</script>'
            . '<meta property="og:url" content="' . htmlspecialchars($uri, ENT_QUOTES) . '"><meta name="twitter:url" content="' . htmlspecialchars($uri, ENT_QUOTES) . '">';
        $body  = $app->getBody();
        $app->setBody(str_ireplace('</head>', $block . '</head>', $body));
    }
}
