#!/usr/bin/env bash
# 3단계: 설치 SD로 부팅한 보드의 eMMC에 Android와 부트로더를 씁니다. eMMC의 데이터는 모두 지워집니다.
# 사용법: ./3-install-emmc.sh [UART 장치, 예: /dev/ttyUSB0] [--verbose]
# 장치를 생략하면 연결된 UART 장치 목록을 보여 주고 묻습니다. 자동으로 고르지 않습니다.
set -euo pipefail
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
source "$here/tools/crz-env.sh"
crz_need_dialout "$here/$(basename -- "$0")" "$@"

for file in "$BOOT0" "$CRZ_DATA/install.scr"; do
    [[ -f $file ]] || die "$file 파일이 없습니다. 먼저 ./1-prepare-pc.sh를 실행해 주세요."
done
exec python3 "$here/tools/crz_board.py" emmc --log-dir "$CRZ_LOGS" \
    --boot0 "$BOOT0" --install-scr "$CRZ_DATA/install.scr" "$@"
