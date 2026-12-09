# CRZ AM625 Android 16 설치 키트

Ubuntu x86-64 PC에서 [설치 안내서](install-guide.md)를 따라 아래 스크립트를 순서대로 실행합니다.

| 순서 | 스크립트 | 하는 일 |
|---|---|---|
| 1 | `./1-prepare-pc.sh` | Ubuntu 패키지 설치, TI 원본과 YAMNet 모델 다운로드, CRZ 패치, SD 설치 데이터 생성 |
| 2 | `./2-make-sd.sh` | USB 리더의 microSD를 설치 SD로 만들기 |
| 3 | `./3-install-emmc.sh` | UART로 U-Boot를 제어해 eMMC에 Android와 부트로더 쓰기 |
| 4 | `./4-setup-android.sh` | 첫 부팅 확인과 10.1인치 LCD 설정 |
| 5 (선택) | `./5-install-audio-app.sh` | 오디오 이벤트 앱과 YAMNet 모델 설치, MQTT 브로커 실행 |

| 폴더 | 내용 |
|---|---|
| `source-porting/` | TI 11.00.01 eMMC 배포본에 적용하는 CRZ 변경분과 패치 |
| `tools/` | super 이미지·SD 설치 데이터 생성 도구, 보드 UART 제어 도구 |
| `app/` | CRZ Audio Events APK, 설치 스크립트, 시험용 WAV, 기본 설정 |
| `app/mqtt/` | 보드용 ARM64 MQTT 브로커와 설정. 팀 저장소의 broker.c를 Zig 0.15.2로 정적 빌드했습니다. [브로커 소스](https://github.com/yoonchulroh/CRZ_AM62x_Linux/tree/fdf119554cb6485c70a18982274c2a107b8566a4/overlay/audio-event-recognition/src) |

[GitHub 최신 문서와 다운로드](https://github.com/13oris/CRZ_AM62x_Android#처음-설치) · [포팅 소스와 라이선스 고지](https://github.com/13oris/CRZ_AM62x_Android/blob/77a85dd5f8861e1ac585f46f08be9730155f3252/licenses/README.md) · [APK 제3자 고지](https://github.com/13oris/CRZ_AM62x_Android/blob/77a85dd5f8861e1ac585f46f08be9730155f3252/apps/audio-event-recognition/THIRD_PARTY.md)
