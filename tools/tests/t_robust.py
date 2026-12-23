#!/usr/bin/env python3
"""0.2.2 review (deadlocks, 1213 / 1205): writes that cross each other at the same moment must never become an error page.
 1. Parallel load: many visitors on valid previews while several backend sessions generate, revoke, move articles to the Trash and
    open the overview (closing expired links, purging history) and rows are inserted and expired all the time. Every HTTP answer
    of every thread is counted; any 5xx fails the test.
 2. The counter of openings writes at most once a minute per link.
 3. A link is created even when closing the expired ones fails: a row of an expired link is locked by another connection, the lock
    wait timeout of the test database is lowered, and the generate must still give a link.
Env: WGP_USER, WGP_PASS. Usage: t_robust.py [seconds]"""
import collections, os, re, subprocess, sys, threading, time
import requests
import t_frontend as T
import t_backend as Bk

SECS = int(sys.argv[1]) if len(sys.argv) > 1 else 40
A, B = T.IDS['A'], T.IDS['B']
results = []
stop = False
codes = collections.Counter()
bad = []
lock = threading.Lock()


def check(name, ok, info=''):
    ok = bool(ok)
    results.append(ok)
    print(('PASS ' if ok else 'FAIL ') + name + (' | ' + info if info else ''))


def note(r, who):
    with lock:
        codes[r.status_code] += 1
        if r.status_code >= 500 and len(bad) < 5:
            bad.append((who, r.status_code, re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', r.text))[-200:]))


def reader(tok):
    s = requests.Session(); s.headers.update(Bk.H)
    while not stop:
        note(s.get(T.BASE + T.url(A, tok), allow_redirects=False, timeout=60), 'reader')


def admin_loop(kind):
    s, _ = Bk.login(os.environ['WGP_USER'], os.environ['WGP_PASS'])
    win = Bk.BASE + '/administrator/index.php?option=com_webgclientpreview&view=link&tmpl=component&article_id=%d' % B
    ov = Bk.BASE + '/administrator/index.php?option=com_webgclientpreview&view=links'
    post = Bk.BASE + '/administrator/index.php?option=com_webgclientpreview&tmpl=component'
    tok = Bk.form_token(s.get(win).text)
    n = 0
    while not stop:
        n += 1
        if kind == 'churn':
            for _ in range(3):
                T.seed(B, T.new_token(), days=-1)
            note(s.post(post, data={'task': 'link.generate', 'article_id': B, 'days': 1, 'label': 'wgptest-robust', tok: '1'}), 'generate')
            lid = T.sql("SELECT id FROM jp_webgclientpreview_links WHERE article_id=%d AND label='wgptest-robust' AND state='active' ORDER BY id DESC LIMIT 1" % B).strip()
            if lid:
                note(s.post(post, data={'task': 'link.revoke', 'article_id': B, 'link_id': lid, tok: '1'}), 'revoke')
        elif kind == 'overview':
            note(s.get(ov), 'overview')
        else:   # trash and restore the article of the previews being generated
            T.sql("UPDATE jp_content SET state=-2 WHERE id=%d" % B)
            T.sql("UPDATE jp_content SET state=0 WHERE id=%d" % B)
            T.sql("UPDATE jp_webgclientpreview_links SET expires=DATE_SUB(UTC_TIMESTAMP(), INTERVAL 1 MINUTE) WHERE article_id=%d AND label LIKE 'wgptest-robust%%' AND state='active' LIMIT 2" % B)
            time.sleep(0.2)


def main():
    global stop
    T.sql("DELETE FROM jp_webgclientpreview_links WHERE %s" % T.SC)
    T.sql("DELETE FROM jp_webgclientpreview_responses WHERE link_id NOT IN (SELECT id FROM jp_webgclientpreview_links)")

    # 2. the counter: two openings in a row count once
    t0 = T.new_token(); T.seed(A, t0)
    T.get(T.url(A, t0)); T.get(T.url(A, t0))
    check('opening counter: two openings within a minute count once', T.sql("SELECT uses FROM jp_webgclientpreview_links WHERE article_id=%d" % A).strip() == '1')
    T.sql("UPDATE jp_webgclientpreview_links SET last_used=DATE_SUB(UTC_TIMESTAMP(), INTERVAL 2 MINUTE) WHERE article_id=%d" % A)
    T.get(T.url(A, t0))
    check('opening counter: an opening after a minute counts again', T.sql("SELECT uses FROM jp_webgclientpreview_links WHERE article_id=%d" % A).strip() == '2')

    # 1. parallel load
    tok = T.new_token(); T.seed(A, tok)
    th = [threading.Thread(target=reader, args=(tok,)) for _ in range(12)]
    th += [threading.Thread(target=admin_loop, args=(k,)) for k in ('churn', 'churn', 'overview', 'overview', 'trash')]
    for t in th:
        t.start()
    time.sleep(SECS)
    stop = True
    for t in th:
        t.join()
    total = sum(codes.values())
    check('parallel load (%d requests: previews, generate, revoke, overview, trash): not one 5xx' % total, total > 300 and not any(c >= 500 for c in codes), '%s %s' % (dict(codes), bad))
    T.sql("UPDATE jp_content SET state=0 WHERE id=%d" % B)

    # 3. creation survives a failed closing of expired links
    T.sql("DELETE FROM jp_webgclientpreview_links WHERE %s" % T.SC)
    exp = T.new_token(); T.seed(B, exp, days=-1)
    eid = T.sql("SELECT id FROM jp_webgclientpreview_links WHERE article_id=%d" % B).strip()
    old = T.sql("SELECT @@GLOBAL.innodb_lock_wait_timeout").strip()
    T.sql("SET GLOBAL innodb_lock_wait_timeout=2")
    holder = subprocess.Popen(['sudo', 'docker', 'exec', '-i', T.DB, 'sh', '-c', 'mariadb -uroot -p"$MARIADB_ROOT_PASSWORD" joomla'],
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        holder.stdin.write("BEGIN; SELECT id FROM jp_webgclientpreview_links WHERE id=%s FOR UPDATE; DO SLEEP(14); ROLLBACK;\n" % eid)
        holder.stdin.flush()
        time.sleep(1.5)
        s, _ = Bk.login(os.environ['WGP_USER'], os.environ['WGP_PASS'])
        win = Bk.BASE + '/administrator/index.php?option=com_webgclientpreview&view=link&tmpl=component&article_id=%d' % B
        tk = Bk.form_token(s.get(win).text)
        t1 = time.time()
        r = s.post(Bk.BASE + '/administrator/index.php?option=com_webgclientpreview&tmpl=component', data={'task': 'link.generate', 'article_id': B, 'days': 3, 'label': 'wgptest-locked', tk: '1'}, allow_redirects=True)
        took = time.time() - t1
        made = T.sql("SELECT COUNT(*) FROM jp_webgclientpreview_links WHERE label='wgptest-locked'").strip()
        check('a link is created although closing the expired ones is blocked by a lock (r=%d, %.1f s)' % (r.status_code, took), r.status_code == 200 and made == '1' and 'wgp-new-link' in r.text, 'links %s' % made)
    finally:
        holder.communicate(timeout=40)
        T.sql("SET GLOBAL innodb_lock_wait_timeout=%s" % old)
    T.sql("DELETE FROM jp_webgclientpreview_links WHERE %s" % T.SC)
    print('\n%d/%d passed' % (sum(results), len(results)))
    sys.exit(0 if all(results) else 1)


main()
