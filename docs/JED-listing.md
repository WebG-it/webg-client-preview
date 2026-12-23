# JED submission: campi pronti (pkg_webgclientpreview)

Valori pronti da incollare nel form "Add an extension" della Joomla Extensions Directory.
La descrizione DEVE essere in inglese.

## Campi principali

| Campo JED | Valore |
|-----------|--------|
| **Extension Name** | `WebG Client Preview` |
| **Version** | `0.3.0` |
| **Extensions File** | carica `pkg_webgclientpreview-0.3.0.zip` (da `dist/`) |
| My extension includes external libraries | **NO** (lasciare deselezionato) |
| **Category** | `Authoring & Content → Article Preview` (in alternativa `Authoring & Content → Content Approval` o `Authoring & Content → Article Elements`) |
| **Tags** (max 5) | preview, approval, draft, client, unpublished |

## Links

| Campo | Valore |
|-------|--------|
| **Project homepage** * | `https://github.com/WebG-it/webg-client-preview` |
| **Download** * | `https://github.com/WebG-it/webg-client-preview/tree/main/dist` |
| Demo | (vuoto) |
| **Support** | `https://github.com/WebG-it/webg-client-preview/issues` |
| **Documentation** | `https://github.com/WebG-it/webg-client-preview/blob/main/docs/webgclientpreview/USAGE.md` |
| License page on your site | (vuoto, solo se a pagamento) |

## Joomla integration options

| Campo | Valore |
|-------|--------|
| **Download type** | `Free Direct Download link:` |
| **Download URL** | `https://raw.githubusercontent.com/WebG-it/webg-client-preview/main/dist/pkg_webgclientpreview-0.3.0.zip` |

## Options

| Campo | Valore |
|-------|--------|
| **License** * | `GPLv2 or later` |
| Related Free/Paid | (nessuno) |
| **Compatibility** * | spunta **6.0 compatible** (Joomla 5 non e' supportato) |
| **uses_updater** * | **spunta** (integra il Joomla Update System: `updates.xml` nel repo; vedi note pre-submit) |
| **Download Type** * | `Free download` |
| **Extension includes** * | spunta **Component**, **Plugin** e **Package** |
| Parent extension | (non applicabile) |

## Media

| Campo | Valore |
|-------|--------|
| Video | (vuoto) |
| **Logo** * | carica `assets/webgclientpreview-jed-logo.png` (1200×525, 16:7) |
| Images (screenshot) | `docs/webgclientpreview/images/` (1200×525 jpg), in quest'ordine: `window.jpg`, `preview.jpg`, `overview.jpg`, `article-list.jpg`, `options.jpg`, `actionlog.jpg` |

## Note pre-submission
- **JED Checker**: eseguito sullo zip 0.3.0 con le regole ufficiali, 0 errori: report in `docs/jed-0.3.0-J6.md`. Prima di inviare si puo' ripassare lo zip nel [JED Checker](https://extensions.joomla.org/extension/jedchecker) del sito (e' una checkbox richiesta da `uses_updater`).
- **Naming**: il nome del pacchetto e del componente installati e' `WebG Client Preview`, uguale al nome dell'entry; i plugin si chiamano `System - WebG Client Preview`, `Page Cache - WebG Client Preview`, `Task - WebG Client Preview`.
- **Update server**: `https://raw.githubusercontent.com/WebG-it/webg-client-preview/main/updates.xml` (esiste su `main` dopo il rilascio della 0.3.0).
- **Invio**: dopo il rilascio su `main` (zip in `dist/` raggiungibile dal Download URL).

---

## Description (incollare nel campo Description, inglese, markdown)

**WebG Client Preview** lets you show a customer an article that is **not published yet**, in the real layout of your site, through a private link with an expiry date. No Joomla account for the customer, nothing published, nothing else of the site opened by the link. Optionally the customer answers right on the page: **Approve**, or **Ask for changes** with a comment, and you are told by email.

### Features

- **Generate link** button in the toolbar of the article editor, and a small icon next to the title in the article list, only for articles that are not visible to the public and only for users who may edit them.
- **Private link** with a random token, an expiry date (15 days by default, your maximum), immediate revocation. The page is the normal article view in your template (YOOtheme Pro and other page builders included), with a small banner "Preview, not published".
- **Only that article** is opened: no login, no session, no rights anywhere else; other drafts are not listed, not even in the previous/next navigation. A wrong, expired or revoked link gets exactly the same answer as no link.
- **Copy link** again at any time (encrypted copy, key in a file outside the database), and **recover** a link you already sent.
- **Customer approval** (optional, off by default): Approve / Ask for changes on the preview page, the last answer with date and reason on the link, the full history of answers, an email to the site administrators and to the addresses you add, a limit of answers per hour.
- **Overview "Preview links and customer answers"**: every link of every article as a history (also revoked, expired and deleted ones) with outcome, reason, filters, search and pagination. Reachable from the Generate link window, from a button in the article list and from an icon in the Control Panel.
- **User Actions Log**: links generated, revoked, copied and recovered, customer answers, links closed with an article, the scheduled task. Never a token or a link in the log.
- Preview pages are **noindex**, never cached (Joomla page cache included), send **no referrer**; the token is removed from `og:url`, `twitter:url` and JSON-LD.
- **Scheduled task** to close expired links and clean the history older than the months you choose.
- One-click updates through the Joomla Update System. English and Italian. No core file touched; namespaces, service providers and typed events for Joomla 6, ready for Joomla 7.

### Configuration

1. Install the package: it enables the plugins.
2. Open any article that is not published, press **Generate link**, choose the days, copy the link and send it to your customer.
3. Optionally, in *Components > WebG Client Preview > Options*: switch on the customer approval, add notification addresses, set the default and maximum duration, the months of history, the icons.
4. Keep the plugin *Page Cache - WebG Client Preview* enabled. Behind a CDN with "cache everything" rules, exclude URLs with the `wgp` parameter (the pages send `no-store`).

### Privacy & data

Everything stays in your Joomla site; **no external service is contacted**. The extension stores, in its own tables: for each link the SHA-256 fingerprint of the token (to recognise it), an encrypted copy of the token (for *Copy link*; the key is a file of the component, never in the database), article, expiry, note, who created it, number and time of the openings; and, if approval is on, each answer of the customer (approve or changes, the comment typed by the customer, date). The extension itself stores no name, email, IP address or cookie of the customer (if you switch on IP logging in the Joomla User Actions Log, Joomla records the IP address with the log entry of each answer). Notification emails go through the mailer of your site to the site administrators and to the addresses you add; they contain the article title, the outcome and the comment. Expired and revoked links stop working at once; their history is deleted after the months you set. Uninstalling removes the tables.

### Documentation & support

- User guide: https://github.com/WebG-it/webg-client-preview/blob/main/docs/webgclientpreview/USAGE.md
- Security notes (Italian): https://github.com/WebG-it/webg-client-preview/blob/main/docs/SICUREZZA.md
- Source code & issue tracker: https://github.com/WebG-it/webg-client-preview

Released under the GNU General Public License v2 or later.
