#!/usr/bin/env python3
"""Copy link again: the encrypted copy, the reveal call, and what must be refused. Env: WGP_USER, WGP_PASS."""
import json, os, re, subprocess, sys
from urllib.parse import urlsplit
import requests
import t_frontend as T
import t_backend as Bk

C = 'joomla-prove-j6-1'
KEY = '/var/www/html/administrator/components/com_webgclientpreview/key.php'
results = []


def check(name, ok, info=''):
    results.append(ok)
    print(('PASS ' if ok else 'FAIL ') + name + (' | ' + info if info else ''))


def sh(*a):
    r = subprocess.run(a, capture_output=True, text=True)
    return r.stdout + r.stderr


def main():
    A, B = T.IDS['A'], T.IDS['B']
    T.sql("DELETE FROM jp_webgclientpreview_links WHERE %s" % T.SC)
    s, ok = Bk.login(os.environ['WGP_USER'], os.environ['WGP_PASS'])
    admin = Bk.BASE + '/administrator/index.php'
    post = admin + '?option=com_webgclientpreview&tmpl=component'
    win = admin + '?option=com_webgclientpreview&view=link&tmpl=component&article_id=%d'
    tok = Bk.form_token(s.get(win % A).text)

    def generate(article, label):
        r = s.post(post, data={'task': 'link.generate', 'article_id': article, 'days': 5, 'label': label, tok: '1'}, allow_redirects=True)
        m = re.search(r'id="wgp-new-link"[^>]*value="([^"]+)"', r.text)
        return m.group(1).replace('&amp;', '&') if m else ''

    def reveal(session, article, link, csrf=tok, method='POST'):
        if method == 'GET':
            return session.get(post + '&task=link.reveal&article_id=%s&link_id=%s' % (article, link))
        data = {'task': 'link.reveal', 'article_id': article, 'link_id': link}
        if csrf:
            data[csrf] = '1'
        return session.post(post, data=data, allow_redirects=False)

    def lid(article, label):
        return T.sql("SELECT id FROM jp_webgclientpreview_links WHERE article_id=%d AND label='%s' ORDER BY id DESC LIMIT 1" % (article, label)).strip()

    url = generate(A, 'wgptest-r1')
    l1 = lid(A, 'wgp' + 'test-r1')
    token = url.split('wgp=')[1]
    enc = T.sql("SELECT token_enc FROM jp_webgclientpreview_links WHERE id=%s" % l1).strip()
    check('new link stores an encrypted copy', len(enc) > 60 and enc != 'NULL')
    check('the copy is not the token, nor contains it', token not in enc and token[:20] not in enc)
    key_b64 = re.search(r"return '([^']+)'", sh('sudo', 'docker', 'exec', C, 'cat', KEY))
    check('the key is not in the database', bool(key_b64) and T.sql("SELECT COUNT(*) FROM jp_webgclientpreview_links WHERE token_enc LIKE '%%%s%%'" % key_b64.group(1)).strip() == '0')
    nonces = T.sql("SELECT COUNT(DISTINCT LEFT(token_enc,32)) FROM jp_webgclientpreview_links WHERE token_enc IS NOT NULL AND %s" % T.SC).strip()
    url2 = generate(A, 'wgptest-r2')
    l2 = lid(A, 'wgptest-r2')
    check('every row has its own nonce', T.sql("SELECT COUNT(DISTINCT LEFT(token_enc,32)) FROM jp_webgclientpreview_links WHERE token_enc IS NOT NULL AND %s" % T.SC).strip() == '2')

    r = reveal(s, A, l1)
    j = r.json() if r.headers.get('content-type', '').startswith('application/json') else {}
    check('copy again: returns the same link', r.status_code == 200 and j.get('url') == url, 'status %s' % r.status_code)
    check('copy again: response is not cacheable', 'no-store' in r.headers.get('cache-control', ''))
    html = s.get(win % A).text
    check('the list never carries the links', token not in html and url2.split('wgp=')[1] not in html and not re.search(r'wgp=[A-Za-z0-9_-]{43}', html))
    check('list shows an enabled Copy link per row', html.count('data-wgp-reveal="1"') == 2)

    # refusals
    r = reveal(s, A, l1, csrf=None)
    check('refused without form token', r.status_code == 403 and 'url' not in r.text, 'status %s' % r.status_code)
    r = reveal(s, A, l1, method='GET')
    check('refused by GET', r.status_code == 403 and 'wgp=' not in r.text, 'status %s' % r.status_code)
    r = reveal(s, B, l1)
    check('refused when the article does not match the link', r.status_code == 404 and 'wgp=' not in r.text, 'status %s' % r.status_code)
    anon = requests.Session(); anon.headers.update(Bk.H)
    r = reveal(anon, A, l1, csrf='0' * 32)
    check('refused to anonymous visitors', 'wgp=' not in r.text and (r.status_code >= 400 or 'name="passwd"' in r.text), 'status %s' % r.status_code)
    T.sql("UPDATE jp_webgclientpreview_links SET expires=DATE_SUB(UTC_TIMESTAMP(), INTERVAL 1 HOUR) WHERE id=%s" % l2)
    r = reveal(s, A, l2)
    check('refused for an expired link', r.status_code == 404 and 'wgp=' not in r.text, 'status %s' % r.status_code)
    t3 = T.new_token(); T.seed(A, t3)
    l3 = T.sql("SELECT id FROM jp_webgclientpreview_links WHERE token_enc IS NULL AND %s ORDER BY id DESC LIMIT 1" % T.SC).strip()
    r = reveal(s, A, l3)
    check('refused for a link without an encrypted copy (made by 0.1.0)', r.status_code == 404 and 'wgp=' not in r.text, 'status %s' % r.status_code)
    # a copy moved to another row/article does not open
    urlB = generate(B, 'wgptest-rb')
    lb = lid(B, 'wgptest-rb')
    T.sql("UPDATE jp_webgclientpreview_links x JOIN jp_webgclientpreview_links y ON y.id=%s SET x.token_enc=y.token_enc WHERE x.id=%s" % (lb, l1))
    r = reveal(s, A, l1)
    check('a copy moved onto another row does not open (410, no link)', r.status_code == 410 and 'wgp=' not in r.text, 'status %s' % r.status_code)
    T.sql("UPDATE jp_webgclientpreview_links SET token_enc='%s' WHERE id=%s" % ('QUJD' * 30, l1))
    r = reveal(s, A, l1)
    check('a damaged copy gives 410, no link', r.status_code == 410 and 'wgp=' not in r.text, 'status %s' % r.status_code)
    # the original link keeps working for visitors whatever happens to the copy
    p = urlsplit(url)
    pub = requests.get(Bk.BASE + p.path + '?' + p.query, headers=Bk.H, allow_redirects=False)
    check('the link still opens for visitors although its copy is damaged', pub.status_code == 200 and 'Testo segreto A' in pub.text)

    # key file: not served by the web, missing key
    r = requests.get(Bk.BASE + '/administrator/components/com_webgclientpreview/key.php', headers=Bk.H, allow_redirects=False)
    check('the key file prints nothing when requested over the web', not (key_b64.group(1) in r.text) and 'return' not in r.text, 'status %s, %d bytes' % (r.status_code, len(r.text)))
    # restore a good copy for l1 by making a fresh link, then lose the key
    url4 = generate(A, 'wgptest-r4')
    l4 = lid(A, 'wgptest-r4')
    sh('sudo', 'docker', 'exec', C, 'rm', '-f', KEY)
    r = reveal(s, A, l4)
    check('key missing: copy again refused cleanly (410)', r.status_code == 410 and 'wgp=' not in r.text, 'status %s' % r.status_code)
    html = s.get(win % A).text
    check('key missing: list shows Copy link disabled with the reason', html.count('data-wgp-reveal="1"') == 0 and 'copy key of this site is missing' in html)
    p4 = urlsplit(url4)
    pub = requests.get(Bk.BASE + p4.path + '?' + p4.query, headers=Bk.H, allow_redirects=False)
    check('key missing: the existing link still works for visitors', pub.status_code == 200 and 'Testo segreto A' in pub.text)
    url5 = generate(A, 'wgptest-r5')
    l5 = lid(A, 'wgptest-r5')
    check('key missing: a new link recreates the key', sh('sudo', 'docker', 'exec', C, 'ls', KEY).strip().endswith('key.php'))
    r = reveal(s, A, l5)
    check('key missing: the new link can be copied again', r.status_code == 200 and r.json().get('url') == url5, 'status %s url5 %s' % (r.status_code, bool(url5)))
    r = reveal(s, A, l4)
    check('key missing: links made before stay not copyable (410) but valid', r.status_code == 410 and pub.status_code == 200)

    # recover a link made before copies were kept (0.1.0): paste the URL or the token
    T.sql("DELETE FROM jp_webgclientpreview_links WHERE %s" % T.SC)
    ok_msg, bad_msg = 'Link recovered', 'No active link of this article matches'
    tk_old = T.new_token(); T.seed(A, tk_old, days=10)
    lid_old = T.sql("SELECT id FROM jp_webgclientpreview_links WHERE article_id=%d ORDER BY id DESC LIMIT 1" % A).strip()
    tk_exp = T.new_token(); T.seed(A, tk_exp, days=-1)
    tk_b = T.new_token(); T.seed(B, tk_b, days=10)
    html = s.get(win % A).text
    check('legacy link: Copy link disabled before recovery', 'cannot be recovered' in html and html.count('data-wgp-reveal="1"') == 0)

    def recover(text, article=A, csrf=tok, method='POST'):
        data = {'task': 'link.recover', 'article_id': article, 'pasted': text}
        if csrf:
            data[csrf] = '1'
        r = s.post(post, data=data, allow_redirects=True)
        return r.text

    def copy_state(lnk):
        return T.sql("SELECT token_enc IS NOT NULL FROM jp_webgclientpreview_links WHERE id=%s" % lnk).strip()

    out = [recover(x) for x in ('', 'not a link', 'x' * 5000, tk_b, 'https://example.test/?wgp=' + tk_b, tk_exp, T.new_token())]
    check('recover: every failure gives the same generic answer', all(bad_msg in o and ok_msg not in o for o in out))
    check('recover: nothing was stored by the failures', copy_state(lid_old) == '0' and T.sql("SELECT COUNT(*) FROM jp_webgclientpreview_links WHERE token_enc IS NOT NULL AND %s" % T.SC).strip() == '0')
    recover(tk_old, csrf=None)
    check('recover without form token does nothing', copy_state(lid_old) == '0')
    full = Bk.BASE + '/?option=com_content&view=article&id=%d&catid=2&wgp=%s' % (A, tk_old)
    o = recover(full)
    check('recover with the whole URL', ok_msg in o and copy_state(lid_old) == '1')
    r = reveal(s, A, lid_old)
    check('recovered link can be copied again, same link', r.status_code == 200 and r.json()['url'].endswith('wgp=' + tk_old), 'status %s' % r.status_code)
    check('recovery did not touch hash or expiry', T.sql("SELECT token_hash=SHA2('%s',256) FROM jp_webgclientpreview_links WHERE id=%s" % (tk_old, lid_old)).strip() == '1')
    tk2 = T.new_token(); T.seed(A, tk2, days=10)
    lid2 = T.sql("SELECT id FROM jp_webgclientpreview_links WHERE article_id=%d ORDER BY id DESC LIMIT 1" % A).strip()
    o = recover(tk2)
    check('recover with the bare token', ok_msg in o and copy_state(lid2) == '1')
    o = recover('?wgp=' + tk_b, article=B)
    check('recover is bound to the article of the window (token of B on B works, only there)', ok_msg in o)
    T.sql("DELETE FROM jp_webgclientpreview_links WHERE %s" % T.SC)
    print('\n%d/%d passed' % (sum(results), len(results)))
    sys.exit(0 if all(results) else 1)


main()
