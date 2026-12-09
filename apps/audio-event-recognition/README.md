# CRZ AM625 · Android 16 오디오 이벤트 인식

1280×800 가로 LCD용 Kotlin 앱이다. USB 마이크의 파형을 YAMNet으로 분석하고, 관심 소리의 이벤트를 화면과 외부 MQTT 구독자에 전달한다. 모델과 마이크 없이도 화면을 시연할 수 있다.

## 빠른 설치

새 보드에 Android와 앱을 처음 설치할 때는 [설치 안내서](../../docs/install-guide.md)의 스크립트를 사용합니다. 아래 방법은 개발 중 Android 16이 이미 부팅된 CRZ AM625에 앱만 다시 넣을 때 씁니다. 다운로드한 APK로 바로 설치하거나 아래의 Gradle 명령으로 다시 빌드할 수 있습니다. APK 검증은 이 디렉터리에서 `shasum -a 256 -c dist/SHA256SUMS`를 실행하세요.

### USB 또는 네트워크 ADB로 설치

보드가 `adb devices -l`에서 `device`로 표시되면 실행합니다. 여러 기기가 연결되어 있으면 `--serial 보드_시리얼`을 추가하세요.

```sh
python3 tools/install_board.py --adb
```

실제 녹음과 WAV 추론까지 준비하려면 같은 명령에 `--model-dir`을 지정합니다. [원본 모델 준비](#원본-모델과-클래스-맵)

```sh
MODEL_DIR="/path/to/CRZ_AM62x_Linux/overlay/audio-event-recognition/model"
python3 tools/install_board.py --adb --model-dir "$MODEL_DIR"
```

### ADB 케이블 없이 UART와 이더넷으로 설치

CRZ Android userdebug 이미지의 UART 콘솔, Mac의 GNU Screen·Python 3, 같은 LAN의 IPv4 연결이 필요합니다. 보드에서 `su 0`, `nc`, `sha256sum`, `run-as`를 쓸 수 있어야 합니다. 실물 검증에서는 이 경로로 APK와 원본 모델을 전달했습니다.

1. UART를 `screen /dev/cu.usbserial-장치명 115200`으로 열고 Android의 `console:/ $` 프롬프트까지 부팅합니다. 설치 중에는 이 콘솔에 다른 명령을 입력하지 마세요.
2. 보드의 UART 콘솔에서 `ip -4 addr show eth0`를 실행해 보드 IPv4를 확인합니다. Mac에서 `route -n get 보드_IPv4`로 인터페이스를 확인하고, 예를 들어 해당 인터페이스가 en0이면 `ipconfig getifaddr en0`으로 Mac IPv4를 확인합니다.
3. Mac의 다른 터미널에서 `screen -ls`에 표시된 전체 세션 이름과 양쪽 IPv4를 지정합니다.

```sh
python3 tools/install_board.py \
  --screen-session '세션_ID' --host-ip 'Mac_IPv4' --board-ip '보드_IPv4' \
  --model-dir "$MODEL_DIR"
```

모델이 없는 화면 시연에는 `--model-dir` 옵션을 생략합니다. 설치기가 Mac의 지정 IPv4에 임시 TCP 수신 소켓을 열면 보드가 접속합니다. APK는 보드에서 SHA-256 검증 뒤 패키지 관리자로 설치하고, 원본 파일과 선택한 `--config`는 앱 전용 폴더에 놓습니다. 설치 후 화면에서 **시뮬레이션 → 예시 이벤트** 또는 **USB 녹음 시작**을 선택합니다. 마이크 권한은 보드에서 허용합니다.

## 빌드 및 설치

JDK 17, Android SDK 플랫폼 36과 Platform Tools, Build Tools 35.0.0 이상을 사용한다. 프로젝트는 AGP 8.12.3, Kotlin 2.0.21, Gradle Wrapper 8.13, LiteRT 1.4.1을 고정한다. `compileSdk`와 `targetSdk`는 36이며 APK ABI는 `arm64-v8a`다. [AGP 호환성](https://developer.android.com/build/releases/agp-8-12-0-release-notes) · [LiteRT Android](https://developers.google.com/edge/litert/android/development)

```sh
# 저장소 루트라면 먼저 cd apps/audio-event-recognition
export JAVA_HOME=$(/usr/libexec/java_home -v 17 -a arm64)  # Apple Silicon Mac
export ANDROID_HOME="$HOME/Library/Android/sdk"
./gradlew :app:assembleDebug :app:testDebugUnitTest :app:lintDebug

adb devices -l
adb -s <BOARD_SERIAL> install -r app/build/outputs/apk/debug/app-debug.apk
adb -s <BOARD_SERIAL> shell am start -n kr.crz.audio/.MainActivity
```

제공 APK는 [dist/crz-audio-event-debug.apk](dist/crz-audio-event-debug.apk)에 있다. 이미 빌드한 APK를 설치할 때는 위 설치 명령에서 이 경로를 지정한다.

보드가 여러 대 연결돼 있으면 명령마다 `-s <BOARD_SERIAL>`을 지정한다. Android Studio에서 이 디렉터리를 열고 동일한 JDK·SDK를 선택해도 된다. 설치 후 **시뮬레이션 → 예시 이벤트**를 누르면 경고가 열린다. 경고를 터치하면 최근 이벤트가 남은 평상시 화면으로 돌아간다. 기본 자동 해제 시간은 60초다.

**USB 녹음 시작**은 화면이 보일 때 사용하며 최초에는 마이크 권한을 허용한다. 알림을 허용하면 알림 창에 실행 알림과 **정지** 버튼이 표시된다. 앱의 **정지** 버튼으로도 종료할 수 있다. 마이크 서비스는 `FOREGROUND_SERVICE`, `FOREGROUND_SERVICE_MICROPHONE`, 런타임 `RECORD_AUDIO`와 `microphone` 타입을 사용한다. 녹음 세션과 알림은 Activity 밖에서 유지되며 프로세스가 종료되면 사용자가 다시 시작한다. [포그라운드 서비스 유형](https://developer.android.com/develop/background-work/services/fgs/service-types#microphone) · [백그라운드 시작 제한](https://developer.android.com/develop/background-work/services/fgs/restrictions-bg-start)

## 원본 모델과 클래스 맵

로컬 Linux 체크아웃의 `fdf119554cb6485c70a18982274c2a107b8566a4` 커밋에서 `overlay/audio-event-recognition/model/`을 확인했다. Kaggle에서 찾았다는 설명은 출처 단서로 기록했다. 기본 float 파일에는 변환 정보와 최소 런타임 메타데이터가 있고, 구체적인 Kaggle 항목이나 가중치 라이선스는 확인되지 않았다. 양자화 모델의 내장 메타데이터는 저자를 TensorFlow, 라이선스를 Apache License 2.0으로 표시한다. 별도 CSV와 기본 모델의 배포 조건은 확인되지 않아 세 파일을 APK와 프로젝트에 번들하지 않았다. [윤철님 Linux 저장소 커밋](https://github.com/yoonchulroh/CRZ_AM62x_Linux/tree/fdf119554cb6485c70a18982274c2a107b8566a4/overlay/audio-event-recognition)

| 파일 | SHA-256 |
|---|---|
| `YAMNet.tflite` | `141fba1cdaae842c816f28edc4937e8b4f0af4c8df21862ccc6b52dc567993c3` |
| `YAMNet_Quantized.tflite` | `10c95ea3eb9a7bb4cb8bddf6feb023250381008177ac162ce169694d05c317de` |
| `yamnet_class_map.csv` | `cdf24d193e196d9e95912a2667051ae203e92a2ba09449218ccb40ef787c6df2` |

두 원본 모델의 입력은 16 kHz 모노 파형이고 입력 정규화 범위는 ±1이다. 스펙트럼 등 특징 계산은 모델 그래프에 포함된다.

| 모델 | 입력 | 출력 |
|---|---|---|
| 기본 float | `waveform`, FLOAT32, 초기 `[1]`, shape signature `[-1]`을 `[15600]`으로 지정 | `Identity` FLOAT32 점수 `[patches,521]`, `Identity_1` 임베딩 `[*,1024]`, `Identity_2` 스펙트럼 `[*,64]` |
| 양자화 | `waveform_binary`, FLOAT32 `[15600]` 고정 | `tower0/network/layer32/final_output`, FLOAT32 `[1,521]` |

Android는 521개 클래스별 patch 평균을 사용한다. 클래스 순서는 CSV의 `index` 0–520이며 `mid`와 `display_name` 순서를 바꾸면 안 된다. 양자화 모델에 내장된 `yamnet_label_list.txt`와 CSV의 521개 이름 및 순서가 일치했다. 관심 클래스의 화면·알림 이름은 INI의 이름을 사용한다. 모델·CSV의 SHA-256과 텐서 계약을 검사하며 누락·불일치는 화면과 `CrzAudio` 로그에 표시한다.

## 파일 주입 및 설정

기본 `app/src/main/assets/config.ini`는 첨부 파일과 바이트 단위로 동일하다. 앱 전용 `files/config.ini`가 있으면 초기 실행 시 그 파일을 사용한다. 변경 후 앱 프로세스를 재시작한다. `model_path`, `class_map_path`는 마지막 경로 성분을 가져와 **앱 전용 files → APK assets** 순으로 찾는다. Linux 기본 파일명 `yamnet.tflite`는 체크아웃의 `YAMNet.tflite`로 매핑한다. 양자화 모델의 WAV 검증에서는 호스트 기준과 일부 점수가 달랐다. 프로젝트 기본값은 float 모델이다. 양자화 모델을 선택하려면 사용할 파일을 주입하고 `model_path = /opt/audio-event/YAMNet_Quantized.tflite`로 설정한다. 모델과 클래스 맵을 배포할 권한을 확인한 빌드에서는 같은 이름으로 `app/src/main/assets/`에 두어도 된다.

```sh
# 연결 기기 1대 기준. 여러 대라면 adb -s <BOARD_SERIAL> 사용.
MODEL_DIR="<Linux checkout>/overlay/audio-event-recognition/model"
adb shell -T 'run-as kr.crz.audio mkdir -p files'
adb shell -T 'run-as kr.crz.audio sh -c "cat > files/YAMNet.tflite"' < "$MODEL_DIR/YAMNet.tflite"
adb shell -T 'run-as kr.crz.audio sh -c "cat > files/yamnet_class_map.csv"' < "$MODEL_DIR/yamnet_class_map.csv"
# 필요하면 첨부 INI를 복사해 수정한 별도 파일을 주입한다.
adb shell -T 'run-as kr.crz.audio sh -c "cat > files/config.ini"' < ./config.local.ini
adb shell am force-stop kr.crz.audio
adb shell am start -n kr.crz.audio/.MainActivity
```

| 섹션 | 첨부 기본값 및 처리 |
|---|---|
| `[board]` | `name = CRZ AM62x (Linux)`. LCD와 MQTT 모두 이 값을 사용한다. 보드의 앱을 구분하려면 로컬 복사본을 바꾼다. |
| `[audio_input]` | `mic_name = USB Audio Device`. USB 제품 이름의 대소문자 무시 부분 일치 힌트다. |
| `[inference]` | `model_path = /opt/audio-event/yamnet.tflite`, `num_threads = 3`. Interpreter CPU 스레드 설정에 사용한다. |
| `[detector]` | `cooldown_sec = 5`. 클래스별 적용. 0이면 쿨다운을 해제한다. |
| `[watched_classes]` | 원본 13개 인덱스와 0.40 임계값. 첫 쉼표 뒤의 표시 이름 전체를 보존한다. |
| `[display]` | `alert_dismiss_sec = 60`, 0이면 터치로 해제. Linux에도 있는 선택 키 `class_map_path` 지원. |
| `[mqtt]` | `broker_port = 1883`, `topic = audio-event`. Android 테스트 전용 `simulation_publish` 기본값은 0. |

### USB 입력 확인

- UAC 마이크를 꽂고 USB 녹음을 시작한다. 48 kHz 스테레오 PCM16을 먼저 열어 본다. 실패하면 48/44.1/16 kHz와 장치가 알려 주는 레이트의 모노·스테레오 PCM16 조합을 시험한다.
- 이름 힌트가 한 USB 입력에만 일치하면 그 입력을 사용한다. USB 입력이 하나뿐이면 이름 불일치 시에도 선택한다. 여러 USB 입력을 구분할 수 없으면 `mic_name`으로 하나를 지정한다. 선택한 ID가 실제 `AudioRecord` 라우트이고 녹음이 차단되지 않은 경우에만 분석한다. 장치 명칭·ID 및 앱 PCM 형식은 화면에, HAL 녹음 형식은 로그에 표시한다. [Android AudioRouting](https://developer.android.com/reference/android/media/AudioRouting)
- USB 분리·라우트 변경·샘플 읽기 중단 시 점수와 레벨을 비우고 `감지 불가`를 표시한다. 새 USB 라우트를 약 1초 간격으로 다시 확인한다. 리샘플러와 추론 큐는 끊긴 입력의 오디오를 폐기한다. 현재 창과 처리 중인 프레임 외에 실시간 추론 대기 프레임은 최대 2개, 이력은 4건이며 PCM은 파일로 저장하지 않는다.
- 실제 연결 뒤 `adb logcat -s CrzAudio`에서 `USB route verified`를 확인한다. 정상 녹음과 USB 분리, 재연결, 홈 이동 및 Activity 재생성 중에도 동일한 서비스가 유지되는지 확인한다. 성능 시험에서는 앱의 추론 ms·큐 드롭을 기록하고 `adb shell dumpsys meminfo kr.crz.audio`, `adb shell dumpsys activity exit-info kr.crz.audio`, `adb shell dumpsys media.audio_flinger`로 PSS, 종료 원인, AudioRecord/HAL 상태를 확인한다. 앱 큐 드롭은 추론이 놓친 프레임 수이며 HAL 오버런 실측과 구분한다.

## 브로커와 Mac 데모

설치 안내서의 `5-install-audio-app.sh`가 보드에 브로커를 설치하고 실행한다. 아래는 브로커를 따로 준비할 때의 방법이다. 보드에서 별도 MQTT 3.1.1 브로커가 실행 중이어야 한다. 앱은 `127.0.0.1:1883`, Mac은 같은 LAN의 `<보드 IPv4>:1883`에 접속한다. 브로커는 루프백과 보드 LAN 주소에서 앱과 Mac 접속을 모두 받아야 한다. Mosquitto를 쓰는 경우 데모 설정은 아래와 같다. 이미 실행 중인 브로커가 있으면 해당 서비스로 포트와 접속 상태를 확인한다. 인증 없는 데모 리스너는 테스트 LAN 범위로 운용한다.

```conf
listener 1883 0.0.0.0
allow_anonymous true
```

보드에 Android용 Mosquitto가 설치됐다면 해당 실행 파일에 위 설정을 지정해 시작한다. 또는 사용 권한이 있는 Linux 체크아웃의 원본 `aer-broker`를 Android NDK의 `aarch64-linux-android30-clang`으로 별도 빌드해 실행할 수 있다. 보드에서 해당 바이너리 배치와 실행 권한이 있어야 한다.

```sh
# NDK_TOOLCHAIN은 NDK의 toolchains/llvm/prebuilt/<host-tag>/bin 디렉터리.
AER_SRC="$MODEL_DIR/../src"
"$NDK_TOOLCHAIN/aarch64-linux-android30-clang" -D_GNU_SOURCE -O2 \
  "$AER_SRC/broker.c" "$AER_SRC/common/config.c" "$AER_SRC/common/socket.c" -o aer-broker
adb push aer-broker /data/local/tmp/crz-aer-broker
adb push app/src/main/assets/config.ini /data/local/tmp/crz-aer-config.ini
adb shell 'chmod 755 /data/local/tmp/crz-aer-broker && exec /data/local/tmp/crz-aer-broker -c /data/local/tmp/crz-aer-config.ini'
```

Mac에서 첨부 구독 클라이언트를 그대로 복사해 실행한다. Python 표준 라이브러리와 macOS `osascript`·`say`를 쓴다. `topic`을 변경했다면 Mac 스크립트의 복사본도 같은 값으로 조정한다.

```sh
cp "/path/to/supplied/client.txt" ./mqtt_client.py
python3 ./mqtt_client.py <BOARD_IPV4> 1883
```

```json
{"device":"CRZ AM62x (Linux)","event_id":1,"class":"Siren","score":0.873,"threshold":0.4,"time":1795064602}
```

Android는 clean session, keepalive 60초, QoS 0, retain false를 사용한다. `event_id`는 앱 프로세스에서 1로 시작하고 실행 모드를 바꿔도 증가한다. `time`은 UTC Unix 초다. MQTT 연결·재시도는 백그라운드 스레드에서 처리하며 큐는 최대 8건이다. 오프라인·큐 포화·발행 실패 이벤트는 미전송으로 집계하며 재연결 때 재발행하지 않는다. 연결 표시는 구독자의 수신 확인을 의미하지 않는다. 시뮬레이션 발행 테스트에만 로컬 설정 파일의 기존 `[mqtt]`에 `simulation_publish = 1`을 추가한다. WAV 비교는 MQTT 발행을 비활성화한다. [첨부와 동일한 Linux MQTT 명세](https://github.com/yoonchulroh/CRZ_AM62x_Linux/blob/fdf119554cb6485c70a18982274c2a107b8566a4/overlay/audio-event-recognition/spec/mqtt_spec.md)

## 동일 WAV 비교

PCM16, 모노 또는 스테레오, 8–192 kHz, 최대 10분 WAV를 지원한다. 앱에서 **WAV 비교**를 누르고 파일을 선택한다. 파일 선택기가 없는 보드에서는 아래처럼 앱 전용 `replay.wav`를 넣으면 버튼이 그 파일을 우선 사용한다. 매번 파일을 선택하려면 이 테스트 파일을 앱 전용 폴더에서 지운다. 마지막으로 성공한 분석의 모든 프레임에 대해 521개 점수와 시간 정렬용 샘플 인덱스, dBFS가 `files/wav_scores.csv`에 기록된다.

```sh
python3 tools/demo_wav.py /tmp/crz-demo.wav
adb shell -T 'run-as kr.crz.audio sh -c "cat > files/replay.wav"' < /tmp/crz-demo.wav
# 앱에서 WAV 비교를 누르고 'WAV 완료' 확인 후 실행
adb exec-out run-as kr.crz.audio cat files/wav_scores.csv > /tmp/android-scores.csv

python3.12 -m venv /tmp/crz-wav-venv
/tmp/crz-wav-venv/bin/pip install ai-edge-litert==2.4.1
/tmp/crz-wav-venv/bin/python tools/compare_wav.py "<Linux checkout>" \
  "$MODEL_DIR/YAMNet.tflite" /tmp/crz-demo.wav /tmp/linux-reference-scores.csv \
  --android-csv /tmp/android-scores.csv --threads 3
```

비교 도구는 Linux 저장소의 원본 `preprocess.c`, `framer.c`의 DSP를 호스트에서 컴파일하고, 같은 모델 파일을 호스트 LiteRT CPU로 실행한다. 프레임 수·정렬, 521개 점수 오차, RMS dBFS, 1위 클래스를 비교한다. 동일 WAV를 Linux 보드의 실행 중인 데몬에 직접 흘려보내려면 Linux 캡처 모듈에 입력 주입 기능이 필요하다. 현재 비교 도구는 그 데몬이나 보드 이미지에 대한 변경 없이 사용한다.

## Linux 구현과의 동작 비교

| 항목 | Android의 결정 |
|---|---|
| 설정 | Linux도 관심 이름의 첫 쉼표만 구분자로 사용한다. 마이크 힌트로 첨부 기본값 `USB Audio Device`를 채택했다. Linux 저장소의 기본값은 `COMS CM420`이다. ALSA와 Android의 제품 이름이 다를 수 있어 Android 이름을 입력 힌트로 취급한다. |
| 입력·전처리 | Linux는 ALSA S16/24/32를 지원한다. Android는 AudioRecord PCM16이며 Linux와 같이 채널 평균, 32768 정규화, Kaiser-windowed sinc 필터(16 zero crossings, β=8, cutoff 비율 0.92), RMS dBFS 하한 −120을 적용한다. 16 kHz에서 15,600 샘플 창, 7,680 샘플 hop을 사용한다. |
| 추론 | Linux 기본 float 모델과 521차원 점수 출력 및 patch 평균 규칙을 사용한다. Linux는 TFLite C 2.14.1, Android는 LiteRT Interpreter CPU API를 쓴다. Android는 `aer optimize`의 RT 스케줄링, 메모리 고정, XNNPACK 프로필을 가져오지 않았다. |
| 판정 | Linux는 매 프레임 쿨다운이 끝난 후보 중 최고 점수를 선택하므로 지속음에서도 재발행할 수 있다. Android는 관심 클래스 중 하나라도 기준을 넘은 첫 프레임에, 쿨다운을 통과한 최고 점수 후보 한 건을 선택한다. 기준을 넘은 모든 동시 후보는 Linux와 같이 쿨다운을 시작한다. 모든 관심 클래스가 기준 미만인 연속 2개 프레임을 받으면 다음 소리를 허용한다. 첫 프레임의 모든 후보가 쿨다운 중이면 그 지속 구간 전체를 억제한다. 별개 소리가 겹치면 이 데모 정책은 한 구간으로 처리한다. `EpisodeRules`와 `DetectionPolicy`에서 시작·종료 및 후보 선택을 조정할 수 있다. |
| UI 및 이벤트 | Linux처럼 최신 경고로 교체하고 해제 시간을 다시 시작한다. UI와 MQTT에 한 이벤트 객체를 공유한다. 같은 프레임의 각 클래스 모델 점수는 합치지 않는다. |
| MQTT | Linux와 같은 필드·자료형·UTC 초·토픽 및 연결 조건을 사용한다. Linux의 점수 소수점 3자리·임계값 유효숫자 3자리 규칙을 적용하며 숫자 끝자리 0 등 JSON 문자열 표현은 달라질 수 있다. |

[테스트 결과와 화면 캡처](verification/RESULTS.md)

[APK에 포함된 외부 라이브러리 고지](THIRD_PARTY.md)
