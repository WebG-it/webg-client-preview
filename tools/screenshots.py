#!/usr/bin/env python3
"""Screenshots for the JED listing and the user guide, from the Joomla 6 test site (English backend, neutral test data):
docs/webgclientpreview/images/{window,preview,overview,article-list,options,actionlog}.jpg, 1200x525 (16:7).
Taken at 1600x700 and scaled down. The titles and texts of the test articles are changed for the pictures and put back at the
end; the links and answers made here are deleted. Env: WGP_USER, WGP_PASS. Run from tools/tests (it uses their helpers)."""
import json, os, re, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tests'))
from playwright.sync_api import sync_playwright
from PIL import Image
import requests
import t_frontend as T
import t_backend as Bk
import t_approval as Ap
import t_copy as Cp

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'docs', 'webgclientpreview', 'images')
ARTS = {695: ('Spring menu: the new dishes', 'From March the kitchen changes: five new dishes with local vegetables, a lighter lunch menu and two desserts made in house.'),
        696: ('Opening hours for the holidays', 'During the holidays the shop is open every day from 9 to 13; closed on the 25th and on the 1st.'),
        697: ('New booking form', 'Book a table online in three steps, with a confirmation by email.'),
        698: ('About us', 'Who we are and what we do.'),
        699: ('Summer events (draft)', 'The programme of the summer, still to be confirmed.'),
        700: ('Workshop for members', 'A practical afternoon for our members, with a small group and a final tasting.')}
ADMIN_NAME, ADMIN_LOGIN, SITE_NAME = 'Editor', 'editor', 'Demo site'
# the menu of the administrator lists every extension of the test site: hidden in the pictures, like the component list of Options
CLEAN_CSS = '#sidebar-wrapper{display:none!important} #component-form #sidebar{display:none!important} #component-form #config{flex:0 0 100%!important;max-width:100%!important}'


def Cp_cli(*a):
    import subprocess
    r = subprocess.run(['sudo', 'docker', 'exec', '-u', 'www-data', 'joomla-prove-j6-1', 'php', 'cli/joomla.php', *a], capture_output=True, text=True)
    return r.stdout + r.stderr


def shot(page, name, clip=None):
    if '/administrator/' in page.url:
        page.add_style_tag(content=CLEAN_CSS)
        page.wait_for_timeout(300)
    tmp = os.path.join(OUT, name + '.png')
    page.screenshot(path=tmp, clip=clip)
    Image.open(tmp).convert('RGB').resize((1200, 525), Image.LANCZOS).save(os.path.join(OUT, name + '.jpg'), 'JPEG', quality=86, optimize=True)
    os.remove(tmp)
    print('saved', name + '.jpg')


def main():
    os.makedirs(OUT, exist_ok=True)
    # kept as hex: the client prints backslashes and new lines escaped, a round trip through text would change the article
    keep = {i: T.sql("SELECT HEX(title), HEX(introtext), HEX(`fulltext`) FROM jp_content WHERE id=%d" % i).strip('\n').split('\t') for i in ARTS}
    site_keep = re.search(r'sitename\s+(.+?)\s*$', Cp_cli('config:get', 'sitename'), re.M).group(1).strip()
    name_keep = T.sql("SELECT name FROM jp_users WHERE username='%s'" % os.environ['WGP_USER']).strip()
    params_keep = T.sql("SELECT params FROM jp_extensions WHERE element='com_webgclientpreview' AND type='component'").strip()
    try:
        for i, (title, text) in ARTS.items():
            T.sql("UPDATE jp_content SET title='%s', introtext='<p>%s</p>', `fulltext`='' WHERE id=%d" % (title.replace("'", "''"), text.replace("'", "''"), i))
        T.sql("UPDATE jp_users SET name='%s', username='%s' WHERE username='%s'" % (ADMIN_NAME, ADMIN_LOGIN, os.environ['WGP_USER']))
        Cp_cli('config:set', 'sitename=' + SITE_NAME)
        T.sql("DELETE FROM jp_webgclientpreview_responses WHERE %s" % T.SC)
        T.sql("DELETE FROM jp_webgclientpreview_links WHERE %s" % T.SC)
        Ap.options(enabled=1, per_hour=50, extra='', quickicon_enabled=1, list_icon_enabled=1)
        T.sql("DELETE FROM jp_action_logs WHERE extension LIKE 'com_webgclientpreview%'")

        s, ok = Bk.login(ADMIN_LOGIN, os.environ['WGP_PASS'])
        admin = Bk.BASE + '/administrator/index.php'
        post = admin + '?option=com_webgclientpreview&tmpl=component'
        win = admin + '?option=com_webgclientpreview&view=link&tmpl=component&article_id=%d'
        made = {}

        def gen(art, days, label):
            tok = Bk.form_token(s.get(win % art).text)
            r = s.post(post, data={'task': 'link.generate', 'article_id': art, 'days': days, 'label': label, tok: '1'})
            u = re.search(r'id="wgp-new-link"[^>]*value="([^"]+)"', r.text).group(1).replace('&amp;', '&')
            made.setdefault(art, []).append(u)
            return u

        def answer(u, do, comment=''):
            path = u[u.index('/', 8):]
            Ap.post(path, {'wgp_do': do, 'wgp_csrf': Ap.csrf_of(T.get(path)[2]), 'wgp_comment': comment})
            time.sleep(1.1)

        u1 = gen(695, 15, 'Chef and owner')
        answer(u1, 'changes', 'Please add the prices and a photo of the risotto.')
        answer(u1, 'approve')
        u2 = gen(695, 7, 'Marketing agency')
        u3 = gen(696, 15, 'Shop manager')
        answer(u3, 'changes', 'The 26th we are open in the afternoon too.')
        u4 = gen(697, 30, 'Web team')
        answer(u4, 'approve')
        u5 = gen(700, 10, 'Old draft')
        lid = T.sql("SELECT id FROM jp_webgclientpreview_links WHERE article_id=700").strip()
        tok = Bk.form_token(s.get(win % 700).text)
        s.post(post, data={'task': 'link.revoke', 'article_id': 700, 'link_id': lid, tok: '1'})
        gen(700, 10, 'Members committee')
        # a copy of a link, for the log
        lid = T.sql("SELECT id FROM jp_webgclientpreview_links WHERE article_id=695 ORDER BY id LIMIT 1").strip()
        tok = Bk.form_token(s.get(win % 695).text)
        s.post(post, data={'task': 'link.reveal', 'article_id': 695, 'link_id': lid, tok: '1'})
        # opened a few times
        for u in (u1, u3, u4):
            T.get(u[u.index('/', 8):])

        srv = Cp.start_proxy()
        base = 'https://127.0.0.1:%d' % Cp.PORT
        with sync_playwright() as p:
            b = p.chromium.launch()
            ctx = b.new_context(ignore_https_errors=True, viewport={'width': 1600, 'height': 700}, locale='en-GB')
            ctx.route('**/*guidedtours*', lambda route: route.abort())
            page = ctx.new_page()

            # customer side first (no login)
            path = u2[u2.index('/', 8):]
            page.goto(base + path)
            page.wait_for_selector('#wgp-banner')
            # the modules of the test site (its menu and login form) are not part of the picture
            page.add_style_tag(content='.container-sidebar-right{visibility:hidden!important}')
            page.wait_for_timeout(500)
            shot(page, 'preview')

            page.goto(base + '/administrator/index.php')
            page.fill('#mod-login-username', ADMIN_LOGIN)
            page.fill('#mod-login-password', os.environ['WGP_PASS'])
            page.click('button.login-button, button[type=submit]')
            page.wait_for_selector('#header, .com_cpanel', timeout=30000)

            # window from the article toolbar
            page.goto(base + '/administrator/index.php?option=com_content&task=article.edit&id=695')
            page.wait_for_selector('joomla-toolbar-button', timeout=30000)
            page.get_by_role('button', name='Generate link').first.click()
            frame = None
            for _ in range(60):
                frame = next((f for f in page.frames if 'com_webgclientpreview' in f.url), None)
                if frame:
                    break
                page.wait_for_timeout(250)
            frame.wait_for_selector('button[type=submit]', timeout=20000)
            # the list of the links of the article with the customer's answers, under the form
            frame.evaluate("() => window.scrollTo(0, document.documentElement.scrollHeight)")
            page.wait_for_timeout(800)
            shot(page, 'window')
            page.keyboard.press('Escape')
            page.goto(base + '/administrator/index.php?option=com_content&task=article.cancel&id=695')

            page.goto(base + '/administrator/index.php?option=com_webgclientpreview&view=links')
            page.wait_for_selector('table')
            page.wait_for_timeout(500)
            shot(page, 'overview')

            page.goto(base + '/administrator/index.php?option=com_content&view=articles&filter[search]=&list[fullordering]=a.id DESC')
            page.wait_for_selector('table')
            page.wait_for_timeout(800)
            el = page.query_selector('[data-wgp-icon], a[href*="com_webgclientpreview"][title]')
            if el:
                el.hover()
                page.wait_for_timeout(500)
            shot(page, 'article-list')

            page.goto(base + '/administrator/index.php?option=com_config&view=component&component=com_webgclientpreview')
            page.wait_for_selector('joomla-tab, .tab-content, #configTabs', timeout=30000)
            tab = page.get_by_role('tab', name='Customer approval')
            if tab.count():
                tab.first.click()
            page.wait_for_timeout(600)
            shot(page, 'options')

            page.goto(base + '/administrator/index.php?option=com_actionlogs&view=actionlogs&filter[extension]=com_webgclientpreview&list[limit]=20')
            page.wait_for_selector('table')
            page.wait_for_timeout(500)
            shot(page, 'actionlog')
            b.close()
        srv.shutdown()
    finally:
        for i, (ht, hi, hf) in keep.items():
            T.sql("UPDATE jp_content SET title=UNHEX('%s'), introtext=UNHEX('%s'), `fulltext`=UNHEX('%s') WHERE id=%d" % (ht, hi, hf, i))
        T.sql("UPDATE jp_users SET name='%s', username='%s' WHERE username IN ('%s','%s')" % (name_keep.replace("'", "''"), os.environ['WGP_USER'], ADMIN_LOGIN, os.environ['WGP_USER']))
        Cp_cli('config:set', 'sitename=' + site_keep)
        T.sql("UPDATE jp_extensions SET params='%s' WHERE element='com_webgclientpreview' AND type='component'" % params_keep.replace('\\', '\\\\').replace("'", "''"))
        T.sql("DELETE FROM jp_webgclientpreview_responses WHERE %s" % T.SC)
        T.sql("DELETE FROM jp_webgclientpreview_links WHERE %s" % T.SC)


main()
