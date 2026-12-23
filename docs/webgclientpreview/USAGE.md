# WebG Client Preview: user guide

For whoever runs the Joomla site. Everything is done from the Joomla administrator: no code, no command line.
Italian version: [USO.md](./USO.md). Security notes (Italian): [../SICUREZZA.md](../SICUREZZA.md).

In one line: you send your customer **a private link to an article that is not published yet**; they see it in the real
layout of the site, without an account, and, if you want, they **approve it or ask for changes** right on the page.

![The Generate link window of an article](./images/window.jpg)

## 1. What you get

- A **Generate link** button in the toolbar of the article editor, and a small **icon** next to the title in *Content >
  Articles*, for every article that is not visible to the public (not published, start date in the future or end date in the
  past) and only for users who may edit it.
- A **private link** with an expiry date (15 days by default) that opens only that article, in your template, with a small
  banner "Preview, not published. Private link valid until ...". No login, no session, no other page or draft opened by it. Revoke it and it stops at once.
- **Copy link** at any time from the list of links, and **Recover a link already sent** for older links.
- **Customer approval** (optional): *Approve* and *Ask for changes* (with a comment) on the preview page, an email to the site
  administrators, the history of every answer.
- The overview **Preview links and customer answers**: every link and every answer of the site, with filters and search.
- Lines in the **User Actions Log** of Joomla for every main action.
- A **scheduled task** that closes expired links and cleans old history.

Requirements: Joomla 6.0 or later (built for 6 and ready for 7; not Joomla 5), PHP 8.3 or later, MySQL or MariaDB. Works with
or without the PHP sodium extension. Tested on Joomla 6.2 with the plugin *Behaviour - Backward Compatibility* off.

## 2. Install and update

*System > Install > Extensions > Upload Package File*, drop `pkg_webgclientpreview-<version>.zip` (from the
[dist folder](https://github.com/WebG-it/webg-client-preview/tree/main/dist)). The installer enables the three plugins.
Later versions arrive in *System > Update > Extensions* like any other extension.

**If you have the older version (0.2.2 or earlier, installed as "pkg_webganteprima")**: just use *System > Update >
Extensions*. Version 0.3.0 is offered there; it moves the old installation to the new one by itself: every link already sent
keeps its address and keeps working, answers, options, permissions and the scheduled task stay, and the old extension is
removed. Bookmarks and email links to the old administrator pages lead to the new ones. Nothing to do by hand.

## 3. Send a preview link

1. Open an article that is not published (or save a new one as unpublished).
2. Press **Generate link** in the toolbar (between the accessibility check and the help).
3. Choose the days (the default and the maximum are in the options), add a note if you like (for example who you send it to),
   press **Generate link**.
4. Press **Copy** and send the link to your customer by email or chat.

The window lists the links of that article with expiry, openings, the customer's answer and **Copy link** / **Revoke**.
From the window, **All the links and the answers** opens the overview.

![The preview seen by the customer](./images/preview.jpg)

## 4. What the customer sees

The article in the template of your site, with a thin bar at the bottom "Preview, not published". With approval switched on
the bar has two buttons: **Approve**, and **Ask for changes**, which needs a short comment. The customer can change their mind:
the last answer counts, all of them are kept. When the link expires or you revoke it, the same address shows the normal
"page not found" of your site.

The page is never indexed by search engines, never cached, and sends no referrer to other sites.

## 5. Customer approval and emails

*Components > WebG Client Preview > Options > Customer approval*:

- **Customer approval**: on or off (off by default).
- **Extra email addresses**: who gets the email besides the administrators. The administrators are the active Super Users with
  *Receive System Emails* on (all active Super Users if nobody has it).
- **Sender of the notification mails** and **Sender name**: optional; empty means the sender of the site. Use an address your
  server may send for (SPF and DKIM of its domain).
- **Answers per link per hour** and **Mails per hour cap for the whole site**: limits against abuse.
- **Text of the Approve button** and **Text of the Ask for changes button**: empty by default (the translated text is shown
  as a hint and used on the page); type your own words, or change the default with the language overrides of Joomla (keys
  `PLG_SYSTEM_WEBGCLIENTPREVIEW_APPROVE` and `PLG_SYSTEM_WEBGCLIENTPREVIEW_CHANGES`).

The notification email says which article, the outcome, the comment and has an **Open** link to the article in the
administrator (the address of the site must be set in *live_site* for that link).

![The overview of every link and every answer](./images/overview.jpg)

## 6. The overview: every link and every answer

Three ways to open it, for users who may manage the component:

- *Components > WebG Client Preview*, or the icon **Preview links and answers** in the *Site* block of the Control Panel
  (it can be switched off in the options);
- the button **Preview links and answers** in the toolbar of *Content > Articles*;
- **All the links and the answers** in the Generate link window.

Each row shows the article, the note, who created the link, expiry, openings, the current outcome with date and reason, the
last reason for changes and the full history of answers. Filters: All links, Active, Approved, Changes requested, Waiting for the
customer, Revoked or expired; search by title or note; Joomla sorting and pagination. Revoked, expired and deleted links stay in the history (they
never open anything again) for the months set in the options (24 by default).

![The icon in the article list](./images/article-list.jpg)

## 7. The icon in the article list

Next to the title of every article that is not visible, a small icon without text: grey, no link yet; blue, link active and no
answer; green, approved; orange, changes requested. Hover for the meaning, click to open the Generate link window. It can be
switched off in the options (*Icons*).

![The options](./images/options.jpg)

## 8. Options

- **Preview links**: default and maximum duration in days.
- **Customer approval**: see section 5.
- **Icons**: icon in the article list, icon in the Control Panel.
- **History**: months of history to keep.
- **Permissions**: who may open the overview and the options (*Access Administration Interface*). Generating and revoking a
  link needs the right to edit that article (*Edit*, or *Edit Own* on your own articles), as in Joomla.

![The User Actions Log](./images/actionlog.jpg)

## 9. User Actions Log

*Users > User Actions Log* shows: link generated (article and days), revoked, copied again, recovered; the answers of the
customer (as "Customer (preview link)", with the outcome only, never the comment); links closed because the article was
trashed or deleted; each run of the scheduled task that closed or cleaned something; the move from the old installation. The
changes of the options are logged by Joomla itself. A token or a link never appears in the log.

The lines follow the option *Events To Log* of the User Actions Log: the extension is added there on the first install; take
it off and nothing is logged (an update does not put it back).

## 10. Scheduled task

*System > Scheduled Tasks > New > Close expired customer preview links and clean the history*: closes expired links for
good and deletes the history older than the months of the options. Without the task the same happens when the overview is
opened; an expired link is refused anyway.

## 11. Good to know

- **Keep the plugin *Page Cache - WebG Client Preview* enabled**: it keeps preview pages out of the Joomla page cache.
- Behind a CDN with "cache everything" rules (for example Cloudflare), exclude URLs with the `wgp` parameter.
- Whoever has the link can forward it: it is a link with an expiry date, not an identity. Revoke it when it is no longer needed.
- The token is in the address, so it ends up in the web server logs and in the page reports of analytics tools.
- **Backups**: `administrator/components/com_webgclientpreview/key.php` (the key of *Copy link*) is a normal file of the site and
  belongs in the backups; keep the backup like every site backup, it holds database and key together.
- Uninstalling removes the tables and the links.

## 12. Support

Questions and bugs: [issues](https://github.com/WebG-it/webg-client-preview/issues). Release notes:
[CHANGELOG.md](../../CHANGELOG.md). Made by [WebG](https://www.webg.it). GPL v2 or later.
