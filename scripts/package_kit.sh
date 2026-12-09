#!/usr/bin/env bash
# Build packages/CRZ-AM625-Android16-install-kit.zip.
# Porting files come from the v4 kit ZIP, the MQTT broker from the MQTT ZIP,
# and the install scripts and guide from installer/ and docs/install-guide.md.
set -euo pipefail

root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
packages=$root/packages
base_zip=CRZ-AM625-ARM64-source-kit.zip
base_dir=CRZ-AM625-Android16-install-kit-v4
mqtt_zip=CRZ-AM625-MQTT.zip
mqtt_sha=e3f68f1867f90995197855bc1e088ff8de05c85713d8f410ab5288568a2244fb
out_zip=CRZ-AM625-Android16-install-kit.zip
name=CRZ-AM625-Android16-install-kit

work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT

(cd "$packages" && sha256sum -c --quiet "$base_zip.sha256")
printf '%s  %s\n' "$mqtt_sha" "$packages/$mqtt_zip" | sha256sum -c --quiet -
unzip -q "$packages/$base_zip" -d "$work/base"
unzip -q "$packages/$mqtt_zip" -d "$work/mqtt"
(cd "$work/mqtt/CRZ-AM625-MQTT" && sha256sum -c --quiet SHA256SUMS)

base=$work/base/$base_dir
kit=$work/out/$name
mkdir -p "$kit/tools" "$kit/app/mqtt"
cp -a "$base/source-porting" "$base/app" "$base/verification" "$kit/"
cp -a "$base/tools/build_crz_super.py" "$base/tools/prepare-sd-emmc.py" "$kit/tools/"
cp -a "$root/installer/"{1-prepare-pc.sh,2-make-sd.sh,3-install-emmc.sh,4-setup-android.sh,5-install-audio-app.sh,README.md} "$kit/"
cp -a "$root/installer/tools/"{crz-env.sh,crz_board.py} "$kit/tools/"
cp -a "$root/docs/install-guide.md" "$kit/"
cp -a "$work/mqtt/CRZ-AM625-MQTT/"{aer-broker,broker.ini} "$kit/app/mqtt/"
(cd "$kit" && find . -type f ! -name SHA256SUMS -printf '%P\n' | LC_ALL=C sort |
    xargs -d '\n' sha256sum > SHA256SUMS)

# Deterministic ZIP: sorted entries, fixed timestamps, 0755 for executables and 0644 otherwise.
python3 - "$work/out" "$packages/$out_zip.tmp" <<'PY'
import os
import sys
import zipfile

top, dest = sys.argv[1:]
files = sorted(
    os.path.join(folder, name)
    for folder, _, names in os.walk(top)
    for name in names
)
with zipfile.ZipFile(dest, "w") as archive:
    for path in files:
        info = zipfile.ZipInfo(os.path.relpath(path, top), date_time=(2026, 12, 9, 0, 0, 0))
        mode = 0o755 if os.stat(path).st_mode & 0o111 else 0o644
        info.external_attr = (0o100000 | mode) << 16
        info.compress_type = zipfile.ZIP_DEFLATED
        with open(path, "rb") as stream:
            archive.writestr(info, stream.read(), compresslevel=9)
PY
mv -- "$packages/$out_zip.tmp" "$packages/$out_zip"
(cd "$packages" && sha256sum "$out_zip" > "$out_zip.sha256")
cat "$packages/$out_zip.sha256"
