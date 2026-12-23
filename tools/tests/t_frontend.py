#!/usr/bin/env python3
"""Frontend cases on the Joomla 6 test site (joomla-prove-j6). Seeds its own rows, prints one line per case.
Needs: sudo docker, the test site on 127.0.0.1:8092, articles seeded as in docs/PROVE.md (ids via --ids)."""
import hashlib, os, re, secrets, subprocess, sys, base64, urllib.request, urllib.error

BASE = os.environ.get('WGP_BASE', 'http://127.0.0.1:8092')
DB = os.environ.get('WGP_DB', 'joomla-prove-j6-db-1')
SC = 'article_id IN (695,696,697,698,699,700)'   # every query on the links table is limited to the test articles
IDS = dict(A=695, B=696, FUT=697, PUB=698, CATNP=699, REG=700)


def sql(q):
    """Run SQL on the test database (statement on stdin, so no shell expansion touches it)."""
    r = subprocess.run(['sudo', 'docker', 'exec', '-i', DB, 'sh', '-c', 'mariadb -uroot -p"$MARIADB_ROOT_PASSWORD" joomla -N'], input=q, capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(r.stderr)
    return r.stdout


def new_token():
    return base64.urlsafe_b64encode(secrets.token_bytes(32)).decode().rstrip('=')


def seed(article, token, days=15):
    h = hashlib.sha256(token.encode()).hexdigest()
    sql("INSERT INTO jp_webgclientpreview_links (article_id,token_hash,label,created,created_by,expires) VALUES (%d,'%s','test',UTC_TIMESTAMP(),709,DATE_ADD(UTC_TIMESTAMP(),INTERVAL %d DAY))" % (article, h, days))
    return h


def get(url, headers=None):
    req = urllib.request.Request(BASE + url, headers=dict({'X-Forwarded-Proto': 'https', 'User-Agent': 'wgp-test'}, **(headers or {})))

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):
            return None
    op = urllib.request.build_opener(NoRedirect)
    try:
        r = op.open(req, timeout=30)
        return r.status, dict((k.lower(), v) for k, v in r.getheaders()), r.read().decode('utf-8', 'replace')
    except urllib.error.HTTPError as e:
        return e.code, dict((k.lower(), v) for k, v in e.headers.items()), e.read().decode('utf-8', 'replace')


def url(aid, token=None, sef=False):
    u = '/?option=com_content&view=article&id=%d&catid=2' % aid
    return u + ('&wgp=' + token if token is not None else '')


results = []


def check(name, ok, info=''):
    results.append(ok)
    print(('PASS ' if ok else 'FAIL ') + name + (' | ' + info if info else ''))


def norm(body):
    return re.sub(r'\s+', ' ', re.sub(r'(?i)<(script|style)[^>]*>.*?</\1>', '', body, flags=re.S))[:100000]


def main():
    sql("DELETE FROM jp_webgclientpreview_links WHERE %s" % SC)
    A, B = IDS['A'], IDS['B']

    # baseline: what any visitor gets for an unpublished article
    s0, h0, b0 = get(url(A))
    check('no token: 404, no secret', s0 == 404 and 'Testo segreto A' not in b0, 'status %s' % s0)

    t = new_token(); seed(A, t)
    hits_before = sql("SELECT hits FROM jp_content WHERE id=%d" % A).strip()
    s, h, b = get(url(A, t))
    check('valid token: 200 and article shown', s == 200 and 'Testo segreto A' in b, 'status %s' % s)
    check('valid token: banner', 'id="wgp-banner"' in b and 'Anteprima, non pubblicato' in b or 'Preview, not published' in b)
    check('valid token: noindex meta', re.search(r'<meta name="robots" content="noindex, nofollow', b) is not None)
    check('valid token: X-Robots-Tag', 'noindex' in h.get('x-robots-tag', ''), h.get('x-robots-tag', ''))
    check('valid token: Referrer-Policy no-referrer', h.get('referrer-policy') == 'no-referrer', h.get('referrer-policy', ''))
    check('valid token: Cache-Control no-store', 'no-store' in h.get('cache-control', ''), h.get('cache-control', ''))
    check('valid token: no session cookie giving rights', 'set-cookie' not in h or 'joomla_user_state=logged_in' not in h.get('set-cookie', ''), h.get('set-cookie', '-')[:60])
    used = sql("SELECT uses FROM jp_webgclientpreview_links WHERE article_id=%d" % A).strip()
    check('valid token: use counted', used == '1', used)
    hits = sql("SELECT hits FROM jp_content WHERE id=%d" % A).strip()
    check('valid token: article hit counter untouched by the preview', hits == hits_before, '%s -> %s' % (hits_before, hits))

    # the address with the token is not copied into the metadata meant for others (og:url, twitter:url, JSON-LD url)
    orig = sql("SELECT introtext FROM jp_content WHERE id=%d" % A).rstrip('\n')
    tm = new_token(); seed(A, tm)
    inj = ('<meta property="og:url" content="https://example.test/x?wgp=%(t)s"><meta name="twitter:url" content="https://example.test/x?a=1&amp;wgp=%(t)s">'
           '<script type="application/ld+json">{"@type":"Article","url":"https:\\/\\/example.test\\/x?wgp=%(t)s","mainEntityOfPage":{"@id":"https://example.test/x?b=2\\u0026wgp=%(t)s"}}</script><p>Testo segreto A</p>') % {'t': tm}
    sql("UPDATE jp_content SET introtext='%s' WHERE id=%d" % (inj.replace("\\", "\\\\").replace("'", "''"), A))
    try:
        s, h, b = get(url(A, tm))
        metas = re.findall(r'<meta[^>]*(?:og:url|twitter:url)[^>]*>', b)
        ld = [x for x in re.findall(r'<script[^>]*application/ld\+json[^>]*>.*?</script>', b, re.S) if 'example.test' in x]
        check('og:url and twitter:url are present and carry no token', len(metas) == 2 and all('wgp=' not in m for m in metas) and 'example.test/x' in metas[0], str(len(metas)))
        check('JSON-LD urls (plain and escaped) carry no token', len(ld) == 1 and 'wgp=' not in ld[0] and 'example.test' in ld[0] and 'b=2' in ld[0], ld[0][:120] if ld else 'no ld+json')
        check('the page itself still works', s == 200 and 'wgp-banner' in b)
    finally:
        sql("UPDATE jp_content SET introtext='%s' WHERE id=%d" % (orig.replace("\\", "\\\\").replace("'", "''"), A))
        sql("DELETE FROM jp_webgclientpreview_links WHERE %s" % SC)

    # JSON-LD with the five forms of the separator: no token left, no separator left behind
    tj = new_token(); seed(A, tj)
    seps = ['&', '&amp;', '%26', '\\\\u0026', '\\\\u0026amp;']
    urls = []
    for i, sp in enumerate(seps):
        urls.append('"u%d":"https:\\\\/\\\\/example.test\\\\/p%d?catid=2%swgp=%s"' % (i, i, sp, tj))
        urls.append('"v%d":"https:\\\\/\\\\/example.test\\\\/q%d?wgp=%s%sz=1"' % (i, i, tj, sp))
        urls.append('"w%d":"https:\\\\/\\\\/example.test\\\\/r%d?wgp=%s"' % (i, i, tj))
    injj = '<script type="application/ld+json">{' + ','.join(urls) + '}</script><p>Testo segreto A</p>'
    sql("UPDATE jp_content SET introtext='%s' WHERE id=%d" % (injj.replace("\\", "\\\\").replace("'", "''"), A))
    try:
        s, h, b = get(url(A, tj))
        lds = [x for x in re.findall(r'<script[^>]*application/ld\+json[^>]*>.*?</script>', b, re.S) if 'example.test' in x]
        ld = lds[0] if lds else ''
        check('JSON-LD: no "wgp=" in any of the 15 urls (5 separator forms, wgp first, middle and last)', len(lds) == 1 and 'wgp=' not in ld and tj not in ld, ld[:100])
        check('JSON-LD: nothing but the parameter was cut', ('catid=2"' in ld) and ('?z=1"' in ld) and ('r0"' in ld or '\\/r0' in ld) and not re.search(r'(&amp;|&|%26|u0026|u0026amp;)"', ld), '')
    finally:
        sql("UPDATE jp_content SET introtext='%s' WHERE id=%d" % (orig.replace("\\", "\\\\").replace("'", "''"), A))
        sql("DELETE FROM jp_webgclientpreview_links WHERE %s" % SC)

    # the token does not open other content
    s, h, b = get(url(B, t))
    check('token of A on article B: 404, same as standard', s == 404 and 'Testo segreto B' not in b and s == get(url(B))[0])
    s, h, b = get(url(IDS['CATNP'], t))
    check('token of A on article in unpublished category: 404', s == 404 and 'Testo cat np' not in b)
    s, h, b = get('/?option=com_content&view=category&id=2&wgp=' + t)
    check('token on a category list does not list drafts', 'Testo segreto' not in b and 'WGP bozza' not in b)
    s, h, b = get('/?option=com_content&view=featured&wgp=' + t)
    check('token on featured: no drafts', 'WGP bozza' not in b)

    # wrong tokens: indistinguishable from no token
    base_norm = norm(b0)
    bad = {
        'random well-formed': new_token(),
        'tampered last char': t[:-1] + ('A' if t[-1] != 'A' else 'B'),
        'too short': t[:-1],
        'too long': t + 'A',
        'bad alphabet': t[:-3] + '!!!',
        'sql-ish': "' OR 1=1 -- ",
        'array': None,
    }
    for name, tk in bad.items():
        if tk is None:
            s, h, b = get(url(A) + '&wgp[]=' + t)
        else:
            s, h, b = get(url(A, urllib.request.quote(tk, safe='')))
        same = (s == s0 and 'Testo segreto A' not in b and norm(b) == base_norm)
        check('bad token (%s): same 404 as standard' % name, same, 'status %s' % s)
        check('bad token (%s): same headers as standard' % name, all(h.get(k) == h0.get(k) for k in ('x-robots-tag', 'referrer-policy', 'cache-control')))

    # scheduled article (future publish_up) and an already visible one
    t2 = new_token(); seed(IDS['FUT'], t2)
    s, h, b = get(url(IDS['FUT']))
    check('scheduled article, no token: 404', s == 404)
    s, h, b = get(url(IDS['FUT'], t2))
    check('scheduled article, valid token: 200', s == 200 and 'Testo futuro' in b)
    t3 = new_token(); seed(IDS['PUB'], t3)
    s, h, b = get(url(IDS['PUB'], t3))
    check('already published: normal page, no banner, no noindex header', s == 200 and 'Testo pubblico' in b and 'wgp-banner' not in b and h.get('referrer-policy') != 'no-referrer')

    # access level: token does not lift it
    t4 = new_token(); seed(IDS['REG'], t4)
    s, h, b = get(url(IDS['REG'], t4))
    check('access level Registered: not shown to a guest even with token', 'Testo registrato' not in b, 'status %s' % s)

    # expired, then revoked
    t5 = new_token(); seed(A, t5, days=-1)
    s, h, b = get(url(A, t5))
    check('expired token: 404', s == 404 and 'Testo segreto A' not in b)
    sql("DELETE FROM jp_webgclientpreview_links WHERE article_id=%d" % A)
    s, h, b = get(url(A, t))
    check('revoked token: 404', s == 404 and 'Testo segreto A' not in b)

    # article becomes public: token not needed
    sql("UPDATE jp_content SET state=1 WHERE id=%d" % B)
    s, h, b = get(url(B))
    check('article published later: visible to everybody', s == 200 and 'Testo segreto B' in b)
    sql("UPDATE jp_content SET state=0 WHERE id=%d" % B)

    # neighbours: Page Navigation must not name other drafts of the category
    sql("UPDATE jp_content SET attribs='%s' WHERE id IN (%d,%d,%d,%d)" % ('{"show_item_navigation":"1"}', A, B, IDS['FUT'], IDS['PUB']))
    try:
        sql("DELETE FROM jp_webgclientpreview_links WHERE %s" % SC)
        tn = new_token(); seed(A, tn)
        s, h, b = get(url(A, tn))
        check('preview page does not name other drafts (Page Navigation on)', s == 200 and 'Testo segreto A' in b and 'WGP bozza B' not in b and 'WGP programmato' not in b and 'pagenavigation' not in b, 'status %s' % s)
    finally:
        sql("UPDATE jp_content SET attribs='{}' WHERE id IN (%d,%d,%d,%d)" % (A, B, IDS['FUT'], IDS['PUB']))
        sql("DELETE FROM jp_webgclientpreview_links WHERE %s" % SC)

    # trashed (-2): refused. archived (2): visible, so no banner, no grant
    sql("UPDATE jp_content SET state=-2 WHERE id=%d" % B)
    tt = new_token(); seed(B, tt)
    s, h, b = get(url(B, tt))
    check('trashed article with a valid token: 404', s == 404 and 'Testo segreto B' not in b, 'status %s' % s)
    sql("UPDATE jp_content SET state=0 WHERE id=%d" % B)
    sql("UPDATE jp_content SET state=2 WHERE id=%d" % IDS['PUB'])
    ta = new_token(); seed(IDS['PUB'], ta)
    s, h, b = get(url(IDS['PUB'], ta))
    check('archived article: normal page, no banner, no preview headers', s == 200 and 'wgp-banner' not in b and h.get('referrer-policy') != 'no-referrer')
    sql("UPDATE jp_content SET state=1 WHERE id=%d" % IDS['PUB'])
    sql("DELETE FROM jp_webgclientpreview_links WHERE %s" % SC)

    # stored value is a hash, never the token
    t6 = new_token(); seed(A, t6)
    stored = sql("SELECT GROUP_CONCAT(token_hash) FROM jp_webgclientpreview_links WHERE %s" % SC)
    check('database holds only hashes', t6 not in stored and hashlib.sha256(t6.encode()).hexdigest() in stored)
    sql("DELETE FROM jp_webgclientpreview_links WHERE %s" % SC)

    print('\n%d/%d passed' % (sum(results), len(results)))
    sys.exit(0 if all(results) else 1)


if __name__ == '__main__':
    main()
