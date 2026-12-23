#!/usr/bin/env python3
"""N2: a valid token must never give a 404 under concurrent load. 16 threads read the preview of article A with a valid
token while another session keeps generating and revoking links on article B (every generate runs the lazy closing of expired
links) and expired rows are inserted all the time for it to close. Counts every answer that is not 200.
Env: WGP_USER, WGP_PASS, WGP_BASE, WGP_DB. Usage: t_stress.py [seconds]"""
import os, re, sys, threading, time, collections
import requests
import t_frontend as T
import t_backend as Bk

SECS = int(sys.argv[1]) if len(sys.argv) > 1 else 40
A, B = T.IDS['A'], T.IDS['B']
stop = False
codes = collections.Counter()
bad = []
lock = threading.Lock()


def reader(tok):
    s = requests.Session(); s.headers.update(Bk.H)
    while not stop:
        r = s.get(T.BASE + T.url(A, tok), allow_redirects=False, timeout=30)
        ok = r.status_code == 200 and 'Testo segreto A' in r.text
        with lock:
            codes[r.status_code if not ok else 200] += 1
            if not ok and len(bad) < 5:
                bad.append((time.strftime('%X'), r.status_code, re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', r.text))[-220:]))


def churn():
    s, _ = Bk.login(os.environ['WGP_USER'], os.environ['WGP_PASS'])
    tok = Bk.form_token(s.get(Bk.BASE + '/administrator/index.php?option=com_webgclientpreview&view=link&tmpl=component&article_id=%d' % B).text)
    post = Bk.BASE + '/administrator/index.php?option=com_webgclientpreview&tmpl=component'
    while not stop:
        # expired rows for the lazy purge to delete, then a generate (purges) and a revoke of it
        for _ in range(5):
            T.seed(B, T.new_token(), days=-1)
        s.post(post, data={'task': 'link.generate', 'article_id': B, 'days': 1, 'label': 'wgptest-stress', tok: '1'})
        lid = T.sql("SELECT id FROM jp_webgclientpreview_links WHERE article_id=%d AND label='wgptest-stress' AND state='active' ORDER BY id DESC LIMIT 1" % B).strip()
        if lid:
            s.post(post, data={'task': 'link.revoke', 'article_id': B, 'link_id': lid, tok: '1'})


def main():
    global stop
    T.sql("DELETE FROM jp_webgclientpreview_links WHERE %s" % T.SC)
    tok = T.new_token(); T.seed(A, tok)
    th = [threading.Thread(target=reader, args=(tok,)) for _ in range(16)] + [threading.Thread(target=churn)]
    for t in th:
        t.start()
    time.sleep(SECS)
    stop = True
    for t in th:
        t.join()
    T.sql("DELETE FROM jp_webgclientpreview_links WHERE %s" % T.SC)
    total = sum(codes.values())
    print('requests %d, answers %s, non-200: %s' % (total, dict(codes), bad))
    sys.exit(0 if set(codes) == {200} else 1)


main()
