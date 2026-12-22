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
