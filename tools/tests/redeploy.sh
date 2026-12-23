#!/usr/bin/env bash
# Build and (re)install the package on the Joomla 6 test site, as www-data (see KB procedure joomla-prove-estensioni).
set -euo pipefail
C=${C:-joomla-prove-j6-1}
here="$(cd "$(dirname "$0")/../.." && pwd)"
python3 "$here/tools/build.py" >/dev/null
Z=$(ls -t "$here"/dist/pkg_webgclientpreview-*.zip | head -1)
sudo docker cp "$Z" "$C:/tmp/pkg.zip"
sudo docker exec "$C" chown www-data /tmp/pkg.zip
sudo docker exec -u www-data "$C" php cli/joomla.php extension:install --path=/tmp/pkg.zip 2>&1 | grep -E "OK|ERROR|rror" || true
