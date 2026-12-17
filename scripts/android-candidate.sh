#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
test -f public-build/index.html
test -f public-build/INTEGRITY.json
test -d "${ANDROID_HOME:?Android SDK missing}/platforms/android-35"
test -x "$ANDROID_HOME/build-tools/35.0.0/apksigner"
rm -rf .android-build
mkdir .android-build
cp -R public-build .android-build/www
cp android-candidate/package.json android-candidate/capacitor.config.json .android-build/
cd .android-build
npm install --no-audit --no-fund
./node_modules/.bin/cap add android
python3 - <<'PY'
from pathlib import Path
import xml.etree.ElementTree as ET
p = Path("android/app/src/main/AndroidManifest.xml")
ns = "http://schemas.android.com/apk/res/android"
ET.register_namespace("android", ns)
tree = ET.parse(p)
root = tree.getroot()
key = "{"+ns+"}name"
existing = {e.attrib.get(key) for e in root.findall("uses-permission")}
for perm in ["android.permission.CAMERA", "android.permission.RECORD_AUDIO", "android.permission.INTERNET"]:
    if perm not in existing:
        ET.SubElement(root, "uses-permission", {key: perm})
app = root.find("application")
assert app is not None
app.set("{"+ns+"}usesCleartextTraffic", "false")
app.set("{"+ns+"}allowBackup", "false")
tree.write(p, encoding="utf-8", xml_declaration=True)
PY
./node_modules/.bin/cap sync android
