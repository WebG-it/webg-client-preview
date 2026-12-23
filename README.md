# WebG Client Preview

Joomla 6 package: share an article that is **not published yet** with a customer through a private link with an
expiry date, no login. The page is the real article in the real template of the site.

- **Button "Genera link"** in the article edit toolbar (after the accessibility check, before the help), only for a
  saved article that is not visible to the public: state other than Published, or start date in the future, or end
  date in the past.
- **Window**: duration in days (default 15 from the component options, changeable for each link, with a maximum), optional
  note, the link to copy, the list of active links with expiry and last opening, revoke.
- **Customer side**: opening the link shows that article only (no other content, no login, no session, no permission
  elsewhere), `noindex`, no cache of any kind, `Referrer-Policy: no-referrer`, a small banner "Anteprima, non pubblicato".
- **Customer approval (optional, off by default)**: Approve / Ask for changes (comment required) on the preview page; the last answer with date and comment is kept on the link, every answer in a history, and the site administrators (Super Users with system emails on, plus extra addresses) get an email.
- **Icon in the article list (optional, on by default)**: a small clickable icon next to articles that are not visible; its colour tells no link / active / approved / changes asked; opens the same window.
- **Overview "Preview links and customer answers"**: every link and every answer as a history; reachable from the Generate link window, from a button in the article list and from an icon in the Site block of the Control Panel (can be switched off), for who may manage the component.
- **User Actions Log**: generate, revoke, Copy link, recover, customer answers (outcome only), links closed with an article, the scheduled task, the migration; never a token or a link.
- **Security**: see [docs/SICUREZZA.md](docs/SICUREZZA.md). Product page texts: [docs/listing](docs/listing).

## What is in the package

| Extension | Role |
|---|---|
| `com_webgclientpreview` | Tables, options (durations, notification sender, months of history), the window and the history overview of all links (filters, search, pagination), ACL, CSRF |
| `plg_system_webgclientpreview` | Serves the preview (frontend) and adds the toolbar button (backend) |
| `plg_pagecache_webgclientpreview` | Tells "System - Page Cache" never to cache URLs with the preview parameter. **Keep it enabled**: without it a revoked or expired link would keep showing the article from the page cache |
| `plg_task_webgclientpreview` | Optional scheduled task that closes expired links for good and deletes the history older than the months of the options |

Backups: `administrator/components/com_webgclientpreview/key.php` (the key of the "Copy link" button) is a normal file of the site and belongs in the backups; a full backup holds database and key together, so it is kept like every site backup. After a restore everything works again, copying included.

Requires Joomla 6 or later, PHP 8.3 or later. Tested on Joomla 6.2 with "Behaviour - Backward Compatibility" off.

## Build and test

```
python3 tools/build.py --xml          # dist/pkg_webgclientpreview-<version>.zip, updates.xml and updates-pkg.xml
tools/tests/redeploy.sh               # install on the Joomla 6 test site (docker, as www-data)
python3 tools/tests/t_frontend.py     # public side
python3 tools/tests/t_backend.py      # toolbar, window, generate, revoke, CSRF (WGP_USER, WGP_PASS)
python3 tools/tests/t_acl.py          # user without edit rights
python3 tools/tests/t_history.py      # history of ended links, filters, search, pagination, retention, dead tokens
python3 tools/tests/t_robust.py       # parallel load, deadlock retries, no 5xx, creation with a locked row
python3 tools/tests/t_unit.py         # safe Location of the 303, Message-ID domain (not with SMTP)
python3 tools/tests/t_cache.py        # page cache + conservative/progressive cache
python3 tools/tests/t_reveal.py       # Copy link again, recover a link already sent, missing key
python3 tools/tests/t_copy.py         # the copy buttons in a real Chromium (Playwright)
python3 tools/tests/t_approval.py     # customer answers: valid, wrong token, CSRF, rate limit, XSS, mail (captured), option off
python3 tools/tests/t_icon.py         # the icon in the article list: states, permissions, one query, Chromium
python3 tools/lang_check.py           # en-GB and it-IT with the same keys, every key used, no text written by hand
python3 tools/tests/t_upgrade.py v0.2.2   # migration from pkg_webganteprima (any tag v0.1.0 to v0.2.2) through Find updates
python3 tools/tests/t_actionlog.py    # clean install, User Actions Log, the ways to the overview
python3 tools/tests/t_stress.py 30    # concurrent preview requests while the lazy purge runs
python3 tools/jed_check.py            # official JED Checker rules -> docs/jed-<version>-J6.md
```

Release process: a candidate lives on a branch `release/<version>` with its zip and `<zip>.sha256`; `updates-pkg.xml` and the tag on `main` are only touched after the final OK (a push to `main` with a new `updates.xml` / `updates-pkg.xml` IS a release: sites are offered the update). Before every round of tests run `python3 tools/tests/preflight.py <version>`: only one session at a time on the test site.

Updates: `https://raw.githubusercontent.com/WebG-it/webg-client-preview/main/updates.xml` (element `pkg_webgclientpreview`, from
0.3.0). The old channel `updates-pkg.xml` (element `pkg_webganteprima`, written on the sites of 0.2.2 and earlier as
`.../WebG-it/webganteprima/main/updates-pkg.xml`, the old name of this repository) stays and offers the same package: its
installer script moves the old installation to the new names (tables renamed, key moved, options, permissions, plugins,
scheduled task, overrides) and removes the old extensions. Both files are rewritten by `tools/build.py --xml`. The repo has to be
public for Joomla to read them. Release rule: every change raises the version and the date in the manifests, CHANGELOG and
updates xml together; `tools/build.py` stops if they disagree.

License GPL-2.0-or-later.
