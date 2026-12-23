#!/usr/bin/env python3
"""Upgrade from the previous release (git ref, default the tag v0.1.0) to the package in dist/ on the Joomla 6 test site, with links
that already exist: they must keep working, the new column and the key must appear, an existing key must survive a
reinstall, old links get a disabled Copy button, new ones an enabled one. Env: WGP_USER, WGP_PASS."""
import glob, hashlib, os, re, subprocess, sys, tempfile, time
import t_frontend as T
import t_backend as Bk

C = 'joomla-prove-j6-1'
KEY = '/var/www/html/administrator/components/com_webganteprima/key.php'
results = []


def check(name, ok, info=''):
    results.append(ok)
    print(('PASS ' if ok else 'FAIL ') + name + (' | ' + info if info else ''))


def sh(*a, inp=None):
    r = subprocess.run(a, capture_output=True, text=True, input=inp)
    return r.stdout + r.stderr


def cli(*a):
    return sh('sudo', 'docker', 'exec', '-u', 'www-data', C, 'php', 'cli/joomla.php', *a)


def install(zipf):
    sh('sudo', 'docker', 'cp', zipf, C + ':/tmp/up.zip')
    sh('sudo', 'docker', 'exec', C, 'chown', 'www-data', '/tmp/up.zip')
    out = cli('extension:install', '--path=/tmp/up.zip')
    time.sleep(4)   # let opcache revalidate the replaced files (it checks timestamps every 2 seconds)
    return out


def pkg_id():
    return T.sql("SELECT extension_id FROM jp_extensions WHERE element='pkg_webganteprima' AND type='package'").strip()


def main():
    ref = sys.argv[1] if len(sys.argv) > 1 else 'v0.1.0'
    here = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
    new_zip = sorted(glob.glob(os.path.join(here, 'dist', 'pkg_webganteprima-*.zip')), key=lambda p: [int(x) for x in re.findall(r'\d+', os.path.basename(p))])[-1]
    old_dir = tempfile.mkdtemp(prefix='wgp_old_')
    arch = subprocess.run(['git', '-C', here, 'archive', ref], capture_output=True).stdout
    subprocess.run(['tar', '-x', '-C', old_dir], input=arch)
    subprocess.run([sys.executable, os.path.join(old_dir, 'tools', 'build.py')], capture_output=True, cwd=old_dir)
    old_zip = sorted(glob.glob(os.path.join(old_dir, 'dist', 'pkg_webganteprima-*.zip')), key=lambda p: [int(x) for x in re.findall(r'\d+', os.path.basename(p))])[-1]
    print('from %s to %s' % (os.path.basename(old_zip), os.path.basename(new_zip)))

    # clean slate: old release installed
    if pkg_id():
        cli('extension:remove', pkg_id(), '-n')
    out = install(old_zip)
    check('previous release installed', 'successfully' in out, out.strip().splitlines()[-1] if out.strip() else '')
    has_col = T.sql("SHOW COLUMNS FROM jp_webganteprima_links LIKE 'token_enc'").strip()
    prev_has_enc = has_col != '' and os.environ.get('WGP_SEED_ONLY') != '1'
    print('previous release %s a token_enc column' % ('has' if prev_has_enc else 'has no'))
    prev_has_col = has_col != ''
    if not prev_has_col:
        check('previous release has no key file', sh('sudo', 'docker', 'exec', C, 'ls', KEY).find('No such') >= 0)

    # links made by the previous release: 5 through its window (3 on A with different durations, 1 on B, 1 on the scheduled
    # article) and 1 hash-only row, as 0.1.0 stores them. They are the links already sent to customers.
    A, B, FUT = T.IDS['A'], T.IDS['B'], T.IDS['FUT']
    T.sql("DELETE FROM jp_webganteprima_links WHERE %s" % T.SC)
    s, ok = Bk.login(os.environ['WGP_USER'], os.environ['WGP_PASS'])
    admin = Bk.BASE + '/administrator/index.php'
    post = admin + '?option=com_webganteprima&tmpl=component'
    win = admin + '?option=com_webganteprima&view=link&tmpl=component&article_id=%d'
    sent = []   # (article, full url as sent, token)
    # WGP_SEED_ONLY=1: every link is a hash-only row (as the links already sent to customers are stored), for an environment where the
    # previous release cannot create links (a PHP without ext-sodium and a release before 0.1.4).
    seed_only = os.environ.get('WGP_SEED_ONLY') == '1'
    for art, days in ((A, 3), (A, 15), (A, 60), (B, 15), (FUT, 15)):
        if seed_only:
            tk = T.new_token(); T.seed(art, tk, days=days)
            u = Bk.BASE + T.url(art, tk)
        else:
            tok = Bk.form_token(s.get(win % art).text)
            r = s.post(post, data={'task': 'link.generate', 'article_id': art, 'days': days, 'label': 'wgptest-0.1.0', tok: '1'})
            m = re.search(r'id="wgp-new-link"[^>]*value="([^"]+)"', r.text)
            u = m.group(1).replace('&amp;', '&') if m else ''
        sent.append((art, u, u.split('wgp=')[-1]))
    t_hash_only = T.new_token(); T.seed(A, t_hash_only, days=20)
    sent.append((A, T.url(A, t_hash_only), t_hash_only))
    check('six links created by the previous release', all(u for _, u, _ in sent) and len(sent) == 6)
    recover_before = os.environ.get('WGP_RECOVER_BEFORE') == '1'
    if recover_before:
        # in the previous release (0.1.1 or later): recover every link already sent, as Marco did on the real site
        for art, u, tk in sent:
            tk_csrf = Bk.form_token(s.get(win % art).text)
            s.post(post, data={'task': 'link.recover', 'article_id': art, 'pasted': u, tk_csrf: '1'})
        got = T.sql("SELECT COUNT(*) FROM jp_webganteprima_links WHERE token_enc IS NOT NULL AND %s" % T.SC).strip()
        check('all six links recovered in the previous release (a copy each)', got == '6', got)
    # a release that already has the answers (0.2.0 and later): the customers answered some of the links, with reasons; they must
    # survive the upgrade untouched (these are the answers a real site has)
    has_appr = T.sql("SHOW COLUMNS FROM jp_webganteprima_links LIKE 'approval_status'").strip() != ''
    if has_appr:
        import t_approval as Ap
        Ap.options(enabled=1, per_hour=50, extra='')
        for idx, plan in ((1, [('changes', 'motivo vecchio uno'), ('approve', '')]), (3, [('changes', 'motivo vecchio B')]), (0, [('approve', '')])):
            art, u_, tk_ = sent[idx]
            path_ = urlsplit(u_)[2] + '?' + urlsplit(u_)[3]
            for do, comment in plan:
                Ap.post(path_, {'wgp_do': do, 'wgp_csrf': Ap.csrf_of(T.get(path_)[2]), 'wgp_comment': comment})
        n_resp0 = T.sql("SELECT COUNT(*) FROM jp_webganteprima_responses WHERE %s" % T.SC).strip()
        check('answers given on the previous release (4: 2 + 1 + 1)', n_resp0 == '4', n_resp0)
    snap = lambda: T.sql("SELECT id, article_id, token_hash, expires, label FROM jp_webganteprima_links WHERE %s ORDER BY id" % T.SC)
    ans_snap = lambda: T.sql("SELECT l.id, l.approval_status, l.approval_comment, l.approval_at, (SELECT GROUP_CONCAT(CONCAT_WS('|', r.id, r.status, r.comment, r.created) ORDER BY r.id) FROM jp_webganteprima_responses r WHERE r.link_id=l.id) FROM jp_webganteprima_links l WHERE %s ORDER BY l.id" % T.SC.replace('article_id', 'l.article_id')) if has_appr else ''
    before = snap()
    answers_before = ans_snap()

    def opens(art, u):
        p = urlsplit(u)
        path = p[2] + ('?' + p[3] if p[3] else '')
        st, hd, body = T.get(path)
        marker = {A: 'Testo segreto A', B: 'Testo segreto B', FUT: 'Testo futuro'}[art]
        return st == 200 and marker in body and 'id="wgp-banner"' in body and 'noindex' in hd.get('x-robots-tag', '') and hd.get('referrer-policy') == 'no-referrer'

    check('before the upgrade every link opens the preview', all(opens(a, u) for a, u, _ in sent))

    key_before = hashlib.sha256(sh('sudo', 'docker', 'exec', C, 'cat', KEY).encode()).hexdigest() if prev_has_col else None

    # upgrade
    out = install(new_zip)
    check('upgrade installed', 'successfully' in out, out.strip().splitlines()[-1] if out.strip() else '')
    if has_appr:
        check('every answer and every link field about answers is unchanged by the upgrade (outcome, reason, date, history rows)', answers_before == ans_snap() and answers_before.count('motivo vecchio') >= 2)
    cols = T.sql("SELECT COLUMN_NAME FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='jp_webganteprima_links' AND COLUMN_NAME IN ('state','ended','article_title','creator_name')").split()
    check('new columns of 0.2.2 added (state, ended, article_title, creator_name)', len(cols) == 4, str(cols))
    st_rows = T.sql("SELECT state, ended IS NULL, article_title <> '', article_title = (SELECT title FROM jp_content WHERE id=article_id) FROM jp_webganteprima_links WHERE %s" % T.SC).strip().splitlines()
    check('every old link is active, has no end date and got the title of its article', len(st_rows) == 6 and all(r_.split('\t') == ['active', '1', '1', '1'] for r_ in st_rows), str(set(st_rows)))
    check('column token_enc added', 'token_enc' in T.sql("SHOW COLUMNS FROM jp_webganteprima_links LIKE 'token_enc'"))
    after = snap()
    check('no row deleted, hash, expiry and article id of every link unchanged', before == after and len(after.splitlines()) == 6)
    n_enc = T.sql("SELECT COUNT(*) FROM jp_webganteprima_links WHERE token_enc IS NOT NULL AND %s" % T.SC).strip()
    check('copies: none for 0.1.0 links, kept for 0.1.1 links (5 of 6, the sixth is hash-only)', n_enc == ('6' if recover_before else '5' if prev_has_enc else '0'), n_enc)
    check('after the upgrade the SAME urls open the preview (200, banner, noindex, no-referrer), all six', all(opens(a, u) for a, u, _ in sent))
    if prev_has_col:
        key_after = hashlib.sha256(sh('sudo', 'docker', 'exec', C, 'cat', KEY).encode()).hexdigest()
        check('the key of the previous release is kept by the upgrade (not replaced)', key_before == key_after)
    else:
        check('key file created by the upgrade', sh('sudo', 'docker', 'exec', C, 'ls', KEY).strip().endswith('key.php'))
    mode = sh('sudo', 'docker', 'exec', C, 'stat', '-c', '%a %U', KEY).strip()
    check('key file mode 600, owned by the web user', mode.startswith('600') and 'www-data' in mode, mode)
    new_ver = re.search(r'pkg_webganteprima-([0-9.]+)\.zip', new_zip).group(1)
    newest_sql = sorted((os.path.basename(f)[:-4] for f in glob.glob(os.path.join(here, 'src', 'com_webganteprima', 'admin', 'sql', 'updates', 'mysql', '*.sql'))), key=lambda v: [int(x) for x in v.split('.')])[-1]
    check('schema version is the latest update file (%s)' % newest_sql, T.sql("SELECT version_id FROM jp_schemas WHERE extension_id=(SELECT extension_id FROM jp_extensions WHERE element='com_webganteprima' AND type='component')").strip() == newest_sql)
    check('installed package version is %s' % new_ver, T.sql("SELECT JSON_UNQUOTE(JSON_EXTRACT(manifest_cache,'$.version')) FROM jp_extensions WHERE element='pkg_webganteprima'").strip() == new_ver)

    # expiry and revocation still work on the old links
    s, ok = Bk.login(os.environ['WGP_USER'], os.environ['WGP_PASS'])
    ids = [r_.split('\t')[0] for r_ in before.splitlines()]
    T.sql("UPDATE jp_webganteprima_links SET expires=DATE_SUB(UTC_TIMESTAMP(), INTERVAL 1 MINUTE) WHERE id=%s" % ids[0])
    check('an old link that expires stops at once (404)', T.get(urlsplit(sent[0][1])[2] + '?' + urlsplit(sent[0][1])[3])[0] == 404)
    tok = Bk.form_token(s.get(win % A).text)
    s.post(post, data={'task': 'link.revoke', 'article_id': A, 'link_id': ids[1], tok: '1'})
    st1 = T.get(urlsplit(sent[1][1])[2] + '?' + urlsplit(sent[1][1])[3])[0]
    check('an old link revoked from the new window stops at once (404)', st1 == 404 and T.sql("SELECT state FROM jp_webganteprima_links WHERE id=%s" % ids[1]).strip() == 'revoked')
    if has_appr:
        check('...its row and its answers stay as history (revoked, 2 answers)', T.sql("SELECT COUNT(*) FROM jp_webganteprima_responses WHERE link_id=%s" % ids[1]).strip() == '2')
        ovh = s.get(Bk.BASE + '/administrator/index.php?option=com_webganteprima&view=links&filter[search]=&filter[outcome]=&limitstart=0&list[limit]=100').text
        check('the overview lists all six old links, the answered ones with outcome and reasons', ovh.count('<tr>') >= 7 and 'motivo vecchio uno' in ovh and 'motivo vecchio B' in ovh and 'Revoked' in ovh and 'Approved' in ovh and 'Changes requested' in ovh)
        check('...and the expired one is closed by that visit (state expired, answers kept)', T.sql("SELECT state FROM jp_webganteprima_links WHERE id=%s" % ids[0]).strip() == 'expired' and T.sql("SELECT COUNT(*) FROM jp_webganteprima_responses WHERE link_id=%s" % ids[0]).strip() == '1')
    check('the other old links are still open', all(opens(a, u) for a, u, _ in sent[2:]))

    # window: old rows disabled; recover one (pasted URL) and one (bare token); copy again
    html = s.get(win % A).text
    check('links without a copy: Copy link disabled with the explanation (links with a copy: enabled)', (recover_before or 'cannot be recovered' in html) and html.count('data-wgp-reveal="1"') == int(T.sql("SELECT COUNT(*) FROM jp_webganteprima_links WHERE article_id=%d AND token_enc IS NOT NULL AND expires > UTC_TIMESTAMP()" % A).strip()))
    tok = Bk.form_token(html)
    s.post(post, data={'task': 'link.recover', 'article_id': A, 'pasted': sent[2][1], tok: '1'})
    s.post(post, data={'task': 'link.recover', 'article_id': A, 'pasted': sent[5][2], tok: '1'})
    html = s.get(win % A).text
    enabled_a = int(T.sql("SELECT COUNT(*) FROM jp_webganteprima_links WHERE article_id=%d AND token_enc IS NOT NULL AND expires > UTC_TIMESTAMP()" % A).strip())
    check('after recovery the Copy link buttons are enabled for every active link with a copy', html.count('data-wgp-reveal="1"') == enabled_a and enabled_a >= 2, str(enabled_a))
    rid = ids[2]
    rv = s.post(post, data={'task': 'link.reveal', 'article_id': A, 'link_id': rid, tok: '1'}, allow_redirects=False)
    check('a recovered link is copied again: the very URL that was sent', rv.status_code == 200 and rv.json().get('url').split('wgp=')[1] == sent[2][2], 'status %s' % rv.status_code)
    check('the page never contains a token', not re.search(r'wgp=[A-Za-z0-9_-]{43}', html))
    # new link after the upgrade: enabled from the start
    tok = Bk.form_token(html)
    s.post(post, data={'task': 'link.generate', 'article_id': A, 'days': 9, 'label': 'wgptest-new', tok: '1'}, allow_redirects=True)
    check('a link created after the upgrade is copyable at once', s.get(win % A).text.count('data-wgp-reveal="1"') == enabled_a + 1)
    # key survives reinstall
    k1 = hashlib.sha256(sh('sudo', 'docker', 'exec', C, 'cat', KEY).encode()).hexdigest()
    install(new_zip)
    k2 = hashlib.sha256(sh('sudo', 'docker', 'exec', C, 'cat', KEY).encode()).hexdigest()
    check('an existing key survives a reinstall of the same version', k1 == k2)
    T.sql("DELETE FROM jp_webganteprima_links WHERE %s" % T.SC)
    print('\n%d/%d passed' % (sum(results), len(results)))
    sys.exit(0 if all(results) else 1)


from urllib.parse import urlsplit
main()
