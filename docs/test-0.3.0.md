# Test log: WebG Client Preview 0.3.0

Test site: Joomla 6.2.1, PHP 8.3, MariaDB 11.4 (docker `joomla-prove-j6`), plugin "Behaviour - Backward Compatibility" off.
One round at a time, `tools/tests/preflight.py 0.3.0` first. Date of the round: 23-12-2026.

Package tested: `dist/pkg_webgclientpreview-0.3.0.zip`, sha256 `1d27396307abbb5b244ed36356ba1e8b930573a56aa27131666763c5f4c1c6b4`
(the full suite ran on the build before the last one, which differs only in a comment at the top of `script.php`; the
migration, the edge cases and the clean install were run again on this exact zip).

## Migration from pkg_webganteprima, through "Find updates"

`t_upgrade.py <tag>`: the old release is installed, links are made through its window (with encrypted copies where the
release has them), one is revoked, answers are given, options, permissions, plugin order and options, a scheduled task and a
language override are set, a preview page is left open; then the old update site is pointed at a local copy of
`updates-pkg.xml` and the update is found and installed from Extensions: Update.

| From | Result | What is checked |
|---|---|---|
| v0.2.2 | 49/49 | rows identical column by column, answers identical, key moved (same sha256, 600), same URLs open, Copy link gives the URL that was sent, the page opened before answers, options (default button texts saved as keys become empty), permissions, plugins, task, override, no old extension / menu / asset / file / table / update site left, new update site, old admin addresses redirected (303, 307 for a form, not for a guest, no open redirect), one log line, nothing offered again by Find updates, reinstall keeps key and rows |
| v0.2.1 | 49/49 | same |
| v0.2.0 | 49/49 | same |
| v0.1.4 | 43/43 | same, without answers (the release has none) |
| v0.1.0 | 42/42 | same, without key and copies (the release has none): a key is created for the new links |

## Migration when something is wrong

`t_migrate_edge.py`, from 0.2.2 with three links made by its window (with copies) and one answer. "Stopped" means: the update is
refused with the reason, nothing new is installed, the old installation (package, tables, rows, key) is untouched, no new key, the
links keep opening. "Complete" means: run again, old extensions gone, rows identical, no temporary table left, the key is the old
one (600), links open, new plugins on.

| Case | Result |
|---|---|
| old key unreadable (`chmod 000`), then readable again and run again | stopped, then complete (10/10) |
| folder of the new component not writable, then removed and run again | stopped, then complete (10/10) |
| new tables already hold rows, then dropped and run again | stopped (their row untouched), then complete (11/11) |
| a different key already in the new folder, then removed and run again | stopped (that key untouched), then complete (11/11) |
| installation killed right after the RENAME (a row of the scheduled task locked by another connection, process killed), then run again through Find updates | half moved: data under the new name, key copied, new plugin on and old plugin off, links still open; run again: complete, task moved (9/9) |
| 0.2.2 site whose key.php was deleted | complete; no new key at the update; old copies refused cleanly (410); a new link creates the key and can be copied (5/5) |

Total 56/56.

## Clean install, User Actions Log, ways to the overview

`t_actionlog.py` 32/32: clean install from zero (plugins on, tables, registration in the log, no trace of the old name, new
update site), "Events To Log" left as the administrator set it by an update; nothing logged when the extension is not in "Events
To Log"; lines for generate (article, days, user, link to the article), Copy link, recover, the customer's answers (user id 0, no
comment), revoke, trash (one line with the count), scheduled task (one line for a run that changed something, none for an empty
run); an administrator logged in on the site who answers from a preview is written as the customer (user id 0); the task started
from the administrator (Run Test) is written with user id 0; options logged by the core; translated lines with the link on the
log page; never a token, a `wgp=` link or the key; window link, article list button, Control Panel icon (and off from the options),
overview title. With the code of the previous candidate the two "user id 0" checks fail (verified).

## Whole suite

| Test | Result |
|---|---|
| t_frontend | 44/44 |
| t_backend | 39/39 |
| t_acl (with the ways to the overview for a user without core.manage) | 19/19 |
| t_history | 58/58 |
| t_unit | 19/19 |
| t_cache | 8 PASS, 0 FAIL |
| t_reveal | 33/33 |
| t_approval | 67/67 |
| t_icon | 19/19 |
| t_key | 6/6 |
| t_race | 15/15 |
| t_sql | 33/33 |
| t_sim | 6/6 |
| t_copy (Chromium) | 20/20 |
| t_robust | 4/4 |
| t_stress 30 | 895 requests, all 200 |

## Without the PHP sodium extension

The extension disabled in PHP (web server and CLI, checked from a page: `compat`), then enabled again (checked: `native`):
`t_upgrade.py v0.2.2` 49/49, `t_migrate_edge.py nokey interrupt` 14/14, `t_reveal.py` 33/33, `t_actionlog.py` 32/32.

## Language and JED

`tools/lang_check.py`: 0 errors, 0 warnings. JED Checker (official rules): 0 errors, 6 warnings `[encoding]` (base64 of key,
token and encrypted copy), report in `docs/jed-0.3.0-J6.md`.
