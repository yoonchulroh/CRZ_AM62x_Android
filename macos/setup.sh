#!/usr/bin/env bash
set -euo pipefail

root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)

if [[ ${1:-} == --help || ${1:-} == -h ]]; then
    echo "사용법: ./setup.sh  (Ubuntu 22.04 의존성과 고정 도구 설치)"
    exit 0
fi
if (( $# )); then
    echo "사용법: ./setup.sh" >&2
    exit 2
fi
if [[ ! -r /etc/os-release ]]; then
    echo "Ubuntu 22.04에서 실행하세요." >&2
    exit 1
fi
. /etc/os-release
if [[ $ID != ubuntu || $VERSION_ID != 22.04 ]]; then
    echo "Ubuntu 22.04에서 실행하세요." >&2
    exit 1
fi
workspace=$(realpath -m -- "${CRZ_WORKSPACE:-${root}-work}")
tools="$workspace/tools"
if [[ $workspace == "$root" || $workspace == "$root/"* || $root == "$workspace/"* ]]; then
    echo "작업 폴더는 저장소 밖의 별도 경로여야 합니다." >&2
    exit 1
fi

apt=(apt-get)
if (( EUID != 0 )); then apt=(sudo apt-get); fi
"${apt[@]}" update
"${apt[@]}" install -y git ca-certificates curl python3 lz4 xz-utils build-essential bison flex pkg-config \
    e2fsprogs openssl secilc libfec-dev libssl-dev adb fastboot picocom
mkdir -p -- "$tools"
stage=$(mktemp -d "$tools/.setup.XXXXXXXX")
trap 'rm -rf -- "$stage"' EXIT

fetch() {
    local url=$1 destination=$2 hash=$3
    curl --fail --silent --show-error --location --connect-timeout 15 --max-time 90 --retry 3 --output "$destination" "$url"
    printf '%s  %s\n' "$hash" "$destination" | sha256sum --check --status
}

fetch https://www.kernel.org/pub/software/utils/dtc/dtc-1.7.2.tar.xz "$stage/dtc.tar.xz" \
    92d8ca769805ae1f176204230438fe52808f4e1c7944053c9eec0e649b237539
tar -xf "$stage/dtc.tar.xz" -C "$stage"
make -j2 -C "$stage/dtc-1.7.2" NO_PYTHON=1 NO_YAML=1 dtc
install -m 0755 "$stage/dtc-1.7.2/dtc" "$stage/dtc"
"$stage/dtc" --version

avb=https://android.googlesource.com/platform/external/avb/+/refs/tags/android-16.0.0_r2
aosp_asset() {
    local source=$1 destination=$2 hash=$3
    curl --fail --silent --show-error --location --connect-timeout 15 --max-time 90 --retry 3 "$avb/$source?format=TEXT" |
        base64 --decode > "$destination"
    printf '%s  %s\n' "$hash" "$destination" | sha256sum --check --status
}

aosp_asset avbtool.py "$stage/avbtool.py" e5a664a38db623da00f080219bc0ee60a640a9dc4a872803616fae4938ac749b
aosp_asset test/data/testkey_rsa4096.pem "$stage/avb-testkey-rsa4096.pem" \
    6a224754880a57ab9cbd308267cd157d94cf05a1c8cb851aec4090e045d24121
cc -std=c11 -O2 -Wall -Wextra -Werror "$root/scripts/fec.c" -lfec -lcrypto -o "$stage/fec"
for file in dtc avbtool.py avb-testkey-rsa4096.pem fec; do
    mv -f -- "$stage/$file" "$tools/$file"
done
printf '설치 완료. 작업 폴더 %s\n' "$workspace"
