# CRZ AM62x Android 16 빌드 매뉴얼

`setup.sh`와 `build.sh`가 TI Android SDK 11.00.01에 패치를 적용하고, CRZ 보드를 위해 바뀐 부분만 빌드해 설치 키트를 만듭니다.

스크립트는 Android 시스템, 커널 이미지와 TI 펌웨어(TF-A, OP-TEE, DM, TIFS)를 TI 원본 그대로 씁니다.

| 스크립트가 빌드하는 것 | 소스 |
|---|---|
| U-Boot (tiboot3, tispl, u-boot.img, boot0) | 작업폴더 `u-boot/` |
| `panel-simple.ko`, `pwm_bl.ko`, Device Tree | 작업폴더 `kernel/` |
| vendor_boot (DTB, kernel command line, ramdisk module) | 작업폴더 `android/vendor_boot/` |
| vendor (설정 파일, SELinux policy 컴파일), vbmeta, super | 작업폴더 `android/vendor/` |

Ubuntu 22.04 host PC가 필요합니다. 디스크 여유 공간은 15 GB 이상 필요합니다.

이 저장소를 내려받고, 저장소 폴더로 이동하세요. 이후의 `./setup.sh`와 `./build.sh`는 이 폴더에서 실행하세요.

```bash
git clone https://github.com/yoonchulroh/CRZ_AM62x_Android.git 
cd CRZ_AM62x_Android
```

## 0. 폴더 정하기

내려받은 파일을 둘 폴더와 작업 폴더를 정하세요.
새 터미널을 열면 다시 실행하세요.

```bash
export CRZ_DOWNLOADS=~/Downloads     # 1단계에서 받은 파일을 두는 폴더
export CRZ_SRC=~/working-directory   # 소스와 빌드 결과를 두는 작업 폴더
```

작업 폴더는 이 저장소 디렉터리의 바깥에 위치해야 하고, 이름에 공백을 가지지 않아야 합니다.

## 1. 파일 내려받기

아래 4개 파일을 `$CRZ_DOWNLOADS` 폴더에 다운로드 받으세요.

| 파일 | 크기 | 링크 |
|---|---|---|
| `AM62x_userdebug_11.00.01_emmc.tgz` | 약 816 MB | [TI](https://dr-download.ti.com/software-development/software-development-kit-sdk/MD-8cVNlmT7Aa/11.00.01/AM62x_userdebug_11.00.01_emmc.tgz) |
| `AM62x_11.00.01_Uboot_ef2eb76b65.tgz` | 약 41 MB | [TI](https://dr-download.ti.com/software-development/software-development-kit-sdk/MD-8cVNlmT7Aa/11.00.01/AM62x_11.00.01_Uboot_ef2eb76b65.tgz) |
| `AM62x_11.00.01_Kernel_e9a61e5d36.tgz` | 약 239 MB | [TI](https://dr-download.ti.com/software-development/software-development-kit-sdk/MD-8cVNlmT7Aa/11.00.01/AM62x_11.00.01_Kernel_e9a61e5d36.tgz) |
| `clang-r536225.tar.gz` | 약 1.1 GB | [Android Clang r536225](https://android.googlesource.com/platform/prebuilts/clang/host/linux-x86/+archive/77c95e8253c2c82ffd4fee92c0ad9f5ac1e8ca04/clang-r536225.tar.gz) |

TI 파일 3개는 [TI 웹사이트](https://www.ti.com/tool/download/PROCESSOR-SDK-ANDROID-AM62X/11.00.01)에서도 받을 수 있습니다.

Clang 파일은 브라우저에 따라 다른 이름으로 저장될 수 있지만, 이름을 바꾸지 않아도 `setup.sh`가 찾아 씁니다.

## 2. 작업 폴더 준비

아래 스크립트를 실행하세요.

```bash
./setup.sh
```

위 스크립트는 다음 작업을 수행합니다.

- 필요한 Ubuntu 패키지를 설치하고, 내려받은 파일의 SHA-256을 확인합니다.
- 작업 폴더에 압축을 풀고 패치를 적용합니다.

## 3. 빌드

아래 스크립트를 실행하세요.

```bash
./build.sh
```

위 스크립트는 설치 키트를 `$CRZ_SRC/CRZ-AM625-Android16-install-kit/` 폴더에 만들고, 빌드 로그를 `$CRZ_SRC/out/logs/` 폴더에 저장합니다.

## 4. 설치

빌드된 설치 키트 폴더(`cd "$CRZ_SRC/CRZ-AM625-Android16-install-kit"`)에서 [설치 안내서](install-guide.md) 1단계부터 진행하세요.
