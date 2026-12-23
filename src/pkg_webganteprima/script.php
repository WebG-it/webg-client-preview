<?php

/**
 * @package     pkg_webganteprima
 * @copyright   (C) 2026 Marco Galassi / WebG
 * @license     GNU General Public License version 2 or later
 *
 * On a NEW install the plugins of the package are switched on (Joomla installs plugins disabled).
 * An update never touches the enabled state: a site that switched one off keeps it off.
 * Install and update create the key of the "Copy link" button (32 random bytes, a PHP file of the component folder that
 * the manifest does not list) ONLY if it does not exist: an existing key is never replaced.
 */

\defined('_JEXEC') or die;

use Joomla\CMS\Factory;
use Joomla\CMS\Installer\InstallerAdapter;
use Joomla\CMS\Language\Text;
use Joomla\CMS\Installer\InstallerScriptInterface;
use Joomla\Database\DatabaseInterface;

return new class () implements InstallerScriptInterface {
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
        return true;
    }

    public function postflight(string $type, InstallerAdapter $adapter): bool
    {
        if ($type === 'install' || $type === 'update') {
            $this->ensureKey();

            // The SQL update scripts mark their ALTER statements "CAN FAIL" so that they can be run again; here we make sure nothing
            // that failed for another reason went unnoticed: every column and index of this version has to be there.
            if (!$this->ensureSchema()) {
                return false;
            }
        }

        if ($type !== 'install') {
            return true;
        }

        try {
            $db = Factory::getContainer()->get(DatabaseInterface::class);

            foreach (['system', 'pagecache', 'task'] as $group) {
                $element = 'webganteprima';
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
        $lang->load('com_webganteprima', JPATH_ADMINISTRATOR);

        try {
            $db      = Factory::getContainer()->get(DatabaseInterface::class);
            $links   = '#__webganteprima_links';
            $answers = '#__webganteprima_responses';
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
                    $app->enqueueMessage(Text::sprintf('COM_WEBGANTEPRIMA_SCHEMA_REPAIR_FAILED', $name, $e->getMessage()), 'error');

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
            $app->enqueueMessage(Text::sprintf('COM_WEBGANTEPRIMA_SCHEMA_REPAIR_FAILED', '-', $e->getMessage()), 'error');

            return false;
        }

        return true;
    }

    private function ensureKey(): void
    {
        $old = umask(0077);

        try {
            $dir  = JPATH_ADMINISTRATOR . '/components/com_webganteprima';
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
