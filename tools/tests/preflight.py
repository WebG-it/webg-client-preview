#!/usr/bin/env python3
"""Before a round of tests: what is installed on the test site, and is it what the round expects?
Several sessions once shared this site and one of them reinstalled another version in the middle of a round of the others.
Usage: preflight.py [expected package version]   (exit 1 when it differs, or when the schema is not the newest update file)."""
import glob, os, re, sys
import t_frontend as T

here = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
ver = T.sql("SELECT JSON_UNQUOTE(JSON_EXTRACT(manifest_cache,'$.version')) FROM jp_extensions WHERE element='pkg_webgclientpreview' AND type='package'").strip()
com = T.sql("SELECT JSON_UNQUOTE(JSON_EXTRACT(manifest_cache,'$.version')) FROM jp_extensions WHERE element='com_webgclientpreview' AND type='component'").strip()
schema = T.sql("SELECT version_id FROM jp_schemas WHERE extension_id=(SELECT extension_id FROM jp_extensions WHERE element='com_webgclientpreview' AND type='component')").strip()
newest = sorted((os.path.basename(f)[:-4] for f in glob.glob(os.path.join(here, 'src', 'com_webgclientpreview', 'admin', 'sql', 'updates', 'mysql', '*.sql'))), key=lambda v: [int(x) for x in v.split('.')])[-1]
want = sys.argv[1] if len(sys.argv) > 1 else re.search(r'<version>([^<]+)</version>', open(os.path.join(here, 'src', 'pkg_webgclientpreview', 'pkg_webgclientpreview.xml')).read()).group(1)
sodium = os.popen("sudo docker exec joomla-prove-j6-1 php -r 'echo extension_loaded(\"sodium\") ? \"native\" : \"no native sodium\";'").read()
print('installed: package %s, component %s, schema %s (newest update file %s); expected %s; sodium: %s' % (ver, com, schema, newest, want, sodium))
sys.exit(0 if (ver == want and com == want and schema == newest) else 1)
