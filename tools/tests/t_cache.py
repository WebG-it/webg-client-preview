#!/usr/bin/env python3
"""With the page cache plugin ON and global caching ON (conservative, then progressive): a previewed page must not be
cached, a revoked link must stop at once, and a plain visit must never get the draft. Also shows what the pagecache
plugin of the package is for (run with --without-pagecache-plugin)."""
import subprocess, sys
import t_frontend as T

C = 'joomla-prove-j6-1'


def cli(*a):
    r = subprocess.run(['sudo', 'docker', 'exec', '-u', 'www-data', C, 'php', 'cli/joomla.php', *a], capture_output=True, text=True)
    return r.stdout + r.stderr


def ext_id(element, folder):
    return T.sql("SELECT extension_id FROM jp_extensions WHERE type='plugin' AND element='%s' AND folder='%s'" % (element, folder)).strip()


def run(label):
    A = T.IDS['A']
    T.sql("DELETE FROM jp_webgclientpreview_links WHERE %s" % T.SC)
    t = T.new_token(); T.seed(A, t)
    s1, h1, b1 = T.get(T.url(A, t)); s2, h2, b2 = T.get(T.url(A, t))
    ok1 = s1 == 200 and s2 == 200 and 'Testo segreto A' in b2 and 'wgp-banner' in b2
    T.sql("DELETE FROM jp_webgclientpreview_links WHERE %s" % T.SC)
    s3, h3, b3 = T.get(T.url(A, t))
    s4, h4, b4 = T.get(T.url(A))
    print(('PASS ' if ok1 else 'FAIL ') + label + ': preview served twice')
    ok2 = s3 == 404 and 'Testo segreto A' not in b3
    print(('PASS ' if ok2 else 'FAIL ') + label + ': after revocation the same URL is 404 (no stale cached copy)')
    ok3 = s4 == 404 and 'Testo segreto A' not in b4
    print(('PASS ' if ok3 else 'FAIL ') + label + ': plain URL of the draft is 404')
    # the public article cached by a normal visit does not get banner/noindex from a previous preview
    s5, h5, b5 = T.get(T.url(T.IDS['PUB']))
    ok4 = s5 == 200 and 'wgp-banner' not in b5
    print(('PASS ' if ok4 else 'FAIL ') + label + ': published article unaffected')
    return ok1 and ok2 and ok3 and ok4


def main():
    without = '--without-pagecache-plugin' in sys.argv
    cache_id, pc_id = ext_id('cache', 'system'), ext_id('webgclientpreview', 'pagecache')
    cli('extension:enable', cache_id)
    if without:
        cli('extension:disable', pc_id)
    res = []
    for mode in ('1', '2'):
        cli('config:set', 'caching=' + mode)
        subprocess.run(['sudo', 'docker', 'exec', C, 'sh', '-c', 'find cache administrator/cache -type f -name "*.php" -o -type f -name "*.cache" 2>/dev/null | head -0'])
        res.append(run('caching=%s page cache plugin on%s' % (mode, ', pagecache plugin OFF' if without else '')))
    cli('config:set', 'caching=0')
    cli('extension:disable', cache_id)
    if without:
        cli('extension:enable', pc_id)
    T.sql("DELETE FROM jp_webgclientpreview_links WHERE %s" % T.SC)
    sys.exit(0 if all(res) else 1)


main()
