#!/usr/bin/env python3
"""A backend user WITHOUT edit rights on the article must not generate or revoke links, nor see the window;
with core.edit.own on their own article they can. Creates a temporary user in the Author group on the test site
and removes it (and the temporary login right) at the end."""
import os, re, secrets, subprocess, sys, base64
import requests
import t_frontend as T
import t_backend as B

PW = base64.b32encode(secrets.token_bytes(10)).decode()
results = []


def check(name, ok, info=''):
    results.append(ok)
    print(('PASS ' if ok else 'FAIL ') + name + (' | ' + info if info else ''))


def main():
    h = subprocess.run(['sudo', 'docker', 'exec', 'joomla-prove-j6-1', 'php', '-r', 'echo password_hash($argv[1], PASSWORD_BCRYPT);', PW], capture_output=True, text=True).stdout.strip()
    old = T.sql("SELECT rules FROM jp_assets WHERE name='root.1'").strip()
    import json
    rules = json.loads(old); rules.setdefault('core.login.admin', {})['3'] = 1
    T.sql("UPDATE jp_assets SET rules='%s' WHERE name='root.1'" % json.dumps(rules).replace("'", "''"))
    T.sql("INSERT INTO jp_users (name,username,email,password,block,sendEmail,registerDate,params,requireReset) VALUES ('WGP autore','wgpautore','wgp-autore@example.invalid','%s',0,0,NOW(),'{}',0)" % h)
    uid = T.sql("SELECT id FROM jp_users WHERE username='wgpautore'").strip()
    T.sql("INSERT INTO jp_user_usergroup_map (user_id,group_id) VALUES (%s,3)" % uid)
    T.sql("DELETE FROM jp_webgclientpreview_links WHERE %s" % T.SC)
    A, B_ = T.IDS['A'], T.IDS['B']
    try:
        s, ok = B.login('wgpautore', PW)
        check('limited user logs in to the backend', ok)
        win = B.BASE + '/administrator/index.php?option=com_webgclientpreview&view=link&tmpl=component&article_id=%d'
        post = B.BASE + '/administrator/index.php?option=com_webgclientpreview&tmpl=component'
        r = s.get(win % A)
        check('window refused for an article the user cannot edit', 'name="days"' not in r.text and r.status_code in (403, 404, 200), 'status %s' % r.status_code)
        tok = B.form_token(s.get(B.BASE + '/administrator/index.php?option=com_content&view=articles').text) or B.form_token(r.text) or 'x' * 32
        s.post(post, data={'task': 'link.generate', 'article_id': A, 'days': 5, tok: '1'})
        check('limited user cannot generate on a foreign article', T.sql("SELECT COUNT(*) FROM jp_webgclientpreview_links WHERE %s" % T.SC).strip() == '0')
        # own article: edit.own
        T.sql("UPDATE jp_content SET created_by=%s WHERE id=%d" % (uid, B_))
        r = s.get(win % B_)
        check('window opens for the own article (core.edit.own)', 'name="days"' in r.text, 'status %s' % r.status_code)
        tok = B.form_token(r.text)
        s.post(post, data={'task': 'link.generate', 'article_id': B_, 'days': 5, tok: '1'})
        check('limited user can generate on the own article', T.sql("SELECT COUNT(*) FROM jp_webgclientpreview_links WHERE article_id=%d" % B_).strip() == '1')
        # copy again: own article yes, foreign article no, foreign link through own article no
        own = T.sql("SELECT id FROM jp_webgclientpreview_links WHERE article_id=%d ORDER BY id DESC LIMIT 1" % B_).strip()
        t_f = T.new_token(); T.seed(A, t_f)
        foreign = T.sql("SELECT id FROM jp_webgclientpreview_links WHERE article_id=%d ORDER BY id DESC LIMIT 1" % A).strip()
        T.sql("UPDATE jp_webgclientpreview_links SET token_enc=(SELECT x.token_enc FROM (SELECT token_enc FROM jp_webgclientpreview_links WHERE id=%s) x) WHERE id=%s" % (own, foreign))
        rv = lambda art, lnk: s.post(post, data={'task': 'link.reveal', 'article_id': art, 'link_id': lnk, tok: '1'}, allow_redirects=False)
        r = rv(B_, own)
        check('limited user can copy again a link of the own article', r.status_code == 200 and 'wgp=' in r.text, 'status %s' % r.status_code)
        r = rv(A, foreign)
        check('limited user cannot copy again a link of a foreign article', r.status_code == 403 and 'wgp=' not in r.text, 'status %s' % r.status_code)
        r = rv(B_, foreign)
        check('foreign link through the own article id is refused', r.status_code in (403, 404) and 'wgp=' not in r.text, 'status %s' % r.status_code)
        T.sql("DELETE FROM jp_webgclientpreview_links WHERE id=%s" % foreign)
        # overview needs core.manage
        r = s.get(B.BASE + '/administrator/index.php?option=com_webgclientpreview&view=links')
        check('overview (all links) closed to a user without core.manage', 'WGP bozza' not in r.text)
        for q in ('view=links', 'view=links&task=link.display', 'task=link.display', 'view=links&task=display'):
            T.sql("DELETE FROM jp_webgclientpreview_links WHERE label='acl'")
            T.sql("INSERT INTO jp_webgclientpreview_links (article_id,token_hash,label,created,created_by,expires) VALUES (%d,'%s','acl',UTC_TIMESTAMP(),1,DATE_ADD(UTC_TIMESTAMP(),INTERVAL 1 DAY))" % (A, 'f' * 64))
            r = s.get(B.BASE + '/administrator/index.php?option=com_webgclientpreview&' + q)
            check('overview not reachable by %s' % q, 'WGP bozza A' not in r.text and 'COM_WEBGCLIENTPREVIEW_COL' not in r.text and 'Expires' not in r.text, 'status %s' % r.status_code)
        T.sql("DELETE FROM jp_webgclientpreview_links WHERE label='acl'")
        # revoke of a link of another article via own article id
        t = T.new_token(); T.seed(A, t)
        lid = T.sql("SELECT id FROM jp_webgclientpreview_links WHERE article_id=%d" % A).strip()
        s.post(post, data={'task': 'link.revoke', 'article_id': B_, 'link_id': lid, tok: '1'})
        check('cannot revoke a link of an article that is not theirs', T.sql("SELECT COUNT(*) FROM jp_webgclientpreview_links WHERE id=%s" % lid).strip() == '1')
        s.post(post, data={'task': 'link.revokeFromOverview', 'article_id': A, 'link_id': lid, tok: '1'})
        check('overview revoke refused without core.manage', T.sql("SELECT COUNT(*) FROM jp_webgclientpreview_links WHERE id=%s" % lid).strip() == '1')
    finally:
        T.sql("DELETE FROM jp_user_usergroup_map WHERE user_id=%s" % uid)
        T.sql("DELETE FROM jp_users WHERE id=%s" % uid)
        T.sql("UPDATE jp_content SET created_by=42 WHERE id=%d" % B_)
        T.sql("UPDATE jp_assets SET rules='%s' WHERE name='root.1'" % old.replace("'", "''"))
        T.sql("DELETE FROM jp_webgclientpreview_links WHERE %s" % T.SC)
    print('\n%d/%d passed' % (sum(results), len(results)))
    sys.exit(0 if all(results) else 1)


main()
