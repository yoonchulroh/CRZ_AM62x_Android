# 포팅 참고 사항

- **부팅과 RAM**. CRZ GP는 1 GiB 보드입니다. U-Boot에서 `init_boot`를 포함한 Android 부팅 이미지와 보드에 맞는 메모리 주소를 사용합니다. `vendor_boot`의 커널 cmdline은 CMA 128 MiB와 UART 진단 로그 설정을 담습니다.
- **LCD·터치**. 전원 공유 GPIO와 300 ms 기동 지연을 적용해 EDT 터치 장치가 냉간 부팅 시 등록됩니다. IRQ 전달 문제를 해결할 때까지 기존 드라이버의 17 ms 폴링을 사용합니다. 0번 DTB만 교체하고 나머지 DTB와 bootconfig를 보존합니다.
- **모듈 ABI**. 실제 배포 부트 커널은 TI 순정과 같습니다. 패널·PWM 모듈 빌드에는 실행 커널의 설정·심벌 ABI를 사용했습니다. `zsmalloc` 다음에 `zram`을 로드합니다.
- **SELinux·오디오**. 백라이트 밝기 권한과 세 sysfs 라벨을 반영했고, 장치의 SELinux Enforcing을 확인했습니다. 출력 전용 오디오 stub은 무음 경로입니다. USB 입력은 실제 장치의 프로파일을 탐색합니다. WM8960 아날로그 경로는 I2C 초기화에 실패했습니다.
- **사용자 설정**. 3버튼 내비게이션, 밀도 160 및 기본 앱 5개 비활성화는 기존 보드의 사용자 설정입니다. 재설치 대상 이미지와 별도로 적용합니다.
- **장치 복구**. F2FS encrypt 기능 복구와 A/B 시도 횟수 조정은 기존 장치의 일회용 복구 기록입니다. 일반 적용 스크립트는 이 작업을 수행하지 않습니다.

[파일별 변경 목록](change-inventory.md) · [검증과 알려진 문제](troubleshooting.md)

## TI에서 받은 기준 입력

| 입력 | 사용한 내용 |
| --- | --- |
| TI U-Boot 2025.01 `ef2eb76` | A53/R5 defconfig와 CRZ DTS 및 Android 부팅 코드의 기준 소스 |
| TI 커널 소스 `e9a61e5` | `panel-simple.c` 패치의 기준 소스 |
| TI `AM62x_userdebug_11.00.01_emmc.tar` | 순정 `boot.img`의 `af4cb0e` 계열 Android 커널, `init_boot.img`, `vendor_boot.img`, `super.img` 등 |

포팅은 TI 배포 이미지를 기준으로 진행했습니다. 전체 AOSP 빌드와 `lunch`는 사용하지 않았습니다. `e9a61e5`는 패널 소스 기준이고, `af4cb0e`는 `boot.img`로 이미 배포된 커널 기준입니다. 순정 커널을 유지하면서 CRZ LCD를 지원하기 위해 패널 모듈을 기존 커널의 ABI에 맞춰 별도로 빌드했습니다. [TI 입력과 해시](../macos/manifest/ti-11.00.01.json) · [재현 입력](../macos/reproduction-inputs.md)

`vendor_boot.img`에서 0번 DTB를 꺼내 DTC 1.7.2로 DTS를 생성하고, 헤더의 `vendor_cmdline`을 줄바꿈을 붙인 텍스트로 추출했습니다. vendor ramdisk CPIO에서 모듈 목록을, `super.img`의 ext4 `vendor_a`에서 설정을 추출했습니다. [추출 방식과 기준 이미지 해시](../macos/manifest/review-files.json)

## 변경 사항

- **U-Boot 수정 8개, 신규 5개.** A53/R5 defconfig와 CRZ DTS로 보드 메모리와 부팅 구성을 반영했습니다. Android 헤더 v4의 `init_boot`에서 generic ramdisk를 읽고, 기존 vendor ramdisk와 bootconfig 인자·트레일러를 처리하도록 했습니다.
- **커널·vendor boot.** 패널 설정과 LCD·터치 DTB를 적용했습니다. `vendor_boot`의 헤더 인자와 ramdisk 모듈 로드·의존성 목록을 조정했습니다.
- **vendor.** 백라이트 권한과 SELinux, USB 오디오 정책, Audio HAL stub, zram 512 MiB를 반영했습니다. 현재 패치는 두 오디오 XML의 AOSP 저작권·Apache 2.0 고지를 보존합니다. 기존 보드 배포본과 XML의 요소와 속성은 일치하고, 주석을 포함한 파일 바이트 및 결과 `vendor_a`·`vbmeta_a` 해시는 다릅니다. [파일별 변경 목록](change-inventory.md) · [기존 배포와 재생성 결과](verification.md)
