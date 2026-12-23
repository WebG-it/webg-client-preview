# WebG Client Preview: product page and JED listing (English)

Draft texts, not published. Source of truth for the facts: `README.md`, `CHANGELOG.md`, `docs/SICUREZZA.md` of this repository.

## Name
WebG Client Preview

## Short description (JED, 150 characters at most)
Show an unpublished Joomla article to a customer with a private, expiring link. No login. Optional approval, and an icon in the article list.

## One-line summary (extension list of webg.it)
Send customers a private preview link of any unpublished article, with an expiry date and, if you want, an Approve / Ask for changes answer by email.

## Long description
**WebG Client Preview** lets you show a customer an article that is not published yet, in the real layout of your site, without giving them a Joomla account and without publishing anything.

Open the article, press **Generate link**, choose how many days the link stays valid (15 by default, you can change it for each link) and copy it. The customer opens the link and sees that article only: not a single other page or draft of the site is opened by it. When the link expires, or when you revoke it, it stops working at once.

**Approval by the customer (optional, off by default).** Switch it on in the options and the customer finds two buttons on the preview: **Approve**, and **Ask for changes** with a required comment. The last answer, with date and comment, is kept on the link, every answer is kept in a history, you see them in the Generate link window and in the overview, and the site administrators (Super Users who receive system emails) get an email, and you can add other addresses. The customer can change their mind: the last answer counts.

**An icon in the article list (optional, on by default).** Next to the title of every article that is not visible to the public a small icon tells the story at a glance: no link yet, link active, approved, changes requested. One click opens the same Generate link window.

### Features
- Private link with a random token, an expiry date (default 15 days, maximum set by you) and immediate revocation.
- Shows the article in the real template of the site. Works with YOOtheme Pro and other page builders because it uses the normal article view.
- Only that article is opened: no session, no login, no extra rights anywhere else; other drafts are not listed, not even in the previous/next navigation.
- Generate link button in the article toolbar, only for articles that are not visible and only for users who may edit them.
- List of the active links of an article with expiry, last opening and revoke; overview of all links as a history: the outcome and the reason of every answer, also for revoked or expired links and deleted articles, with filters, search and pagination.
- Copy the link again at any time from the list (encrypted copy, key kept in a file outside the database), and recover links you already sent.
- Optional customer approval with email notification, comment, history and rate limit.
- Optional icon in Content > Articles, one database query for the whole page.
- Preview pages are noindex, never cached (also with Joomla page cache and Cloudflare-style caches), send no referrer, and carry a small banner "Preview, not published".
- Overview "Preview links and customer answers", reachable from the Generate link window, a button in the article list and an icon in the Control Panel.
- Lines in the User Actions Log for every main action (never a token or a link).
- Scheduled task to close expired links and clean the history older than the months you choose. Language files: English and Italian.
- No change to Joomla core files; written with namespaces, service providers and typed events for Joomla 6 and ready for Joomla 7.

### Security in short
Random 32-byte tokens, only a SHA-256 fingerprint is used to recognise a link, tokens are bound to one article, expiry is checked on the server, CSRF protection and permission checks (`core.edit` / `core.edit.own` on that article) on every action, all queries use bound parameters, all output is escaped. A wrong, expired or revoked link gets exactly the same answer as no link. The customer form is protected by the link token, a stateless anti-CSRF value, POST only, text-only comments with a maximum length, no header injection in emails and a limit of answers per hour. The full review notes are in the documentation.

### Requirements
- Joomla 6.0 or later (built for Joomla 6 and 7; Joomla 5 is not supported).
- PHP 8.3 or later; works with the PHP sodium extension or with the sodium_compat library that Joomla loads when the extension is missing.
- MySQL or MariaDB as for Joomla itself.
- If the site sits behind a CDN with "cache everything" rules, exclude URLs with the `wgp` parameter (the pages send `no-store`).
- Keep the plugin "Page Cache - WebG Client Preview" enabled (it keeps preview pages out of the Joomla page cache).

### What is installed
One package: the component, the system plugin, the page cache plugin and the task plugin.

### License
GNU General Public License version 2 or later.

### Documentation and support
- Documentation and security notes: https://github.com/WebG-it/webg-client-preview (README and the docs folder).
- Release notes: CHANGELOG.md in the same repository.
- Support and contact: WebG, https://www.webg.it

## JED listing fields (proposal)
- **Category:** Content / Authoring & content workflow (or the closest "Content review" category available).
- **Tags:** preview, draft, approval, client, unpublished, article, review, token link
- **Joomla versions:** 6.x
- **License type:** GPL
- **Type:** Free
- **Update server:** https://raw.githubusercontent.com/WebG-it/webg-client-preview/main/updates.xml
- **Screenshots:** `docs/webgclientpreview/images/` (1200x525). Fields of the JED form: `docs/JED-listing.md`.
