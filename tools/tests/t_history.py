#!/usr/bin/env python3
"""0.2.2: the overview is a HISTORY. A link that ends (revoked, expired, article trashed, article deleted) stops working at once and for good,
but its row and the answers of the customer stay, with the title of the article (also after it is deleted) and who made the link.
Covers: outcome and reason on every link (current outcome + last reason for changes + count), the filters, the search, the Joomla
pagination, the dead token (also after the dates are tampered with), no new answers on an ended link, the months of history kept
(default 24, from the options) and the scheduled task that closes and cleans.
Env: WGP_USER, WGP_PASS."""
import json, os, re, subprocess, sys, time
import requests
import t_frontend as T
import t_backend as Bk
import t_approval as Ap

C = 'joomla-prove-j6-1'
results = []
OV = Bk.BASE + '/administrator/index.php?option=com_webgclientpreview&view=links'


def check(name, ok, info=''):
    ok = bool(ok)
    results.append(ok)
    print(('PASS ' if ok else 'FAIL ') + name + (' | ' + info if info else ''))


def overview(s, **params):
    # Joomla keeps the filters in the session: every call says all of them, so nothing is inherited from the call before
    params = dict({'filter[search]': '', 'filter[outcome]': '', 'limitstart': 0, 'list[fullordering]': 'l.id DESC'}, **params)
    q = ''.join('&%s=%s' % (k, requests.utils.quote(str(v))) for k, v in params.items())
    return s.get(OV + q).text


def rows_of(html):
    """The text of every row of the overview table, tags removed."""
    tb = re.search(r'<tbody>(.*?)</tbody>', html, re.S)
    if not tb:
        return []
    return [re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', r)).strip() for r in re.findall(r'<tr>(.*?)</tr>', tb.group(1), re.S)]


def old_token_is_dead(u, secret):
    st, hd, body = T.get(u)
    return st == 404 and secret not in body and 'wgp-banner' not in body


def main():
    A, B = T.IDS['A'], T.IDS['B']
    T.sql("DELETE FROM jp_webgclientpreview_links WHERE %s OR article_id NOT IN (SELECT id FROM jp_content)" % T.SC)
    T.sql("DELETE FROM jp_webgclientpreview_responses WHERE article_id IN (695,696,697,698,699,700) OR link_id NOT IN (SELECT id FROM jp_webgclientpreview_links)")
    saved_params = T.sql("SELECT params FROM jp_extensions WHERE element='com_webgclientpreview' AND type='component'").strip()
    s, ok = Bk.login(os.environ['WGP_USER'], os.environ['WGP_PASS'])
    check('login', ok)
    tmp_id = None
    task_id = None
    try:
        Ap.options(enabled=1, per_hour=50, extra='', notify_from_email='', notify_from_name='', history_months=24)

        # ------------------------------------------------------------ one link made by the window, answered twice by the customer
        win = Bk.BASE + '/administrator/index.php?option=com_webgclientpreview&view=link&tmpl=component&article_id=%d'
        post = Bk.BASE + '/administrator/index.php?option=com_webgclientpreview&tmpl=component'
        tok = Bk.form_token(s.get(win % A).text)
        r = s.post(post, data={'task': 'link.generate', 'article_id': A, 'days': 10, 'label': 'cliente-uno', tok: '1'}, allow_redirects=True)
        u1 = re.search(r'id="wgp-new-link"[^>]*value="([^"]+)"', r.text).group(1).replace('&amp;', '&')
        u1 = u1.split(Bk.BASE)[-1] if u1.startswith(Bk.BASE) else re.sub(r'^https?://[^/]+', '', u1)
        lid1 = T.sql("SELECT id FROM jp_webgclientpreview_links WHERE label='cliente-uno'").strip()
        snap = T.sql("SELECT article_title, creator_name FROM jp_webgclientpreview_links WHERE id=%s" % lid1).strip().split('\t')
        check('a new link records the title of the article and who made it', snap == ['WGP bozza A', 'Amministratore prove'], str(snap))
        check('new text in the window: the link can be copied again (no "cannot be shown again")', 'cannot be shown again' not in r.text and 'Copy link' in r.text and 'wgp-new-link' in r.text)
        c = Ap.csrf_of(T.get(u1)[2])
        Ap.post(u1, {'wgp_do': 'changes', 'wgp_csrf': c, 'wgp_comment': 'primo motivo: cambiare il titolo'}); time.sleep(0.3)
        Ap.post(u1, {'wgp_do': 'approve', 'wgp_csrf': c})
        html = overview(s)
        row = next((x for x in rows_of(html) if 'cliente-uno' in x), '')
        check('overview, link answered twice: current outcome Approved', 'Approved' in row, row[:160])
        check('overview: the number of answers (2 answers)', '2 answers' in row, row[:160])
        check('overview: the last reason for changes is kept after the approval ("primo motivo")', 'Last reason for changes' in row and 'primo motivo: cambiare il titolo' in row, row[:200])
        check('overview: the reason line of an approval says there is none', 'The customer did not write a reason' in row)
        wtxt = s.get(win % A).text
        check('the window of the article shows the same (current outcome, last reason, count)', 'Approved' in wtxt and 'primo motivo: cambiare il titolo' in wtxt and '2 answers' in wtxt)
        # a link whose LAST answer is "changes": the reason is the one shown
        tk2 = T.new_token(); h2 = T.seed(A, tk2)
        lid2 = T.sql("SELECT id FROM jp_webgclientpreview_links WHERE token_hash='%s'" % h2).strip()
        u2 = T.url(A, tk2)
        T.sql("UPDATE jp_webgclientpreview_links SET label='cliente-due' WHERE id=%s" % lid2)
        c2 = Ap.csrf_of(T.get(u2)[2])
        Ap.post(u2, {'wgp_do': 'changes', 'wgp_csrf': c2, 'wgp_comment': 'solo questo motivo'})
        row2 = next((x for x in rows_of(overview(s)) if 'cliente-due' in x), '')
        check('overview, last answer = changes: outcome Changes requested with its reason and 1 answer', 'Changes requested' in row2 and 'solo questo motivo' in row2 and '1 answer' in row2, row2[:200])
        tk3 = T.new_token(); T.seed(A, tk3)
        lid3 = T.sql("SELECT MAX(id) FROM jp_webgclientpreview_links").strip()
        T.sql("UPDATE jp_webgclientpreview_links SET label='cliente-tre' WHERE id=%s" % lid3)
        row3 = next((x for x in rows_of(overview(s)) if 'cliente-tre' in x), '')
        check('overview, nothing answered yet: waiting for the customer, no answers line', 'Waiting for the customer' in row3 and 'answer' not in row3.replace('Waiting for the customer', ''), row3[:160])

        # ------------------------------------------------------------ the four ways a link ends: dead token, row and answers kept
        secret = 'Testo segreto A'
        # (a) revoked from the overview, by its button
        ovtext = overview(s)
        tk = Bk.form_token(ovtext)
        r = s.post(OV.replace('&view=links', '') + '&link_id=%s&article_id=%d' % (lid1, A), data={'task': 'link.revokeFromOverview', tk: '1'}, allow_redirects=True)
        st = T.sql("SELECT state, token_enc IS NULL, token_hash LIKE 'dead%%' FROM jp_webgclientpreview_links WHERE id=%s" % lid1).strip().split('\t')
        check('revoke from the overview: row kept as revoked, hash destroyed, copy gone', st == ['revoked', '1', '1'], str(st))
        check('revoked: the old link is a 404 at once', old_token_is_dead(u1, secret))
        # even if somebody puts the row back to "active" with a future date, the old token stays dead (its hash no longer exists)
        T.sql("UPDATE jp_webgclientpreview_links SET state='active', expires=DATE_ADD(UTC_TIMESTAMP(), INTERVAL 30 DAY) WHERE id=%s" % lid1)
        check('revoked: even with state and date put back by hand the old token is dead (the hash is destroyed)', old_token_is_dead(u1, secret))
        T.sql("UPDATE jp_webgclientpreview_links SET state='revoked' WHERE id=%s" % lid1)
        n_resp = T.sql("SELECT COUNT(*) FROM jp_webgclientpreview_responses WHERE link_id=%s" % lid1).strip()
        check('revoked: the answers are still in the history (2)', n_resp == '2', n_resp)
        r = Ap.post(u1, {'wgp_do': 'approve', 'wgp_csrf': c})
        check('revoked: a new answer with the old token is refused (404) and recorded nowhere', r.status_code == 404 and T.sql("SELECT COUNT(*) FROM jp_webgclientpreview_responses WHERE link_id=%s" % lid1).strip() == '2')
        row = next((x for x in rows_of(overview(s)) if 'cliente-uno' in x), '')
        check('overview: the revoked link is listed with Revoked, its outcome and its reason', 'Revoked' in row and 'Approved' in row and 'primo motivo' in row, row[:200])
        check('overview: no Revoke button on a revoked link (and one on each active link)', ('link_id=%s&amp;article_id' % lid1) not in overview(s) and ('link_id=%s&amp;article_id' % lid3) in overview(s))

        # (b) expired by date: closed by the next visit to the overview, token destroyed, answers kept
        T.sql("UPDATE jp_webgclientpreview_links SET expires=DATE_SUB(UTC_TIMESTAMP(), INTERVAL 1 HOUR) WHERE id=%s" % lid2)
        check('expired (date passed, not yet closed): the old link is a 404 at once', old_token_is_dead(u2, secret))
        html = overview(s)
        st = T.sql("SELECT state, token_hash LIKE 'dead%%', token_enc IS NULL FROM jp_webgclientpreview_links WHERE id=%s" % lid2).strip().split('\t')
        check('expired: opening the overview closes it for good (state expired, hash destroyed)', st == ['expired', '1', '1'], str(st))
        T.sql("UPDATE jp_webgclientpreview_links SET state='active', expires=DATE_ADD(UTC_TIMESTAMP(), INTERVAL 30 DAY) WHERE id=%s" % lid2)
        check('expired: even with state and date put back by hand the old token is dead', old_token_is_dead(u2, secret))
        T.sql("UPDATE jp_webgclientpreview_links SET state='expired', expires=DATE_SUB(UTC_TIMESTAMP(), INTERVAL 1 HOUR) WHERE id=%s" % lid2)
        row = next((x for x in rows_of(overview(s)) if 'cliente-due' in x), '')
        check('overview: the expired link is listed with Expired, its outcome and its reason', 'Expired' in row and 'Changes requested' in row and 'solo questo motivo' in row, row[:200])
        r = Ap.post(u2, {'wgp_do': 'approve', 'wgp_csrf': c2})
        check('expired: a new answer is refused and recorded nowhere', r.status_code == 404 and T.sql("SELECT COUNT(*) FROM jp_webgclientpreview_responses WHERE link_id=%s" % lid2).strip() == '1')

        # (c) the article goes to the Trash from the list
        tb = T.new_token(); T.seed(B, tb)
        lidb = T.sql("SELECT MAX(id) FROM jp_webgclientpreview_links").strip()
        T.sql("UPDATE jp_webgclientpreview_links SET label='cliente-b' WHERE id=%s" % lidb)
        ub = T.url(B, tb)
        cb = Ap.csrf_of(T.get(ub)[2])
        Ap.post(ub, {'wgp_do': 'changes', 'wgp_csrf': cb, 'wgp_comment': 'motivo di B'})
        lst = s.get(Bk.BASE + '/administrator/index.php?option=com_content&view=articles')
        s.post(Bk.BASE + '/administrator/index.php?option=com_content&view=articles', data={'task': 'articles.trash', 'cid[]': B, 'boxchecked': 1, Bk.form_token(lst.text): '1'})
        st = T.sql("SELECT state, token_hash LIKE 'dead%%' FROM jp_webgclientpreview_links WHERE id=%s" % lidb).strip().split('\t')
        check('article trashed: its link ends as trashed, hash destroyed, row kept', st == ['trashed', '1'], str(st))
        T.sql("UPDATE jp_content SET state=0 WHERE id=%d" % B)
        check('article trashed (then restored): the old link stays dead', old_token_is_dead(ub, 'Testo segreto B'))
        row = next((x for x in rows_of(overview(s)) if 'cliente-b' in x), '')
        check('overview: the link of a trashed article shows the reason and the state', 'Closed: article in the Trash' in row and 'motivo di B' in row, row[:200])

        # (d) the article is deleted for real (a copy of article A, so the real ones are never touched)
        T.sql("INSERT INTO jp_content (asset_id,title,alias,introtext,`fulltext`,state,catid,created,created_by,created_by_alias,modified,modified_by,publish_up,images,urls,attribs,version,ordering,metakey,metadesc,access,hits,metadata,featured,language,note) "
              "SELECT 0,'WGP articolo da cancellare','wgp-da-cancellare',introtext,`fulltext`,0,catid,created,created_by,created_by_alias,modified,modified_by,publish_up,images,urls,attribs,version,ordering,metakey,metadesc,access,hits,metadata,featured,language,note FROM jp_content WHERE id=%d" % A)
        tmp_id = int(T.sql("SELECT id FROM jp_content WHERE alias='wgp-da-cancellare'").strip())
        td = T.new_token(); T.seed(tmp_id, td)
        lidd = T.sql("SELECT MAX(id) FROM jp_webgclientpreview_links").strip()
        T.sql("UPDATE jp_webgclientpreview_links SET label='cliente-cancellato' WHERE id=%s" % lidd)
        ud = T.url(tmp_id, td)
        cd = Ap.csrf_of(T.get(ud)[2])
        Ap.post(ud, {'wgp_do': 'changes', 'wgp_csrf': cd, 'wgp_comment': 'motivo prima della cancellazione'})
        T.sql("UPDATE jp_webgclientpreview_links SET article_title='' WHERE id=%s" % lidd)   # as a link made before 0.2.2 and not yet backfilled would be
        lst = s.get(Bk.BASE + '/administrator/index.php?option=com_content&view=articles&filter[published]=*')
        ltok = Bk.form_token(lst.text)
        s.post(Bk.BASE + '/administrator/index.php?option=com_content&view=articles', data={'task': 'articles.trash', 'cid[]': tmp_id, 'boxchecked': 1, ltok: '1'})
        lst = s.get(Bk.BASE + '/administrator/index.php?option=com_content&view=articles&filter[published]=-2')
        s.post(Bk.BASE + '/administrator/index.php?option=com_content&view=articles', data={'task': 'articles.delete', 'cid[]': tmp_id, 'boxchecked': 1, Bk.form_token(lst.text): '1'})
        gone = T.sql("SELECT COUNT(*) FROM jp_content WHERE id=%d" % tmp_id).strip()
        st = T.sql("SELECT state, token_hash LIKE 'dead%%', article_title FROM jp_webgclientpreview_links WHERE id=%s" % lidd).strip().split('\t')
        check('the article is really deleted from the database', gone == '0', gone)
        check('article deleted: the link row stays (history), hash destroyed, and the title is kept', st[1] == '1' and st[0] == 'deleted' and st[2] in ('WGP articolo da cancellare',), str(st))
        check('article deleted: the old link is dead', old_token_is_dead(ud, 'Testo segreto A'))
        row = next((x for x in rows_of(overview(s)) if 'cliente-cancellato' in x), '')
        check('overview: the link of a deleted article shows the title, "Article deleted", the outcome and the reason', 'WGP articolo da cancellare' in row and 'Article deleted' in row and 'Closed: article deleted' in row and 'Changes requested' in row and 'motivo prima della cancellazione' in row, row[:220])
        tmp_id = None

        # ------------------------------------------------------------ filters, search, pagination
        T.sql("DELETE FROM jp_webgclientpreview_links WHERE label LIKE 'bulk-%'")
        # 30 ended rows, 25 months ago ... 1 day ago (not touched by the 24 months), dead hashes, with the three outcomes
        T.sql("INSERT INTO jp_webgclientpreview_links (article_id,token_hash,label,created,created_by,expires,approval_status,approval_at,state,ended,article_title,creator_name) "
              "SELECT 695, CONCAT('dead', SUBSTR(SHA2(CONCAT('b', seq), 256), 1, 60)), CONCAT('bulk-', seq), DATE_SUB(UTC_TIMESTAMP(), INTERVAL (seq + 10) DAY), 709, DATE_SUB(UTC_TIMESTAMP(), INTERVAL (seq + 1) DAY), "
              "ELT(1 + seq MOD 3, 'approved', 'changes', 'pending'), DATE_SUB(UTC_TIMESTAMP(), INTERVAL (seq + 2) DAY), 'revoked', DATE_SUB(UTC_TIMESTAMP(), INTERVAL (seq + 1) DAY), 'WGP bozza A', 'Amministratore prove' FROM seq_1_to_30")
        total = int(T.sql("SELECT COUNT(*) FROM jp_webgclientpreview_links").strip())
        counts = {
            '': total,
            'active': int(T.sql("SELECT COUNT(*) FROM jp_webgclientpreview_links WHERE state='active' AND expires > UTC_TIMESTAMP()").strip()),
            'approved': int(T.sql("SELECT COUNT(*) FROM jp_webgclientpreview_links WHERE approval_status='approved'").strip()),
            'changes': int(T.sql("SELECT COUNT(*) FROM jp_webgclientpreview_links WHERE approval_status='changes'").strip()),
            'pending': int(T.sql("SELECT COUNT(*) FROM jp_webgclientpreview_links WHERE state='active' AND expires > UTC_TIMESTAMP() AND approval_status='pending'").strip()),
            'closed': int(T.sql("SELECT COUNT(*) FROM jp_webgclientpreview_links WHERE NOT (state='active' AND expires > UTC_TIMESTAMP())").strip()),
        }
        for key, want in counts.items():
            html = overview(s, **{'filter[outcome]': key, 'list[limit]': 100})
            got = len(rows_of(html))
            check('filter "%s": %d rows (as the database counts)' % (key or 'all', want), got == want and want >= 0, 'got %d' % got)
        check('the filters are real (not all the same number)', len(set(counts.values())) >= 4, str(counts))
        html = overview(s, **{'filter[outcome]': 'approved', 'list[limit]': 100})
        check('filter "approved": only approved links', all('Approved' in x for x in rows_of(html)))
        html = overview(s, **{'filter[outcome]': 'closed', 'list[limit]': 100})
        check('filter "revoked or expired": no active link in it', all(('Revoked' in x or 'Expired' in x or 'Closed' in x) for x in rows_of(html)))
        # search by title (also the title of a deleted article), by note
        h1 = overview(s, **{'filter[search]': 'cancellare', 'list[limit]': 100})
        check('search by title finds the link of the deleted article, only that', len(rows_of(h1)) == 1 and 'cliente-cancellato' in rows_of(h1)[0], str(len(rows_of(h1))))
        h2 = overview(s, **{'filter[search]': 'bozza A', 'list[limit]': 100})
        check('search by title: every link of "WGP bozza A"', len(rows_of(h2)) == int(T.sql("SELECT COUNT(*) FROM jp_webgclientpreview_links WHERE article_id=695").strip()))
        h3 = overview(s, **{'filter[search]': 'cliente-b', 'list[limit]': 100})
        check('search by note', len(rows_of(h3)) == 1)
        T.sql("INSERT INTO jp_webgclientpreview_links (article_id,token_hash,label,created,created_by,expires,state,ended,article_title) VALUES "
              "(695,CONCAT('dead',REPEAT('5',60)),'noans-revoked',UTC_TIMESTAMP(),709,DATE_ADD(UTC_TIMESTAMP(),INTERVAL 5 DAY),'revoked',UTC_TIMESTAMP(),'x'),"
              "(695,CONCAT('dead',REPEAT('6',60)),'noans-expired',UTC_TIMESTAMP(),709,UTC_TIMESTAMP(),'expired',UTC_TIMESTAMP(),'x')")
        na = rows_of(overview(s, **{'filter[search]': 'noans', 'list[limit]': 100}))
        check('closed links (revoked, expired) with no answer say "No answer", not "Waiting for the customer"', len(na) == 2 and all('No answer' in x and 'Waiting for the customer' not in x for x in na), str(na)[:200])
        T.sql("DELETE FROM jp_webgclientpreview_links WHERE label LIKE 'noans-%'")
        T.sql("INSERT INTO jp_webgclientpreview_links (article_id,token_hash,label,created,created_by,expires,state,ended,article_title) VALUES "
              "(695,CONCAT('dead',REPEAT('1',60)),'wild-500',UTC_TIMESTAMP(),709,UTC_TIMESTAMP(),'revoked',UTC_TIMESTAMP(),'x'),"
              "(695,CONCAT('dead',REPEAT('2',60)),'wild-50% off',UTC_TIMESTAMP(),709,UTC_TIMESTAMP(),'revoked',UTC_TIMESTAMP(),'x'),"
              "(695,CONCAT('dead',REPEAT('3',60)),'wild_a',UTC_TIMESTAMP(),709,UTC_TIMESTAMP(),'revoked',UTC_TIMESTAMP(),'x'),"
              "(695,CONCAT('dead',REPEAT('4',60)),'wild-b',UTC_TIMESTAMP(),709,UTC_TIMESTAMP(),'revoked',UTC_TIMESTAMP(),'x')")
        w1 = rows_of(overview(s, **{'filter[search]': '50%', 'list[limit]': 100}))
        w2 = rows_of(overview(s, **{'filter[search]': 'wild_', 'list[limit]': 100}))
        check('search: % is a letter (50% finds only "wild-50% off", not "wild-500")', len(w1) == 1 and 'wild-50% off' in w1[0], str(len(w1)))
        check('search: _ is a letter ("wild_" finds only "wild_a", not "wild-b")', len(w2) == 1 and 'wild_a' in w2[0], str(len(w2)))
        T.sql("DELETE FROM jp_webgclientpreview_links WHERE label LIKE 'wild%'")
        h4 = overview(s, **{'filter[search]': 'nessun titolo cosi', 'list[limit]': 100})
        check('search with no match: a message, no table', 'No link matches the chosen filters' in h4 and not rows_of(h4))
        h5 = overview(s, **{'filter[search]': "' OR 1=1 -- ", 'list[limit]': 100})
        check('search with SQL in it: no error, no row', 'No link matches the chosen filters' in h5 and '<joomla-alert type="danger"' not in h5 and 'error in your SQL' not in h5 and 'Database' not in re.sub(r'<script.*?</script>', '', h5, flags=re.S)[-6000:], 'rows %d, no-match %s' % (len(rows_of(h5)), 'No link matches the chosen filters' in h5))
        # pagination
        p1 = overview(s, **{'list[limit]': 20})
        p2 = overview(s, **{'list[limit]': 20, 'limitstart': 20})
        check('pagination: 20 rows on the first page, the rest on the second', len(rows_of(p1)) == 20 and len(rows_of(p2)) == total - 20, '%d + %d of %d' % (len(rows_of(p1)), len(rows_of(p2)), total))
        check('pagination: the Joomla page links are there and the pages do not overlap', 'class="pagination' in p1 and 'page-link' in p1 and not (set(rows_of(p1)) & set(rows_of(p2))))
        o1 = rows_of(overview(s, **{'list[fullordering]': 'article_title ASC', 'list[limit]': 100}))
        check('ordering by title works (no error)', len(o1) == total)

        # ------------------------------------------------------------ history kept for the months of the options, cleaned by the scheduled task
        T.sql("DELETE FROM jp_webgclientpreview_links WHERE label LIKE 'bulk-%'")
        T.sql("DELETE FROM jp_webgclientpreview_responses WHERE link_id NOT IN (SELECT id FROM jp_webgclientpreview_links)")
        def ended_row(label, months, extra_answers=1):
            T.sql("INSERT INTO jp_webgclientpreview_links (article_id,token_hash,label,created,created_by,expires,approval_status,state,ended,article_title) VALUES "
                  "(695, CONCAT('dead', SUBSTR(SHA2('%s', 256), 1, 60)), '%s', DATE_SUB(UTC_TIMESTAMP(), INTERVAL %d MONTH), 709, DATE_SUB(UTC_TIMESTAMP(), INTERVAL %d MONTH), 'approved', 'expired', DATE_SUB(UTC_TIMESTAMP(), INTERVAL %d MONTH), 'x')" % (label, label, months + 1, months, months))
            lid = T.sql("SELECT id FROM jp_webgclientpreview_links WHERE label='%s'" % label).strip()
            T.sql("INSERT INTO jp_webgclientpreview_responses (link_id,article_id,status,comment,created) VALUES (%s,695,'approved','',DATE_SUB(UTC_TIMESTAMP(), INTERVAL %d MONTH))" % (lid, months))
            return lid
        l25 = ended_row('keep-25', 25); l23 = ended_row('keep-23', 23)
        task_id = None
        T.sql("INSERT INTO jp_scheduler_tasks (asset_id,title,type,execution_rules,cron_rules,state,priority,ordering,cli_exclusive,params,created,created_by,next_execution) VALUES "
              "(0,'wgptest cleanup','plg_task_webgclientpreview_cleanup','{\"rule-type\":\"interval-hours\",\"interval-hours\":\"24\",\"exec-day\":\"01\",\"exec-time\":\"00:00\"}','{\"type\":\"interval\",\"exp\":\"PT24H\"}',1,0,0,0,"
              "'{\"individual_log\":false,\"log_file\":\"\",\"notifications\":{\"success_mail\":\"0\",\"failure_mail\":\"1\",\"fatal_failure_mail\":\"1\",\"orphan_mail\":\"1\"}}',UTC_TIMESTAMP(),709,UTC_TIMESTAMP())")
        task_id = T.sql("SELECT id FROM jp_scheduler_tasks WHERE title='wgptest cleanup'").strip()
        # an active link that expires now: the task closes it
        te = T.new_token(); T.seed(A, te)
        lide = T.sql("SELECT MAX(id) FROM jp_webgclientpreview_links").strip()
        T.sql("UPDATE jp_webgclientpreview_links SET label='keep-expired-now', expires=DATE_SUB(UTC_TIMESTAMP(), INTERVAL 5 MINUTE) WHERE id=%s" % lide)
        out = Ap.cli('scheduler:run', '--id=%s' % task_id)
        left = {r.split('\t')[0] for r in T.sql("SELECT label FROM jp_webgclientpreview_links WHERE label LIKE 'keep-%'").strip().splitlines()}
        check('scheduled task, default 24 months: the link ended 25 months ago is deleted with its answer', 'keep-25' not in left and T.sql("SELECT COUNT(*) FROM jp_webgclientpreview_responses WHERE link_id=%s" % l25).strip() == '0', out.strip()[-120:])
        check('scheduled task: the link ended 23 months ago is kept with its answer', 'keep-23' in left and T.sql("SELECT COUNT(*) FROM jp_webgclientpreview_responses WHERE link_id=%s" % l23).strip() == '1')
        check('scheduled task: an expired active link is CLOSED (state expired, hash destroyed), not deleted', T.sql("SELECT state, token_hash LIKE 'dead%%' FROM jp_webgclientpreview_links WHERE id=%s" % lide).strip().split('\t') == ['expired', '1'])
        check('scheduled task: the link of the other tests (revoked a while ago) is untouched', T.sql("SELECT COUNT(*) FROM jp_webgclientpreview_links WHERE id=%s" % lid1).strip() == '1')
        # the months come from the options
        Ap.options(enabled=1, per_hour=50, extra='', history_months=1)
        l2m = ended_row('keep-2m', 2); l20d = T.sql("SELECT id FROM jp_webgclientpreview_links WHERE label='keep-23'").strip()
        T.sql("UPDATE jp_scheduler_tasks SET next_execution=UTC_TIMESTAMP(), locked=NULL WHERE id=%s" % task_id)
        Ap.cli('scheduler:run', '--id=%s' % task_id)
        left = {r.split('\t')[0] for r in T.sql("SELECT label FROM jp_webgclientpreview_links WHERE label LIKE 'keep-%'").strip().splitlines()}
        check('options: with 1 month of history the link ended 2 months ago is deleted, and the one of 23 months too', 'keep-2m' not in left and 'keep-23' not in left)
        check('options: with 1 month of history a link revoked minutes ago is kept', T.sql("SELECT COUNT(*) FROM jp_webgclientpreview_links WHERE id=%s" % lid1).strip() == '1')
        Ap.options(enabled=1, per_hour=50, extra='', history_months=24)
        # the log of the task
        log = T.sql("SELECT message FROM jp_action_logs WHERE 1=0") if False else ''
        # the overview applies the same retention when it is opened (a site without the task stays clean)
        ended_row('keep-lazy', 30)
        overview(s)
        check('the overview applies the retention too (a site without the scheduled task)', T.sql("SELECT COUNT(*) FROM jp_webgclientpreview_links WHERE label='keep-lazy'").strip() == '0')

        # ------------------------------------------------------------ texts: it-IT and en-GB, the stale claim is gone
        here = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', 'src', 'com_webgclientpreview', 'admin', 'language'))
        for lang, bad, good in (('en-GB', 'cannot be shown again', 'Copy link'), ('it-IT', 'non si puo\' rivedere', 'Copia link')):
            ini = open(os.path.join(here, lang, 'com_webgclientpreview.ini'), encoding='utf-8').read()
            line = re.search(r'^COM_WEBGCLIENTPREVIEW_NEW_LINK_HELP="(.*)"$', ini, re.M).group(1)
            check('%s: the text of the new link window no longer says it cannot be seen again, and names the button' % lang, bad not in line and good in line, line[:90])
    finally:
        T.sql("UPDATE jp_extensions SET params='%s' WHERE element='com_webgclientpreview' AND type='component'" % saved_params.replace("\\", "\\\\").replace("'", "''"))
        if task_id:
            T.sql("DELETE FROM jp_scheduler_tasks WHERE id=%s" % task_id)
        T.sql("DELETE FROM jp_content WHERE alias='wgp-da-cancellare'")
        T.sql("UPDATE jp_content SET state=0 WHERE id IN (695,696)")
        T.sql("DELETE FROM jp_webgclientpreview_links WHERE %s OR article_id NOT IN (SELECT id FROM jp_content)" % T.SC)
        T.sql("DELETE FROM jp_webgclientpreview_responses WHERE link_id NOT IN (SELECT id FROM jp_webgclientpreview_links)")
    print('\n%d/%d passed' % (sum(results), len(results)))
    sys.exit(0 if all(results) else 1)


if __name__ == '__main__':
    main()
