#!/usr/bin/env python3
"""Migration from an old release (element pkg_webganteprima, git ref, default the tag v0.2.2) to the package in dist/
(pkg_webgclientpreview) on the Joomla 6 test site, THROUGH "Find updates": the old update site is pointed at a copy of
updates-pkg.xml served by the test site itself (same path as on GitHub), the update is found and installed from
Extensions: Update, as a site owner does it.

Before: links made by the old release (active, revoked, with answers, with an encrypted copy, one hash-only), options,
permissions, plugin order, a scheduled task, a language override, a preview page left open. After: every row identical, the same
URLs open the preview, Copy link gives the very URL that was sent, the open page can still answer, settings carried over, the old
extensions, menu, asset and update site gone, the new update site there, old admin addresses redirected, one line in the User
Actions Log. Env: WGP_USER, WGP_PASS. Optional: WGP_SEED_ONLY=1 (every link hash-only, for an old release that cannot create links
on this PHP)."""
import glob, hashlib, json, os, re, subprocess, sys, tempfile, time
from urllib.parse import urlsplit
import requests
import t_frontend as T
import t_backend as Bk

C = 'joomla-prove-j6-1'
WEB = '/var/www/html'
OLD_KEY = WEB + '/administrator/components/com_webganteprima/key.php'
NEW_KEY = WEB + '/administrator/components/com_webgclientpreview/key.php'
CHANNEL_DIR = WEB + '/WebG-it/webganteprima/main'
CHANNEL_URL = 'http://localhost/WebG-it/webganteprima/main/updates-pkg.xml'
OVR = WEB + '/language/overrides/en-GB.override.ini'
results = []


def check(name, ok, info=''):
    results.append(bool(ok))
    print(('PASS ' if ok else 'FAIL ') + name + (' | ' + info if info else ''))


def sh(*a, inp=None):
    r = subprocess.run(a, capture_output=True, text=True, input=inp)
    return r.stdout + r.stderr


def dex(*a, user=None):
    return sh('sudo', 'docker', 'exec', *(['-u', user] if user else []), C, *a)


def cli(*a):
    return dex('php', 'cli/joomla.php', *a, user='www-data')


def put(local, remote):
    sh('sudo', 'docker', 'cp', local, C + ':' + remote)
    dex('chown', 'www-data', remote)


def install(zipf):
    put(zipf, '/tmp/up.zip')
    out = cli('extension:install', '--path=/tmp/up.zip')
    time.sleep(4)   # opcache revalidates the replaced files every 2 seconds
    return out


def ext_id(etype, element, folder=''):
    return T.sql("SELECT extension_id FROM jp_extensions WHERE type='%s' AND element='%s' AND folder='%s'" % (etype, element, folder)).strip()


def file_hash(path):
    """sha256 of a file of the container (the content itself never reaches this process's output)."""
    out = dex('sha256sum', path).strip()
    return out.split()[0] if out and 'No such' not in out else ''


def build_ref(here, ref):
    d = tempfile.mkdtemp(prefix='wgp_old_')
    arch = subprocess.run(['git', '-C', here, 'archive', ref], capture_output=True).stdout
    subprocess.run(['tar', '-x', '-C', d], input=arch)
    subprocess.run([sys.executable, os.path.join(d, 'tools', 'build.py')], capture_output=True, cwd=d)
    z = sorted(glob.glob(os.path.join(d, 'dist', 'pkg_webganteprima-*.zip')), key=lambda p: [int(x) for x in re.findall(r'\d+', os.path.basename(p))])
    return z[-1] if z else None


def clean_slate():
    for el in ('pkg_webgclientpreview', 'pkg_webganteprima'):
        i = ext_id('package', el)
        if i:
            cli('extension:remove', i, '-n')
    for t in ('webganteprima', 'webgclientpreview'):
        T.sql('DROP TABLE IF EXISTS jp_%s_links, jp_%s_responses' % (t, t))
    T.sql("DELETE FROM jp_scheduler_tasks WHERE type IN ('plg_task_webganteprima_cleanup','plg_task_webgclientpreview_cleanup')")
    T.sql("DELETE FROM jp_action_logs WHERE extension LIKE 'com_webgclientpreview%'")
    dex('sh', '-c', 'rm -rf %s/WebG-it; printf "" > %s' % (WEB, OVR), user='www-data')


def opens(art, u):
    p = urlsplit(u)
    st, hd, body = T.get(p[2] + ('?' + p[3] if p[3] else ''))
    marker = {T.IDS['A']: 'Testo segreto A', T.IDS['B']: 'Testo segreto B', T.IDS['FUT']: 'Testo futuro'}[art]
    return st == 200 and marker in body and 'id="wgp-banner"' in body and 'noindex' in hd.get('x-robots-tag', '') and hd.get('referrer-policy') == 'no-referrer'


def path_of(u):
    p = urlsplit(u)
    return p[2] + '?' + p[3]


def main():
    ref = sys.argv[1] if len(sys.argv) > 1 else 'v0.2.2'
    here = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
    new_zip = sorted(glob.glob(os.path.join(here, 'dist', 'pkg_webgclientpreview-*.zip')), key=lambda p: [int(x) for x in re.findall(r'\d+', os.path.basename(p))])[-1]
    new_ver = re.search(r'pkg_webgclientpreview-([0-9.]+)\.zip', new_zip).group(1)
    old_zip = build_ref(here, ref)
    print('from %s (%s) to %s, through Find updates' % (os.path.basename(old_zip or '-'), ref, os.path.basename(new_zip)))

    clean_slate()
    out = install(old_zip)
    check('old release installed (pkg_webganteprima)', 'successfully' in out and ext_id('package', 'pkg_webganteprima'), out.strip().splitlines()[-1] if out.strip() else '')
    has_enc = T.sql("SHOW COLUMNS FROM jp_webganteprima_links LIKE 'token_enc'").strip() != ''
    has_appr = T.sql("SHOW COLUMNS FROM jp_webganteprima_links LIKE 'approval_status'").strip() != ''
    seed_only = os.environ.get('WGP_SEED_ONLY') == '1'
    print('old release: copies %s, answers %s' % (has_enc, has_appr))

    # --- links of the old release, as on a real site
    A, B, FUT = T.IDS['A'], T.IDS['B'], T.IDS['FUT']
    s, ok = Bk.login(os.environ['WGP_USER'], os.environ['WGP_PASS'])
    admin = Bk.BASE + '/administrator/index.php'
    post = admin + '?option=com_webganteprima&tmpl=component'
    win = admin + '?option=com_webganteprima&view=link&tmpl=component&article_id=%d'
    sent = []
    for art, days in ((A, 3), (A, 15), (A, 60), (B, 15), (FUT, 15)):
        if seed_only:
            tk = T.new_token()
            T.sql("INSERT INTO jp_webganteprima_links (article_id,token_hash,label,created,created_by,expires) VALUES (%d,'%s','wgptest',UTC_TIMESTAMP(),709,DATE_ADD(UTC_TIMESTAMP(),INTERVAL %d DAY))" % (art, hashlib.sha256(tk.encode()).hexdigest(), days))
            u = Bk.BASE + T.url(art, tk)
        else:
            tok = Bk.form_token(s.get(win % art).text)
            r = s.post(post, data={'task': 'link.generate', 'article_id': art, 'days': days, 'label': 'wgptest-old', tok: '1'})
            m = re.search(r'id="wgp-new-link"[^>]*value="([^"]+)"', r.text)
            u = m.group(1).replace('&amp;', '&') if m else ''
        sent.append((art, u, u.split('wgp=')[-1]))
    tk6 = T.new_token()
    T.sql("INSERT INTO jp_webganteprima_links (article_id,token_hash,label,created,created_by,expires) VALUES (%d,'%s','hash-only',UTC_TIMESTAMP(),709,DATE_ADD(UTC_TIMESTAMP(),INTERVAL 20 DAY))" % (A, hashlib.sha256(tk6.encode()).hexdigest()))
    sent.append((A, Bk.BASE + T.url(A, tk6), tk6))
    check('six links made by the old release', all(u for _, u, _ in sent) and len(sent) == 6)
    ids = T.sql("SELECT id FROM jp_webganteprima_links WHERE %s ORDER BY id" % T.SC).split()

    # one link revoked in the old release (0.2.2 keeps it as history, earlier releases delete the row)
    tok = Bk.form_token(s.get(win % B).text)
    s.post(post, data={'task': 'link.revoke', 'article_id': B, 'link_id': ids[3], tok: '1'})
    revoked_url = sent[3][1]
    check('old release: the revoked link no longer opens', T.get(path_of(revoked_url))[0] == 404)
    n_rows = len(T.sql("SELECT id FROM jp_webganteprima_links").split())

    def set_old_params(**kv):
        cur = json.loads(T.sql("SELECT params FROM jp_extensions WHERE element='com_webganteprima' AND type='component'").strip() or '{}')
        cur.update(kv)
        T.sql("UPDATE jp_extensions SET params='%s' WHERE element='com_webganteprima' AND type='component'" % json.dumps(cur).replace("'", "''"))

    open_page = None
    if has_appr:
        # the texts of the buttons as Joomla saves them when the options are saved: the language keys of the old name
        set_old_params(approval_enabled=1, approval_per_hour=50, approval_extra_emails='', default_days=7, max_days=45, list_icon_enabled=0,
                       approval_text_approve='PLG_SYSTEM_WEBGANTEPRIMA_APPROVE', approval_text_changes='PLG_SYSTEM_WEBGANTEPRIMA_CHANGES')
        for idx, plan in ((1, [('changes', 'motivo vecchio uno'), ('approve', '')]), (0, [('approve', '')])):
            for do, comment in plan:
                html = T.get(path_of(sent[idx][1]))[2]
                csrf = re.search(r'name="wgp_csrf" value="([0-9a-f]{64})"', html)
                requests.post(T.BASE + path_of(sent[idx][1]), data={'wgp_do': do, 'wgp_csrf': csrf.group(1) if csrf else '', 'wgp_comment': comment}, headers=Bk.H, allow_redirects=False, timeout=30)
        n0 = T.sql("SELECT COUNT(*) FROM jp_webganteprima_responses").strip()
        check('answers given in the old release (3)', n0 == '3', n0)
        # a preview page opened BEFORE the update, answered AFTER it
        html = T.get(path_of(sent[2][1]))[2]
        m = re.search(r'name="wgp_csrf" value="([0-9a-f]{64})"', html)
        open_page = m.group(1) if m else None
        check('a preview page is open before the update (answer form with its anti-CSRF value)', open_page is not None)
    else:
        set_old_params(default_days=7, max_days=45)

    # settings that must survive: permissions, plugin order and options, a scheduled task, a language override
    T.sql("UPDATE jp_assets SET rules='{\"core.manage\":{\"6\":1},\"core.admin\":{\"7\":1}}' WHERE name='com_webganteprima'")
    T.sql("UPDATE jp_extensions SET ordering=77, params='{\"wgptest\":\"kept\"}' WHERE type='plugin' AND folder='system' AND element='webganteprima'")
    T.sql("UPDATE jp_extensions SET ordering=5 WHERE type='plugin' AND folder='task' AND element='webganteprima'")
    T.sql("INSERT INTO jp_scheduler_tasks (asset_id,title,type,execution_rules,cron_rules,state,next_execution,priority,ordering,cli_exclusive,params,note,created,created_by) "
          "VALUES (0,'wgptest cleanup','plg_task_webganteprima_cleanup','{\"rule-type\":\"interval-hours\",\"interval-hours\":\"12\",\"exec-day\":\"1\",\"exec-time\":\"12:00\"}','{\"type\":\"interval\",\"exp\":\"PT12H\"}',1,DATE_ADD(UTC_TIMESTAMP(),INTERVAL 1 DAY),0,0,0,'{\"individual_log\":false,\"log_file\":\"\",\"notifications\":{}}','',UTC_TIMESTAMP(),709)")
    task_id = T.sql("SELECT id FROM jp_scheduler_tasks WHERE title='wgptest cleanup'").strip()
    dex('sh', '-c', "printf 'PLG_SYSTEM_WEBGANTEPRIMA_APPROVE=\"Va bene cosi\"\\n' > %s" % OVR, user='www-data')

    check('before the update every active link opens the preview', all(opens(a, u) for i, (a, u, _) in enumerate(sent) if i != 3))

    # what must not change (taken after the last visit: a visit updates the open counter)
    cols_old = T.sql("SELECT COLUMN_NAME FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='jp_webganteprima_links' ORDER BY ORDINAL_POSITION").split()
    snap = lambda t, cols=cols_old: T.sql("SELECT %s FROM jp_%s_links ORDER BY id" % (','.join(cols), t))
    resp = lambda t: T.sql("SELECT * FROM jp_%s_responses ORDER BY id" % t) if has_appr else ''
    links_before, resp_before = snap('webganteprima'), resp('webganteprima')
    key_before = file_hash(OLD_KEY) if has_enc else ''
    plg_before = T.sql("SELECT folder, enabled, ordering, access, params FROM jp_extensions WHERE type='plugin' AND element='webganteprima' ORDER BY folder")
    params_before = json.loads(T.sql("SELECT params FROM jp_extensions WHERE element='com_webganteprima' AND type='component'").strip())

    # --- the update channel of the old element, served by the test site at the same path as on GitHub
    xml = open(os.path.join(here, 'updates-pkg.xml'), encoding='utf-8').read()
    sha = hashlib.sha256(open(new_zip, 'rb').read()).hexdigest()
    xml = re.sub(r'<downloadurl([^>]*)>[^<]+</downloadurl>', r'<downloadurl\1>http://localhost/WebG-it/webganteprima/main/%s</downloadurl>' % os.path.basename(new_zip), xml)
    xml = re.sub(r'<version>[^<]+</version>', '<version>%s</version>' % new_ver, xml, count=1)
    xml = re.sub(r'<sha256>[^<]+</sha256>', '<sha256>%s</sha256>' % sha, xml)
    check('the old channel names the old element and offers the new version', '<element>pkg_webganteprima</element>' in xml and '<version>%s</version>' % new_ver in xml)
    tmp = tempfile.mkdtemp(prefix='wgp_chan_')
    open(os.path.join(tmp, 'updates-pkg.xml'), 'w').write(xml)
    dex('mkdir', '-p', CHANNEL_DIR, user='www-data')
    put(os.path.join(tmp, 'updates-pkg.xml'), CHANNEL_DIR + '/updates-pkg.xml')
    put(new_zip, CHANNEL_DIR + '/' + os.path.basename(new_zip))
    old_site = T.sql("SELECT s.update_site_id FROM jp_update_sites s JOIN jp_update_sites_extensions e ON e.update_site_id=s.update_site_id WHERE e.extension_id=%s" % ext_id('package', 'pkg_webganteprima')).strip()
    T.sql("UPDATE jp_update_sites SET location='%s', enabled=1, last_check_timestamp=0 WHERE update_site_id=%s" % (CHANNEL_URL, old_site))

    # --- Find updates, then Update, from Extensions: Update
    s, ok = Bk.login(os.environ['WGP_USER'], os.environ['WGP_PASS'])
    tok = Bk.form_token(s.get(admin + '?option=com_installer&view=update').text)
    s.get(admin + '?option=com_installer&view=update&task=update.find&%s=1' % tok)
    uid = T.sql("SELECT update_id FROM jp_updates WHERE element='pkg_webganteprima' AND version='%s'" % new_ver).strip()
    check('Find updates shows %s for the old package' % new_ver, uid != '', uid)
    tok = Bk.form_token(s.get(admin + '?option=com_installer&view=update').text)
    r = s.post(admin + '?option=com_installer&view=update', data={'task': 'update.update', 'cid[]': uid, 'boxchecked': '1', tok: '1'})
    msg = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', r.text))
    time.sleep(4)
    m = re.search(r'(Updating package[^.]*\.|Error[^.]*\.)', msg)
    check('the update from Find updates succeeds', 'Updating package was successful' in msg, m.group(1) if m else msg[:200])
    check('...and says the old installation was moved', 'old installation (pkg_webganteprima) has been moved' in msg)

    # --- after
    exts = T.sql("SELECT type, element, folder, JSON_UNQUOTE(JSON_EXTRACT(manifest_cache,'$.version')) FROM jp_extensions WHERE element LIKE '%webgclientpreview%' ORDER BY type, folder").strip().splitlines()
    check('new package, component and three plugins installed at %s' % new_ver, len(exts) == 5 and all(e.endswith(new_ver) for e in exts), str(exts))
    left = T.sql("SELECT COUNT(*) FROM jp_extensions WHERE element LIKE '%webganteprima%'").strip()
    check('no old extension left in #__extensions', left == '0', left)
    check('no old menu item or asset left', T.sql("SELECT (SELECT COUNT(*) FROM jp_menu WHERE link LIKE '%com_webganteprima%') + (SELECT COUNT(*) FROM jp_assets WHERE name LIKE 'com_webganteprima%')").strip() == '0')
    check('no old file or folder left (component, plugins, media, manifest)', all('No such' in dex('ls', p) for p in (WEB + '/administrator/components/com_webganteprima', WEB + '/plugins/system/webganteprima', WEB + '/plugins/task/webganteprima', WEB + '/plugins/pagecache/webganteprima', WEB + '/media/com_webganteprima', WEB + '/administrator/manifests/packages/pkg_webganteprima.xml')))
    check('the old tables are gone (renamed)', T.sql("SHOW TABLES LIKE 'jp_webganteprima%'").strip() == '')
    sites = T.sql("SELECT location FROM jp_update_sites WHERE location LIKE '%webganteprima%' OR location LIKE '%webg-client-preview%'").strip().splitlines()
    check('update sites: the new channel updates.xml is there, the old one is gone', sites == ['https://raw.githubusercontent.com/WebG-it/webg-client-preview/main/updates.xml'], str(sites))
    check('the new update site is linked to the new package', T.sql("SELECT COUNT(*) FROM jp_update_sites_extensions e JOIN jp_update_sites s ON s.update_site_id=e.update_site_id WHERE s.location LIKE '%%/updates.xml' AND e.extension_id=%s" % ext_id('package', 'pkg_webgclientpreview')).strip() == '1')
    check('no pending update left for the old element', T.sql("SELECT COUNT(*) FROM jp_updates WHERE element='pkg_webganteprima'").strip() == '0')
    links_after = snap('webgclientpreview')
    diffs = []
    for rb, ra in zip(links_before.splitlines(), links_after.splitlines()):
        for col, vb, va in zip(cols_old, rb.split('\t'), ra.split('\t')):
            # the snapshot of title and creator is filled when it was empty (a row written by hand in the test), as every update does
            if vb != va and not (col in ('article_title', 'creator_name') and vb == ''):
                diffs.append('%s: %s -> %s' % (col, vb[:20], va[:20]))
    check('every link row identical (all old columns, %d rows)' % n_rows, not diffs and len(links_after.splitlines()) == n_rows == len(links_before.splitlines()), '; '.join(diffs[:5]))
    if has_appr:
        check('every answer row identical (outcome, reason, date)', resp_before == resp('webgclientpreview') and 'motivo vecchio uno' in resp_before)
    newcols = T.sql("SELECT COLUMN_NAME FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='jp_webgclientpreview_links' AND COLUMN_NAME IN ('token_enc','csrf_seed','approval_status','state','ended','article_title','creator_name')").split()
    check('the schema of this version is complete (columns added for an older release)', len(newcols) == 7, str(newcols))
    schema = T.sql("SELECT version_id FROM jp_schemas WHERE extension_id=%s" % ext_id('component', 'com_webgclientpreview')).strip()
    newest = sorted((os.path.basename(f)[:-4] for f in glob.glob(os.path.join(here, 'src', 'com_webgclientpreview', 'admin', 'sql', 'updates', 'mysql', '*.sql'))), key=lambda v: [int(x) for x in v.split('.')])[-1]
    check('schema version of the new component is %s' % newest, schema == newest, schema)

    if has_enc:
        check('the key moved, not regenerated (same sha256), the old folder is gone', file_hash(NEW_KEY) == key_before and key_before != '' and 'No such' in dex('ls', OLD_KEY))
    else:
        check('no key in the old release: a key is created for the new links', file_hash(NEW_KEY) != '')
    mode = dex('stat', '-c', '%a %U', NEW_KEY).strip()
    check('key file 600, owned by the web user', mode.startswith('600') and 'www-data' in mode, mode)

    check('after the update the SAME urls open the preview (all five active)', all(opens(a, u) for i, (a, u, _) in enumerate(sent) if i != 3))
    check('the link revoked before the update stays closed', T.get(path_of(revoked_url))[0] == 404)

    s, ok = Bk.login(os.environ['WGP_USER'], os.environ['WGP_PASS'])
    npost = admin + '?option=com_webgclientpreview&tmpl=component'
    nwin = admin + '?option=com_webgclientpreview&view=link&tmpl=component&article_id=%d'
    html = s.get(nwin % A).text
    tok = Bk.form_token(html)
    check('the window links to the overview', re.search(r'id="wgp-overview-link" href="[^"]*option=com_webgclientpreview&(amp;)?view=links"', html) is not None)
    if has_enc and not seed_only:
        rv = s.post(npost, data={'task': 'link.reveal', 'article_id': A, 'link_id': ids[2], tok: '1'}, allow_redirects=False)
        got = rv.json().get('url', '') if rv.status_code == 200 else ''
        check('Copy link on an old link gives the very URL that was sent', got.split('wgp=')[-1] == sent[2][2], 'status %s' % rv.status_code)
    s.post(npost, data={'task': 'link.recover', 'article_id': A, 'pasted': sent[5][1], tok: '1'})
    rv = s.post(npost, data={'task': 'link.reveal', 'article_id': A, 'link_id': ids[5], tok: '1'}, allow_redirects=False)
    check('a hash-only old link is recovered and then copied again (same URL)', rv.status_code == 200 and rv.json().get('url', '').split('wgp=')[-1] == tk6, 'status %s' % rv.status_code)
    check('the window never contains a token', not re.search(r'wgp=[A-Za-z0-9_-]{43}', s.get(nwin % A).text))

    if has_appr:
        r = requests.post(T.BASE + path_of(sent[2][1]), data={'wgp_do': 'changes', 'wgp_csrf': open_page, 'wgp_comment': 'risposta dalla pagina aperta prima'}, headers=Bk.H, allow_redirects=False, timeout=30)
        check('the page opened before the update can still answer (303, answer recorded)', r.status_code == 303 and T.sql("SELECT COUNT(*) FROM jp_webgclientpreview_responses WHERE comment='risposta dalla pagina aperta prima'").strip() == '1', 'status %s' % r.status_code)
        ov = s.get(admin + '?option=com_webgclientpreview&view=links&filter[search]=&filter[outcome]=&list[limit]=100').text
        check('the overview shows the old answers and its new title', 'motivo vecchio uno' in ov and 'Preview links and customer answers' in ov)

    params_after = json.loads(T.sql("SELECT params FROM jp_extensions WHERE element='com_webgclientpreview' AND type='component'").strip())
    # the default texts saved as language keys become empty (the translated text is used); anything else is copied as it is
    renamed = lambda k, v: '' if k in ('approval_text_approve', 'approval_text_changes') and re.match(r'^PLG_SYSTEM_WEBGANTEPRIMA_(APPROVE|CHANGES)$', str(v)) else (v.replace('WEBGANTEPRIMA', 'WEBGCLIENTPREVIEW') if isinstance(v, str) and re.match(r'^(COM|PLG_[A-Z]+)_WEBGANTEPRIMA', v) else v)
    check('component options carried over (default button texts saved as keys become empty)', all(params_after.get(k) == renamed(k, v) for k, v in params_before.items()) and params_after.get('default_days') == 7 and 'WEBGANTEPRIMA' not in json.dumps(params_after) and 'WEBGCLIENTPREVIEW' not in json.dumps(params_after), str({k: params_after.get(k) for k in ('default_days', 'max_days', 'approval_enabled')}))
    rules = T.sql("SELECT rules FROM jp_assets WHERE name='com_webgclientpreview'").strip()
    check('permissions of the component carried over', json.loads(rules) == {'core.manage': {'6': 1}, 'core.admin': {'7': 1}}, rules)
    plg_after = T.sql("SELECT folder, enabled, ordering, access, params FROM jp_extensions WHERE type='plugin' AND element='webgclientpreview' ORDER BY folder")
    check('plugins: enabled state, order, access and options carried over', plg_before == plg_after, plg_after.replace('\n', ' / ')[:200])
    check('scheduled task now runs the new routine (same row)', T.sql("SELECT type FROM jp_scheduler_tasks WHERE id=%s" % task_id).strip() == 'plg_task_webgclientpreview_cleanup')
    ovr = dex('cat', OVR)
    check('language override copied to the new key (old line kept)', 'PLG_SYSTEM_WEBGCLIENTPREVIEW_APPROVE="Va bene cosi"' in ovr and 'PLG_SYSTEM_WEBGANTEPRIMA_APPROVE' in ovr)
    if has_appr:
        pv = T.get(path_of(sent[4][1]))[2]
        check('...and the customer buttons show the overridden text and a real text (never a raw key)', 'Va bene cosi' in pv and 'Ask for changes' in pv and 'WEBGANTEPRIMA' not in pv and 'WEBGCLIENTPREVIEW_' not in pv)

    # old admin addresses (bookmarks, "Open" of the mails already sent)
    for old, want in (('option=com_webganteprima&view=links', 'option=com_webgclientpreview&view=links'),
                      ('option=com_webganteprima', 'option=com_webgclientpreview&view=links'),
                      ('option=com_webganteprima&view=link&tmpl=component&article_id=%d' % A, 'option=com_webgclientpreview&view=link&tmpl=component&article_id=%d' % A),
                      ('option=com_webganteprima&view=links&return=aHR0cHM6Ly9ldmlsLmV4YW1wbGU%3D&url=https://evil.example', 'option=com_webgclientpreview&view=links')):
        r = s.get(admin + '?' + old, allow_redirects=False)
        loc = r.headers.get('location', '')
        check('old address redirects: %s' % old[:70], r.status_code == 303 and loc.endswith('/administrator/index.php?' + want) and 'evil' not in loc, '%s %s' % (r.status_code, loc))
    r = s.post(admin + '?option=com_webganteprima&tmpl=component', data={'task': 'link.revoke', 'article_id': A, 'link_id': ids[0], Bk.form_token(s.get(nwin % A).text): '1'}, allow_redirects=False)
    check('a form left open on the old address is sent again to the new one (307, keeps the task)', r.status_code == 307 and 'option=com_webgclientpreview' in r.headers.get('location', '') and 'task=link.revoke' in r.headers.get('location', ''), '%s %s' % (r.status_code, r.headers.get('location', '')))
    g = requests.get(admin + '?option=com_webganteprima&view=links', headers=Bk.H, allow_redirects=False, timeout=30)
    check('a guest is not redirected (login form of Joomla)', g.status_code == 200 and 'name="passwd"' in g.text, str(g.status_code))

    logs = T.sql("SELECT message_language_key, message FROM jp_action_logs WHERE extension='com_webgclientpreview.link' ORDER BY id")
    check('one line "migrated" in the User Actions Log', logs.count('COM_WEBGCLIENTPREVIEW_LOG_MIGRATED') == 1, logs[:200])
    check('no token in the User Actions Log', not any(tk and tk in logs for _, _, tk in sent))
    al = s.get(admin + '?option=com_actionlogs&view=actionlogs&filter[extension]=com_webgclientpreview&list[limit]=100').text
    check('the log page shows the translated line', 'moved WebG Client Preview from the old installation' in al)

    # Find updates again: nothing left to offer to the old element; a reinstall keeps the key and the rows
    tok = Bk.form_token(s.get(admin + '?option=com_installer&view=update').text)
    s.get(admin + '?option=com_installer&view=update&task=update.find&%s=1' % tok)
    check('after the update Find updates offers nothing for the old element', T.sql("SELECT COUNT(*) FROM jp_updates WHERE element='pkg_webganteprima'").strip() == '0')
    k1 = file_hash(NEW_KEY)
    rows1 = snap('webgclientpreview', ['id', 'token_hash', 'token_enc' if has_enc else 'id', 'expires'])
    install(new_zip)
    check('a reinstall of the same version keeps the key and the rows', file_hash(NEW_KEY) == k1 and snap('webgclientpreview', ['id', 'token_hash', 'token_enc' if has_enc else 'id', 'expires']) == rows1)

    dex('sh', '-c', 'rm -rf %s/WebG-it; printf "" > %s' % (WEB, OVR), user='www-data')
    T.sql("DELETE FROM jp_scheduler_tasks WHERE id=%s" % task_id)
    T.sql("DELETE FROM jp_webgclientpreview_responses WHERE %s" % T.SC)
    T.sql("DELETE FROM jp_webgclientpreview_links WHERE %s" % T.SC)
    print('\n%d/%d passed' % (sum(results), len(results)))
    sys.exit(0 if all(results) else 1)


if __name__ == '__main__':
    main()
