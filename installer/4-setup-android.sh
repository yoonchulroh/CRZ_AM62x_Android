#!/usr/bin/env bash
# 4단계: eMMC로 처음 부팅한 Android를 확인하고 10.1인치 LCD에 맞게 화면을 설정합니다.
# 사용법: ./4-setup-android.sh [UART 장치, 예: /dev/ttyUSB0] [--verbose]
# 장치를 생략하면 연결된 UART 장치 목록을 보여 주고 묻습니다. 자동으로 고르지 않습니다.
set -euo pipefail
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
source "$here/tools/crz-env.sh"
crz_need_dialout "$here/$(basename -- "$0")" "$@"

exec python3 "$here/tools/crz_board.py" android --log-dir "$CRZ_LOGS" "$@"
