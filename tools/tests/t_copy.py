#!/usr/bin/env python3
"""Copy buttons, in a real Chromium (Playwright), opening the window for real from the article toolbar (joomla-dialog iframe).
The test site speaks plain http behind a proxy that says "https", so a small local TLS proxy fronts it (secure context,
as in production). Scenarios, for the button next to the new link and for "Copy link" in the list of active links:
clipboard permission granted -> the clipboard holds the whole URL and the button says "Copied"; no permission at all ->
still copies (execCommand inside the click); everything blocked -> the whole link is selected and the button says
"Press Ctrl+C", never "Copied". Env: WGP_USER, WGP_PASS."""
import http.client, os, ssl, subprocess, sys, tempfile, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from playwright.sync_api import sync_playwright
import t_frontend as T

UP_HOST, UP_PORT = '127.0.0.1', int(T.BASE.rsplit(':', 1)[1])
PORT = 18443
results = []


def check(name, ok, info=''):
    results.append(ok)
    print(('PASS ' if ok else 'FAIL ') + name + (' | ' + info if info else ''))


class Proxy(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.0'

    def log_message(self, *a):
        pass

    def do_any(self):
        try:
            self._do_any()
        except (ssl.SSLError, ConnectionError, BrokenPipeError):
            pass  # the browser closed the connection

    def _do_any(self):
        n = int(self.headers.get('Content-Length') or 0)
        body = self.rfile.read(n) if n else None
        h = {k: v for k, v in self.headers.items() if k.lower() not in ('connection', 'accept-encoding')}
        h['X-Forwarded-Proto'] = 'https'
        c = http.client.HTTPConnection(UP_HOST, UP_PORT, timeout=60)
        c.request(self.command, self.path, body=body, headers=h)
        r = c.getresponse()
        data = r.read()
        self.send_response(r.status)
        for k, v in r.getheaders():
            if k.lower() in ('transfer-encoding', 'connection', 'content-length'):
                continue
            self.send_header(k, v)
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    do_GET = do_POST = do_HEAD = do_any


def start_proxy():
    d = tempfile.mkdtemp(prefix='wgpcert_')
    key, crt = os.path.join(d, 'k.key'), os.path.join(d, 'c.crt')
    subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-keyout', key, '-out', crt, '-days', '1',
                    '-subj', '/CN=127.0.0.1', '-addext', 'subjectAltName=IP:127.0.0.1'], check=True, capture_output=True)
    srv = ThreadingHTTPServer(('127.0.0.1', PORT), Proxy)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(crt, key)
    srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


BLOCK_JS = """() => { document.execCommand = () => false;
    Object.defineProperty(navigator, 'clipboard', {value: {writeText: () => Promise.reject(new Error('blocked'))}, configurable: true}); }"""
REFUSE_WRITE_JS = """() => { Object.defineProperty(navigator, 'clipboard', {value: {writeText: () => Promise.reject(new Error('no write permission'))}, configurable: true}); }"""
SELECTED_JS = "(id) => { const f = document.getElementById(id); return f && !f.classList.contains('d-none') ? f.value.substring(f.selectionStart, f.selectionEnd) : ''; }"


def read_clipboard(page, perms):
    if 'clipboard-read' in perms:
        return page.evaluate("() => navigator.clipboard.readText()")
    page.evaluate("() => { let t = document.getElementById('wgp-paste'); if (!t) { t = document.createElement('textarea'); t.id = 'wgp-paste'; document.body.appendChild(t); } t.value = ''; t.focus(); }")
    page.keyboard.press('Control+V')
    return page.input_value('#wgp-paste')


def scenario(p, name, perms, block, refuse_write=False):
    ART = T.IDS['A']
    base = 'https://127.0.0.1:%d' % PORT
    T.sql("DELETE FROM jp_webgclientpreview_links WHERE %s" % T.SC)
    browser = p.chromium.launch()
    ctx = browser.new_context(ignore_https_errors=True, permissions=perms, viewport={'width': 1400, 'height': 900})
    # the guided tours of the Joomla backend (a tour in progress redirects to the dashboard) are not part of the test
    ctx.route('**/*guidedtours*', lambda route: route.abort())
    page = ctx.new_page()
    page.goto(base + '/administrator/index.php')
    page.fill('#mod-login-username', os.environ['WGP_USER'])
    page.fill('#mod-login-password', os.environ['WGP_PASS'])
    page.click('button.login-button, button[type=submit]')
    page.wait_for_selector('#toolbar, .com_cpanel, #header', timeout=30000)
    page.goto(base + '/administrator/index.php?option=com_content&task=article.edit&id=%d' % ART)
    page.wait_for_selector('joomla-toolbar-button', timeout=30000)
    page.get_by_role('button', name='Generate link').first.click()
    frame = None
    for _ in range(60):
        for f in page.frames:
            if 'com_webgclientpreview' in f.url:
                frame = f
        if frame:
            break
        page.wait_for_timeout(250)
    check(name + ': window opened from the toolbar', frame is not None)
    frame.wait_for_selector('button[type=submit]', timeout=20000)
    frame.click('button.btn-primary[type=submit]')
    frame.wait_for_selector('#wgp-new-link', timeout=20000)
    url = frame.input_value('#wgp-new-link')
    check(name + ': link shown in the window', 'wgp=' in url, url.split('wgp=')[0])

    # 1. the Copy button next to the new link
    if block:
        frame.evaluate(BLOCK_JS)
    if refuse_write:
        frame.evaluate(REFUSE_WRITE_JS)
    frame.click('[data-wgp-copy]')
    page.wait_for_timeout(600)
    label = frame.inner_text('[data-wgp-copy]').strip()
    if block:
        sel = frame.evaluate("() => { const f = document.getElementById('wgp-new-link'); return f.value.substring(f.selectionStart, f.selectionEnd); }")
        check(name + ': copy blocked -> button asks for Ctrl+C, never says Copied', label == 'Press Ctrl+C', label)
        check(name + ': copy blocked -> the whole link is selected', sel == url, 'selected %d of %d chars' % (len(sel), len(url)))
    else:
        clip = read_clipboard(page, perms)
        check(name + ': clipboard holds the whole URL', clip == url, '%d chars' % len(clip or ''))
        check(name + ': button says Copied', label == 'Copied', label)

    # 2. "Copy link" in the list (the new link is no longer in the page after a reload)
    frame.evaluate("() => { window.__wgp_old = true; location.reload(); }")
    frame.wait_for_function("() => !window.__wgp_old", timeout=20000)
    frame.wait_for_selector('[data-wgp-reveal]', timeout=20000)
    html = frame.content()
    check(name + ': after the reload the page holds no link', url.split('wgp=')[1] not in html)
    if block:
        frame.evaluate(BLOCK_JS)
    if refuse_write:
        frame.evaluate(REFUSE_WRITE_JS)
    frame.click('[data-wgp-reveal]')
    page.wait_for_timeout(1500)
    label2 = frame.inner_text('[data-wgp-reveal]').strip()
    if block:
        shown = frame.evaluate(SELECTED_JS, 'wgp-reveal-field')
        check(name + ': list copy blocked -> Ctrl+C asked, field shown with the whole link selected', label2 == 'Press Ctrl+C' and shown == url, label2)
    else:
        clip2 = read_clipboard(page, perms)
        check(name + ': list Copy link puts the whole URL on the clipboard', clip2 == url, '%d chars' % len(clip2 or ''))
        check(name + ': list button says Copied', label2 == 'Copied', label2)
    browser.close()
    T.sql("DELETE FROM jp_webgclientpreview_links WHERE %s" % T.SC)


def main():
    start_proxy()
    with sync_playwright() as p:
        scenario(p, 'permission granted', ['clipboard-read', 'clipboard-write'], False)
        scenario(p, 'read permission only, writeText refused', ['clipboard-read'], False, refuse_write=True)
        scenario(p, 'everything blocked', [], True)
    print('\n%d/%d passed' % (sum(results), len(results)))
    sys.exit(0 if all(results) else 1)



if __name__ == '__main__':
    main()
