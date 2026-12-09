#!/usr/bin/env bash
# 소스 빌드: 작업 폴더의 소스로 U-Boot, 커널 모듈, 장치 트리, Android 이미지와 설치 키트를 만듭니다.
# 사용법: ./build.sh [작업폴더] [--jobs N]   (작업폴더를 빼면 환경 변수 CRZ_SRC를 씁니다)
set -euo pipefail
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)

usage() {
    echo "사용법: ./build.sh [작업폴더] [--jobs N]  (또는 export CRZ_SRC=작업폴더 후 ./build.sh)" >&2
    exit 2
}
work=${CRZ_SRC:-}
jobs=()
while (( $# )); do
    case $1 in
        --jobs|-j) (( $# >= 2 )) || usage; jobs=(--jobs "$2"); shift 2 ;;
        -*) usage ;;
        *) work=$1; shift ;;
    esac
done
[[ -n $work ]] || usage
exec python3 "$root/sdk/tools/crz_sdk.py" build "$work" "${jobs[@]}"
