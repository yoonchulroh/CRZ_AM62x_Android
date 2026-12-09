# macOS 전용 (이전 빌드 흐름)

이 폴더는 **macOS의 UTM ARM64 Ubuntu VM**에서 쓰던 이전 빌드 스크립트와 문서입니다.
x86-64 Ubuntu에서 소스로 설치 키트를 만들 때는 저장소 루트의 `setup.sh`, `build.sh`와
[docs/build-guide.md](../docs/build-guide.md)를 쓰세요.

- `setup.sh`, `apply_change.sh`, `build.sh`, `scripts/`: 이전 macOS 흐름 (작업 폴더 `macos-work`)
- `patches/vendor-boot/`: 디컴파일한 DTB에 거는 패치 (새 흐름은 커널 `k3-am625-crz.dts`를 빌드합니다)
- `patches/`의 나머지 폴더: `sdk/patches/`를 가리키는 링크
- `overlay/`, `manifest/`: 이전 흐름의 입력과 고정 해시
- `build-guide-MacOS.md`, `install-guide-MacOS.md`, `environment.md`: 이전 문서
- `flashing-guide.md`: `scripts/flash.sh`, `scripts/verify.sh`로 기존 보드의 이미지를 부분 교체·복구하는 방법
- `review-files.md`: `scripts/export_review.sh`와 `changed_files/`, `original_files/`, `diffs/` 검토본 안내
- `reproduction-inputs.md`: 이전 흐름의 TI 입력과 `overlay/` 파일 설명
