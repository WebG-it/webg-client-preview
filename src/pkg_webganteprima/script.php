<?php

/**
 * @package     pkg_webganteprima
 * @copyright   (C) 2026 Marco Galassi / WebG
 * @license     GNU General Public License version 2 or later
 *
 * On a NEW install the plugins of the package are switched on (Joomla installs plugins disabled).
 * An update never touches the enabled state: a site that switched one off keeps it off.
 */

\defined('_JEXEC') or die;

use Joomla\CMS\Factory;
use Joomla\CMS\Installer\InstallerAdapter;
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
};
