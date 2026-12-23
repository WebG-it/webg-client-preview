#!/usr/bin/env python3
"""An SEO extension writes its JSON-LD and Open Graph tags AFTER our plugin (4SEO does it in its own onAfterRender). The fixture
plugin plg_system_wgpsim reproduces that order (priority -100, below the lowest) and writes the page address, token included,
with escaped slashes (json_encode style) and with ?wgp as the ONLY parameter. The preview must send none of them with the token.
Installs the fixture on the test site and removes it at the end."""
import io, os, re, subprocess, sys, zipfile
import t_frontend as T

C = 'joomla-prove-j6-1'
FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fixtures', 'plg_system_wgpsim')
results = []


def check(name, ok, info=''):
    ok = bool(ok)
    results.append(ok)
    print(('PASS ' if ok else 'FAIL ') + name + (' | ' + info if info else ''))


def cli(*a):
    r = subprocess.run(['sudo', 'docker', 'exec', '-u', 'www-data', C, 'php', 'cli/joomla.php', *a], capture_output=True, text=True)
    return r.stdout + r.stderr


def main():
    z = '/tmp/claude-1001/wgpsim.zip' if os.path.isdir('/tmp/claude-1001') else '/tmp/wgpsim.zip'
    with zipfile.ZipFile(z, 'w', zipfile.ZIP_DEFLATED) as zf:
        for base, _, files in os.walk(FIX):
            for f in files:
                full = os.path.join(base, f)
                zf.write(full, os.path.relpath(full, FIX))
    subprocess.run(['sudo', 'docker', 'cp', z, C + ':/tmp/wgpsim.zip'])
    subprocess.run(['sudo', 'docker', 'exec', C, 'chown', 'www-data', '/tmp/wgpsim.zip'])
    cli('extension:install', '--path=/tmp/wgpsim.zip')
    eid = T.sql("SELECT extension_id FROM jp_extensions WHERE element='wgpsim' AND folder='system'").strip()
    cli('extension:enable', eid)
    import time; time.sleep(3)
    A = T.IDS['A']
    try:
        T.sql("DELETE FROM jp_webgclientpreview_links WHERE %s" % T.SC)
        tok = T.new_token(); T.seed(A, tok)
        # on the preview, with the simulated SEO extension
        s, h, b = T.get('/?option=com_content&view=article&id=%d&catid=2&wgpsim=1&wgp=%s' % (A, tok))
        blocks = re.findall(r'<script[^>]*4SEO_structured_data_page[^>]*>.*?</script>', b, re.S)
        check('the simulated SEO block is on the page (after our plugin ran)', s == 200 and len(blocks) == 1 and 'schema.org' in blocks[0], 'status %s, %d block(s)' % (s, len(blocks)))
        check('JSON-LD of the SEO extension: no token (escaped slashes, three urls)', blocks and 'wgp=' not in blocks[0] and tok not in blocks[0], blocks[0][-160:] if blocks else '')
        check('JSON-LD: the address is kept, only the parameter is cut', blocks and blocks[0].count('127.0.0.1') >= 3 and 'wgpsim=1' in blocks[0])
        metas = re.findall(r'<meta[^>]*(?:og:url|twitter:url)[^>]*>', b)
        check('og:url and twitter:url written by the SEO extension: no token', len(metas) == 2 and all('wgp=' not in m for m in metas))
        check('the page itself works (banner, preview headers)', 'id="wgp-banner"' in b and h.get('referrer-policy') == 'no-referrer')
        # the page without a valid token is untouched by us (the SEO block is whatever it is)
        s2, h2, b2 = T.get('/?option=com_content&view=article&id=%d&catid=2&wgpsim=1&wgp=%s' % (T.IDS['PUB'], T.new_token()))
        check('a published article with a bad token: served normally', s2 == 200 and 'Testo pubblico' in b2)
    finally:
        T.sql("DELETE FROM jp_webgclientpreview_links WHERE %s" % T.SC)
        cli('extension:remove', eid, '-n')
    print('\n%d/%d passed' % (sum(results), len(results)))
    sys.exit(0 if all(results) else 1)


main()
