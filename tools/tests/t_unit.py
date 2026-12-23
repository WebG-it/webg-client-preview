#!/usr/bin/env python3
"""Small pure functions of the mail and the redirect, run by PHP inside the test container on the INSTALLED class (no site needed):
  safeRelative(): the Location of the 303 is a path with one leading slash, no backslash, no control character, else "/";
  messageIdHost(): the domain of the Message-ID is the sender's, but never with SMTP (there Hostname is the EHLO: left as Joomla has it)."""
import json, subprocess, sys

C = 'joomla-prove-j6-1'
results = []


def check(name, ok, info=''):
    results.append(bool(ok))
    print(('PASS ' if ok else 'FAIL ') + name + (' | ' + info if info else ''))


def php(code):
    pre = 'define("_JEXEC",1); require "/var/www/html/administrator/components/com_webgclientpreview/src/Service/ApprovalMail.php"; use WebG\\Component\\Webgclientpreview\\Administrator\\Service\\ApprovalMail as M; '
    r = subprocess.run(['sudo', 'docker', 'exec', '-u', 'www-data', C, 'php', '-r', pre + code], capture_output=True, text=True)
    return r.stdout.strip() + r.stderr.strip()


cases = {'/a/b?x=1&wgp=abc': '/a/b?x=1&wgp=abc', '/': '/', '': '/', 'x': '/', '//evil.example.invalid/': '/', '/a\\evil.example.invalid': '/',
         '/\\evil.example.invalid': '/', '/a\rb': '/', '/a\nb': '/', '/a\x07b': '/', '/a\x00b': '/', '/a\x7fb': '/', '/ok?q=%5C': '/ok?q=%5C'}
out = json.loads(php('echo json_encode(array_map(fn($p) => M::safeRelative($p), json_decode(' + json.dumps(json.dumps(list(cases))) + ', true)));'))
for (src, want), got in zip(cases.items(), out):
    check('safeRelative(%s) -> %s' % (json.dumps(src), json.dumps(want)), got == want, json.dumps(got))
host = {('smtp', 'a@example.invalid'): None, ('SMTP', 'a@example.invalid'): None, ('sendmail', 'a@example.invalid'): 'example.invalid',
        ('mail', 'a@example.invalid'): 'example.invalid', ('mail', 'a@bad host'): None, ('mail', 'nodomain'): None}
res = json.loads(php('echo json_encode([M::messageIdHost("smtp","a@example.invalid"), M::messageIdHost("SMTP","a@example.invalid"), M::messageIdHost("sendmail","a@example.invalid"), M::messageIdHost("mail","a@example.invalid"), M::messageIdHost("mail","a@bad host"), M::messageIdHost("mail","nodomain")]);'))
for (k, want), got in zip(host.items(), res):
    check('messageIdHost%s -> %s (SMTP left alone)' % (k, want), got == want, str(got))
print('\n%d/%d passed' % (sum(results), len(results)))
sys.exit(0 if all(results) else 1)
