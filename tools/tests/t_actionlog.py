#!/usr/bin/env python3
"""0.3.0: a clean install from zero (no old installation), the User Actions Log and the ways to the overview.
 1. Clean install: package, component and plugins enabled, tables, key, User Actions Log registration (list of extensions,
    content type, "Events To Log"), no trace of the old name anywhere.
 2. User Actions Log: generate, revoke, Copy link, recover, the customer's answers (as "Customer (preview link)", user 0, never the
    comment), trash of an article, the scheduled task (one line per run), the options (core), and nothing at all when the
    extension is taken off "Events To Log". Never a token in the log.
 3. Overview: the link in the window, the button in the article list, the icon in the Control Panel (and off from the options),
    nothing of it for a user without the permission to manage the component.
Env: WGP_USER, WGP_PASS."""
import glob, json, os, re, subprocess, sys, time
import requests
import t_frontend as T
import t_backend as Bk

C = 'joomla-prove-j6-1'
results = []


def check(name, ok, info=''):
    results.append(bool(ok))
    print(('PASS ' if ok else 'FAIL ') + name + (' | ' + info if info else ''))


def sh(*a):
    r = subprocess.run(a, capture_output=True, text=True)
    return r.stdout + r.stderr


def cli(*a):
    return sh('sudo', 'docker', 'exec', '-u', 'www-data', C, 'php', 'cli/joomla.php', *a)


def ext_id(etype, element, folder=''):
    return T.sql("SELECT extension_id FROM jp_extensions WHERE type='%s' AND element='%s' AND folder='%s'" % (etype, element, folder)).strip()


def logs():
    return T.sql("SELECT message_language_key, user_id, message FROM jp_action_logs WHERE extension='com_webgclientpreview.link' ORDER BY id")


def set_loggable(on):
    p = json.loads(T.sql("SELECT params FROM jp_extensions WHERE element='com_actionlogs'").strip())
    lst = [e for e in p.get('loggable_extensions', []) if e != 'com_webgclientpreview'] + (['com_webgclientpreview'] if on else [])
    p['loggable_extensions'] = lst
    T.sql("UPDATE jp_extensions SET params='%s' WHERE element='com_actionlogs'" % json.dumps(p).replace("'", "''"))


def main():
    here = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
    new_zip = sorted(glob.glob(os.path.join(here, 'dist', 'pkg_webgclientpreview-*.zip')), key=lambda p: [int(x) for x in re.findall(r'\d+', os.path.basename(p))])[-1]

    # 1. clean install from zero
    for el in ('pkg_webgclientpreview', 'pkg_webganteprima'):
        if ext_id('package', el):
            cli('extension:remove', ext_id('package', el), '-n')
    set_loggable(False)
    T.sql("DELETE FROM jp_action_logs_extensions WHERE extension='com_webgclientpreview'")
    T.sql("DELETE FROM jp_action_logs WHERE extension LIKE 'com_webgclientpreview%'")
    check('after uninstall: no table, no log registration left', T.sql("SHOW TABLES LIKE 'jp_webgclientpreview%'").strip() == '' and T.sql("SELECT COUNT(*) FROM jp_action_log_config WHERE type_alias='com_webgclientpreview.link'").strip() == '0')
    sh('sudo', 'docker', 'cp', new_zip, C + ':/tmp/new.zip')
    sh('sudo', 'docker', 'exec', C, 'chown', 'www-data', '/tmp/new.zip')
    out = cli('extension:install', '--path=/tmp/new.zip')
    time.sleep(3)
    check('clean install succeeds', 'successfully' in out, out.strip().splitlines()[-1] if out.strip() else '')
    en = T.sql("SELECT folder, enabled FROM jp_extensions WHERE type='plugin' AND element='webgclientpreview' ORDER BY folder").split()
    check('the three plugins are enabled on a clean install', en == ['pagecache', '1', 'system', '1', 'task', '1'], str(en))
    check('tables created', len(T.sql("SHOW TABLES LIKE 'jp_webgclientpreview%'").split()) == 2)
    check('no trace of the old name in the database', T.sql("SELECT (SELECT COUNT(*) FROM jp_extensions WHERE element LIKE '%webganteprima%') + (SELECT COUNT(*) FROM jp_menu WHERE link LIKE '%webganteprima%') + (SELECT COUNT(*) FROM jp_assets WHERE name LIKE '%webganteprima%')").strip() == '0')
    check('admin menu item of the new component', T.sql("SELECT COUNT(*) FROM jp_menu WHERE client_id=1 AND link LIKE 'index.php?option=com_webgclientpreview%'").strip() == '1')
    check('User Actions Log: extension and content type registered', T.sql("SELECT COUNT(*) FROM jp_action_logs_extensions WHERE extension='com_webgclientpreview'").strip() == '1' and T.sql("SELECT table_name FROM jp_action_log_config WHERE type_alias='com_webgclientpreview.link'").strip() == '#__webgclientpreview_links')
    check('...and added to "Events To Log" on the first install', 'com_webgclientpreview' in T.sql("SELECT params FROM jp_extensions WHERE element='com_actionlogs'"))
    sites = T.sql("SELECT location FROM jp_update_sites s JOIN jp_update_sites_extensions e ON e.update_site_id=s.update_site_id WHERE e.extension_id=%s" % ext_id('package', 'pkg_webgclientpreview')).strip()
    check('update site of the new package: updates.xml under the new name of the repository', sites == 'https://raw.githubusercontent.com/WebG-it/webg-client-preview/main/updates.xml', sites)

    # an update (reinstall) never puts the extension back into "Events To Log" once the administrator took it off
    set_loggable(False)
    cli('extension:install', '--path=/tmp/new.zip')
    time.sleep(3)
    check('an update leaves "Events To Log" as the administrator set it', 'com_webgclientpreview' not in T.sql("SELECT params FROM jp_extensions WHERE element='com_actionlogs'"))

    # 2. the log
    A, B = T.IDS['A'], T.IDS['B']
    T.sql("DELETE FROM jp_webgclientpreview_links WHERE %s" % T.SC)
    s, ok = Bk.login(os.environ['WGP_USER'], os.environ['WGP_PASS'])
    admin = Bk.BASE + '/administrator/index.php'
    post = admin + '?option=com_webgclientpreview&tmpl=component'
    win = admin + '?option=com_webgclientpreview&view=link&tmpl=component&article_id=%d'
    tok = Bk.form_token(s.get(win % A).text)
    s.post(post, data={'task': 'link.generate', 'article_id': A, 'days': 9, 'label': 'off', tok: '1'})
    check('log off for the extension: nothing written', logs().strip() == '')

    set_loggable(True)
    import t_approval as Ap
    Ap.options(enabled=1, per_hour=50, extra='')
    r = s.post(post, data={'task': 'link.generate', 'article_id': A, 'days': 12, 'label': 'on', tok: '1'})
    url = re.search(r'id="wgp-new-link"[^>]*value="([^"]+)"', r.text).group(1).replace('&amp;', '&')
    token = url.split('wgp=')[1]
    lid = T.sql("SELECT id FROM jp_webgclientpreview_links WHERE article_id=%d AND label='on'" % A).strip()
    rv = s.post(post, data={'task': 'link.reveal', 'article_id': A, 'link_id': lid, tok: '1'}, allow_redirects=False)
    check('Copy link works', rv.status_code == 200 and rv.json().get('url', '').endswith(token))
    t2 = T.new_token(); T.seed(A, t2)
    s.post(post, data={'task': 'link.recover', 'article_id': A, 'pasted': t2, tok: '1'})
    path = url[url.index('/', 8):].replace(Bk.BASE, '')
    for do, comment in (('changes', 'commento riservato del cliente'), ('approve', '')):
        html = T.get(path)[2]
        Ap.post(path, {'wgp_do': do, 'wgp_csrf': Ap.csrf_of(html), 'wgp_comment': comment})
    time.sleep(1)
    lid2 = T.sql("SELECT id FROM jp_webgclientpreview_links WHERE article_id=%d AND label='test'" % A).strip()
    s.post(post, data={'task': 'link.revoke', 'article_id': A, 'link_id': lid2, tok: '1'})
    L = logs()
    keys = [l.split('\t')[0] for l in L.strip().splitlines()]
    for k in ('GENERATED', 'COPIED', 'RECOVERED', 'ANSWER_CHANGES', 'ANSWER_APPROVED', 'REVOKED'):
        check('log line %s' % k, 'COM_WEBGCLIENTPREVIEW_LOG_' + k in keys, str(keys))
    gen = [l for l in L.splitlines() if 'LOG_GENERATED' in l][0]
    check('...generate: article, duration, user, link to the article', '"days":"12"' in gen and '"title":"' in gen and '"username":"prove"' in gen and 'option=com_content&task=article.edit&id=%d' % A in gen.replace('\\/', '/'), gen[:200])
    ans = [l for l in L.splitlines() if 'LOG_ANSWER' in l]
    check('...customer answers: user id 0, no username, no comment', all(l.split('\t')[1] == '0' and 'username' not in l for l in ans) and 'commento riservato' not in L, str([a[:120] for a in ans]))
    check('...never a token, a link with wgp= or the key in the log', token not in L and t2 not in L and 'wgp=' not in L and 'key.php' not in L)

    # an administrator logged in on the site who answers from a preview is NOT written as the author (user id 0)
    fs = Bk.Sess(); fs.headers.update(Bk.H)
    lp = fs.get(Bk.BASE + '/index.php?option=com_users&view=login').text
    ret = re.search(r'name="return" value="([^"]*)"', lp)
    fs.post(Bk.BASE + '/index.php?option=com_users&task=user.login', data={'username': os.environ['WGP_USER'], 'password': os.environ['WGP_PASS'], 'return': ret.group(1) if ret else '', Bk.form_token(lp): '1'})
    logged = 'task=user.logout' in fs.get(Bk.BASE + '/index.php?option=com_users&view=login').text or 'Log out' in fs.get(Bk.BASE + '/index.php?option=com_users&view=login').text
    html = fs.get(Bk.BASE + path).text
    fs.post(Bk.BASE + path, data={'wgp_do': 'changes', 'wgp_csrf': Ap.csrf_of(html), 'wgp_comment': 'da amministratore collegato'}, allow_redirects=False)
    time.sleep(1)
    last = [l for l in logs().splitlines() if 'LOG_ANSWER' in l][-1]
    check('an administrator logged in on the site who answers is written as the customer (user id 0)', logged and len([l for l in logs().splitlines() if 'LOG_ANSWER' in l]) == 3 and last.split('\t')[1] == '0', 'logged in %s | %s' % (logged, last[:80]))

    # trash: one line with the count
    T.sql("UPDATE jp_content SET state=0 WHERE id=%d" % B)
    tb = Bk.form_token(s.get(win % B).text)
    s.post(post, data={'task': 'link.generate', 'article_id': B, 'days': 5, tb: '1'})
    s.post(post, data={'task': 'link.generate', 'article_id': B, 'days': 6, tb: '1'})
    lt = Bk.form_token(s.get(admin + '?option=com_content&view=articles').text)
    s.post(admin + '?option=com_content&view=articles', data={'task': 'articles.trash', 'cid[]': B, 'boxchecked': '1', lt: '1'})
    tr = [l for l in logs().splitlines() if 'LOG_CLOSED_TRASHED' in l]
    check('trash: one line with the number of links closed', len(tr) == 1 and '"count":"2"' in tr[0], str(tr)[:200])
    T.sql("UPDATE jp_content SET state=0 WHERE id=%d" % B)

    # scheduled task: one summary line per run, only when it changed something
    T.sql("UPDATE jp_webgclientpreview_links SET expires=DATE_SUB(UTC_TIMESTAMP(), INTERVAL 1 HOUR) WHERE article_id=%d AND state='active' AND label='on'" % A)
    T.sql("DELETE FROM jp_scheduler_tasks WHERE type='plg_task_webgclientpreview_cleanup'")
    T.sql("INSERT INTO jp_scheduler_tasks (asset_id,title,type,execution_rules,cron_rules,state,next_execution,priority,ordering,cli_exclusive,params,note,created,created_by) "
          "VALUES (0,'wgptest cleanup','plg_task_webgclientpreview_cleanup','{\"rule-type\":\"interval-hours\",\"interval-hours\":\"12\"}','{\"type\":\"interval\",\"exp\":\"PT12H\"}',1,DATE_ADD(UTC_TIMESTAMP(),INTERVAL 1 DAY),0,0,0,'{\"individual_log\":false,\"log_file\":\"\",\"notifications\":{}}','',UTC_TIMESTAMP(),709)")
    tid = T.sql("SELECT id FROM jp_scheduler_tasks WHERE title='wgptest cleanup'").strip()
    out1 = cli('scheduler:run', '--id=' + tid)
    out2 = cli('scheduler:run', '--id=' + tid)
    tl = [l for l in logs().splitlines() if 'LOG_TASK_CLEANUP' in l]
    check('scheduled task: one summary line for a run that closed links, none for an empty run', len(tl) == 1 and '"closed":"1"' in tl[0], (str(tl)[:160] + ' ' + out1.strip()[-80:]))
    # the same task started from the administrator (Run Test, a visit of a logged-in administrator): still user id 0
    T.sql("UPDATE jp_webgclientpreview_links SET expires=DATE_SUB(UTC_TIMESTAMP(), INTERVAL 1 HOUR) WHERE article_id=%d AND state='active'" % A)
    rt = Bk.form_token(s.get(admin + '?option=com_scheduler&view=tasks').text)
    s.get(admin + '?option=com_ajax&format=json&plugin=RunSchedulerTest&group=system&id=%s&%s=1' % (tid, rt))
    tl = [l for l in logs().splitlines() if 'LOG_TASK_CLEANUP' in l]
    check('scheduled task started by a logged-in administrator: the line has user id 0', len(tl) == 2 and all(l.split('\t')[1] == '0' for l in tl), str([l[:60] for l in tl]))
    T.sql("DELETE FROM jp_scheduler_tasks WHERE id=%s" % tid)

    # options: logged by the core (com_config)
    pg = s.get(admin + '?option=com_config&view=component&component=com_webgclientpreview').text
    ftok = Bk.form_token(pg)
    data = {k: v for k, v in re.findall(r'name="(jform\[[a-z_]+\])"[^>]*value="([^"]*)"', pg)}
    data.update({'jform[default_days]': '11', 'task': 'component.apply', 'id': ext_id('component', 'com_webgclientpreview'), 'component': 'com_webgclientpreview', ftok: '1'})
    s.post(admin + '?option=com_config', data=data)
    core = T.sql("SELECT COUNT(*) FROM jp_action_logs WHERE extension='com_config.component' AND message LIKE '%com_webgclientpreview%'").strip()
    check('a change of the options is logged by the core (com_config)', core != '0', core)

    al = s.get(admin + '?option=com_actionlogs&view=actionlogs&list[limit]=100&filter[extension]=com_webgclientpreview').text
    check('the log page shows translated lines with the link to the article', 'created a preview link for the article' in al and 'Customer (preview link) approved the article' in al and re.search(r'approved the article <a href="[^"]*option=com_content&(amp;)?task=article.edit&(amp;)?id=%d"' % A, al) is not None)

    # 3. ways to the overview
    check('window: link "All the links and the answers"', 'All the links and the answers' in s.get(win % A).text)
    lst = s.get(admin + '?option=com_content&view=articles').text
    check('article list: toolbar button to the overview', 'Preview links and answers' in lst and 'option=com_webgclientpreview&amp;view=links' in lst or 'option=com_webgclientpreview&view=links' in lst)
    cp = s.get(admin + '?option=com_cpanel&view=cpanel').text
    check('Control Panel: icon in the Site block', 'plg_system_webgclientpreview_overview' in cp and 'Preview links and answers' in cp)
    Ap.options(enabled=1, per_hour=50, extra='', quickicon_enabled=0)
    check('...switched off from the options', 'plg_system_webgclientpreview_overview' not in s.get(admin + '?option=com_cpanel&view=cpanel').text)
    Ap.options(enabled=1, per_hour=50, extra='', quickicon_enabled=1)
    ov = s.get(admin + '?option=com_webgclientpreview&view=links').text
    check('overview: clear title', 'Preview links and customer answers' in ov)

    T.sql("DELETE FROM jp_webgclientpreview_responses WHERE %s" % T.SC)
    T.sql("DELETE FROM jp_webgclientpreview_links WHERE %s" % T.SC)
    print('\n%d/%d passed' % (sum(results), len(results)))
    sys.exit(0 if all(results) else 1)


main()
