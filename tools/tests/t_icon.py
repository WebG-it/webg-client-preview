#!/usr/bin/env python3
"""The icon in Content > Articles: present only for articles that are not visible and that the user may edit; the colour tells the state;
off when the option is off; one query on the links table for the whole page; opens the Generate link window (Chromium).
Env: WGP_USER, WGP_PASS."""
import base64, json, os, re, secrets, subprocess, sys, tempfile, threading, time
import requests
import t_frontend as T
import t_backend as Bk

C = 'joomla-prove-j6-1'
results = []


def check(name, ok, info=''):
    ok = bool(ok)
    results.append(ok)
    print(('PASS ' if ok else 'FAIL ') + name + (' | ' + info if info else ''))


def options(**kw):
    cur = json.loads(T.sql("SELECT params FROM jp_extensions WHERE element='com_webgclientpreview' AND type='component'").strip() or '{}')
    cur.update(kw)
    T.sql("UPDATE jp_extensions SET params='%s' WHERE element='com_webgclientpreview' AND type='component'" % json.dumps(cur).replace("'", "''"))


def icons(html):
    """{article id: (colour, title)} for the icons of the page."""
    out = {}
    for m in re.finditer(r'<a class="wgp-list-icon" href="[^"]*article_id=(\d+)[^"]*" data-joomla-dialog=\'[^\']*\' title="([^"]*)" aria-label="([^"]*)" style="[^"]*color:(#[0-9a-f]{6})', html):
        out[int(m.group(1))] = (m.group(4), m.group(2), m.group(3))
    return out


def list_page(s):
    return s.get(Bk.BASE + '/administrator/index.php?option=com_content&view=articles&filter[search]=WGP&filter[published]=*&list[limit]=100').text


def main():
    A, B, FUT, PUB, CATNP, REG = (T.IDS[k] for k in ('A', 'B', 'FUT', 'PUB', 'CATNP', 'REG'))
    saved = T.sql("SELECT params FROM jp_extensions WHERE element='com_webgclientpreview' AND type='component'").strip()
    # the articles of the test were written straight into the database: the list of Joomla only shows articles that have a workflow stage
    for aid in (A, B, FUT, PUB, CATNP, REG):
        T.sql("INSERT IGNORE INTO jp_workflow_associations (item_id, stage_id, extension) VALUES (%d, 1, 'com_content.article')" % aid)
    T.sql("DELETE FROM jp_webgclientpreview_links WHERE %s" % T.SC)
    s, ok = Bk.login(os.environ['WGP_USER'], os.environ['WGP_PASS'])
    try:
        options(list_icon_enabled=1, approval_enabled=1)
        html = list_page(s)
        ic = icons(html)
        check('icons on the articles that are not visible (unpublished, scheduled, in an unpublished category)', all(i in ic for i in (A, B, FUT, CATNP, REG)), str(sorted(ic)))
        check('no icon on a published article', PUB not in ic)
        T.sql("UPDATE jp_content SET state=2 WHERE id=%d" % PUB)
        check('no icon on an archived article (visible for Joomla)', PUB not in icons(list_page(s)))
        T.sql("UPDATE jp_content SET state=-2 WHERE id=%d" % PUB)
        check('no icon on a trashed article', PUB not in icons(list_page(s)))
        T.sql("UPDATE jp_content SET state=1, publish_down=DATE_SUB(NOW(), INTERVAL 1 DAY) WHERE id=%d" % PUB)
        check('an icon once the publishing end date has passed', PUB in icons(list_page(s)))
        T.sql("UPDATE jp_content SET publish_down=NULL WHERE id=%d" % PUB)
        check('it disappears again when the article is visible', PUB not in icons(list_page(s)))

        # accessibility of the icon
        ic = icons(html)
        c, title, aria = ic[A]
        check('the icon has a tooltip and an aria-label, no visible text', title and aria and title == aria and re.search(r'<a class="wgp-list-icon"[^>]*><span class="icon-link" aria-hidden="true"></span></a>', html))

        # colours: none / active / approved / changes
        colours = {'none': '#6c757d', 'active': '#0d6efd', 'approved': '#198754', 'changes': '#fd7e14'}
        check('colour: no link yet', ic[A][0] == colours['none'])
        t = T.new_token(); T.seed(A, t)
        check('colour: an active link', icons(list_page(s))[A][0] == colours['active'])
        T.sql("UPDATE jp_webgclientpreview_links SET approval_status='approved', approval_at=UTC_TIMESTAMP() WHERE article_id=%d" % A)
        check('colour: approved by the customer', icons(list_page(s))[A][0] == colours['approved'])
        t2 = T.new_token(); T.seed(A, t2)
        T.sql("UPDATE jp_webgclientpreview_links SET approval_status='changes', approval_at=UTC_TIMESTAMP() WHERE article_id=%d ORDER BY id DESC LIMIT 1" % A)
        check('colour: changes requested (wins over approved)', icons(list_page(s))[A][0] == colours['changes'])
        check('the other articles keep their own state', icons(list_page(s))[B][0] == colours['none'])

        # one query on the links table for the whole page (MariaDB general log)
        T.sql("SET GLOBAL general_log=0")
        T.sql("TRUNCATE mysql.general_log")
        T.sql("SET GLOBAL log_output='TABLE'")
        T.sql("SET GLOBAL general_log=1")
        list_page(s)
        T.sql("SET GLOBAL general_log=0")
        log = T.sql("SELECT argument FROM mysql.general_log WHERE command_type='Execute' AND argument LIKE '%webgclientpreview_links%' AND argument NOT LIKE '%general_log%'")
        n = len([x for x in log.split('\n') if x.strip()])
        check('one query on the links table for the whole page (not one per row)', n == 1, '%d queries' % n)

        # option off
        options(list_icon_enabled=0)
        check('option off: no icon at all', not icons(list_page(s)))
        options(list_icon_enabled=1)

        # permissions: an Author sees the icon only for the own article
        pw = base64.b32encode(secrets.token_bytes(10)).decode()
        h = subprocess.run(['sudo', 'docker', 'exec', C, 'php', '-r', 'echo password_hash($argv[1], PASSWORD_BCRYPT);', pw], capture_output=True, text=True).stdout.strip()
        old = T.sql("SELECT rules FROM jp_assets WHERE name='root.1'").strip()
        rules = json.loads(old); rules.setdefault('core.login.admin', {})['3'] = 1
        T.sql("UPDATE jp_assets SET rules='%s' WHERE name='root.1'" % json.dumps(rules).replace("'", "''"))
        old_com = T.sql("SELECT rules FROM jp_assets WHERE name='com_content'").strip()
        rc = json.loads(old_com or '{}'); rc.setdefault('core.manage', {})['3'] = 1
        T.sql("UPDATE jp_assets SET rules='%s' WHERE name='com_content'" % json.dumps(rc).replace("'", "''"))
        T.sql("INSERT INTO jp_users (name,username,email,password,block,sendEmail,registerDate,params,requireReset) VALUES ('WGP autore','wgpautore','wgp-autore@example.invalid','%s',0,0,NOW(),'{}',0)" % h)
        uid = T.sql("SELECT id FROM jp_users WHERE username='wgpautore'").strip()
        T.sql("INSERT INTO jp_user_usergroup_map (user_id,group_id) VALUES (%s,3)" % uid)
        T.sql("UPDATE jp_content SET created_by=%s WHERE id=%d" % (uid, B))
        try:
            s2, ok2 = Bk.login('wgpautore', pw)
            ic2 = icons(list_page(s2))
            check('an Author: the icon only on the own article (core.edit.own), not on the others', B in ic2 and A not in ic2 and FUT not in ic2, str(sorted(ic2)))
        finally:
            T.sql("DELETE FROM jp_user_usergroup_map WHERE user_id=%s" % uid)
            T.sql("DELETE FROM jp_users WHERE id=%s" % uid)
            T.sql("UPDATE jp_content SET created_by=42 WHERE id=%d" % B)
            T.sql("UPDATE jp_assets SET rules='%s' WHERE name='root.1'" % old.replace("'", "''"))
            T.sql("UPDATE jp_assets SET rules='%s' WHERE name='com_content'" % old_com.replace("'", "''"))

        # Chromium: click the icon, the window opens
        from playwright.sync_api import sync_playwright
        import t_copy
        t_copy.start_proxy()
        base = 'https://127.0.0.1:%d' % t_copy.PORT
        with sync_playwright() as p:
            browser = p.chromium.launch()
            ctx = browser.new_context(ignore_https_errors=True, viewport={'width': 1400, 'height': 900})
            ctx.route('**/*guidedtours*', lambda route: route.abort())
            page = ctx.new_page()
            page.goto(base + '/administrator/index.php')
            page.fill('#mod-login-username', os.environ['WGP_USER'])
            page.fill('#mod-login-password', os.environ['WGP_PASS'])
            page.click('button.login-button, button[type=submit]')
            page.wait_for_selector('#toolbar, .com_cpanel, #header', timeout=30000)
            page.goto(base + '/administrator/index.php?option=com_content&view=articles&filter[search]=WGP&filter[published]=*&list[limit]=100')
            icon = page.locator('a.wgp-list-icon[href*="article_id=%d"]' % A)
            icon.first.wait_for(timeout=30000)
            check('Chromium: the icon is on the page, small, without text', icon.count() == 1 and icon.first.inner_text().strip() == '')
            check('Chromium: the tooltip is the state', 'changes' in (icon.first.get_attribute('title') or ''))
            icon.first.click()
            frame = None
            for _ in range(60):
                for f in page.frames:
                    if 'com_webgclientpreview' in f.url and 'article_id=%d' % A in f.url:
                        frame = f
                if frame:
                    break
                page.wait_for_timeout(250)
            check('Chromium: the icon opens the Generate link window', frame is not None)
            if frame:
                frame.wait_for_selector('input[name=days]', timeout=20000)
                check('Chromium: the window is the usual one (duration field, answer column)', frame.locator('input[name=days]').count() == 1 and 'Customer answer' in frame.content())
            browser.close()
    except SystemExit:
        raise
    finally:
        T.sql("UPDATE jp_extensions SET params='%s' WHERE element='com_webgclientpreview' AND type='component'" % saved.replace("'", "''"))
        T.sql("UPDATE jp_content SET state=1, publish_down=NULL WHERE id=%d" % PUB)
        T.sql("DELETE FROM jp_webgclientpreview_links WHERE %s" % T.SC)
    print('\n%d/%d passed' % (sum(results), len(results)))
    sys.exit(0 if all(results) else 1)


if __name__ == '__main__':
    main()
