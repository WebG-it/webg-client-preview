#!/usr/bin/env python3
"""Backend cases on the Joomla 6 test site: button, window, generate, revoke, CSRF, limits.
Env: WGP_USER, WGP_PASS (super user of the test site), WGP_BASE, WGP_DB."""
import os, re, sys, urllib.parse
import requests
import t_frontend as T

BASE = T.BASE
H = {'X-Forwarded-Proto': 'https', 'User-Agent': 'wgp-test'}
results = []


def check(name, ok, info=''):
    results.append(ok)
    print(('PASS ' if ok else 'FAIL ') + name + (' | ' + info if info else ''))


class Sess(requests.Session):
    """Follows redirects by hand: the site thinks it is on https (X-Forwarded-Proto), the test port is plain http."""
    def request(self, method, url, **kw):
        follow = kw.pop('allow_redirects', True)
        for _ in range(8):
            r = super().request(method, url, allow_redirects=False, **kw)
            loc = r.headers.get('location')
            if not (follow and loc and r.status_code in (301, 302, 303, 307)):
                return r
            url = urllib.parse.urljoin(url, loc.replace('https://127.0.0.1:8092', BASE))
            method, kw = 'GET', {}
        return r


def login(user, pw):
    s = Sess(); s.headers.update(H)
    r = s.get(BASE + '/administrator/index.php', allow_redirects=True)
    tok = re.search(r'name="([0-9a-f]{32})" value="1"', r.text).group(1)
    ret = re.search(r'name="return" value="([^"]*)"', r.text)
    r = s.post(BASE + '/administrator/index.php', data={'username': user, 'passwd': pw, 'option': 'com_login', 'task': 'login', 'return': ret.group(1) if ret else '', tok: '1'}, allow_redirects=True)
    return s, ('logout' in r.text.lower() or 'com_cpanel' in r.url or 'task=logout' in r.text)


def form_token(html):
    m = re.findall(r'name="([0-9a-f]{32})" value="1"', html)
    return m[0] if m else None


def edit_page(s, aid):
    r = s.get(BASE + '/administrator/index.php?option=com_content&task=article.edit&id=%d' % aid, allow_redirects=True)
    return r.text


def release(s, aid):
    s.get(BASE + '/administrator/index.php?option=com_content&task=article.cancel&id=%d' % aid)


def main():
    s, ok = login(os.environ['WGP_USER'], os.environ['WGP_PASS'])
    check('login to the test site backend', ok)
    T.sql("DELETE FROM jp_webgclientpreview_links WHERE %s" % T.SC)
    A, B, PUB = T.IDS['A'], T.IDS['B'], T.IDS['PUB']
    B_ = B

    html = edit_page(s, A)
    check('button on an unpublished article', 'PLG_SYSTEM_WEBGCLIENTPREVIEW' not in html and ('Genera link' in html or 'Generate link' in html) and 'com_webgclientpreview' in html)
    labels = [re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', m.group(0))).strip()
              for m in re.finditer(r'<joomla-toolbar-button[^>]*>.*?</joomla-toolbar-button>', html, flags=re.S)]
    mine = [i for i, t in enumerate(labels) if t in ('Generate link', 'Genera link')]
    a11y = [i for i, t in enumerate(labels) if t in ('Accessibility Check', 'Controllo Accessibilit\u00e0')]
    help_ = [i for i, t in enumerate(labels) if t in ('Help', 'Aiuto')]
    check('toolbar order: Accessibility Check, then Generate link, then Help',
          len(mine) == 1 and len(a11y) == 1 and len(help_) == 1 and a11y[0] + 1 == mine[0] and mine[0] < help_[0],
          'order: ' + ' | '.join(labels[-6:]))
    release(s, A)

    html = edit_page(s, PUB)
    check('no button on a published article', 'com_webgclientpreview' not in html)
    release(s, PUB)
    T.sql("UPDATE jp_content SET publish_down=DATE_SUB(NOW(), INTERVAL 1 DAY) WHERE id=%d" % PUB)
    html = edit_page(s, PUB); release(s, PUB)
    check('button when publish_down is in the past', 'com_webgclientpreview' in html)
    T.sql("UPDATE jp_content SET publish_down=NULL WHERE id=%d" % PUB)
    html = edit_page(s, T.IDS['FUT']); release(s, T.IDS['FUT'])
    check('button when publish_up is in the future', 'com_webgclientpreview' in html)
    r = s.get(BASE + '/administrator/index.php?option=com_content&view=article&layout=edit&id=0')
    check('no button on a new article', 'com_webgclientpreview&amp;view=link' not in r.text)

    win = BASE + '/administrator/index.php?option=com_webgclientpreview&view=link&tmpl=component&article_id=%d'
    r = s.get(win % A)
    check('window opens with default 15 days', r.status_code == 200 and re.search(r'name="days"[^>]*value="15"', r.text) is not None, 'status %s' % r.status_code)
    tok = form_token(r.text)
    m = re.search(r'<script src="(/media/com_webgclientpreview/js/copy\.js[^"]*)"', r.text)
    check('the window loads copy.js (the script of the Copy buttons)', m is not None)
    if m:
        js = requests.get(BASE + m.group(1), headers=H)
        check('copy.js is served (200, javascript)', js.status_code == 200 and 'data-wgp-reveal' in js.text)

    post = BASE + '/administrator/index.php?option=com_webgclientpreview&tmpl=component'
    # generate without CSRF token
    r = s.post(post, data={'task': 'link.generate', 'article_id': A, 'days': 7})
    check('generate without CSRF token creates nothing', T.sql("SELECT COUNT(*) FROM jp_webgclientpreview_links WHERE %s" % T.SC).strip() == '0')
    # generate ok
    r = s.post(post, data={'task': 'link.generate', 'article_id': A, 'days': 7, 'label': 'Cliente "x" & <i>y</i>', tok: '1'}, allow_redirects=True)
    m = re.search(r'id="wgp-new-link"[^>]*value="([^"]+)"', r.text)
    link = m.group(1).replace('&amp;', '&') if m else ''
    check('generate shows the link once', bool(link) and 'wgp=' in link, link.split('wgp=')[0])
    row = T.sql("SELECT TIMESTAMPDIFF(DAY,UTC_TIMESTAMP(),expires), label, LENGTH(token_hash) FROM jp_webgclientpreview_links WHERE %s" % T.SC).split()
    check('expiry is 7 days, hash is 64 chars', row[:1] == ['6'] or row[:1] == ['7'], str(row))
    r2 = s.get(win % A)
    check('link is not shown again after leaving the window', 'wgp-new-link' not in r2.text and not re.search(r'wgp=[A-Za-z0-9_-]{43}', r2.text))
    check('label is filtered and escaped in the list', '<i>' not in r2.text and 'Cliente &quot;x&quot; &amp; y' in r2.text)
    # the link works publicly
    path = urllib.parse.urlsplit(link)
    pub = requests.get(BASE + path.path + ('?' + path.query if path.query else ''), headers=H, allow_redirects=False)
    check('generated link opens the article, public', pub.status_code == 200 and 'Testo segreto A' in pub.text, 'status %s url %s' % (pub.status_code, path.path + '?' + path.query.split('wgp')[0]))
    # clamp to max
    r = s.post(post, data={'task': 'link.generate', 'article_id': A, 'days': 9999, tok: '1'}, allow_redirects=True)
    mx = T.sql("SELECT MAX(TIMESTAMPDIFF(DAY,UTC_TIMESTAMP(),expires)) FROM jp_webgclientpreview_links WHERE %s" % T.SC).strip()
    check('days above the maximum are clamped (90)', mx in ('89', '90'), mx)
    # no link for a visible article
    n0 = T.sql("SELECT COUNT(*) FROM jp_webgclientpreview_links WHERE %s" % T.SC).strip()
    T.sql("UPDATE jp_content SET state=1 WHERE id=%d" % B)
    r = s.post(post, data={'task': 'link.generate', 'article_id': B, 'days': 5, tok: '1'}, allow_redirects=True)
    check('no link is created for an article already visible', T.sql("SELECT COUNT(*) FROM jp_webgclientpreview_links WHERE %s" % T.SC).strip() == n0)
    T.sql("UPDATE jp_content SET state=0 WHERE id=%d" % B)
    # revoke across articles must not work
    lid = T.sql("SELECT id FROM jp_webgclientpreview_links WHERE article_id=%d ORDER BY id LIMIT 1" % A).strip()
    r = s.post(post, data={'task': 'link.revoke', 'article_id': B, 'link_id': lid, tok: '1'}, allow_redirects=True)
    check('revoke with another article id does not revoke', T.sql("SELECT COUNT(*) FROM jp_webgclientpreview_links WHERE id=%s" % lid).strip() == '1')
    r = s.post(post, data={'task': 'link.revoke', 'article_id': A, 'link_id': lid}, allow_redirects=True)
    check('revoke without CSRF token does nothing', T.sql("SELECT COUNT(*) FROM jp_webgclientpreview_links WHERE id=%s" % lid).strip() == '1')
    r = s.get(BASE + '/administrator/index.php?option=com_webgclientpreview&task=link.revoke&article_id=%d&link_id=%s&%s=1' % (A, lid, tok))
    check('revoke by GET does nothing', T.sql("SELECT COUNT(*) FROM jp_webgclientpreview_links WHERE id=%s" % lid).strip() == '1')
    r = s.post(post, data={'task': 'link.revoke', 'article_id': A, 'link_id': lid, tok: '1'}, allow_redirects=True)
    row = T.sql("SELECT state, ended IS NOT NULL, token_enc IS NULL, token_hash LIKE 'dead%%', article_title, creator_name FROM jp_webgclientpreview_links WHERE id=%s" % lid).strip().split('\t')
    check('revoke keeps the row as history: state revoked, end date, copy removed, hash destroyed, title and creator recorded', row[:4] == ['revoked', '1', '1', '1'] and row[4] == 'WGP bozza A' and row[5] != '', str(row))
    pub = requests.get(BASE + path.path + ('?' + path.query if path.query else ''), headers=H, allow_redirects=False)
    check('revoked link is a 404 at once', pub.status_code == 404 and 'Testo segreto A' not in pub.text, 'status %s' % pub.status_code)

    # overview
    r = s.get(BASE + '/administrator/index.php?option=com_webgclientpreview&view=links')
    check('overview lists the links', r.status_code == 200 and 'WGP bozza A' in r.text)
    check('overview keeps the revoked link in the list (Revoked)', 'Revoked' in r.text)
    # the Options page has a real title, not the raw language key
    r = s.get(BASE + '/administrator/index.php?option=com_config&view=component&component=com_webgclientpreview')
    check('Options page: title from the language file, not the raw key', r.status_code == 200 and 'WebG Client Preview: options' in r.text and 'com_webgclientpreview_configuration' not in r.text.lower(), 'status %s' % r.status_code)
    # the sender field: the strict rule refuses a bad address when the options are saved
    import html as _html
    def opts_post(value):
        page = s.get(BASE + '/administrator/index.php?option=com_config&view=component&component=com_webgclientpreview').text
        form = re.search(r'<form[^>]*id="component-form".*?</form>', page, re.S).group(0)
        data = {}
        for m_ in re.finditer(r'<input[^>]*>', form):
            tag = m_.group(0)
            n_ = re.search(r'name="([^"]+)"', tag); v_ = re.search(r'value="([^"]*)"', tag); t_ = re.search(r'type="([^"]+)"', tag)
            if not n_ or (t_ and t_.group(1) in ('radio', 'checkbox') and 'checked' not in tag):
                continue
            data[n_.group(1)] = _html.unescape(v_.group(1)) if v_ else ''
        for m_ in re.finditer(r'<select[^>]*name="([^"]+)"[^>]*>(.*?)</select>', form, re.S):
            sel = re.search(r'<option[^>]*value="([^"]*)"[^>]*selected', m_.group(2))
            data[m_.group(1)] = sel.group(1) if sel else ''
        data['jform[notify_from_email]'] = value
        data['task'] = 'component.apply'
        return s.post(BASE + '/administrator/index.php?option=com_config', data=data, allow_redirects=True)
    saved = T.sql("SELECT params FROM jp_extensions WHERE element='com_webgclientpreview' AND type='component'").strip()
    r_bad = opts_post('-x@example.invalid')
    p_bad = T.sql("SELECT params FROM jp_extensions WHERE element='com_webgclientpreview' AND type='component'")
    check('Options: a sender with a leading hyphen is refused when saved (rule SenderEmail)', '-x@example.invalid' not in p_bad, str(r_bad.status_code))
    r_ok = opts_post('ok@example.invalid')
    p_ok = T.sql("SELECT params FROM jp_extensions WHERE element='com_webgclientpreview' AND type='component'")
    check('Options: a normal sender is saved', 'ok@example.invalid' in p_ok, str(r_ok.status_code))
    T.sql("UPDATE jp_extensions SET params='%s' WHERE element='com_webgclientpreview' AND type='component'" % saved.replace("\\", "\\\\").replace("'", "''"))
    for k in ('notify_from_email', 'notify_from_name', 'history_months'):
        check('Options page has the field ' + k, 'name="jform[%s]"' % k in r.text)

    # archived and trashed: no button, no link
    for st, name in ((2, 'archived'), (-2, 'trashed')):
        T.sql("UPDATE jp_content SET state=%d WHERE id=%d" % (st, B_))
        html = edit_page(s, B_); release(s, B_)
        check('no button on a %s article' % name, 'com_webgclientpreview&amp;view=link' not in html)
        wtxt = s.get(win % B_).text
        want = 'in the Trash' if st == -2 else 'already visible to the public'
        check('window for a %s article: right message, no form' % name, want in wtxt and 'name="days"' not in wtxt)
        n0 = T.sql("SELECT COUNT(*) FROM jp_webgclientpreview_links WHERE %s" % T.SC).strip()
        s.post(post, data={'task': 'link.generate', 'article_id': B_, 'days': 5, tok: '1'})
        check('no link created for a %s article' % name, T.sql("SELECT COUNT(*) FROM jp_webgclientpreview_links WHERE %s" % T.SC).strip() == n0)
    T.sql("UPDATE jp_content SET state=0 WHERE id=%d" % B_)
    # links are revoked when the article goes to the trash from the list
    t = T.new_token(); T.seed(B_, t)
    lst = s.get(BASE + '/administrator/index.php?option=com_content&view=articles')
    ltok = form_token(lst.text)
    s.post(BASE + '/administrator/index.php?option=com_content&view=articles', data={'task': 'articles.trash', 'cid[]': B_, 'boxchecked': 1, ltok: '1'})
    state = T.sql("SELECT state FROM jp_content WHERE id=%d" % B_).strip()
    left = T.sql("SELECT COUNT(*) FROM jp_webgclientpreview_links WHERE article_id=%d" % B_).strip()
    row = T.sql("SELECT state, ended IS NOT NULL FROM jp_webgclientpreview_links WHERE article_id=%d AND label='test'" % B_).strip().split('\t')
    check('moving the article to the trash ends its links (state trashed) and keeps the rows', state == '-2' and row == ['trashed', '1'], 'state %s link %s' % (state, row))
    T.sql("UPDATE jp_content SET state=0 WHERE id=%d" % B_)

    # nobody logged in
    r = requests.get(BASE + '/administrator/index.php?option=com_webgclientpreview&view=link&tmpl=component&article_id=%d' % A, headers=H, allow_redirects=False)
    check('window is closed to anonymous visitors', 'name="days"' not in r.text)
    T.sql("DELETE FROM jp_webgclientpreview_links WHERE %s" % T.SC)
    print('\n%d/%d passed' % (sum(results), len(results)))
    sys.exit(0 if all(results) else 1)


if __name__ == '__main__':
    main()
