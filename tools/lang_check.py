#!/usr/bin/env python3
"""Language gate of WebG Client Preview.

  1. en-GB and it-IT of every extension of the package have EXACTLY the same keys (.ini and .sys.ini).
  2. every language key used in PHP, JS and manifests exists in en-GB (dynamic keys: the prefix must exist).
  3. every key of en-GB is used somewhere (a warning, not an error).
  4. no visible text written by hand in templates, PHP and JS (text nodes, title/placeholder/aria-label/alt, JS string literals):
     all words come from Text::_() / Text::sprintf() / Text::script() + Joomla.Text._().
  5. the keys JOOMLA itself asks for, which no line of our code names: the name and description of every extension and the menu
     entries of the manifests (in the .sys.ini, where the Extensions manager reads them), the title of the Options page of the
     component (<COMPONENT>_CONFIGURATION, read by com_config when config.xml exists: without it the page is titled with the raw key),
     and the Task Scheduler title and description of the routines (<prefix>_TITLE, <prefix>_DESC). en-GB AND it-IT.
  6. Italian is written with real accented letters (piu' -> più, e' -> è): a vowel followed by an apostrophe at the end of a word in an
     it-IT file is an error (a closing quote after a vowel, 'like this', is told apart by its opening quote). UTF-8, no BOM.
Exit 1 on any error. Usage: python3 tools/lang_check.py [--quiet]"""
import glob, os, re, sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
SRC = os.path.join(ROOT, 'src')
EXT = {
    'com_webgclientpreview': ['admin/language'],
    'plg_system_webgclientpreview': ['language'],
    'plg_pagecache_webgclientpreview': ['language'],
    'plg_task_webgclientpreview': ['language'],
    'pkg_webgclientpreview': ['language'],
}
KEY = re.compile(r'^([A-Z][A-Z0-9_]+)="', re.M)
errors, warnings = [], []


def keys(path):
    return set(KEY.findall(open(path, encoding='utf-8').read()))


# 1. parity
en_keys = set()
for ext, dirs in EXT.items():
    for d in dirs:
        base = os.path.join(SRC, ext, d)
        for f in sorted(glob.glob(os.path.join(base, 'en-GB', '*.ini'))):
            other = os.path.join(base, 'it-IT', os.path.basename(f))
            if not os.path.exists(other):
                errors.append('missing it-IT file for %s' % f)
                continue
            a, b = keys(f), keys(other)
            en_keys |= a
            for k in sorted(a - b):
                errors.append('%s: key only in en-GB: %s' % (os.path.basename(f), k))
            for k in sorted(b - a):
                errors.append('%s: key only in it-IT: %s' % (os.path.basename(f), k))
        for f in sorted(glob.glob(os.path.join(base, 'it-IT', '*.ini'))):
            if not os.path.exists(os.path.join(base, 'en-GB', os.path.basename(f))):
                errors.append('missing en-GB file for %s' % f)

# 2/3. usage
code_files = [p for p in glob.glob(os.path.join(SRC, '**', '*'), recursive=True) if os.path.isfile(p) and p.endswith(('.php', '.js', '.xml', '.json')) and '/language/' not in p and '/packages/' not in p]
used, prefixes = set(), set()
LIT = re.compile(r"\b((?:COM|PLG)_WEBGCLIENTPREVIEW[A-Z0-9_]*)(_?)['\"]?")
for p in code_files:
    txt = open(p, encoding='utf-8').read()
    for m in re.finditer(r"['\">]((?:COM|PKG|PLG)_(?:SYSTEM_|PAGECACHE_|TASK_)?WEBGCLIENTPREVIEW[A-Z0-9_]*)(['\"<]?)", txt):
        k, close = m.group(1), m.group(2)
        if k.endswith('_') and close in ("'", '"'):
            prefixes.add(k)          # dynamic key: 'PLG_..._LIST_' . $state
        else:
            used.add(k)
for k in sorted(used):
    if k not in en_keys and any(e.startswith(k + '_') for e in en_keys):
        prefixes.add(k + '_')   # a prefix the Task Scheduler completes with _TITLE and _DESC
        continue
    if k not in en_keys:
        errors.append('key used in code but missing in en-GB: %s' % k)
for pre in sorted(prefixes):
    if not any(k.startswith(pre) for k in en_keys):
        errors.append('no key for the dynamic prefix %s' % pre)
for k in sorted(en_keys):
    if k not in used and not any(k.startswith(p) for p in prefixes) and not k.endswith(('_XML_DESCRIPTION',)):
        warnings.append('key never used: %s' % k)

# 4. hand written visible text
def strip_php(txt):
    return re.sub(r'<\?(?:php|=).*?\?>', ' ', txt, flags=re.S)


TEXT_NODE = re.compile(r'>([^<>]*[A-Za-z]{2,}[^<>]*)<')
ATTR = re.compile(r'\b(?:title|placeholder|aria-label|alt|value)="([^"<>]*[A-Za-z]{3,}[^"<>]*)"')
for p in glob.glob(os.path.join(SRC, '**', 'tmpl', '**', '*.php'), recursive=True):
    html = strip_php(open(p, encoding='utf-8').read())
    for m in TEXT_NODE.finditer(html):
        t = m.group(1).strip()
        if t and not re.fullmatch(r'[\s&;#a-z0-9()\[\]./:,-]*', t, re.I) or (t and re.search(r'[A-Za-z]{3,}', re.sub(r'&[a-z]+;', '', t))):
            errors.append('hand written text in template %s: "%s"' % (os.path.relpath(p, SRC), t[:60]))
    for m in ATTR.finditer(html):
        if m.group(1).strip() and not re.fullmatch(r'[0-9A-Za-z_.-]+', m.group(1).strip()):
            errors.append('hand written attribute text in %s: "%s"' % (os.path.relpath(p, SRC), m.group(1)[:60]))

# PHP classes: HTML fragments with visible text inside string literals
for p in glob.glob(os.path.join(SRC, '**', 'src', '**', '*.php'), recursive=True):
    txt = open(p, encoding='utf-8').read()
    for lit in re.findall(r"'((?:[^'\\\n]|\\.)*)'", txt):
        if re.search(r'>[^<>{}$]*[A-Za-z]{3,}[^<>]*<', lit) and '<' in lit and 'preg' not in lit and not lit.startswith(('#', '/')):
            errors.append('hand written HTML text in %s: %s' % (os.path.relpath(p, SRC), lit[:70]))
        if re.search(r'\b(?:title|placeholder|aria-label|alt)="[A-Za-z][^"]*[a-z]{3,}', lit) and 'e(' not in lit:
            errors.append('hand written attribute text in %s: %s' % (os.path.relpath(p, SRC), lit[:70]))

# JS: string literals with words
for p in glob.glob(os.path.join(SRC, '**', '*.js'), recursive=True):
    txt = re.sub(r'/\*.*?\*/', '', open(p, encoding='utf-8').read(), flags=re.S)
    txt = re.sub(r'(?m)^\s*//.*$', '', txt)
    for lit in re.findall(r"'([^'\n]*)'|\"([^\"\n]*)\"", txt):
        s = lit[0] or lit[1]
        if re.search(r'[A-Za-z]{3,}\s+[A-Za-z]{2,}', s) and not re.search(r'[\[\].#=:>_-]|^data|^click|^wgp|^Copy$|^use strict$', s):
            errors.append('hand written text in JS %s: "%s"' % (os.path.relpath(p, SRC), s[:60]))

# 5. keys that Joomla reads by itself
def ini_keys(path):
    return keys(path) if os.path.exists(path) else set()


for ext, dirs in EXT.items():
    base = os.path.join(SRC, ext, dirs[0])
    manifests = [p for p in glob.glob(os.path.join(SRC, ext, '*.xml'))]
    for man in manifests:
        xml = open(man, encoding='utf-8').read()
        if '<extension' not in xml:
            continue
        name = re.search(r'<name>([^<]+)</name>', xml)
        wanted_sys = set()
        if name and re.fullmatch(r'[A-Z][A-Z0-9_]+', name.group(1).strip()):
            wanted_sys.add(name.group(1).strip())
        desc = re.search(r'<description>([^<]+)</description>', xml)
        if desc and re.fullmatch(r'[A-Z][A-Z0-9_]+', desc.group(1).strip()):
            wanted_sys.add(desc.group(1).strip())
        for m in re.finditer(r'<menu\b[^>]*>([^<]+)</menu>', xml):
            if re.fullmatch(r'[A-Z][A-Z0-9_]+', m.group(1).strip()):
                wanted_sys.add(m.group(1).strip())
        main_name = re.match(r'(.+?)\.xml$', os.path.basename(man)).group(1)
        for lang in ('en-GB', 'it-IT'):
            for f in glob.glob(os.path.join(base, lang, '*.sys.ini')):
                have = ini_keys(f)
                for k in sorted(wanted_sys - have):
                    errors.append('%s: Joomla reads %s from the manifest %s but the key is missing' % (os.path.relpath(f, SRC), k, os.path.basename(man)))
        # Options page of a component
        cfg = os.path.join(SRC, ext, 'admin', 'config.xml')
        if ext.startswith('com_') and os.path.exists(cfg) and name:
            title = ext.upper() + '_CONFIGURATION'
            warnings[:] = [w for w in warnings if w != 'key never used: ' + title]   # asked for by Joomla, not by our code
            for lang in ('en-GB', 'it-IT'):
                f = os.path.join(base, lang, ext + '.ini')
                if title not in ini_keys(f):
                    errors.append('%s: the Options page of the component is titled by %s (read by com_config), missing: it would show the raw key' % (os.path.relpath(f, SRC), title))
    # Task Scheduler routines
    for p in glob.glob(os.path.join(SRC, ext, 'src', '**', '*.php'), recursive=True):
        txt = open(p, encoding='utf-8').read()
        for pre in re.findall(r"'langConstPrefix'\s*=>\s*'([A-Z0-9_]+)'", txt):
            for lang in ('en-GB', 'it-IT'):
                for f in glob.glob(os.path.join(base, lang, '*.ini')):
                    if f.endswith('.sys.ini'):
                        continue
                    have = ini_keys(f)
                    for suffix in ('_TITLE', '_DESC'):
                        if pre + suffix not in have:
                            errors.append('%s: the Task Scheduler reads %s, missing' % (os.path.relpath(f, SRC), pre + suffix))
                    break

# 6. accents in it-IT
for f in sorted(glob.glob(os.path.join(SRC, '**', 'it-IT', '*.ini'), recursive=True)):
    raw = open(f, 'rb').read()
    if raw.startswith(b'\xef\xbb\xbf'):
        errors.append('%s: has a BOM' % os.path.relpath(f, SRC))
    for n, line in enumerate(raw.decode('utf-8').splitlines(), 1):
        if line.startswith(';'):
            continue
        for m in re.finditer(r"[A-Za-z]*[aeiouAEIOU]'(?![A-Za-z])", line):
            before = line[:m.end() - 1]
            opened = len(re.findall(r"(?<![A-Za-z])'(?=[A-Za-z])", before))
            closed = len(re.findall(r"(?<=[A-Za-z.,!?])'(?![A-Za-z])", before))
            if opened > closed:
                continue   # the closing quote of a quoted phrase
            errors.append('%s:%d: accent written with an apostrophe: "%s" (use the accented letter)' % (os.path.relpath(f, SRC), n, m.group(0)))

if '--quiet' not in sys.argv:
    for w in warnings:
        print('warning:', w)
for e in errors:
    print('ERROR:', e)
print('lang_check: %d errors, %d warnings, %d keys in en-GB' % (len(errors), len(warnings), len(en_keys)))
sys.exit(1 if errors else 0)
