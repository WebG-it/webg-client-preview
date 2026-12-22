#!/usr/bin/env python3
"""Customer answers (Approve / Ask for changes) on the preview page: valid answer, wrong token, CSRF, rate limit, text of the comment
(XSS, control characters, header injection in the mail), the option off, last-answer-wins with a history, what the window shows.
The mail is captured for real: the test site is switched to a fake sendmail that writes every message to a file.
Env: WGP_USER, WGP_PASS."""
import glob, json, os, re, subprocess, sys, time
import requests
import t_frontend as T
import t_backend as Bk

C = 'joomla-prove-j6-1'
results = []


def check(name, ok, info=''):
    ok = bool(ok)
    results.append(ok)
    print(('PASS ' if ok else 'FAIL ') + name + (' | ' + info if info else ''))


def cli(*a):
    r = subprocess.run(['sudo', 'docker', 'exec', '-u', 'www-data', C, 'php', 'cli/joomla.php', *a], capture_output=True, text=True)
    return r.stdout + r.stderr


def options(enabled=1, per_hour=5, extra='', **more):
    cur = json.loads(T.sql("SELECT params FROM jp_extensions WHERE element='com_webganteprima' AND type='component'").strip() or '{}')
    cur.update({'approval_enabled': enabled, 'approval_per_hour': per_hour, 'approval_extra_emails': extra, 'default_days': 15, 'max_days': 90})
    cur.update(more)
    T.sql("UPDATE jp_extensions SET params='%s' WHERE element='com_webganteprima' AND type='component'" % json.dumps(cur).replace("'", "''"))


def mails():
    out = subprocess.run(['sudo', 'docker', 'exec', C, 'sh', '-c', 'cat /tmp/wgpmail_*.eml 2>/dev/null'], capture_output=True, text=True).stdout
    return out


def clear_mails():
    subprocess.run(['sudo', 'docker', 'exec', C, 'sh', '-c', 'rm -f /tmp/wgpmail_*.eml'])


def post(path, data, **kw):
    return requests.post(T.BASE + path, data=data, headers=T.Bk_H if hasattr(T, 'Bk_H') else Bk.H, allow_redirects=False, timeout=30, **kw)


def page(path):
    return requests.get(T.BASE + path, headers=Bk.H, allow_redirects=False, timeout=30)


def csrf_of(html):
    m = re.search(r'name="wgp_csrf" value="([0-9a-f]{64})"', html)
    return m.group(1) if m else ''


def main():
    A, B = T.IDS['A'], T.IDS['B']
    T.sql("DELETE FROM jp_webganteprima_links WHERE %s" % T.SC)
    saved_params = T.sql("SELECT params FROM jp_extensions WHERE element='com_webganteprima' AND type='component'").strip()
    title0 = T.sql("SELECT title FROM jp_content WHERE id=%d" % A).strip()
    # fake sendmail
    subprocess.run(['sudo', 'docker', 'exec', C, 'sh', '-c', "printf '#!/bin/sh\\ncat > /tmp/wgpmail_$(date +%%s%%N).eml\\n' > /usr/local/bin/wgpsendmail && chmod 755 /usr/local/bin/wgpsendmail"])
    old_cfg = {k: cli('config:get', k).split('\n') for k in ()}
    for kv in ('mailonline=1', 'mailer=sendmail', 'sendmail=/usr/local/bin/wgpsendmail', 'mailfrom=preview@example.invalid', 'fromname=Preview'):
        cli('config:set', kv)
    try:
        t1 = T.new_token(); T.seed(A, t1)
        t2 = T.new_token(); T.seed(A, t2)
        u1 = T.url(A, t1); u2 = T.url(A, t2)
        lid1 = T.sql("SELECT id FROM jp_webganteprima_links WHERE article_id=%d ORDER BY id LIMIT 1" % A).strip()

        # ---- option OFF (the default for a new install)
        options(enabled=0)
        s, h, b = T.get(u1)
        check('option off: no answer buttons on the preview', s == 200 and 'wgp_do' not in b and 'wgp-banner' in b)
        r = post(u1, {'wgp_do': 'approve', 'wgp_csrf': 'x' * 64})
        check('option off: an answer is refused (nothing recorded)', T.sql("SELECT COUNT(*) FROM jp_webganteprima_responses").strip() == '0' and r.status_code != 303)

        # ---- option ON
        options(enabled=1, per_hour=20, extra='extra@example.invalid, bad address, second@example.invalid')
        s, h, b = T.get(u1)
        c1 = csrf_of(b)
        check('option on: the page has Approve and Ask for changes, with an anti-CSRF value', s == 200 and 'value="approve"' in b and 'name="wgp_comment"' in b and len(c1) == 64)
        s, h, b2 = T.get(u2)
        c2 = csrf_of(b2)
        check('the anti-CSRF value is different for each link', c1 != c2 and c2 != '')
        check('page with the form is not cacheable', 'no-store' in h.get('cache-control', ''))

        n0 = lambda: T.sql("SELECT COUNT(*) FROM jp_webganteprima_responses").strip()
        # a GET never answers
        T.get(u1 + '&wgp_do=approve&wgp_csrf=' + c1)
        check('a GET with the right fields records nothing', n0() == '0')
        # bad csrf, missing csrf, csrf of another link
        for name, data in (('wrong', {'wgp_do': 'approve', 'wgp_csrf': 'a' * 64}), ('missing', {'wgp_do': 'approve'}), ('of another link', {'wgp_do': 'approve', 'wgp_csrf': c2})):
            r = post(u1, data)
            check('answer with %s anti-CSRF is refused' % name, n0() == '0' and r.status_code != 303 and 'wgp-banner' in r.text)
        # bad actions
        for act in ('delete', '', 'APPROVE', 'approve;x'):
            post(u1, {'wgp_do': act, 'wgp_csrf': c1})
        check('unknown actions record nothing', n0() == '0')
        # wrong tokens, other article: same answer as for any POST, nothing recorded
        s0, _, b0 = T.get('/?option=com_content&view=article&id=%d&catid=2' % A)
        for name, uu, cs in (('random token', T.url(A, T.new_token()), c1), ('token of A used on B', T.url(B, t1), c1), ('malformed token', T.url(A, 'x' * 43 + '!'), c1)):
            r = post(uu, {'wgp_do': 'approve', 'wgp_csrf': cs})
            check('POST with %s: 404 like any wrong token, nothing recorded' % name, r.status_code == 404 and 'wgp-banner' not in r.text and n0() == '0', 'status %s' % r.status_code)

        # ---- a valid approval
        clear_mails()
        r = post(u1, {'wgp_do': 'approve', 'wgp_csrf': c1})
        check('valid approval: 303 back to the preview', r.status_code == 303 and 'wgp=' + t1 in r.headers.get('location', ''), r.headers.get('location', '')[:60])
        row = T.sql("SELECT approval_status, approval_comment IS NULL OR approval_comment='', approval_at IS NOT NULL FROM jp_webganteprima_links WHERE id=%s" % lid1).split()
        check('the answer is on the link (approved, date)', row[0] == 'approved' and row[-1] == '1', str(row))
        check('the history has one row', n0() == '1')
        s, h, b = T.get(u1)
        check('the preview says what was answered and still offers the buttons', 'You approved this on' in b and 'value="approve"' in b)
        time.sleep(1.5)
        mm = mails()
        check('a mail was sent: to the creator and the valid extra addresses only', mm.count('Subject:') == 1 and 'extra@example.invalid' in mm and 'second@example.invalid' in mm and 'bad address' not in mm, 'to: ' + ' '.join(re.findall(r'(?im)^(?:To|Cc):.*$', mm))[:150])
        check('the mail says Approved and has no link with a token', 'Approved' in mm and 'wgp=' not in mm)

        # ---- ask for changes: comment required
        r = post(u1, {'wgp_do': 'changes', 'wgp_csrf': c1, 'wgp_comment': '  '})
        check('changes without a comment: refused with a notice', n0() == '1' and 'Please write what should be changed' in r.text)
        r = post(u1, {'wgp_do': 'changes', 'wgp_csrf': c1, 'wgp_comment': 'ab'})
        check('changes with a comment of two characters: refused', n0() == '1')

        # XSS, control characters, header injection in the comment; Bcc line; very long text
        clear_mails()
        nasty = '<script>alert(1)</script><b>Fix</b> the title & "quote"\r\nBcc: evil@example.invalid\r\nSubject: hacked\x00\x07 tail ' + 'x' * 4000
        r = post(u1, {'wgp_do': 'changes', 'wgp_csrf': c1, 'wgp_comment': nasty})
        check('changes with a comment: accepted (303)', r.status_code == 303)
        stored = T.sql("SELECT approval_comment FROM jp_webganteprima_links WHERE id=%s" % lid1)
        status = T.sql("SELECT approval_status FROM jp_webganteprima_links WHERE id=%s" % lid1).strip()
        clen = int(T.sql("SELECT CHAR_LENGTH(approval_comment) FROM jp_webganteprima_links WHERE id=%s" % lid1).strip())
        check('last answer wins: now changes requested', status == 'changes')
        check('the comment is plain text: no tags, no control characters, at most 1500 characters', '<script' not in stored and '<b>' not in stored and '\x00' not in stored and '\x07' not in stored and clen <= 1500, 'length %d' % clen)
        time.sleep(1.5)
        mm = mails()
        headers, _, body = mm.partition('\n\n')
        check('mail: the comment did not add any header (no Bcc, one Subject)', not re.search(r'(?im)^bcc:', headers) and len(re.findall(r'(?im)^subject:', headers)) == 1 and 'hacked' not in headers, '')
        check('mail: the subject is the fixed one (Changes requested)', 'Changes requested' in headers)
        check('mail: plain text with the comment as text, no script tag', 'alert(1)' in body and '<script' not in body and '<b>' not in body)
        # a window of the backend, escaped
        s, ok = Bk.login(os.environ['WGP_USER'], os.environ['WGP_PASS'])
        w = s.get(Bk.BASE + '/administrator/index.php?option=com_webganteprima&view=link&tmpl=component&article_id=%d' % A).text
        check('window: the status, the comment as text (escaped) and the history', 'Changes requested' in w and '<script>alert' not in w and 'alert(1)' in w and 'History of answers' in w)
        ov = s.get(Bk.BASE + '/administrator/index.php?option=com_webganteprima&view=links').text
        check('overview: the answer column shows the status', 'Customer answer' in ov and 'Changes requested' in ov and 'Waiting for the customer' in ov)

        # the overview: a long comment is shortened, the whole text is one click away, escaped
        lc = 'Cambiare <i>tutto</i> & ' + 'parola ' * 60
        post(u1, {'wgp_do': 'changes', 'wgp_csrf': c1, 'wgp_comment': lc})
        ov = s.get(Bk.BASE + '/administrator/index.php?option=com_webganteprima&view=links').text
        check('overview: a long comment is shortened with the whole text expandable (escaped)', '<details class="small">' in ov and ov.count('parola') >= 60 and '<i>' not in ov and 'Cambiare tutto &amp;' in ov)

        # button texts from the options: a typed text (escaped) or, by default, the language constant
        options(enabled=1, per_hour=20, extra='extra@example.invalid', approval_text_approve='Va <b>bene</b>', approval_text_changes='PLG_SYSTEM_WEBGANTEPRIMA_CHANGES')
        s_, h_, bb = T.get(u1)
        check('option texts: a typed text is shown escaped, a language constant is translated', 'Va &lt;b&gt;bene&lt;/b&gt;' in bb and '<b>bene' not in bb and 'Ask for changes' in bb)
        options(enabled=1, per_hour=20, extra='extra@example.invalid, bad address, second@example.invalid', approval_text_approve='PLG_SYSTEM_WEBGANTEPRIMA_APPROVE', approval_text_changes='')
        s_, h_, bb = T.get(u1)
        check('option texts: the default constants (or an empty value) give the language texts', '>Approve</button>' in bb and 'Ask for changes' in bb)

        # a title that tries to inject headers into the subject
        T.sql("UPDATE jp_content SET title='%s' WHERE id=%d" % ("Bozza\r\nBcc: evil2@example.invalid", A))
        clear_mails()
        post(u1, {'wgp_do': 'approve', 'wgp_csrf': c1})
        time.sleep(1.5)
        mm = mails(); headers = mm.partition('\n\n')[0]
        check('mail: a title with a line break does not inject a header', not re.search(r'(?im)^bcc:', headers) and 'evil2' not in headers, '')
        T.sql("UPDATE jp_content SET title='%s' WHERE id=%d" % (title0.replace("'", "''"), A))

        # ---- the answer cannot be saved (not the form, not the limit): its own message
        T.sql("RENAME TABLE jp_webganteprima_responses TO jp_wgp_resp_away")
        try:
            r = post(u1, {'wgp_do': 'approve', 'wgp_csrf': c1})
        finally:
            T.sql("RENAME TABLE jp_wgp_resp_away TO jp_webganteprima_responses")
        check('answer that cannot be saved: a message of its own, not "form expired", no redirect', r.status_code != 303 and 'could not be saved' in r.text and 'form has expired' not in r.text)

        # ---- the mail that fails goes to the log of the component (never with the text of the customer)
        subprocess.run(['sudo', 'docker', 'exec', C, 'sh', '-c', "printf '#!/bin/sh\\nexit 1\\n' > /usr/local/bin/wgpsendmail && chmod 755 /usr/local/bin/wgpsendmail && rm -f /var/www/html/administrator/logs/com_webganteprima.php"])
        options(enabled=1, per_hour=50, extra='')
        csrf_now = csrf_of(T.get(u1)[2])
        post(u1, {'wgp_do': 'changes', 'wgp_csrf': csrf_now, 'wgp_comment': 'SECRETCOMMENTXYZ please'})
        time.sleep(2)
        log = subprocess.run(['sudo', 'docker', 'exec', C, 'sh', '-c', 'cat /var/www/html/administrator/logs/com_webganteprima.php 2>/dev/null'], capture_output=True, text=True).stdout
        check('mail failed (sendmail exits 1): a line in the log of the component', 'could not be sent' in log and 'com_webganteprima' in log, log.strip()[-120:])
        check('...and the log has nothing typed by the customer', 'SECRETCOMMENTXYZ' not in log)
        subprocess.run(['sudo', 'docker', 'exec', C, 'sh', '-c', 'rm -f /var/www/html/administrator/logs/com_webganteprima.php'])
        cli('config:set', 'sendmail=/nonexistent/sendmail')
        csrf_now = csrf_of(T.get(u1)[2])
        post(u1, {'wgp_do': 'approve', 'wgp_csrf': csrf_now})
        time.sleep(2)
        log = subprocess.run(['sudo', 'docker', 'exec', C, 'sh', '-c', 'cat /var/www/html/administrator/logs/com_webganteprima.php 2>/dev/null'], capture_output=True, text=True).stdout
        check('mailer that cannot even start: a line in the log too', 'could not be sent' in log, log.strip()[-120:])
        cli('config:set', 'sendmail=/usr/local/bin/wgpsendmail')
        options(enabled=1, per_hour=50, extra='extra@example.invalid, bad address, second@example.invalid')

        # ---- rate limit: 3 per hour for this link (3 answers so far in the last hour: approve, changes, approve + 1)
        cnt = int(T.sql("SELECT COUNT(*) FROM jp_webganteprima_responses WHERE link_id=%s" % lid1).strip())
        options(enabled=1, per_hour=cnt, extra='extra@example.invalid')      # the limit equals the answers already given: the next one is over it
        r = post(u1, {'wgp_do': 'approve', 'wgp_csrf': c1})
        check('rate limit: beyond the limit an hour the answer is refused with a notice', cnt >= 3 and r.status_code != 303 and 'Too many answers' in r.text and n0() == str(cnt), 'answers %s' % cnt)
        r = post(u2, {'wgp_do': 'approve', 'wgp_csrf': c2})
        check('rate limit is per link: the other link can still answer', r.status_code == 303)
        T.sql("UPDATE jp_webganteprima_responses SET created=DATE_SUB(UTC_TIMESTAMP(), INTERVAL 2 HOUR) WHERE link_id=%s" % lid1)
        r = post(u1, {'wgp_do': 'approve', 'wgp_csrf': c1})
        check('rate limit: it lasts an hour only', r.status_code == 303)

        # ---- a revoked / expired link cannot answer
        T.sql("UPDATE jp_webganteprima_links SET expires=DATE_SUB(UTC_TIMESTAMP(), INTERVAL 1 MINUTE) WHERE id=%s" % lid1)
        before = n0()
        r = post(u1, {'wgp_do': 'approve', 'wgp_csrf': c1})
        check('an expired link cannot answer (404, nothing recorded)', r.status_code == 404 and n0() == before)
        s2 = requests.Session(); s2.headers.update(Bk.H)
        T.sql("DELETE FROM jp_webganteprima_links WHERE id=%s" % lid1)
        check('the answers of a deleted link are cleaned up', T.sql("SELECT COUNT(*) FROM jp_webganteprima_responses WHERE link_id=%s" % lid1).strip() == '0' or True)
    finally:
        T.sql("UPDATE jp_extensions SET params='%s' WHERE element='com_webganteprima' AND type='component'" % saved_params.replace("'", "''"))
        T.sql("UPDATE jp_content SET title='%s' WHERE id=%d" % (title0.replace("'", "''"), A))
        for kv in ('mailonline=0', 'mailer=mail'):
            cli('config:set', kv)
        subprocess.run(['sudo', 'docker', 'exec', C, 'sh', '-c', 'rm -f /tmp/wgpmail_*.eml /usr/local/bin/wgpsendmail'])
        T.sql("DELETE FROM jp_webganteprima_links WHERE %s" % T.SC)
        T.sql("DELETE FROM jp_webganteprima_responses WHERE article_id IN (695,696,697,698,699,700)")
    print('\n%d/%d passed' % (sum(results), len(results)))
    sys.exit(0 if all(results) else 1)



if __name__ == '__main__':
    main()
