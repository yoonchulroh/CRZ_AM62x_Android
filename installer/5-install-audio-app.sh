#!/usr/bin/env bash
# 5단계(선택): 설치 SD에서 오디오 이벤트 앱, YAMNet 모델과 MQTT 브로커를 설치하고 브로커를 실행합니다.
# 보드를 다시 켠 뒤 브로커를 다시 실행할 때도 이 스크립트를 실행합니다. 끝난 작업은 건너뜁니다.
# 사용법: ./5-install-audio-app.sh [UART 장치, 예: /dev/ttyUSB0] [--verbose]
# 장치를 생략하면 연결된 UART 장치 목록을 보여 주고 묻습니다. 자동으로 고르지 않습니다.
set -euo pipefail
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
source "$here/tools/crz-env.sh"
crz_need_dialout "$here/$(basename -- "$0")" "$@"

for file in "${APP_FILES[@]}" "${MQTT_FILES[@]}"; do
    [[ -f $file ]] || die "$file 파일이 없습니다. 먼저 ./1-prepare-pc.sh를 실행해 주세요."
done
exec python3 "$here/tools/crz_board.py" app --log-dir "$CRZ_LOGS" \
    --apk "${APP_FILES[0]}" --yamnet "${APP_FILES[2]}" --class-map "${APP_FILES[3]}" \
    --wav "${APP_FILES[4]}" --broker "${MQTT_FILES[0]}" --broker-ini "${MQTT_FILES[1]}" "$@"
