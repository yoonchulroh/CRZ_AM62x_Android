# CRZ AM625 Android 16

TI Processor SDK Android **11.00.01**을 CRZ AM625 GP 보드(1 GiB, BSD101WX1-300 LCD)에 적용합니다.

## 처음 설치

Ubuntu x86-64 PC에서 [설치 안내서](docs/install-guide.md)를 따릅니다. 설치 키트의 스크립트가 TI 원본을 받아 CRZ용으로 패치하고, microSD와 디버그 UART로 eMMC에 Android를 설치합니다. 오디오 이벤트 인식 앱과 MQTT 브로커 설치는 선택 단계입니다.

| 다운로드 | 내용 |
| --- | --- |
| [설치 키트 ZIP](https://raw.githubusercontent.com/13oris/CRZ_AM62x_Android/main/packages/CRZ-AM625-Android16-install-kit.zip) · [SHA-256](https://raw.githubusercontent.com/13oris/CRZ_AM62x_Android/main/packages/CRZ-AM625-Android16-install-kit.zip.sha256) | 설치 스크립트와 안내서, CRZ 패치, SD 설치 도구, APK, 시험용 WAV, 보드용 MQTT 브로커 |
| [MQTT 추가 패키지 ZIP](https://raw.githubusercontent.com/13oris/CRZ_AM62x_Android/main/packages/CRZ-AM625-MQTT.zip) | 브로커 단독 배포본과 Mac 수신 클라이언트. 설치 키트에는 브로커가 이미 들어 있습니다. |

## 개발 및 검증 자료

| 목적 | 문서 |
| --- | --- |
| 저장소에서 U-Boot·커널 모듈·Android 이미지 빌드 | [빌드 안내](docs/build-guide.md) · [개발 환경](docs/environment.md) |
| 기존 보드의 부분 교체와 복구 | [유지보수용 플래싱](docs/flashing-guide.md) · [문제 해결](docs/troubleshooting.md) |
| CRZ 패치와 TI 기준 입력 | [포팅 기록](docs/porting-notes.md) · [변경 목록](docs/change-inventory.md) · [재현 입력](docs/reproduction-inputs.md) · [파일별 diff](docs/review-files.md) |
| 실물 설치 및 재현 검증 | [검증 기록](docs/verification.md) |
| CRZ Audio Events 앱 소스와 개별 테스트 | [앱 문서](apps/audio-event-recognition/README.md) |
| 설치 키트 다시 만들기 | `scripts/package_kit.sh`가 `installer/`의 스크립트와 설치 안내서를 이전 키트의 포팅 파일과 묶습니다. |
