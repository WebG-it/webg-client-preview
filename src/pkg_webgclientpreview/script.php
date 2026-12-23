<?php

/**
 * @package     pkg_webgclientpreview
 * @copyright   (C) 2026 Marco Galassi / WebG
 * @license     GNU General Public License version 2 or later
 *
 * On a NEW install the plugins of the package are switched on (Joomla installs plugins disabled).
 * An update never touches the enabled state: a site that switched one off keeps it off.
 * Install and update create the key of the "Copy link" button (32 random bytes, a PHP file of the component folder that
 * the manifest does not list) ONLY if it does not exist: an existing key is never replaced.
 *
 * Migration from the old name (0.3.0). Up to 0.2.2 the extension was installed as pkg_webganteprima / com_webganteprima /
 * plugins "webganteprima". The old update channel offers this package; when this script finds the old installation it moves
 * it here: the tables are renamed (rows, codes and copies untouched, so every link already sent keeps its URL), the key is moved
 * without being regenerated (the copies of the links stay readable), options, permissions, enabled state and order of the
 * plugins, the scheduled task, admin menu items and language overrides are carried over; then the old extensions are
 * uninstalled (their uninstall SQL finds no table any more) and their update site goes with them. If a step that the data
 * depend on fails, the old installation is left in place and nothing is deleted.
 */

\defined('_JEXEC') or die;

use Joomla\CMS\Factory;
use Joomla\CMS\Installer\Installer;
use Joomla\CMS\Installer\InstallerAdapter;
use Joomla\CMS\Language\Text;
use Joomla\CMS\Installer\InstallerScriptInterface;
use Joomla\Database\DatabaseInterface;
use Joomla\Database\ParameterType;

return new class () implements InstallerScriptInterface {
    private const NEW_COMPONENT = 'com_webgclientpreview';
    private const NEW_PLUGIN    = 'webgclientpreview';
    private const NEW_ROUTINE   = 'plg_task_webgclientpreview_cleanup';
    private const NEW_TABLES    = ['links' => '#__webgclientpreview_links', 'responses' => '#__webgclientpreview_responses'];

    private const OLD_PACKAGE   = 'pkg_webganteprima';
    private const OLD_COMPONENT = 'com_webganteprima';
    private const OLD_PLUGIN    = 'webganteprima';
    private const OLD_ROUTINE   = 'plg_task_webganteprima_cleanup';
    private const OLD_TABLES    = ['links' => '#__webganteprima_links', 'responses' => '#__webganteprima_responses'];
    /** The old channel: the address written on the sites of 0.2.2 and earlier, and the same file under the new name of the repository. */
    private const OLD_CHANNELS  = ['WebG-it/webganteprima/main/updates-pkg.xml', 'WebG-it/webg-client-preview/main/updates-pkg.xml'];

    private const GROUPS = ['system', 'pagecache', 'task'];

    /** True when this package was already installed before this run (an update of the new name). */
    private bool $hadNew = false;

    public function install(InstallerAdapter $adapter): bool
    {
        return true;
    }

    public function update(InstallerAdapter $adapter): bool
    {
        return true;
    }

    public function uninstall(InstallerAdapter $adapter): bool
    {
        return true;
    }

    public function preflight(string $type, InstallerAdapter $adapter): bool
    {
        try {
            $this->hadNew = $this->extensionId('package', 'pkg_webgclientpreview') > 0;
        } catch (\Throwable $e) {
            $this->hadNew = false;
        }

        return true;
    }

    public function postflight(string $type, InstallerAdapter $adapter): bool
    {
        if ($type !== 'install' && $type !== 'update') {
            return true;
        }

        $app = Factory::getApplication();
        $app->getLanguage()->load(self::NEW_COMPONENT, JPATH_ADMINISTRATOR);

        // The old installation, if any: tables and key first (before a new key could be created), then everything else.
        $migrated = false;

        if ($this->oldInstalled()) {
            try {
                $migrated = $this->migrate();
            } catch (\Throwable $e) {
                $app->enqueueMessage(Text::sprintf('COM_WEBGCLIENTPREVIEW_MIGRATION_FAILED', $e->getMessage()), 'error');
            }
        }

        $this->ensureKey();

        // The SQL update scripts mark their ALTER statements "CAN FAIL" so that they can be run again; here we make sure nothing
        // that failed for another reason went unnoticed: every column and index of this version has to be there.
        if (!$this->ensureSchema()) {
            return false;
        }

        $this->registerActionLog(!$this->hadNew);

        if ($migrated) {
            $this->finishMigration();

            return true;
        }

        if ($this->hadNew) {
            return true;
        }

        try {
            $db = $this->db();

            foreach (self::GROUPS as $group) {
                $element = self::NEW_PLUGIN;
                $query   = $db->createQuery()
                    ->update($db->quoteName('#__extensions'))
                    ->set($db->quoteName('enabled') . ' = 1')
                    ->where($db->quoteName('type') . ' = ' . $db->quote('plugin'))
                    ->where($db->quoteName('folder') . ' = :folder')
                    ->where($db->quoteName('element') . ' = :element')
                    ->bind(':folder', $group)
                    ->bind(':element', $element);
                $db->setQuery($query)->execute();
            }
        } catch (\Throwable $e) {
            // Non-fatal: the plugins can be enabled from the Plugins manager.
        }

        return true;
    }

    /* ------------------------------------------------------------------ migration from pkg_webganteprima */

    private function db(): DatabaseInterface
    {
        return Factory::getContainer()->get(DatabaseInterface::class);
    }

    private function extensionId(string $type, string $element, string $folder = ''): int
    {
        $db    = $this->db();
        $query = $db->createQuery()
            ->select($db->quoteName('extension_id'))
            ->from($db->quoteName('#__extensions'))
            ->where($db->quoteName('type') . ' = :type')
            ->where($db->quoteName('element') . ' = :element')
            ->where($db->quoteName('folder') . ' = :folder')
            ->bind(':type', $type)
            ->bind(':element', $element)
            ->bind(':folder', $folder);

        return (int) $db->setQuery($query)->loadResult();
    }

    private function oldInstalled(): bool
    {
        try {
            if ($this->extensionId('package', self::OLD_PACKAGE) > 0 || $this->extensionId('component', self::OLD_COMPONENT) > 0) {
                return true;
            }

            foreach (self::GROUPS as $group) {
                if ($this->extensionId('plugin', self::OLD_PLUGIN, $group) > 0) {
                    return true;
                }
            }
        } catch (\Throwable $e) {
            return false;
        }

        return false;
    }

    private function tableExists(string $table): bool
    {
        $db = $this->db();

        return \in_array($db->replacePrefix($table), $db->getTableList(), true);
    }

    private function rows(string $table): int
    {
        $db = $this->db();

        return (int) $db->setQuery($db->createQuery()->select('COUNT(*)')->from($db->quoteName($table)))->loadResult();
    }

    /**
     * Moves the data and the key. False (old installation left as it is, nothing deleted) when the tables or the key cannot be
     * moved; true when the rest can follow.
     */
    private function migrate(): bool
    {
        $db = $this->db();

        // 1. Tables. The new component has just created its own, empty: they give way to the old ones (one RENAME, atomic).
        $renames = [];

        foreach (self::OLD_TABLES as $name => $old) {
            if (!$this->tableExists($old)) {
                continue;
            }

            $new = self::NEW_TABLES[$name];

            if ($this->tableExists($new)) {
                if ($this->rows($new) > 0) {
                    throw new \RuntimeException('table ' . $db->replacePrefix($new) . ' already holds data');
                }

                $db->setQuery('DROP TABLE ' . $db->quoteName($new))->execute();
            }

            $renames[] = $db->quoteName($old) . ' TO ' . $db->quoteName($new);
        }

        if ($renames) {
            $db->setQuery('RENAME TABLE ' . implode(', ', $renames))->execute();
        }

        // 2. Key of "Copy link": the very same bytes (an exclusive copy, 0600), never a new key. Without it the copies of the
        // links already sent could not be read: in that case the old installation stays.
        $oldKey = JPATH_ADMINISTRATOR . '/components/' . self::OLD_COMPONENT . '/key.php';
        $newKey = JPATH_ADMINISTRATOR . '/components/' . self::NEW_COMPONENT . '/key.php';

        if (is_file($oldKey)) {
            if (is_file($newKey)) {
                if (!hash_equals((string) hash_file('sha256', $oldKey), (string) hash_file('sha256', $newKey))) {
                    throw new \RuntimeException('a different key is already in the new component folder');
                }
            } elseif (!$this->moveKey($oldKey, $newKey)) {
                throw new \RuntimeException('the key could not be moved');
            }
        }

        return true;
    }

    /**
     * An exclusive copy of the key (never a hard link: when Joomla removes the old folder it makes each file 0777 before deleting
     * it, and a shared inode would take the new key with it). Born 0600, checked byte for byte.
     */
    private function moveKey(string $from, string $to): bool
    {
        $old = umask(0077);

        try {
            $code = @file_get_contents($from);

            if (!\is_string($code) || $code === '') {
                return false;
            }

            $h = @fopen($to, 'xb');

            if ($h === false) {
                return false;
            }

            $written = fwrite($h, $code);
            fclose($h);

            if ($written !== \strlen($code)) {
                @unlink($to);

                return false;
            }

            @chmod($to, 0600);

            return hash_equals((string) hash_file('sha256', $from), (string) hash_file('sha256', $to));
        } finally {
            umask($old);
        }
    }

    /** Everything after the data: settings, permissions, task, menus, overrides, then the old extensions go. */
    private function finishMigration(): void
    {
        $app = Factory::getApplication();
        $db  = $this->db();

        $steps = [
            'options'     => fn () => $this->copyComponent(),
            'plugins'     => fn () => $this->copyPlugins(),
            'task'        => fn () => $db->setQuery(
                $db->createQuery()->update($db->quoteName('#__scheduler_tasks'))
                    ->set($db->quoteName('type') . ' = ' . $db->quote(self::NEW_ROUTINE))
                    ->where($db->quoteName('type') . ' = ' . $db->quote(self::OLD_ROUTINE))
            )->execute(),
            'menus'       => fn () => $this->moveAdminMenus(),
            'overrides'   => fn () => $this->copyOverrides(),
        ];

        foreach ($steps as $name => $step) {
            try {
                $step();
            } catch (\Throwable $e) {
                $app->enqueueMessage(Text::sprintf('COM_WEBGCLIENTPREVIEW_MIGRATION_FAILED', $name . ': ' . $e->getMessage()), 'warning');
            }
        }

        try {
            $this->uninstallOld();
        } catch (\Throwable $e) {
            $app->enqueueMessage(Text::sprintf('COM_WEBGCLIENTPREVIEW_MIGRATION_FAILED', 'uninstall: ' . $e->getMessage()), 'warning');
        }

        try {
            $this->removeOldChannel();
        } catch (\Throwable $e) {
            // The old update site can be removed from Extensions: Update Sites.
        }

        $links   = $this->tableExists(self::NEW_TABLES['links']) ? $this->rows(self::NEW_TABLES['links']) : 0;
        $answers = $this->tableExists(self::NEW_TABLES['responses']) ? $this->rows(self::NEW_TABLES['responses']) : 0;

        $this->logMigration($links, $answers);
        $app->enqueueMessage(Text::_('COM_WEBGCLIENTPREVIEW_MIGRATED'), 'message');
    }

    /** Options and permissions of the old component. */
    private function copyComponent(): void
    {
        $db    = $this->db();
        $query = $db->createQuery()
            ->select($db->quoteName('params'))
            ->from($db->quoteName('#__extensions'))
            ->where($db->quoteName('type') . ' = ' . $db->quote('component'))
            ->where($db->quoteName('element') . ' = ' . $db->quote(self::OLD_COMPONENT));
        $params = $db->setQuery($query)->loadResult();

        // Values that are language keys of the old name (the default texts of the two customer buttons are saved as keys when the
        // options are saved) follow the keys to the new name; every other value is copied as it is.
        $data = \is_string($params) ? json_decode($params, true) : null;

        if (\is_array($data)) {
            array_walk_recursive($data, static function (&$value): void {
                if (\is_string($value) && preg_match('/^(?:COM|PLG_[A-Z]+)_WEBGANTEPRIMA(?:_[A-Z0-9_]+)?$/', $value)) {
                    $value = str_replace('WEBGANTEPRIMA', 'WEBGCLIENTPREVIEW', $value);
                }
            });
            $params = json_encode($data);
        }

        if (\is_string($params) && $params !== '' && $params !== '{}' && $params !== '[]') {
            $db->setQuery(
                $db->createQuery()->update($db->quoteName('#__extensions'))
                    ->set($db->quoteName('params') . ' = :params')
                    ->where($db->quoteName('type') . ' = ' . $db->quote('component'))
                    ->where($db->quoteName('element') . ' = ' . $db->quote(self::NEW_COMPONENT))
                    ->bind(':params', $params)
            )->execute();
        }

        $rules = $db->setQuery(
            $db->createQuery()->select($db->quoteName('rules'))->from($db->quoteName('#__assets'))
                ->where($db->quoteName('name') . ' = ' . $db->quote(self::OLD_COMPONENT))
        )->loadResult();

        if (\is_string($rules) && $rules !== '' && $rules !== '{}') {
            $db->setQuery(
                $db->createQuery()->update($db->quoteName('#__assets'))
                    ->set($db->quoteName('rules') . ' = :rules')
                    ->where($db->quoteName('name') . ' = ' . $db->quote(self::NEW_COMPONENT))
                    ->bind(':rules', $rules)
            )->execute();
        }
    }

    /** Options, enabled state, order and access of the old plugins. */
    private function copyPlugins(): void
    {
        $db = $this->db();

        foreach (self::GROUPS as $group) {
            $old = $db->setQuery(
                $db->createQuery()
                    ->select($db->quoteName(['params', 'enabled', 'ordering', 'access']))
                    ->from($db->quoteName('#__extensions'))
                    ->where($db->quoteName('type') . ' = ' . $db->quote('plugin'))
                    ->where($db->quoteName('folder') . ' = :folder')
                    ->where($db->quoteName('element') . ' = ' . $db->quote(self::OLD_PLUGIN))
                    ->bind(':folder', $group)
            )->loadObject();

            if ($old === null) {
                continue;
            }

            $params   = (string) $old->params;
            $enabled  = (int) $old->enabled;
            $ordering = (int) $old->ordering;
            $access   = (int) $old->access;

            $db->setQuery(
                $db->createQuery()->update($db->quoteName('#__extensions'))
                    ->set($db->quoteName('params') . ' = :params')
                    ->set($db->quoteName('enabled') . ' = :enabled')
                    ->set($db->quoteName('ordering') . ' = :ordering')
                    ->set($db->quoteName('access') . ' = :access')
                    ->where($db->quoteName('type') . ' = ' . $db->quote('plugin'))
                    ->where($db->quoteName('folder') . ' = :folder')
                    ->where($db->quoteName('element') . ' = ' . $db->quote(self::NEW_PLUGIN))
                    ->bind(':params', $params)
                    ->bind(':enabled', $enabled, ParameterType::INTEGER)
                    ->bind(':ordering', $ordering, ParameterType::INTEGER)
                    ->bind(':access', $access, ParameterType::INTEGER)
                    ->bind(':folder', $group)
            )->execute();
        }
    }

    /** Items of custom administrator menus that pointed to the old component (its own menu item goes with it). */
    private function moveAdminMenus(): void
    {
        $db    = $this->db();
        $newId = $this->extensionId('component', self::NEW_COMPONENT);
        $like  = 'index.php?option=' . self::OLD_COMPONENT . '%';
        $rows  = $db->setQuery(
            $db->createQuery()->select($db->quoteName(['id', 'link']))->from($db->quoteName('#__menu'))
                ->where($db->quoteName('client_id') . ' = 1')
                ->where($db->quoteName('menutype') . ' <> ' . $db->quote('main'))
                ->where($db->quoteName('link') . ' LIKE :like')
                ->bind(':like', $like)
        )->loadObjectList();

        foreach ($rows as $row) {
            $link = 'index.php?option=' . self::NEW_COMPONENT . substr((string) $row->link, \strlen('index.php?option=' . self::OLD_COMPONENT));
            $id   = (int) $row->id;
            $db->setQuery(
                $db->createQuery()->update($db->quoteName('#__menu'))
                    ->set($db->quoteName('link') . ' = :link')
                    ->set($db->quoteName('component_id') . ' = :cid')
                    ->where($db->quoteName('id') . ' = :id')
                    ->bind(':link', $link)
                    ->bind(':cid', $newId, ParameterType::INTEGER)
                    ->bind(':id', $id, ParameterType::INTEGER)
            )->execute();
        }
    }

    /**
     * Language overrides of the old keys (for example the texts of the customer buttons): the same text under the new key, added
     * to the same override file, only when the new key is not overridden yet. The old lines are left as they are.
     */
    private function copyOverrides(): void
    {
        foreach ([JPATH_SITE, JPATH_ADMINISTRATOR] as $base) {
            foreach (glob($base . '/language/overrides/*.override.ini') ?: [] as $file) {
                $text = @file_get_contents($file);

                if (!\is_string($text) || !str_contains($text, 'WEBGANTEPRIMA')) {
                    continue;
                }

                $add = [];

                if (preg_match_all('/^((?:COM|PLG_[A-Z]+)_WEBGANTEPRIMA[A-Z0-9_]*)=(.*)$/m', $text, $m, PREG_SET_ORDER)) {
                    foreach ($m as $line) {
                        $key = str_replace('WEBGANTEPRIMA', 'WEBGCLIENTPREVIEW', $line[1]);

                        if (!preg_match('/^' . preg_quote($key, '/') . '=/m', $text)) {
                            $add[] = $key . '=' . rtrim($line[2], "\r");
                        }
                    }
                }

                if ($add) {
                    @file_put_contents($file, rtrim($text, "\r\n") . "\n" . implode("\n", $add) . "\n", LOCK_EX);
                }
            }
        }
    }

    /** The old package and its children (each child also alone, if the package record is gone). */
    private function uninstallOld(): void
    {
        $installer = new Installer();
        $installer->setDatabase($this->db());

        $pkg = $this->extensionId('package', self::OLD_PACKAGE);

        if ($pkg > 0) {
            $installer->uninstall('package', $pkg);
        }

        $installer->setPackageUninstall(true);

        foreach (self::GROUPS as $group) {
            $id = $this->extensionId('plugin', self::OLD_PLUGIN, $group);

            if ($id > 0) {
                $installer->uninstall('plugin', $id);
            }
        }

        $com = $this->extensionId('component', self::OLD_COMPONENT);

        if ($com > 0) {
            $installer->uninstall('component', $com);
        }
    }

    /** The update site of the old element, if anything is left of it after the uninstall. */
    private function removeOldChannel(): void
    {
        $db  = $this->db();
        $ids = [];

        foreach (self::OLD_CHANNELS as $channel) {
            $like = '%' . $channel;
            $ids  = array_merge($ids, $db->setQuery(
                $db->createQuery()->select($db->quoteName('update_site_id'))->from($db->quoteName('#__update_sites'))
                    ->where($db->quoteName('location') . ' LIKE :like')
                    ->bind(':like', $like)
            )->loadColumn());
        }

        foreach (array_map('intval', $ids) as $id) {
            foreach (['#__update_sites_extensions', '#__updates', '#__update_sites'] as $table) {
                $db->setQuery(
                    $db->createQuery()->delete($db->quoteName($table))
                        ->where($db->quoteName('update_site_id') . ' = :id')
                        ->bind(':id', $id, ParameterType::INTEGER)
                )->execute();
            }
        }
    }

    /* ------------------------------------------------------------------ User Actions Log */

    /**
     * The extension in the User Actions Log: its name in the list of extensions and its content type; on the first install (or the
     * migration) also in the option "Events To Log" of the log, which the administrator can switch off later (an update never
     * puts it back).
     */
    private function registerActionLog(bool $first): void
    {
        try {
            $db  = $this->db();
            $ext = self::NEW_COMPONENT;

            $has = (int) $db->setQuery(
                $db->createQuery()->select('COUNT(*)')->from($db->quoteName('#__action_logs_extensions'))
                    ->where($db->quoteName('extension') . ' = :ext')->bind(':ext', $ext)
            )->loadResult();

            if ($has === 0) {
                $row = (object) ['extension' => $ext];
                $db->insertObject('#__action_logs_extensions', $row);
            }

            $alias = $ext . '.link';
            $has   = (int) $db->setQuery(
                $db->createQuery()->select('COUNT(*)')->from($db->quoteName('#__action_log_config'))
                    ->where($db->quoteName('type_alias') . ' = :alias')->bind(':alias', $alias)
            )->loadResult();

            if ($has === 0) {
                $row = (object) [
                    'type_title'   => 'link',
                    'type_alias'   => $alias,
                    'id_holder'    => 'id',
                    'title_holder' => 'article_title',
                    'table_name'   => self::NEW_TABLES['links'],
                    'text_prefix'  => 'COM_WEBGCLIENTPREVIEW',
                ];
                $db->insertObject('#__action_log_config', $row);
            }

            if (!$first) {
                return;
            }

            $params = (string) $db->setQuery(
                $db->createQuery()->select($db->quoteName('params'))->from($db->quoteName('#__extensions'))
                    ->where($db->quoteName('type') . ' = ' . $db->quote('component'))
                    ->where($db->quoteName('element') . ' = ' . $db->quote('com_actionlogs'))
            )->loadResult();
            $data = json_decode($params ?: '{}', true);

            if (!\is_array($data)) {
                return;
            }

            $list = (array) ($data['loggable_extensions'] ?? []);

            if (\in_array($ext, $list, true)) {
                return;
            }

            $list[]                      = $ext;
            $data['loggable_extensions'] = array_values($list);
            $json                        = json_encode($data);

            $db->setQuery(
                $db->createQuery()->update($db->quoteName('#__extensions'))
                    ->set($db->quoteName('params') . ' = :params')
                    ->where($db->quoteName('type') . ' = ' . $db->quote('component'))
                    ->where($db->quoteName('element') . ' = ' . $db->quote('com_actionlogs'))
                    ->bind(':params', $json)
            )->execute();
        } catch (\Throwable $e) {
            // Non-fatal: without it the actions are simply not logged.
        }
    }

    /** One line in the User Actions Log for the migration, if the log is on for this extension. */
    private function logMigration(int $links, int $answers): void
    {
        try {
            $db     = $this->db();
            $params = json_decode((string) $db->setQuery(
                $db->createQuery()->select($db->quoteName('params'))->from($db->quoteName('#__extensions'))
                    ->where($db->quoteName('type') . ' = ' . $db->quote('component'))
                    ->where($db->quoteName('element') . ' = ' . $db->quote('com_actionlogs'))
                    ->where($db->quoteName('enabled') . ' = 1')
            )->loadResult() ?: '{}', true);

            if (!\is_array($params) || !\in_array(self::NEW_COMPONENT, (array) ($params['loggable_extensions'] ?? []), true)) {
                return;
            }

            $user    = Factory::getApplication()->getIdentity();
            $message = ['action' => 'migrated', 'type' => 'COM_WEBGCLIENTPREVIEW_LOG_TYPE_LINK', 'links' => (string) $links, 'answers' => (string) $answers];

            if ($user !== null && (int) $user->id > 0) {
                $message['userid']      = (int) $user->id;
                $message['username']    = (string) $user->username;
                $message['accountlink'] = 'index.php?option=com_users&task=user.edit&id=' . (int) $user->id;
            }

            $model = Factory::getApplication()->bootComponent('com_actionlogs')->getMVCFactory()
                ->createModel('Actionlog', 'Administrator', ['ignore_request' => true]);

            if ($model !== null) {
                $model->addLog([$message], 'COM_WEBGCLIENTPREVIEW_LOG_MIGRATED', self::NEW_COMPONENT . '.link', $user !== null ? (int) $user->id : 0);
            }
        } catch (\Throwable $e) {
            // The log is a record only.
        }
    }

    /* ------------------------------------------------------------------ schema and key */

    /**
     * What the database must have after install or update: column => definition, index => definition. A missing piece is added
     * again with a plain ALTER (no CAN FAIL marker); if that fails too the installation reports an error.
     */
    private const COLUMNS = [
        'csrf_seed'        => "`csrf_seed` char(32) NOT NULL DEFAULT '' AFTER `uses`",
        'approval_status'  => "`approval_status` varchar(12) NOT NULL DEFAULT 'pending' AFTER `csrf_seed`",
        'approval_comment' => '`approval_comment` text DEFAULT NULL AFTER `approval_status`',
        'approval_at'      => '`approval_at` datetime DEFAULT NULL AFTER `approval_comment`',
        'token_enc'        => '`token_enc` varchar(255) DEFAULT NULL AFTER `token_hash`',
        'state'            => "`state` varchar(12) NOT NULL DEFAULT 'active' AFTER `approval_at`",
        'ended'            => '`ended` datetime DEFAULT NULL AFTER `state`',
        'article_title'    => "`article_title` varchar(255) NOT NULL DEFAULT '' AFTER `ended`",
        'creator_name'     => "`creator_name` varchar(190) NOT NULL DEFAULT '' AFTER `article_title`",
    ];

    private function ensureSchema(): bool
    {
        $app  = Factory::getApplication();
        $lang = $app->getLanguage();
        $lang->load('com_webgclientpreview', JPATH_ADMINISTRATOR);

        try {
            $db      = Factory::getContainer()->get(DatabaseInterface::class);
            $links   = '#__webgclientpreview_links';
            $answers = '#__webgclientpreview_responses';
            $have    = array_keys($db->getTableColumns($links, true));
            $missing = [];

            foreach (self::COLUMNS as $name => $ddl) {
                if (!\in_array($name, $have, true)) {
                    $missing[$name] = 'ALTER TABLE ' . $db->quoteName($links) . ' ADD COLUMN ' . $ddl;
                }
            }

            $keys = array_map(static fn ($k) => $k->Key_name ?? '', (array) $db->getTableKeys($answers));

            if (!\in_array('idx_link_id', $keys, true)) {
                $missing['idx_link_id'] = 'ALTER TABLE ' . $db->quoteName($answers) . ' ADD INDEX `idx_link_id` (`link_id`, `id`)';
            }

            $linkKeys = array_map(static fn ($k) => $k->Key_name ?? '', (array) $db->getTableKeys($links));

            if (!\in_array('idx_state', $linkKeys, true)) {
                $missing['idx_state'] = 'ALTER TABLE ' . $db->quoteName($links) . ' ADD INDEX `idx_state` (`state`, `ended`)';
            }

            foreach ($missing as $name => $sql) {
                try {
                    $db->setQuery($sql)->execute();
                } catch (\Throwable $e) {
                    $app->enqueueMessage(Text::sprintf('COM_WEBGCLIENTPREVIEW_SCHEMA_REPAIR_FAILED', $name, $e->getMessage()), 'error');

                    return false;
                }
            }

            // The title of the article and the name of whoever made the link are kept on the link (for the history, also after the
            // article is deleted): fill the empty ones. Never touches a link that already has them.
            $db->setQuery(
                'UPDATE ' . $db->quoteName($links) . ' AS l INNER JOIN ' . $db->quoteName('#__content') . ' AS c ON c.`id` = l.`article_id`'
                . ' SET l.`article_title` = LEFT(c.`title`, 255) WHERE l.`article_title` = ' . $db->quote('')
            )->execute();
            $db->setQuery(
                'UPDATE ' . $db->quoteName($links) . ' AS l INNER JOIN ' . $db->quoteName('#__users') . ' AS u ON u.`id` = l.`created_by`'
                . ' SET l.`creator_name` = LEFT(u.`name`, 190) WHERE l.`creator_name` = ' . $db->quote('')
            )->execute();
        } catch (\Throwable $e) {
            $app->enqueueMessage(Text::sprintf('COM_WEBGCLIENTPREVIEW_SCHEMA_REPAIR_FAILED', '-', $e->getMessage()), 'error');

            return false;
        }

        return true;
    }

    private function ensureKey(): void
    {
        $old = umask(0077);

        try {
            $dir  = JPATH_ADMINISTRATOR . '/components/com_webgclientpreview';
            $file = $dir . '/key.php';

            if (is_file($file) || !is_dir($dir) || !\function_exists('random_bytes')) {
                return;
            }

            $code = "<?php\n\\defined('_JEXEC') or die;\n\nreturn '" . base64_encode(random_bytes(32)) . "';\n";
            $tmp  = $file . '.' . bin2hex(random_bytes(6)) . '.tmp';
            $h    = @fopen($tmp, 'xb');

            if ($h === false) {
                return;
            }

            fwrite($h, $code);
            fclose($h);

            // link() never replaces an existing file; without hard links the key is created exclusively.
            if (!@link($tmp, $file) && !is_file($file)) {
                $h = @fopen($file, 'xb');

                if ($h !== false) {
                    fwrite($h, $code);
                    fclose($h);
                }
            }

            @unlink($tmp);
        } catch (\Throwable $e) {
            // Non-fatal: the key is created at the first link if it can be.
        } finally {
            umask($old);
        }
    }
};
