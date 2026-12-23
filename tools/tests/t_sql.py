#!/usr/bin/env python3
"""The update scripts can be run again: from the tables of an old release (scratch database) and on the live test database, twice,
without error and without touching one value of the links (hash, expiry, article, copy, label)."""
import glob, os, re, subprocess, sys
import t_frontend as T

here = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
UPD = os.path.join(here, 'src', 'com_webgclientpreview', 'admin', 'sql', 'updates', 'mysql')
results = []


def check(name, ok, info=''):
    ok = bool(ok)
    results.append(ok)
    print(('PASS ' if ok else 'FAIL ') + name + (' | ' + info if info else ''))


def mariadb(sql, db='joomla'):
    # --force: as the Joomla installer does for a statement marked CAN FAIL, go on after an error
    r = subprocess.run(['sudo', 'docker', 'exec', '-i', T.DB, 'sh', '-c', 'mariadb -uroot -p"$MARIADB_ROOT_PASSWORD" -N --force %s' % db], input=sql, capture_output=True, text=True)
    return r.returncode, (r.stdout + r.stderr)


def only_already_there(out):
    """The only errors tolerated on a second run: duplicate column (1060) and duplicate key name (1061), nothing else."""
    errs = re.findall(r'ERROR (\d+)', out)
    return all(e in ('1060', '1061') for e in errs)


def marked(sql):
    return all('/** CAN FAIL **/;' in stmt for stmt in re.split(r'(?<=;)\s*\n', sql) if stmt.strip().upper().startswith('ALTER TABLE'))


def versions():
    return sorted((os.path.basename(f)[:-4] for f in glob.glob(os.path.join(UPD, '*.sql'))), key=lambda v: [int(x) for x in v.split('.')])


def main():
    old_install = subprocess.run(['git', '-C', here, 'show', 'v0.1.4:src/com_webganteprima/admin/sql/install.mysql.utf8.sql'], capture_output=True, text=True).stdout.replace('webganteprima', 'webgclientpreview')
    check('the 0.1.4 tables are available to start from', 'token_enc' in old_install)
    mariadb('DROP DATABASE IF EXISTS wgp_sqltest; CREATE DATABASE wgp_sqltest CHARACTER SET utf8mb4')
    rc, out = mariadb(old_install.replace('#__', 'zz_'), 'wgp_sqltest')
    check('scratch database with the old tables', rc == 0, out[-120:])
    # the two tables of Joomla that 0.2.2.sql reads to fill the title of the article and the name of the creator
    mariadb("CREATE TABLE zz_content (id int unsigned PRIMARY KEY, title varchar(255)); CREATE TABLE zz_users (id int unsigned PRIMARY KEY, name varchar(400)); "
            "INSERT INTO zz_content VALUES (1,'Titolo uno'),(2,'Titolo due'); INSERT INTO zz_users VALUES (1,'Marco Prova')", 'wgp_sqltest')
    rc, out = mariadb("INSERT INTO zz_webgclientpreview_links (article_id,token_hash,token_enc,label,created,created_by,expires) VALUES "
                      "(1,REPEAT('a',64),NULL,'one',NOW(),1,NOW()+INTERVAL 5 DAY),(2,REPEAT('b',64),'QUJD','two',NOW(),1,NOW()+INTERVAL 6 DAY),(3,REPEAT('c',64),NULL,'',NOW(),1,NOW()+INTERVAL 7 DAY)", 'wgp_sqltest')
    cksum = "SELECT MD5(GROUP_CONCAT(CONCAT_WS('|',id,article_id,token_hash,IFNULL(token_enc,'-'),label,created_by,expires,uses) ORDER BY id)) FROM zz_webgclientpreview_links"
    rc, before = mariadb(cksum, 'wgp_sqltest')
    for round_ in (1, 2, 3):
        for v in versions():
            if v < '0.2.0':
                continue
            sql = open(os.path.join(UPD, v + '.sql'), encoding='utf-8').read().replace('#__', 'zz_')
            rc, out = mariadb(sql, 'wgp_sqltest')
            check('run %d of %s.sql: %s' % (round_, v, 'no error' if round_ == 1 else 'only "already there" answers, every ALTER marked CAN FAIL'), (('ERROR' not in out) if round_ == 1 else (only_already_there(out) and marked(sql))), out.strip()[-120:])
    rc, after = mariadb(cksum, 'wgp_sqltest')
    check('the links are untouched by the scripts (all values)', before == after and before.strip() != '', before.strip()[:12])
    rc, cols = mariadb("SELECT GROUP_CONCAT(COLUMN_NAME) FROM information_schema.COLUMNS WHERE TABLE_SCHEMA='wgp_sqltest' AND TABLE_NAME='zz_webgclientpreview_links'", 'wgp_sqltest')
    check('the new columns are there, once', all(c in cols for c in ('csrf_seed', 'approval_status', 'approval_comment', 'approval_at', 'state', 'ended', 'article_title', 'creator_name')) and cols.count('csrf_seed') == 1 and cols.count('article_title') == 1, cols.strip()[-120:])
    rc, ix = mariadb("SELECT COUNT(*) FROM information_schema.STATISTICS WHERE TABLE_SCHEMA='wgp_sqltest' AND TABLE_NAME='zz_webgclientpreview_links' AND INDEX_NAME='idx_state'", 'wgp_sqltest')
    check('the index idx_state is there, once per column (2 columns)', ix.strip() == '2', ix.strip())
    rc, bf = mariadb("SELECT id, state, ended IS NULL, article_title, creator_name FROM zz_webgclientpreview_links ORDER BY id", 'wgp_sqltest')
    check('0.2.2: old links are active, with the title and the creator filled where the article and the user exist (the third has no article: empty title)', [l.split('\t') for l in bf.strip().splitlines()] == [['1', 'active', '1', 'Titolo uno', 'Marco Prova'], ['2', 'active', '1', 'Titolo due', 'Marco Prova'], ['3', 'active', '1', '', 'Marco Prova']], bf.strip()[:120])
    rc, idx = mariadb("SELECT COUNT(*) FROM information_schema.STATISTICS WHERE TABLE_SCHEMA='wgp_sqltest' AND TABLE_NAME='zz_webgclientpreview_responses' AND INDEX_NAME='idx_link_id'", 'wgp_sqltest')
    check('the new index is there, once per column (2 columns)', idx.strip() == '2', idx.strip())
    rc, d = mariadb("SELECT approval_status, csrf_seed='' FROM zz_webgclientpreview_links WHERE id=1", 'wgp_sqltest')
    check('existing links start as pending with no seed yet', d.split() == ['pending', '1'], d.strip())
    mariadb('DROP DATABASE wgp_sqltest')

    # the live test database, already migrated: twice more, nothing changes
    live_before = T.sql("SELECT COUNT(*), IFNULL(MD5(GROUP_CONCAT(token_hash)),'') FROM jp_webgclientpreview_links")
    for round_ in (1, 2):
        for v in versions():
            if v < '0.2.0':
                continue
            sql = open(os.path.join(UPD, v + '.sql'), encoding='utf-8').read().replace('#__', 'jp_')
            rc, out = mariadb(sql)
            check('live database, run %d of %s.sql: only "already there" answers' % (round_, v), only_already_there(out) and marked(sql), out.strip()[-120:])
    check('live database: the links are the same', live_before == T.sql("SELECT COUNT(*), IFNULL(MD5(GROUP_CONCAT(token_hash)),'') FROM jp_webgclientpreview_links"))
    # the real thing: Joomla runs the scripts again over tables that already have everything (schema version put back to 0.1.4)
    ext = T.sql("SELECT extension_id FROM jp_extensions WHERE element='com_webgclientpreview' AND type='component'").strip()
    T.sql("UPDATE jp_schemas SET version_id='0.1.4' WHERE extension_id=%s" % ext)
    snap = "SELECT COUNT(*), IFNULL(MD5(GROUP_CONCAT(CONCAT_WS('|',id,article_id,token_hash,IFNULL(token_enc,'-'),expires,csrf_seed,approval_status) ORDER BY id)),'') FROM jp_webgclientpreview_links"
    T.sql("INSERT INTO jp_webgclientpreview_links (article_id,token_hash,label,created,created_by,expires) VALUES (695,REPEAT('f',64),'wgptest-sql',UTC_TIMESTAMP(),1,DATE_ADD(UTC_TIMESTAMP(),INTERVAL 1 DAY))")
    snap_before = T.sql(snap)
    zips = sorted(glob.glob(os.path.join(here, 'dist', 'pkg_webgclientpreview-*.zip')), key=lambda p: [int(x) for x in re.findall(r'\d+', os.path.basename(p))])
    subprocess.run(['sudo', 'docker', 'cp', zips[-1], 'joomla-prove-j6-1:/tmp/sqlrerun.zip'])
    subprocess.run(['sudo', 'docker', 'exec', 'joomla-prove-j6-1', 'chown', 'www-data', '/tmp/sqlrerun.zip'])
    r = subprocess.run(['sudo', 'docker', 'exec', '-u', 'www-data', 'joomla-prove-j6-1', 'php', 'cli/joomla.php', 'extension:install', '--path=/tmp/sqlrerun.zip'], capture_output=True, text=True)
    check('Joomla reruns 0.2.0.sql, 0.2.1.sql and 0.2.2.sql over tables that already have everything: installed without error', 'successfully' in r.stdout, (r.stdout + r.stderr).strip()[-100:])
    check('...the schema version is the newest update file again', T.sql("SELECT version_id FROM jp_schemas WHERE extension_id=%s" % ext).strip() == versions()[-1])
    check('...and not one value of the links changed', snap_before == T.sql(snap))
    T.sql("DELETE FROM jp_webgclientpreview_links WHERE label='wgptest-sql'")

    # a piece of the schema taken away by hand (as if a CAN FAIL statement had failed for a reason other than "already there"):
    # the installation puts it back (postflight of the package), and reports an error only if it cannot
    T.sql("INSERT INTO jp_webgclientpreview_links (article_id,token_hash,label,created,created_by,expires,approval_status) VALUES (695,REPEAT('e',64),'wgptest-sql',UTC_TIMESTAMP(),1,DATE_ADD(UTC_TIMESTAMP(),INTERVAL 1 DAY),'approved')")
    T.sql("ALTER TABLE jp_webgclientpreview_links DROP COLUMN csrf_seed")
    T.sql("ALTER TABLE jp_webgclientpreview_links DROP COLUMN approval_comment")
    T.sql("ALTER TABLE jp_webgclientpreview_responses DROP INDEX idx_link_id")
    T.sql("ALTER TABLE jp_webgclientpreview_links DROP INDEX idx_state")
    T.sql("ALTER TABLE jp_webgclientpreview_links DROP COLUMN article_title")
    gone = T.sql("SELECT COUNT(*) FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='jp_webgclientpreview_links' AND COLUMN_NAME IN ('csrf_seed','approval_comment')").strip()
    check('two columns and one index removed by hand', gone == '0')
    r = subprocess.run(['sudo', 'docker', 'exec', '-u', 'www-data', 'joomla-prove-j6-1', 'php', 'cli/joomla.php', 'extension:install', '--path=/tmp/sqlrerun.zip'], capture_output=True, text=True)
    back = T.sql("SELECT COUNT(*) FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='jp_webgclientpreview_links' AND COLUMN_NAME IN ('csrf_seed','approval_comment')").strip()
    idx = T.sql("SELECT COUNT(*) FROM information_schema.STATISTICS WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='jp_webgclientpreview_responses' AND INDEX_NAME='idx_link_id'").strip()
    check('the installation puts the columns and the index back', 'successfully' in r.stdout and back == '2' and idx == '2', 'columns %s, index rows %s, %s' % (back, idx, (r.stdout + r.stderr).strip()[-60:]))
    check('...also idx_state and article_title (filled again from the article)', T.sql("SELECT COUNT(*) FROM information_schema.STATISTICS WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='jp_webgclientpreview_links' AND INDEX_NAME='idx_state'").strip() == '2' and T.sql("SELECT article_title FROM jp_webgclientpreview_links WHERE label='wgptest-sql'").strip() == 'WGP bozza A')
    check('...and the data of the link is still there', T.sql("SELECT approval_status FROM jp_webgclientpreview_links WHERE label='wgptest-sql'").strip() == 'approved')
    # when it cannot be put back the installation says so: take the ALTER privilege from the user of the site for a moment
    user = subprocess.run(['sudo', 'docker', 'exec', T.DB, 'sh', '-c', 'echo $MARIADB_USER'], capture_output=True, text=True).stdout.strip()
    grants = T.sql("SHOW GRANTS FOR '%s'@'%%'" % user)
    if user and 'ALL PRIVILEGES' in grants:
        try:
            T.sql("REVOKE ALTER ON joomla.* FROM '%s'@'%%'" % user)
            T.sql("ALTER TABLE jp_webgclientpreview_links DROP COLUMN approval_at")
            r = subprocess.run(['sudo', 'docker', 'exec', '-u', 'www-data', 'joomla-prove-j6-1', 'php', 'cli/joomla.php', 'extension:install', '--path=/tmp/sqlrerun.zip'], capture_output=True, text=True)
            out = r.stdout + r.stderr
            check('a piece that cannot be put back: the installation shows an error naming the piece', 'could not be added' in out and 'approval_at' in out, out.strip()[-120:])
        finally:
            T.sql("GRANT ALTER ON joomla.* TO '%s'@'%%'" % user)
        r = subprocess.run(['sudo', 'docker', 'exec', '-u', 'www-data', 'joomla-prove-j6-1', 'php', 'cli/joomla.php', 'extension:install', '--path=/tmp/sqlrerun.zip'], capture_output=True, text=True)
        have = T.sql("SELECT COUNT(*) FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='jp_webgclientpreview_links' AND COLUMN_NAME='approval_at'").strip()
        check('with the privilege back the installation repairs it', 'successfully' in r.stdout and have == '1', (r.stdout + r.stderr).strip()[-80:])
    else:
        check('(skipped) the user of the test site does not have ALL PRIVILEGES', True)
    T.sql("DELETE FROM jp_webgclientpreview_links WHERE label='wgptest-sql'")
    print('\n%d/%d passed' % (sum(results), len(results)))
    sys.exit(0 if all(results) else 1)


main()
