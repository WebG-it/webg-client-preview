<?php

/**
 * @package     com_webgclientpreview
 * @copyright   (C) 2026 Marco Galassi / WebG
 * @license     GNU General Public License version 2 or later
 */

namespace WebG\Component\Webgclientpreview\Administrator\Service;

\defined('_JEXEC') or die;

use Joomla\CMS\Component\ComponentHelper;
use Joomla\CMS\Factory;
use Joomla\CMS\User\User;
use Joomla\Database\DatabaseInterface;
use Joomla\Database\ParameterType;

/** Who may create and revoke the preview links of an article, and the global options. */
final class Access
{
    public function __construct(private readonly DatabaseInterface $db)
    {
    }

    /** The article row or null when it does not exist. */
    public function getArticle(int $articleId): ?object
    {
        if ($articleId < 1) {
            return null;
        }

        $query = $this->db->createQuery()
            ->select(
                [
                    $this->db->quoteName('a.id'),
                    $this->db->quoteName('a.title'),
                    $this->db->quoteName('a.alias'),
                    $this->db->quoteName('a.catid'),
                    $this->db->quoteName('a.language'),
                    $this->db->quoteName('a.created_by'),
                    $this->db->quoteName('a.access'),
                    $this->db->quoteName('a.state'),
                    $this->db->quoteName('a.publish_up'),
                    $this->db->quoteName('a.publish_down'),
                    $this->db->quoteName('c.published', 'cat_published'),
                ]
            )
            ->from($this->db->quoteName('#__content', 'a'))
            ->join('LEFT', $this->db->quoteName('#__categories', 'c'), $this->db->quoteName('c.id') . ' = ' . $this->db->quoteName('a.catid'))
            ->where($this->db->quoteName('a.id') . ' = :id')
            ->bind(':id', $articleId, ParameterType::INTEGER);

        return $this->db->setQuery($query, 0, 1)->loadObject() ?: null;
    }

    /**
     * True when the article is visible to the public right now: Published or Archived (the core shows both),
     * started and not ended.
     */
    public static function isPubliclyVisible(object $article): bool
    {
        $now = Factory::getDate()->toSql();

        if (!\in_array((int) $article->state, [1, 2], true)) {
            return false;
        }

        if (!empty($article->publish_up) && $article->publish_up > $now) {
            return false;
        }

        if (!empty($article->publish_down) && $article->publish_down < $now) {
            return false;
        }

        return true;
    }

    /**
     * The single rule used to show the button, to create a link and to honour a token: the article is NOT visible to
     * the public (Unpublished, or Published/Archived but not started or already ended) and is not in the Trash.
     */
    public static function canPreview(object $article): bool
    {
        return (int) $article->state !== -2 && !self::isPubliclyVisible($article);
    }

    /** Same rule the core applies to edit an article: core.edit, or core.edit.own on one's own article. */
    public function canEditArticle(User $user, int $articleId): bool
    {
        if ($user->guest || $articleId < 1) {
            return false;
        }

        $article = $this->getArticle($articleId);

        if ($article === null) {
            return false;
        }

        $asset = 'com_content.article.' . $articleId;

        if ($user->authorise('core.edit', $asset)) {
            return true;
        }

        return $user->authorise('core.edit.own', $asset) && (int) $article->created_by === (int) $user->id;
    }

    /** Default and maximum duration, in days, from the component options (sane even if never saved). */
    public static function durations(): array
    {
        $params = ComponentHelper::getParams('com_webgclientpreview');
        $max    = max(1, min(365, (int) $params->get('max_days', 90)));
        $def    = max(1, min($max, (int) $params->get('default_days', 15)));

        return ['default' => $def, 'max' => $max];
    }
}
