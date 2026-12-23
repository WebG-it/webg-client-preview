#!/usr/bin/env python3
"""The move from the old installation (pkg_webganteprima 0.2.2) when something is wrong, on the Joomla 6 test site.
Each case starts from the old release with links made by it (with their encrypted copies and an answer), installs the new
package, checks what happened, removes the cause, runs it again and checks that the move is complete:
  key       the old key cannot be read (chmod 000)            -> stopped before installing anything; again -> complete
  folder    the folder of the new component cannot be written -> stopped before installing anything; again -> complete
  tables    the new tables already hold rows                  -> stopped before installing anything; again -> complete
  otherkey  a different key is already in the new folder      -> stopped before installing anything; again -> complete
  interrupt the installation is killed right after the RENAME  -> half moved; again, through Find updates -> complete
  nokey     a 0.2.2 site whose key.php was deleted            -> complete, no new key until the first new link, old copies refused
Env: WGP_USER, WGP_PASS. Usage: t_migrate_edge.py [case ...] (all by default)."""
import glob, hashlib, json, os, re, subprocess, sys, tempfile, time
import requests
import t_frontend as T
import t_backend as Bk
import t_upgrade as U

NEWDIR = U.WEB + '/administrator/components/com_webgclientpreview'
results = []


def check(name, ok, info=''):
    results.append(bool(ok))
    print(('PASS ' if ok else 'FAIL ') + name + (' | ' + info if info else ''))


HERE = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
NEW_ZIP = sorted(glob.glob(os.path.join(HERE, 'dist', 'pkg_webgclientpreview-*.zip')), key=lambda p: [int(x) for x in re.findall(r'\d+', os.path.basename(p))])[-1]
OLD_ZIP = None


def old_site():
    """Old release with three links made through its window (encrypted copies, so a key), one answered."""
    global OLD_ZIP
    OLD_ZIP = OLD_ZIP or U.build_ref(HERE, 'v0.2.2')
    U.clean_slate()
    U.dex('sh', '-c', 'chmod -R u+rwX %s 2>/dev/null; rm -rf %s' % (NEWDIR, NEWDIR))
    U.install(OLD_ZIP)
    s, ok = Bk.login(os.environ['WGP_USER'], os.environ['WGP_PASS'])
    admin = Bk.BASE + '/administrator/index.php'
    sent = []
    for art in (T.IDS['A'], T.IDS['A'], T.IDS['B']):
        tok = Bk.form_token(s.get(admin + '?option=com_webganteprima&view=link&tmpl=component&article_id=%d' % art).text)
        r = s.post(admin + '?option=com_webganteprima&tmpl=component', data={'task': 'link.generate', 'article_id': art, 'days': 15, 'label': 'edge', tok: '1'})
        sent.append((art, re.search(r'id="wgp-new-link"[^>]*value="([^"]+)"', r.text).group(1).replace('&amp;', '&')))
    cur = json.loads(T.sql("SELECT params FROM jp_extensions WHERE element='com_webganteprima' AND type='component'").strip() or '{}')
    cur.update({'approval_enabled': 1, 'approval_per_hour': 50})
    T.sql("UPDATE jp_extensions SET params='%s' WHERE element='com_webganteprima' AND type='component'" % json.dumps(cur).replace("'", "''"))
    p = U.path_of(sent[0][1])
    csrf = re.search(r'name="wgp_csrf" value="([0-9a-f]{64})"', T.get(p)[2]).group(1)
    requests.post(T.BASE + p, data={'wgp_do': 'changes', 'wgp_csrf': csrf, 'wgp_comment': 'motivo edge'}, headers=Bk.H, allow_redirects=False, timeout=30)
    return sent


def snap(t):
    return T.sql("SELECT id, article_id, token_hash, token_enc, expires, label, approval_status, approval_comment FROM jp_%s_links ORDER BY id" % t)


def installed(element):
    return U.ext_id('package', element) != ''


def tables(name):
    return T.sql("SHOW TABLES LIKE 'jp_%s_%%'" % name).split()


def opens_all(sent):
    return all(U.opens(a, u) for a, u in sent)


def stopped(out, reason, before, key_before, sent, label):
    check(label + ': the update is refused with the reason', 'ERROR' in out.upper() and reason in out, out.strip().splitlines()[-1][:200] if out.strip() else '')
    check(label + ': nothing new installed (no new package, component or plugin)', not installed('pkg_webgclientpreview') and T.sql("SELECT COUNT(*) FROM jp_extensions WHERE element LIKE '%webgclientpreview%'").strip() == '0')
    check(label + ': old installation untouched (package, tables, rows, key)', installed('pkg_webganteprima') and snap('webganteprima') == before and U.file_hash(U.OLD_KEY) == key_before)
    check(label + ': no new key written', U.file_hash(U.NEW_KEY) == '' or label.startswith('otherkey'))
    check(label + ': the links already sent still open', opens_all(sent))


def complete(before, key_before, sent, label, via_update=False):
    if via_update:
        out = update_via_find()
    else:
        out = U.install(NEW_ZIP)
    check(label + ': run again, the move is complete', installed('pkg_webgclientpreview') and not installed('pkg_webganteprima') and T.sql("SELECT COUNT(*) FROM jp_extensions WHERE element LIKE '%webganteprima%'").strip() == '0', out.strip().splitlines()[-1][:160] if out.strip() else '')
    check(label + ': rows identical, old tables gone, no table left with a temporary name', snap('webgclientpreview') == before and tables('webganteprima') == [] and sorted(tables('webgclientpreview')) == ['jp_webgclientpreview_links', 'jp_webgclientpreview_responses'], str(tables('webgclientpreview')))
    if key_before:
        check(label + ': the key is the old one (same sha256), 600', U.file_hash(U.NEW_KEY) == key_before and U.dex('stat', '-c', '%a', U.NEW_KEY).strip() == '600')
    check(label + ': the links already sent open the preview', opens_all(sent))
    en = T.sql("SELECT folder, enabled FROM jp_extensions WHERE type='plugin' AND element='webgclientpreview' ORDER BY folder").split()
    check(label + ': the new plugins are on', en == ['pagecache', '1', 'system', '1', 'task', '1'], str(en))


def update_via_find():
    """Find updates + Update from Extensions: Update, with the old update site pointed at a copy of the old channel served locally."""
    xml = open(os.path.join(HERE, 'updates-pkg.xml'), encoding='utf-8').read()
    ver = re.search(r'pkg_webgclientpreview-([0-9.]+)\.zip', NEW_ZIP).group(1)
    xml = re.sub(r'<downloadurl([^>]*)>[^<]+</downloadurl>', r'<downloadurl\1>http://localhost/WebG-it/webganteprima/main/%s</downloadurl>' % os.path.basename(NEW_ZIP), xml)
    xml = re.sub(r'<sha256>[^<]+</sha256>', '<sha256>%s</sha256>' % hashlib.sha256(open(NEW_ZIP, 'rb').read()).hexdigest(), xml)
    tmp = tempfile.mkdtemp(prefix='wgp_chan_')
    open(os.path.join(tmp, 'updates-pkg.xml'), 'w').write(xml)
    U.dex('mkdir', '-p', U.CHANNEL_DIR, user='www-data')
    U.put(os.path.join(tmp, 'updates-pkg.xml'), U.CHANNEL_DIR + '/updates-pkg.xml')
    U.put(NEW_ZIP, U.CHANNEL_DIR + '/' + os.path.basename(NEW_ZIP))
    site = T.sql("SELECT s.update_site_id FROM jp_update_sites s JOIN jp_update_sites_extensions e ON e.update_site_id=s.update_site_id WHERE e.extension_id=%s" % U.ext_id('package', 'pkg_webganteprima')).strip()
    T.sql("UPDATE jp_update_sites SET location='%s', enabled=1, last_check_timestamp=0 WHERE update_site_id=%s" % (U.CHANNEL_URL, site))
    T.sql("DELETE FROM jp_updates WHERE element IN ('pkg_webganteprima','pkg_webgclientpreview')")
    s, ok = Bk.login(os.environ['WGP_USER'], os.environ['WGP_PASS'])
    admin = Bk.BASE + '/administrator/index.php'
    tok = Bk.form_token(s.get(admin + '?option=com_installer&view=update').text)
    s.get(admin + '?option=com_installer&view=update&task=update.find&%s=1' % tok)
    uid = T.sql("SELECT update_id FROM jp_updates WHERE element='pkg_webganteprima' AND version='%s'" % ver).strip()
    tok = Bk.form_token(s.get(admin + '?option=com_installer&view=update').text)
    r = s.post(admin + '?option=com_installer&view=update', data={'task': 'update.update', 'cid[]': uid, 'boxchecked': '1', tok: '1'})
    time.sleep(4)
    msg = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', r.text))
    m = re.search(r'(Updating package[^.]*\.)', msg)
    return (m.group(1) if m else msg[:300]) + ' [update id %s]' % uid


def case_key():
    sent = old_site(); before, kb = snap('webganteprima'), U.file_hash(U.OLD_KEY)
    U.dex('chmod', '000', U.OLD_KEY)
    out = U.install(NEW_ZIP)
    U.dex('chmod', '600', U.OLD_KEY)
    stopped(out, 'cannot be read', before, kb, sent, 'key unreadable')
    complete(before, kb, sent, 'key unreadable')


def case_folder():
    sent = old_site(); before, kb = snap('webganteprima'), U.file_hash(U.OLD_KEY)
    U.dex('sh', '-c', 'mkdir -p %s && chmod 555 %s' % (NEWDIR, NEWDIR), user='www-data')
    out = U.install(NEW_ZIP)
    stopped(out, 'cannot be written', before, kb, sent, 'folder not writable')
    U.dex('sh', '-c', 'chmod 755 %s && rmdir %s' % (NEWDIR, NEWDIR), user='www-data')
    complete(before, kb, sent, 'folder not writable')


def case_tables():
    sent = old_site(); before, kb = snap('webganteprima'), U.file_hash(U.OLD_KEY)
    T.sql("CREATE TABLE jp_webgclientpreview_links LIKE jp_webganteprima_links")
    T.sql("INSERT INTO jp_webgclientpreview_links (article_id,token_hash,label,created,created_by,expires) VALUES (695,'%s','other',UTC_TIMESTAMP(),709,UTC_TIMESTAMP())" % ('e' * 64))
    out = U.install(NEW_ZIP)
    stopped(out, 'already holds data', before, kb, sent, 'new tables with rows')
    check('new tables with rows: their row is untouched', T.sql("SELECT label FROM jp_webgclientpreview_links").strip() == 'other')
    T.sql("DROP TABLE jp_webgclientpreview_links")
    complete(before, kb, sent, 'new tables with rows')


def case_otherkey():
    sent = old_site(); before, kb = snap('webganteprima'), U.file_hash(U.OLD_KEY)
    U.dex('sh', '-c', "mkdir -p %s && umask 077 && printf \"<?php\\n\\\\defined('_JEXEC') or die;\\n\\nreturn '%s';\\n\" > %s/key.php" % (NEWDIR, 'QUFB' * 11, NEWDIR), user='www-data')
    other = U.file_hash(U.NEW_KEY)
    out = U.install(NEW_ZIP)
    stopped(out, 'different key', before, kb, sent, 'otherkey present')
    check('otherkey present: the other key is left as it is', U.file_hash(U.NEW_KEY) == other and other != '')
    U.dex('rm', '-rf', NEWDIR, user='www-data')
    complete(before, kb, sent, 'otherkey present')


def case_interrupt():
    sent = old_site(); before, kb = snap('webganteprima'), U.file_hash(U.OLD_KEY)
    # a scheduled task of the old routine, its row locked by another connection: the move waits right after the RENAME
    T.sql("INSERT INTO jp_scheduler_tasks (asset_id,title,type,execution_rules,cron_rules,state,next_execution,priority,ordering,cli_exclusive,params,note,created,created_by) "
          "VALUES (0,'wgptest edge','plg_task_webganteprima_cleanup','{}','{}',1,DATE_ADD(UTC_TIMESTAMP(),INTERVAL 1 DAY),0,0,0,'{}','',UTC_TIMESTAMP(),709)")
    tid = T.sql("SELECT id FROM jp_scheduler_tasks WHERE title='wgptest edge'").strip()
    lock = subprocess.Popen(['sudo', 'docker', 'exec', '-i', T.DB, 'sh', '-c', 'mariadb -uroot -p"$MARIADB_ROOT_PASSWORD" joomla -N'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    lock.stdin.write("BEGIN; SELECT id FROM jp_scheduler_tasks WHERE id=%s FOR UPDATE; SELECT 'locked';\n" % tid)
    lock.stdin.flush()
    time.sleep(2)
    U.put(NEW_ZIP, '/tmp/up.zip')
    proc = subprocess.Popen(['sudo', 'docker', 'exec', '-u', 'www-data', U.C, 'php', 'cli/joomla.php', 'extension:install', '--path=/tmp/up.zip'], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    renamed = False
    for _ in range(80):
        if tables('webganteprima') == [] and 'jp_webgclientpreview_links' in tables('webgclientpreview'):
            renamed = True
            break
        time.sleep(0.25)
    time.sleep(1)
    U.dex('pkill', '-9', '-f', 'extension:install')
    proc.wait(timeout=30)
    lock.stdin.write("ROLLBACK;\n"); lock.stdin.close(); lock.wait(timeout=30)
    check('interrupt: the installation was killed after the RENAME', renamed)
    check('interrupt: half moved state (old package still there, data under the new name, key copied)', installed('pkg_webganteprima') and snap('webgclientpreview') == before and U.file_hash(U.NEW_KEY) == kb)
    check('interrupt: in the half moved state the links already sent still open (new plugin on, old plugin off)', opens_all(sent))
    complete(before, kb, sent, 'interrupt, run again through Find updates', via_update=True)
    check('interrupt: the scheduled task now runs the new routine', T.sql("SELECT type FROM jp_scheduler_tasks WHERE id=%s" % tid).strip() == 'plg_task_webgclientpreview_cleanup')
    T.sql("DELETE FROM jp_scheduler_tasks WHERE id=%s" % tid)
    U.dex('rm', '-rf', U.WEB + '/WebG-it', user='www-data')


def case_nokey():
    sent = old_site(); before = snap('webganteprima')
    U.dex('rm', '-f', U.OLD_KEY, user='www-data')
    out = U.install(NEW_ZIP)
    check('0.2.2 without key.php: the move is complete', installed('pkg_webgclientpreview') and not installed('pkg_webganteprima') and snap('webgclientpreview') == before, out.strip().splitlines()[-1][:160] if out.strip() else '')
    check('0.2.2 without key.php: no new key at the update (the old copies need the lost key)', U.file_hash(U.NEW_KEY) == '')
    check('0.2.2 without key.php: the links already sent open the preview', opens_all(sent))
    s, ok = Bk.login(os.environ['WGP_USER'], os.environ['WGP_PASS'])
    admin = Bk.BASE + '/administrator/index.php'
    post, win = admin + '?option=com_webgclientpreview&tmpl=component', admin + '?option=com_webgclientpreview&view=link&tmpl=component&article_id=%d'
    lid = T.sql("SELECT id FROM jp_webgclientpreview_links ORDER BY id LIMIT 1").strip()
    tok = Bk.form_token(s.get(win % T.IDS['A']).text)
    rv = s.post(post, data={'task': 'link.reveal', 'article_id': T.IDS['A'], 'link_id': lid, tok: '1'}, allow_redirects=False)
    check('0.2.2 without key.php: Copy link on an old link is refused cleanly (no link, no error page)', rv.status_code in (404, 410) and 'wgp=' not in rv.text, str(rv.status_code))
    r = s.post(post, data={'task': 'link.generate', 'article_id': T.IDS['A'], 'days': 5, 'label': 'after', tok: '1'})
    nid = T.sql("SELECT id FROM jp_webgclientpreview_links WHERE label='after'").strip()
    rv = s.post(post, data={'task': 'link.reveal', 'article_id': T.IDS['A'], 'link_id': nid, tok: '1'}, allow_redirects=False)
    check('0.2.2 without key.php: a new link creates the key and can be copied', U.file_hash(U.NEW_KEY) != '' and rv.status_code == 200 and 'wgp=' in rv.json().get('url', ''))


CASES = {'key': case_key, 'folder': case_folder, 'tables': case_tables, 'otherkey': case_otherkey, 'interrupt': case_interrupt, 'nokey': case_nokey}


def main():
    for name in (sys.argv[1:] or list(CASES)):
        print('--- case %s' % name)
        CASES[name]()
    U.clean_slate()
    U.install(NEW_ZIP)
    T.sql("DELETE FROM jp_webgclientpreview_responses WHERE %s" % T.SC)
    T.sql("DELETE FROM jp_webgclientpreview_links WHERE %s" % T.SC)
    print('\n%d/%d passed' % (sum(results), len(results)))
    sys.exit(0 if all(results) else 1)


if __name__ == '__main__':
    main()
