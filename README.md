# CRZ AM62x Android 16

TI Processor SDK Android 11.00.01을 CRZ AM62x 보드에서 쓸 수 있게 포팅하였습니다.

- **[설치 안내서](docs/install-guide.md)**: 설치 키트로 보드의 eMMC에 Android를 설치합니다.
- **[빌드 안내서](docs/build-guide.md)**: TI 원본 SDK에 바뀐 부분을 적용해 설치 키트를 직접 만듭니다.

## 처음 설치

Ubuntu 22.04 PC에서 [설치 안내서](docs/install-guide.md)를 따라 하세요. 설치 키트의 스크립트가 TI 원본을 내려받아 CRZ 보드에 맞게 패치한 뒤, microSD와 디버그 UART를 이용해 eMMC에 Android를 설치합니다. 오디오 이벤트 인식 앱과 MQTT 브로커는 원하면 설치합니다.

## 개발 자료

| 내용 | 문서 · 파일 |
| --- | --- |
| 설치 키트로 보드에 Android 설치 | [설치 안내서](docs/install-guide.md) |
| 설치 스크립트, 패치, 앱이 담긴 설치 키트 | [설치 키트 ZIP](packages/CRZ-AM625-Android16-install-kit.zip) · [SHA-256](packages/CRZ-AM625-Android16-install-kit.zip.sha256) |
| 소스에서 설치 키트 빌드 | [빌드 안내서](docs/build-guide.md) · [적용되는 패치](sdk/patches/) |
| 바뀐 부분과 그 이유 | [포팅 기록](docs/porting-notes.md) · [변경 목록](docs/change-inventory.md) |
| 설치 중 문제가 생겼을 때 | [문제 해결](docs/troubleshooting.md) |
| 실제 보드에서 확인한 결과 | [검증 기록](docs/verification.md) |
| 오디오 이벤트 앱 소스와 테스트 | [앱 문서](apps/audio-event-recognition/README.md) |
| MQTT 브로커와 Mac용 수신 프로그램 | [MQTT 추가 패키지 ZIP](packages/CRZ-AM625-MQTT.zip) |
| 이전 macOS(UTM) 빌드, 부분 플래싱, 파일별 diff | [macOS](macos/README.md) |
