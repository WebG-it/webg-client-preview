#!/usr/bin/env python3
"""The key file: twelve processes create it at the same moment (as www-data, on the test site) -> one key for all, mode 600, no
temporary file left; an existing key is never replaced; a damaged file is left alone (feature off), never overwritten."""
import re, subprocess, sys
import t_frontend as T

C = 'joomla-prove-j6-1'
KEY = '/var/www/html/administrator/components/com_webgclientpreview/key.php'
results = []


def check(name, ok, info=''):
    results.append(ok)
    print(('PASS ' if ok else 'FAIL ') + name + (' | ' + info if info else ''))


def sh(*a):
    r = subprocess.run(a, capture_output=True, text=True)
    return r.stdout + r.stderr


PHP = ('define("_JEXEC",1); define("JPATH_ADMINISTRATOR","/var/www/html/administrator"); '
       'require "/var/www/html/administrator/components/com_webgclientpreview/src/Service/KeyStore.php"; '
       '$k = WebG\\Component\\Webgclientpreview\\Administrator\\Service\\KeyStore::loadOrCreate(); echo $k === null ? "NULL" : sha1($k);')


def run_many(n):
    ps = [subprocess.Popen(['sudo', 'docker', 'exec', '-u', 'www-data', C, 'php', '-r', PHP], stdout=subprocess.PIPE, text=True) for _ in range(n)]
    return [p.communicate()[0].strip() for p in ps]


def main():
    keep = sh('sudo', 'docker', 'exec', C, 'cat', KEY)
    sh('sudo', 'docker', 'exec', C, 'rm', '-f', KEY)
    out = run_many(12)
    check('twelve simultaneous creations give one and the same key', len(set(out)) == 1 and out[0] != 'NULL', str(set(out))[:60])
    mode = sh('sudo', 'docker', 'exec', C, 'stat', '-c', '%a %U', KEY).strip()
    check('key file mode 600, web user', mode.startswith('600') and 'www-data' in mode, mode)
    left = sh('sudo', 'docker', 'exec', C, 'sh', '-c', 'ls /var/www/html/administrator/components/com_webgclientpreview | grep -c "\\.tmp$"').strip()
    check('no temporary file left behind', left == '0', left)
    body = sh('sudo', 'docker', 'exec', C, 'cat', KEY)
    check('the file is the guarded PHP file', body.startswith("<?php\n\\defined('_JEXEC') or die;"))
    again = run_many(4)
    check('an existing key is not replaced', set(again) == set(out))
    # a damaged file is never overwritten
    sh('sudo', 'docker', 'exec', C, 'sh', '-c', 'echo damaged > ' + KEY)
    dmg = run_many(2)
    still = sh('sudo', 'docker', 'exec', C, 'cat', KEY).strip()
    check('a damaged key file is left alone (feature off, nothing overwritten)', set(dmg) == {'NULL'} and still == 'damaged', str(set(dmg)))
    sh('sudo', 'docker', 'exec', C, 'rm', '-f', KEY)
    run_many(1)
    print('\n%d/%d passed' % (sum(results), len(results)))
    sys.exit(0 if all(results) else 1)


main()
