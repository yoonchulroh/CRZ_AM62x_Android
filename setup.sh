#!/usr/bin/env bash
# 소스 빌드 준비: TI SDK 11.00.01 파일을 작업 폴더에 풀고 CRZ 패치를 적용합니다.
# 사용법: ./setup.sh [작업폴더] [--downloads 내려받은파일폴더]
# 인자를 빼면 환경 변수 CRZ_SRC, CRZ_DOWNLOADS를 씁니다 (CRZ_DOWNLOADS가 없으면 ~/Downloads).
# 다시 실행하면 이미 만든 폴더(직접 고친 소스 포함)는 그대로 둡니다.
set -euo pipefail
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)

usage() {
    echo "사용법: ./setup.sh [작업폴더] [--downloads 내려받은파일폴더]" >&2
    echo "        또는 export CRZ_SRC=작업폴더 CRZ_DOWNLOADS=내려받은파일폴더 후 ./setup.sh" >&2
    exit 2
}
work=${CRZ_SRC:-}
downloads=${CRZ_DOWNLOADS:-$(xdg-user-dir DOWNLOAD 2>/dev/null || echo "$HOME/Downloads")}
while (( $# )); do
    case $1 in
        --downloads) (( $# >= 2 )) || usage; downloads=$2; shift 2 ;;
        -*) usage ;;
        *) work=$1; shift ;;
    esac
done
[[ -n $work ]] || usage

. /etc/os-release
if [[ $ID != ubuntu || $VERSION_ID != 22.04 || $(uname -m) != x86_64 ]]; then
    echo "[CRZ] 오류: x86-64 Ubuntu 22.04에서 실행해 주세요." >&2
    exit 1
fi

# U-Boot, the kernel modules and the image tools need these.
PACKAGES=(build-essential bc bison flex libssl-dev libgnutls28-dev uuid-dev python3-dev python3-setuptools
    python3-pyelftools python3-yaml python3-jsonschema yamllint swig gcc-arm-linux-gnueabihf
    gcc-aarch64-linux-gnu dwarves libelf-dev libdw-dev lz4 secilc e2fsprogs openssl libfec-dev cpio)
missing=()
for package in "${PACKAGES[@]}"; do
    dpkg-query -W -f='${Status}' "$package" 2>/dev/null | grep -q 'ok installed' || missing+=("$package")
done
if (( ${#missing[@]} )); then
    echo "[CRZ] 빌드에 필요한 Ubuntu 패키지를 설치합니다."
    apt=(sudo apt-get -o DPkg::Lock::Timeout=600)
    "${apt[@]}" update
    "${apt[@]}" install -y "${missing[@]}"
fi
exec python3 "$root/sdk/tools/crz_sdk.py" setup "$work" --downloads "$downloads"
