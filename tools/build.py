#!/usr/bin/env python3
"""
Build the WebG Client Preview package from src/.

  python3 tools/build.py            -> dist/pkg_webgclientpreview-<version>.zip (+ prints the sha256)
  python3 tools/build.py --xml      -> also rewrites updates.xml and updates-pkg.xml (version, download URL, sha256)

The children are zipped into src/pkg_webgclientpreview/packages/ (git-ignored) and wrapped by the package.
The version is read from src/pkg_webgclientpreview/pkg_webgclientpreview.xml; every manifest must carry the same
version and the same creationDate or the build stops. Zips are reproducible (fixed timestamps).
"""
import hashlib
import json
import os
import re
import sys
import zipfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SRC = os.path.join(ROOT, "src")
CHILDREN = {
    "com_webgclientpreview": "com_webgclientpreview.xml",
    "plg_system_webgclientpreview": "webgclientpreview.xml",
    "plg_pagecache_webgclientpreview": "webgclientpreview.xml",
    "plg_task_webgclientpreview": "webgclientpreview.xml",
}
FIXED_TIME = (2026, 12, 22, 0, 0, 0)


def zip_dir(src_dir, dest_zip):
    entries = []
    for base, dirs, files in os.walk(src_dir):
        dirs.sort()
        for f in sorted(files):
            full = os.path.join(base, f)
            entries.append((os.path.relpath(full, src_dir).replace(os.sep, "/"), full))
    with zipfile.ZipFile(dest_zip, "w", zipfile.ZIP_DEFLATED) as z:
        for rel, full in entries:
            info = zipfile.ZipInfo(rel, FIXED_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            with open(full, "rb") as fh:
                z.writestr(info, fh.read())


def tag(path, name):
    return re.search(r"<%s>([^<]+)</%s>" % (name, name), open(path, encoding="utf-8").read()).group(1).strip()


def main():
    pkg_dir = os.path.join(SRC, "pkg_webgclientpreview")
    pkg_xml = os.path.join(pkg_dir, "pkg_webgclientpreview.xml")
    version, date = tag(pkg_xml, "version"), tag(pkg_xml, "creationDate")

    wrong = {}
    for child, manifest in CHILDREN.items():
        p = os.path.join(SRC, child, manifest)
        if (tag(p, "version"), tag(p, "creationDate")) != (version, date):
            wrong[child] = (tag(p, "version"), tag(p, "creationDate"))
    asset = json.load(open(os.path.join(SRC, "com_webgclientpreview", "media", "joomla.asset.json"), encoding="utf-8")).get("version")
    if asset != version:
        wrong["joomla.asset.json"] = asset
    if not re.search(r"^## %s, %s" % (re.escape(version), re.escape(".".join(reversed(date.split("-"))).replace(".", "-"))), open(os.path.join(ROOT, "CHANGELOG.md"), encoding="utf-8").read(), re.M):
        wrong["CHANGELOG.md"] = "no heading '## %s, <dd-mm-yyyy>'" % version
    if wrong:
        sys.exit("version/date mismatch (package %s %s): %s" % (version, date, wrong))

    # language gate: same keys in en-GB and it-IT, every key used exists, no visible text written by hand
    import subprocess
    r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "lang_check.py"), "--quiet"], capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit("language check failed:\n" + r.stdout + r.stderr)

    packages = os.path.join(pkg_dir, "packages")
    os.makedirs(packages, exist_ok=True)
    # only the children of this version: a zip left by an older build (another name) must never end up in the package
    for stale in os.listdir(packages):
        os.remove(os.path.join(packages, stale))
    for child in CHILDREN:
        zip_dir(os.path.join(SRC, child), os.path.join(packages, child + ".zip"))

    os.makedirs(os.path.join(ROOT, "dist"), exist_ok=True)
    out = os.path.join(ROOT, "dist", "pkg_webgclientpreview-%s.zip" % version)
    zip_dir(pkg_dir, out)
    sha = hashlib.sha256(open(out, "rb").read()).hexdigest()
    print("package %s\nfile    %s\nsha256  %s" % (version, out, sha))
    # The sha256 also in a file of its own, so a release candidate can be published on a branch without touching updates-pkg.xml.
    with open(out + ".sha256", "w", encoding="utf-8", newline="\n") as fh:
        fh.write("%s  %s\n" % (sha, os.path.basename(out)))

    if "--xml" in sys.argv:
        # Two channels, same zip: updates.xml is the channel of pkg_webgclientpreview; updates-pkg.xml stays for the sites that still
        # have the old element pkg_webganteprima (0.2.2 and earlier): it offers them the same package, which migrates the old install.
        for name in ("updates.xml", "updates-pkg.xml"):
            p = os.path.join(ROOT, name)
            x = open(p, encoding="utf-8").read()
            x = re.sub(r"<version>[^<]+</version>", "<version>%s</version>" % version, x, count=1)
            x = re.sub(r"dist/pkg_webg[a-z]+-[0-9.]+\.zip", "dist/pkg_webgclientpreview-%s.zip" % version, x)
            x = re.sub(r"<sha256>[^<]+</sha256>", "<sha256>%s</sha256>" % sha, x)
            open(p, "w", encoding="utf-8", newline="\n").write(x)
            print("%s updated" % name)

if __name__ == "__main__":
    main()
