#!/usr/bin/env python3
"""The limit of answers is atomic (50 simultaneous answers give exactly the limit, at most that many mails), the history of a link is
cut at 100 answers and goes with the link when it really expires, and a slow mail server does not slow down the customer.
Env: WGP_USER, WGP_PASS."""
import json, os, re, subprocess, sys, threading, time
import requests
import t_frontend as T
import t_backend as Bk
import t_approval as A

C = A.C
results = []


def check(name, ok, info=''):
    ok = bool(ok)
    results.append(ok)
    print(('PASS ' if ok else 'FAIL ') + name + (' | ' + info if info else ''))


def sendmail(slow):
    body = '#!/bin/sh\\n' + ('sleep 4\\n' if slow else '') + 'cat > /tmp/wgpmail_$(date +%%s%%N).eml\\n'
    subprocess.run(['sudo', 'docker', 'exec', C, 'sh', '-c', "printf '%s' > /usr/local/bin/wgpsendmail && chmod 755 /usr/local/bin/wgpsendmail" % body])


def mail_count():
    out = subprocess.run(['sudo', 'docker', 'exec', C, 'sh', '-c', 'ls /tmp/wgpmail_*.eml 2>/dev/null | wc -l'], capture_output=True, text=True).stdout.strip()
    return int(out or 0)


def main():
    Aid = T.IDS['A']
    saved = T.sql("SELECT params FROM jp_extensions WHERE element='com_webgclientpreview' AND type='component'").strip()
    T.sql("DELETE FROM jp_webgclientpreview_links WHERE %s" % T.SC)
    for kv in ('mailonline=1', 'mailer=sendmail', 'sendmail=/usr/local/bin/wgpsendmail', 'mailfrom=preview@example.invalid', 'fromname=Preview'):
        A.cli('config:set', kv)
    try:
        # ---------------------------------------------------------------- 50 simultaneous answers, limit 5
        A.options(enabled=1, per_hour=5, extra='')
        sendmail(False)
        A.clear_mails()
        tok = T.new_token(); T.seed(Aid, tok)
        u = T.url(Aid, tok)
        lid = T.sql("SELECT id FROM jp_webgclientpreview_links WHERE article_id=%d ORDER BY id DESC LIMIT 1" % Aid).strip()
        page = A.page(u).text
        csrf = A.csrf_of(page)
        codes, lock, start = [], threading.Lock(), threading.Event()

        def worker(i):
            start.wait()
            data = {'wgp_do': 'changes' if i % 2 else 'approve', 'wgp_csrf': csrf}
            if i % 2:
                data['wgp_comment'] = 'comment number %d' % i
            r = A.post(u, data)
            with lock:
                codes.append((r.status_code, 'Too many answers' in r.text))

        th = [threading.Thread(target=worker, args=(i,)) for i in range(50)]
        for t in th:
            t.start()
        start.set()
        for t in th:
            t.join()
        time.sleep(5)
        rows = int(T.sql("SELECT COUNT(*) FROM jp_webgclientpreview_responses WHERE link_id=%s" % lid).strip())
        redirects = sum(1 for c, _ in codes if c == 303)
        refused = sum(1 for c, m in codes if c != 303 and m)
        check('50 simultaneous answers: exactly 5 rows in the history', rows == 5, 'rows %d' % rows)
        check('50 simultaneous answers: 5 accepted (303), 45 told "too many"', redirects == 5 and refused == 45, '303: %d, refused: %d, other: %d' % (redirects, refused, 50 - redirects - refused))
        check('at most 5 mails (exactly the accepted ones)', mail_count() == 5, '%d mails' % mail_count())
        st = T.sql("SELECT approval_status FROM jp_webgclientpreview_links WHERE id=%s" % lid).strip()
        last = T.sql("SELECT status FROM jp_webgclientpreview_responses WHERE link_id=%s ORDER BY id DESC LIMIT 1" % lid).strip()
        check('the link holds the last answer of the history', st == last, '%s / %s' % (st, last))

        # ---------------------------------------------------------------- history ceiling: 100 per link
        T.sql("DELETE FROM jp_webgclientpreview_responses WHERE link_id=%s" % lid)
        T.sql("INSERT INTO jp_webgclientpreview_responses (link_id, article_id, status, comment, created) "
              "SELECT %s, %d, 'approved', CONCAT('old ', seq), DATE_SUB(UTC_TIMESTAMP(), INTERVAL (200 + seq) MINUTE) FROM seq_1_to_130" % (lid, Aid))
        before = int(T.sql("SELECT COUNT(*) FROM jp_webgclientpreview_responses WHERE link_id=%s" % lid).strip())
        A.options(enabled=1, per_hour=5, extra='')
        csrf = A.csrf_of(A.page(u).text)
        r = A.post(u, {'wgp_do': 'changes', 'wgp_csrf': csrf, 'wgp_comment': 'the newest answer'})
        after = int(T.sql("SELECT COUNT(*) FROM jp_webgclientpreview_responses WHERE link_id=%s" % lid).strip())
        newest = T.sql("SELECT comment FROM jp_webgclientpreview_responses WHERE link_id=%s ORDER BY id DESC LIMIT 1" % lid).strip()
        oldest_kept = T.sql("SELECT MIN(id) FROM jp_webgclientpreview_responses WHERE link_id=%s" % lid).strip()
        gone = T.sql("SELECT COUNT(*) FROM jp_webgclientpreview_responses WHERE link_id=%s AND comment IN ('old 1','old 2','old 30')" % lid).strip()
        check('history ceiling: %d answers + 1 new = exactly 100 kept' % before, r.status_code == 303 and after == 100, 'after %d' % after)
        check('the newest answer is kept, the oldest ones are the ones deleted', newest == 'the newest answer' and gone == '0')

        # ---------------------------------------------------------------- real expiry: the link ends, the history STAYS (0.2.2)
        s, ok = Bk.login(os.environ['WGP_USER'], os.environ['WGP_PASS'])
        T.sql("UPDATE jp_webgclientpreview_links SET expires=DATE_SUB(UTC_TIMESTAMP(), INTERVAL 1 MINUTE) WHERE id=%s" % lid)
        check('before the clean-up the history of the expired link is still there', T.sql("SELECT COUNT(*) FROM jp_webgclientpreview_responses WHERE link_id=%s" % lid).strip() == '100')
        tk = Bk.form_token(s.get(Bk.BASE + '/administrator/index.php?option=com_webgclientpreview&view=link&tmpl=component&article_id=%d' % T.IDS['B']).text)
        s.post(Bk.BASE + '/administrator/index.php?option=com_webgclientpreview&tmpl=component', data={'task': 'link.generate', 'article_id': T.IDS['B'], 'days': 1, 'label': 'wgptest-purge', tk: '1'})
        row = T.sql("SELECT state, token_hash LIKE 'dead%%', token_enc IS NULL FROM jp_webgclientpreview_links WHERE id=%s" % lid).strip().split('\t')
        check('the lazy closing of expired links ends the link: state expired, hash destroyed, copy removed', row == ['expired', '1', '1'], str(row))
        check('...and its whole history is still there (100 answers)', T.sql("SELECT COUNT(*) FROM jp_webgclientpreview_responses WHERE link_id=%s" % lid).strip() == '100')

        # ---------------------------------------------------------------- a slow mail server does not slow the customer down
        sendmail(True)
        A.clear_mails()
        T.sql("DELETE FROM jp_webgclientpreview_links WHERE %s" % T.SC)
        T.sql("DELETE FROM jp_webgclientpreview_responses WHERE article_id=%d" % Aid)   # history now outlives the link: clean by hand
        tok = T.new_token(); T.seed(Aid, tok)
        u = T.url(Aid, tok)
        csrf = A.csrf_of(A.page(u).text)
        t0 = time.time()
        r = A.post(u, {'wgp_do': 'approve', 'wgp_csrf': csrf})
        elapsed = time.time() - t0
        check('slow mail (4 s): the customer gets the 303 at once', r.status_code == 303 and elapsed < 2.5, '%.2f s' % elapsed)
        check('...and the answer is already saved', T.sql("SELECT COUNT(*) FROM jp_webgclientpreview_responses WHERE article_id=%d" % Aid).strip() == '1')
        n_now = mail_count()
        time.sleep(7)
        check('...the mail arrives after the response', n_now == 0 and mail_count() == 1, 'at once %d, later %d' % (n_now, mail_count()))
        # the customer closes the connection the very moment he sends the answer: it is saved and the mail goes out anyway
        import socket
        A.clear_mails()
        T.sql("DELETE FROM jp_webgclientpreview_responses WHERE article_id=%d" % Aid)
        T.sql("DELETE FROM jp_webgclientpreview_links WHERE %s" % T.SC)
        tok = T.new_token(); T.seed(Aid, tok)
        u = T.url(Aid, tok)
        csrf = A.csrf_of(A.page(u).text)
        body = 'wgp_do=approve&wgp_csrf=' + csrf
        host, port = T.BASE.replace('http://', '').split(':')
        sk = socket.create_connection((host, int(port)))
        sk.sendall(('POST %s HTTP/1.1\r\nHost: %s:%s\r\nX-Forwarded-Proto: https\r\nContent-Type: application/x-www-form-urlencoded\r\nContent-Length: %d\r\nConnection: close\r\n\r\n%s' % (u, host, port, len(body), body)).encode())
        sk.close()      # gone, without reading a byte
        time.sleep(9)
        check('client gone at once: the answer is saved', T.sql("SELECT COUNT(*) FROM jp_webgclientpreview_responses WHERE article_id=%d" % Aid).strip() == '1')
        check('client gone at once: the mail is sent all the same', mail_count() == 1, '%d mails' % mail_count())

        # the page is back at once also when the mail cannot be sent at all
        A.cli('config:set', 'mailonline=0')
        csrf = A.csrf_of(A.page(u).text)
        t0 = time.time()
        r = A.post(u, {'wgp_do': 'approve', 'wgp_csrf': csrf})
        check('mail switched off: the answer is saved and the customer is not held', r.status_code == 303 and time.time() - t0 < 2.5)
    finally:
        T.sql("UPDATE jp_extensions SET params='%s' WHERE element='com_webgclientpreview' AND type='component'" % saved.replace("'", "''"))
        for kv in ('mailonline=0', 'mailer=mail'):
            A.cli('config:set', kv)
        subprocess.run(['sudo', 'docker', 'exec', C, 'sh', '-c', 'rm -f /tmp/wgpmail_*.eml /usr/local/bin/wgpsendmail'])
        T.sql("DELETE FROM jp_webgclientpreview_links WHERE %s" % T.SC)
        T.sql("DELETE FROM jp_webgclientpreview_responses WHERE article_id IN (695,696,697,698,699,700)")
    print('\n%d/%d passed' % (sum(results), len(results)))
    sys.exit(0 if all(results) else 1)


main()
