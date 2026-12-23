<?php

/**
 * @package     com_webgclientpreview
 * @copyright   (C) 2026 Marco Galassi / WebG
 * @license     GNU General Public License version 2 or later
 */

namespace WebG\Component\Webgclientpreview\Administrator\Model;

\defined('_JEXEC') or die;

use Joomla\CMS\Factory;
use Joomla\CMS\MVC\Model\ListModel;
use WebG\Component\Webgclientpreview\Administrator\Service\ApprovalStore;
use WebG\Component\Webgclientpreview\Administrator\Service\LinkStore;

/**
 * The history of the preview links: every link ever made (active, expired, revoked, of an article now in the Trash or deleted) with
 * the answers of the customer, filtered by outcome, searched by title and paginated by Joomla.
 */
class LinksModel extends ListModel
{
    /** The values of the "outcome" filter. */
    public const OUTCOMES = ['active', 'approved', 'changes', 'pending', 'closed'];

    protected $filterFormName = 'filter_links';

    public function __construct($config = [], $factory = null)
    {
        $config['filter_fields'] = ['l.id', 'l.created', 'l.expires', 'l.approval_at', 'article_title', 'l.uses'];

        parent::__construct($config, $factory);
    }

    protected function populateState($ordering = 'l.id', $direction = 'DESC')
    {
        parent::populateState($ordering, $direction);
    }

    protected function getStoreId($id = '')
    {
        $id .= ':' . $this->getState('filter.search');
        $id .= ':' . $this->getState('filter.outcome');

        return parent::getStoreId($id);
    }

    protected function getListQuery()
    {
        $db    = $this->getDatabase();
        $now   = Factory::getDate()->toSql();
        $query = $db->createQuery();
        $links = $db->quoteName('l.state');
        $nowQ  = $db->quote($now);   // a date made here, never typed by anybody: written in the SQL, no binding to lose in the count query
        $live  = '(' . $links . ' = ' . $db->quote(LinkStore::ACTIVE) . ' AND ' . $db->quoteName('l.expires') . ' > ' . $nowQ . ')';

        $query->select(
            [
                $db->quoteName('l.id'),
                $db->quoteName('l.article_id'),
                $db->quoteName('l.label'),
                $db->quoteName('l.created'),
                $db->quoteName('l.expires'),
                $db->quoteName('l.ended'),
                $db->quoteName('l.last_used'),
                $db->quoteName('l.uses'),
                $db->quoteName('l.approval_status'),
                $db->quoteName('l.approval_at'),
                $db->quoteName('l.approval_comment'),
                'COALESCE(NULLIF(c.' . $db->quoteName('title') . ", ''), l." . $db->quoteName('article_title') . ') AS ' . $db->quoteName('article_title'),
                '(c.' . $db->quoteName('id') . ' IS NOT NULL) AS ' . $db->quoteName('article_exists'),
                'COALESCE(NULLIF(u.' . $db->quoteName('name') . ", ''), l." . $db->quoteName('creator_name') . ') AS ' . $db->quoteName('creator'),
                'CASE WHEN ' . $links . ' <> ' . $db->quote(LinkStore::ACTIVE) . ' THEN ' . $links
                    . ' WHEN ' . $db->quoteName('l.expires') . ' <= ' . $nowQ . ' THEN ' . $db->quote(LinkStore::EXPIRED)
                    . ' ELSE ' . $db->quote(LinkStore::ACTIVE) . ' END AS ' . $db->quoteName('link_state'),
            ]
        )
            ->from($db->quoteName('#__webgclientpreview_links', 'l'))
            ->join('LEFT', $db->quoteName('#__content', 'c'), $db->quoteName('c.id') . ' = ' . $db->quoteName('l.article_id'))
            ->join('LEFT', $db->quoteName('#__users', 'u'), $db->quoteName('u.id') . ' = ' . $db->quoteName('l.created_by'));

        $outcome = (string) $this->getState('filter.outcome');

        switch ($outcome) {
            case 'active':
                $query->where($live);
                break;
            case 'pending':
                $query->where($live)
                    ->where($db->quoteName('l.approval_status') . ' = ' . $db->quote(ApprovalStore::PENDING));
                break;
            case 'approved':
                $query->where($db->quoteName('l.approval_status') . ' = ' . $db->quote(ApprovalStore::APPROVED));
                break;
            case 'changes':
                $query->where($db->quoteName('l.approval_status') . ' = ' . $db->quote(ApprovalStore::CHANGES));
                break;
            case 'closed':
                $query->where('NOT ' . $live);
                break;
        }

        $search = trim((string) $this->getState('filter.search'));

        if ($search !== '') {
            // % and _ typed by the user are letters, not wildcards (the escape character of LIKE is the backslash)
            $like = '%' . str_replace(' ', '%', str_replace(['\\', '%', '_'], ['\\\\', '\\%', '\\_'], $search)) . '%';
            $query->where(
                '(COALESCE(NULLIF(c.' . $db->quoteName('title') . ", ''), l." . $db->quoteName('article_title') . ') LIKE :search1 OR '
                . $db->quoteName('l.label') . ' LIKE :search2)'
            )
                ->bind(':search1', $like)
                ->bind(':search2', $like);
        }

        $ordering  = (string) $this->getState('list.ordering', 'l.id');
        $direction = strtoupper((string) $this->getState('list.direction', 'DESC')) === 'ASC' ? 'ASC' : 'DESC';

        if (!\in_array($ordering, $this->filter_fields, true)) {
            $ordering = 'l.id';
        }

        // The title column is an alias of the query: it is ordered by its alias, never by anything typed in a request.
        $query->order($db->quoteName($ordering === 'article_title' ? 'article_title' : $ordering) . ' ' . $direction);

        if ($ordering !== 'l.id') {
            $query->order($db->quoteName('l.id') . ' DESC');
        }

        return $query;
    }

    /** The page of links, each with its answers ($item->history, newest first) and what to show about them ($item->answers). */
    public function getItems()
    {
        $items = parent::getItems();

        if (!$items) {
            return [];
        }

        $history = (new ApprovalStore($this->getDatabase()))->history(array_map(static fn ($i) => (int) $i->id, $items));

        foreach ($items as $item) {
            $item->history = $history[(int) $item->id] ?? [];
            $item->answers = ApprovalStore::describe($item->history);
        }

        return $items;
    }
}
