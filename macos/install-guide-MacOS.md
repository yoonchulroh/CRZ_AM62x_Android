# 처음 받은 CRZ AM625에 Android 16과 오디오 인식 앱 설치

CRZ AM625 **GP** 보드와 빈 eMMC에서 시작합니다. TI Android SDK **11.00.01**을 받아 CRZ용으로 패치하고, microSD로 설치한 뒤 SD 없이 Android를 처음 부팅합니다. 마지막에 같은 SD로 **CRZ Audio Events** 앱과 YAMNet 모델을 설치합니다.

## 0. 준비물과 터미널

- **설치 키트 ZIP** · 매뉴얼, CRZ 패치, SD 설치 도구, APK와 시험용 WAV를 받습니다. [GitHub packages 폴더](https://github.com/13oris/CRZ_AM62x_Android/tree/main/packages) · [설치 키트 ZIP](https://raw.githubusercontent.com/13oris/CRZ_AM62x_Android/main/packages/CRZ-AM625-ARM64-source-kit.zip)
- **장비** · CRZ AM625 GP 보드와 전원, BSD101WX1-300 10.1인치 LCD, 디버그 UART 어댑터, 지워도 되는 microSD와 USB 리더. 실시간 인식까지 시험하려면 USB 마이크를 준비합니다.
- **Mac과 Ubuntu** · Apple Silicon Mac과 UTM의 ARM64 Ubuntu에서 진행합니다. Ubuntu를 처음 준비할 때는 UTM에서 **Virtualize → Linux**를 선택하고 Ubuntu Server **ARM64** ISO로 설치합니다. 설치 후 Ubuntu 창에서 `uname -m`이 `aarch64`인지 확인합니다. [UTM 설치](https://docs.getutm.app/installation/macos/) · [Ubuntu Server ARM64 다운로드](https://ubuntu.com/download/server/arm)

명령마다 실행 위치가 다릅니다. **Mac 터미널**은 파일 전송과 UART 열기, **Ubuntu 터미널**은 파일 다운로드·패치·SD 작성, **보드 UART**는 U-Boot와 Android를 제어하는 데 사용합니다. Ubuntu 명령은 UTM의 화면이나 Ubuntu에 로그인한 SSH 터미널에서 실행합니다. 코드는 블록 안의 줄만 복사합니다. `=>`는 U-Boot 프롬프트입니다.

## 1. TI 원본을 다운로드하고 CRZ 패치 적용

CRZ 설치 키트는 GitHub 저장소의 `packages/`에서, Android 16 원본은 TI에서 받습니다. 이 매뉴얼에서 사용하는 TI 파일 이름은 **`AM62x_userdebug_11.00.01_emmc.tgz`**입니다. Mac이 압축을 풀어 저장한 동일 배포본의 `.tar`도 사용할 수 있습니다. [GitHub packages 폴더](https://github.com/13oris/CRZ_AM62x_Android/tree/main/packages) · [TI 공식 다운로드](https://www.ti.com/tool/download/PROCESSOR-SDK-ANDROID-AM62X/11.00.01)

### 1.1. Ubuntu에서 설치 키트와 TI 파일 받기

**Ubuntu 터미널**에서 도구를 설치하고 GitHub의 `packages/`에서 ZIP과 SHA-256 파일을 받습니다. `CRZ-AM625-ARM64-source-kit.zip: OK`가 나오면 압축을 풉니다. 이미 풀어 둔 설치 키트가 있으면 `Downloads`의 `.previous.*` 폴더로 옮겨 보관합니다.

```sh
sudo apt update && sudo apt install -y unzip zstd python3 wget parted dosfstools mtools eject usbutils gdisk e2fsprogs u-boot-tools
```

```sh
KIT_URL=https://raw.githubusercontent.com/13oris/CRZ_AM62x_Android/main/packages
KIT_ZIP=CRZ-AM625-ARM64-source-kit.zip
KIT_DIR=CRZ-AM625-Android16-install-kit-v4
mkdir -p "$HOME/Downloads" &&
(
  cd "$HOME/Downloads" &&
  wget -O "$KIT_ZIP" "$KIT_URL/$KIT_ZIP" &&
  wget -O "$KIT_ZIP.sha256" "$KIT_URL/$KIT_ZIP.sha256" &&
  sha256sum -c "$KIT_ZIP.sha256" || exit 1
  if [ -e "$KIT_DIR" ]; then
    KIT_BACKUP="$(mktemp -d "$KIT_DIR.previous.XXXXXX")" &&
    mv -- "$KIT_DIR" "$KIT_BACKUP/" || exit 1
    printf '기존 설치 키트 보관 위치: %s\n' "$HOME/Downloads/$KIT_BACKUP/$KIT_DIR"
  fi
  unzip -n "$KIT_ZIP"
)
```

TI eMMC 파일도 **Ubuntu 터미널**에서 받습니다.

```sh
wget -c -P "$HOME/Downloads" https://dr-download.ti.com/software-development/software-development-kit-sdk/MD-8cVNlmT7Aa/11.00.01/AM62x_userdebug_11.00.01_emmc.tgz
```

**TI 파일을 Mac에 이미 받았다면** 위 TI 다운로드 대신 Mac에서 파일을 보냅니다. Ubuntu에서 `whoami`와 `hostname -I`로 사용자명과 IPv4를 확인합니다. SSH 서버가 없다면 Ubuntu에서 `sudo apt install -y openssh-server`로 설치합니다. 아래 코드는 **Mac 터미널**에서 실행합니다.

```sh
printf 'Ubuntu SSH 사용자명@IPv4: '
read -r CRZ_VM
printf 'Mac에 있는 TI eMMC 파일 전체 경로: '
read -r TI_MAC
ls -lh "$TI_MAC" && scp "$TI_MAC" "$CRZ_VM:Downloads/"
```

### 1.2. 자동 패치 실행

**Ubuntu**에서 설치 폴더를 만듭니다. 파일 경로를 물으면 Ubuntu에 저장된 TI 파일의 전체 경로를 입력합니다. 예를 들어 `/home/ubuntu/Downloads/AM62x_userdebug_11.00.01_emmc.tgz`입니다. 같은 설치 폴더가 이미 있다면 조립 결과를 확인한 뒤 재사용합니다.

```sh
CRZ_KIT="$HOME/Downloads/CRZ-AM625-Android16-install-kit-v4"
printf 'Ubuntu에 있는 TI eMMC 파일 전체 경로: '
read -r TI_EMMC
(cd "$CRZ_KIT" && sha256sum -c SHA256SUMS) &&
bash "$CRZ_KIT/source-porting/prepare-crz-sdk.sh" "$TI_EMMC" "$HOME/crz-android16-install"
```

원본과 결과의 SHA-256을 각각 검사합니다. 마지막에 `super.img: OK`가 나오면 CRZ 패치가 끝난 것입니다. 원본 압축 파일은 보관합니다. `SHA-256` 오류가 나면 TI 페이지에서 SDK 버전과 eMMC 배포본 이름을 다시 확인합니다.

### 1.3. 자동 패치가 바꾸는 파일

`source-porting/prepare-crz-sdk.sh`가 TI 배포본을 풀고 `images.json`에 고정된 원본과 결과 해시를 확인합니다. `rebuild_release.py`가 `zstd --patch-from`으로 CRZ 변경분을 적용하고, `build_crz_super.py`가 수정된 `vendor_a`를 `super.img`에 넣습니다. 이 경로에서 쓰는 TI 입력은 eMMC 배포본입니다. 공식 페이지의 별도 U-Boot·커널 소스 아카이브는 소스 확인용입니다.

| TI 배포본 입력 | CRZ 설치본에서 적용하는 변경 |
|---|---|
| `tiboot3-am62x-sk.bin`, `tispl-am62x-sk.bin`, `u-boot-am62x-sk.img` | 실물에서 동작한 CRZ GP용 부팅 체인으로 패치합니다. A53 SPL과 U-Boot의 UART는 `serial2`, eMMC는 `mmc 0`, SD는 `mmc 1`입니다. 기준 DTS는 `source-porting/patches/uboot/`에 있습니다. 검증된 A53 SPL의 `mmc@fa00000`은 `vmmc-supply`와 `vqmmc-supply`를 유지합니다. |
| CRZ 부트로더 3개 | eMMC 하드웨어 부트 영역용 4 MiB `boot0.img`를 만듭니다. `tiboot3.bin`, `tispl.bin`, `u-boot.img`가 각각 `0x0`, `0x80000`, `0x280000`에 들어갑니다. |
| `boot.img`, `init_boot.img`, `dtbo.img` | TI 원본 해시 그대로 A 슬롯 이름으로 복사합니다. 커널 본체도 이 `boot.img`를 사용합니다. |
| `vendor_boot.img` | CRZ의 BSD101WX1-300 패널, 백라이트와 터치 설정을 첫 DTB에 합치고, ramdisk에 LCD·터치·zram 모듈과 로드 목록을 반영합니다. 패널 드라이버 소스 패치와 DTS 기준은 `source-porting/patches/display/`에 있습니다. |
| `super.img`의 `vendor_a` | CRZ 오디오 정책, USB 마이크 입력 설정, VINTF stub, 화면 관련 SELinux 정책과 `ueventd` 변경을 반영합니다. 비교 파일은 `source-porting/patches/vendor/`에 있습니다. |
| `vbmeta.img` | 패치된 `vendor_boot_a`와 `vendor_a`에 맞춰 검증된 `vbmeta_a.img`를 복원합니다. 부팅할 때 A 슬롯 이미지들은 한 묶음으로 사용합니다. |

패치 결과는 `~/crz-android16-install/CRZ-generated/`, SD 작성에 사용할 SDK는 같은 폴더의 `flash/` 아래에 있습니다. 파일별 SHA-256과 변경분 이름은 키트의 `source-porting/images.json`에서 확인할 수 있습니다. 이후 **Ubuntu에서 새 터미널을 열 때마다** 다음 세 줄을 실행합니다.

```sh
CRZ="$HOME/crz-android16-install"
WORK="$CRZ/CRZ-generated"
SDK="$CRZ/flash/AM62x_userdebug_11.00.01_emmc"
```

## 2. 오디오 앱과 모델 준비

**Ubuntu 터미널**에서 GitHub의 검증된 APK, 원본 YAMNet 모델과 클래스 맵을 내려받습니다. 각 파일은 확인한 커밋에 고정되어 있으며, 아래 `OK` 세 줄을 확인한 뒤 3절로 넘어갑니다. [CRZ 오디오 앱](https://github.com/13oris/CRZ_AM62x_Android/tree/77a85dd5f8861e1ac585f46f08be9730155f3252/apps/audio-event-recognition) · [팀 YAMNet 저장소](https://github.com/yoonchulroh/CRZ_AM62x_Linux/tree/fdf119554cb6485c70a18982274c2a107b8566a4/overlay/audio-event-recognition/model)

```sh
CRZ_APP="$HOME/crz-audio-app"
APK_URL=https://raw.githubusercontent.com/13oris/CRZ_AM62x_Android/77a85dd5f8861e1ac585f46f08be9730155f3252/apps/audio-event-recognition/dist/crz-audio-event-debug.apk
mkdir -p "$CRZ_APP" &&
wget -O "$CRZ_APP/crz-audio-event-debug.apk" "$APK_URL" &&
(
  cd "$CRZ_APP" &&
  printf '%s  %s\n' dc697a8b5c2ffea5c2c844f55da705c4e168354d61c55a682483a5942f91f8f5 crz-audio-event-debug.apk |
    sha256sum -c -
)
```

```sh
CRZ_MODEL="$HOME/crz-yamnet"
MODEL_URL=https://raw.githubusercontent.com/yoonchulroh/CRZ_AM62x_Linux/fdf119554cb6485c70a18982274c2a107b8566a4/overlay/audio-event-recognition/model
mkdir -p "$CRZ_MODEL" &&
wget -O "$CRZ_MODEL/YAMNet.tflite" "$MODEL_URL/YAMNet.tflite" &&
wget -O "$CRZ_MODEL/yamnet_class_map.csv" "$MODEL_URL/yamnet_class_map.csv" &&
(
  cd "$CRZ_MODEL" &&
  printf '%s  %s\n' \
    141fba1cdaae842c816f28edc4937e8b4f0af4c8df21862ccc6b52dc567993c3 YAMNet.tflite \
    cdf24d193e196d9e95912a2667051ae203e92a2ba09449218ccb40ef787c6df2 yamnet_class_map.csv |
    sha256sum -c -
)
```

APK 다운로드가 어려우면 **Ubuntu 터미널**에서 아래 명령으로 키트의 APK를 복사합니다. 두 APK는 바이트 단위로 일치합니다.

```sh
CRZ_KIT="$HOME/Downloads/CRZ-AM625-Android16-install-kit-v4"
mkdir -p "$HOME/crz-audio-app" &&
cp "$CRZ_KIT/app/dist/crz-audio-event-debug.apk" "$HOME/crz-audio-app/"
```

## 3. 설치 SD 만들기

지워도 되는 microSD에 부트로더·Android 설치 데이터·오디오 앱을 함께 넣습니다. 이후 보드로 옮길 때까지 Ubuntu에서 작업합니다.

1. Mac에 지워도 되는 SD와 USB 리더를 연결합니다. **macOS 27·UTM 5의 Apple Virtualization VM**에서는 Mac 메뉴 막대의 케이블 아이콘(**Virtual Machine Accessories**)에서 리더를 UTM에 할당합니다. 필요하면 UTM 창 상단의 **USB**에서 연결합니다. QEMU VM에서는 **USB Sharing**을 켠 뒤 해당 USB 메뉴를 사용합니다. [UTM USB 안내](https://docs.getutm.app/guest-support/sharing/usb/)
2. 연결이 안 보이면 **Mac 터미널**에서 `diskutil list external physical`로 확인합니다. Mac에서 직접 확인하려면 UTM의 USB 연결을 먼저 해제합니다. Mac과 Ubuntu 어디에도 나타나지 않으면 카드를 리더에 끝까지 넣고 리더를 다시 연결합니다. 재연결 뒤에는 새 장치 번호를 확인합니다. Mac에서 미리 만들어 둔 SD 이미지를 기록할 때 `Device not configured`가 나오면 기록이 중단된 상태입니다. 리더를 다시 연결하고 장치 번호와 전체 기록 바이트 수를 확인합니다.
3. **Ubuntu**에서 아래 명령을 실행해 새로 나타난 USB 디스크를 확인합니다. 예를 들어 29.7G `Mass-Storage`의 이름이 `sdb`라면 전체 디스크는 `/dev/sdb`입니다. 지워도 되는 카드인지 확인하고, 그 아래 파티션에 마운트 경로가 있으면 해당 파티션을 먼저 해제합니다.

```sh
lsblk -o NAME,SIZE,MODEL,TRAN,FSTYPE,TYPE,MOUNTPOINTS
```

**Ubuntu**에서 실제 카드 경로를 입력합니다. 다음 명령은 **선택한 SD의 기존 파티션을 덮어씁니다.**

```sh
printf '지워도 되는 SD 전체 디스크 경로: '
read -r SD
test "$(lsblk -dn -o TYPE,TRAN -- "$SD" | xargs)" = 'disk usb' &&
test "$(lsblk -bdn -o SIZE -- "$SD")" -gt 0 &&
test -z "$(lsblk -nr -o MOUNTPOINTS -- "$SD")" &&
cd "$SDK" &&
sudo bash ./flashall.sh --board am62x-sk --bootloader --sdcard "$SD"
```

`Done preparing bootstrap SD Card`가 나오면 카드를 뺐다가 다시 꽂고 UTM에 연결합니다. 쓰기 직후 리더가 `0B`로 나온 것은 스크립트가 카드를 꺼내기 처리했기 때문입니다. 작은 FAT 파티션이 Mac에서 열리지 않으면 Ubuntu에서 계속합니다. [TI 부팅 SD 작성 절차](https://software-dl.ti.com/processor-sdk-android/esd/AM62X/11_00_01/docs/android/Application_Notes_Android_Bootloader_SD_Card.html)

### 3.1 부팅용 FAT에 `boot0.img` 복사

**Ubuntu**에서 `lsblk -o NAME,SIZE,MODEL,TRAN,FSTYPE,TYPE,MOUNTPOINTS`를 실행합니다. SD의 **`vfat` 파티션**이 `sdb1`이면 아래 `FAT` 값은 `/dev/sdb1`입니다. 이 파티션이 이미 **`/mnt/crz-install-sd`**에 마운트되어 있으면 아래 마운트 블록을 건너뛰고 파일 복사 블록부터 실행합니다. 다른 경로에 자동으로 마운트되었다면 해당 파티션을 먼저 해제합니다.

```sh
FAT=/dev/sdb1
test "$(lsblk -dn -o TYPE,FSTYPE -- "$FAT" | xargs)" = 'part vfat' &&
sudo mkdir -p /mnt/crz-install-sd &&
sudo mount "$FAT" /mnt/crz-install-sd
```

파일을 복사하고 비교한 뒤 FAT 파티션을 마운트 해제합니다. **현재 `/mnt/crz-install-sd`에 연결된 SD 파티션 이름을 `FAT`에 적습니다.**

```sh
FAT=/dev/sdb1
CRZ="${CRZ:-$HOME/crz-android16-install}"
WORK="$CRZ/CRZ-generated"
SDK="$CRZ/flash/AM62x_userdebug_11.00.01_emmc"
test "$(findmnt -rn -o SOURCE --mountpoint /mnt/crz-install-sd)" = "$FAT" &&
cmp "$SDK/tiboot3-am62x-sk.bin" /mnt/crz-install-sd/tiboot3.bin &&
cmp "$SDK/tispl-am62x-sk.bin" /mnt/crz-install-sd/tispl.bin &&
cmp "$SDK/u-boot-am62x-sk.img" /mnt/crz-install-sd/u-boot.img &&
sudo cp "$WORK/uboot/boot0.img" /mnt/crz-install-sd/boot0.img &&
cmp "$WORK/uboot/boot0.img" /mnt/crz-install-sd/boot0.img &&
sync &&
sudo umount /mnt/crz-install-sd
```

`cmp`는 일치하면 아무것도 출력하지 않습니다. 복사나 비교 중 오류가 났다면 그 오류를 해결한 뒤 이 블록을 다시 실행합니다. 마운트 해제 후 SD를 Ubuntu에 연결한 상태로 다음 단계에 들어갑니다.

### 3.2 설치 데이터용 3번 파티션 만들기

**Ubuntu**에서 `lsblk -o NAME,SIZE,MODEL,TRAN,PARTLABEL,FSTYPE,MOUNTPOINTS`로 SD의 전체 디스크와 마운트 상태를 확인합니다. `sdb1`의 `MOUNTPOINTS`가 `/mnt/crz-install-sd`이면 3.1을 완료해 마운트를 해제합니다. 현재 SD 전체가 `sdb`이면 아래 값을 그대로 사용합니다. 이미 같은 SD에 `crz-install`이라는 이름의 3번 파티션이 보이면 3.3으로 넘어갑니다.

```sh
SD=/dev/sdb
(
  set -e
  if [ "$(lsblk -dn -o TYPE,TRAN -- "$SD" | xargs)" != 'disk usb' ]; then
    printf '%s\n' 'lsblk에서 확인한 SD 전체 디스크 경로를 SD에 입력하세요.' >&2
    exit 1
  fi
  if [ -n "$(lsblk -nr -o MOUNTPOINTS -- "$SD")" ]; then
    lsblk -o NAME,SIZE,MOUNTPOINTS -- "$SD"
    printf '%s\n' 'SD 아래에 연결된 파티션의 마운트를 해제한 뒤 다시 실행하세요.' >&2
    exit 1
  fi
  sudo sgdisk -e "$SD"
  sudo sgdisk -n 3:32768:0 -t 3:8300 -c 3:crz-install "$SD"
  sudo partprobe "$SD"
  sudo udevadm settle
  lsblk -o NAME,SIZE,PARTLABEL,FSTYPE,MOUNTPOINTS -- "$SD"
)
```

마지막 출력에 **`sdb3`와 `PARTLABEL=crz-install`**이 보이면 3.3으로 갑니다. `FSTYPE`은 포맷하기 전까지 비어 있습니다. 앞선 명령에 오류가 있으면 그 출력을 확인합니다. `sdb1`과 `sdb2`까지만 보이면 3번 파티션을 만드는 단계부터 확인합니다.

### 3.3 설치 데이터를 만들고 3번 파티션 포맷

**Ubuntu**에서 3.2의 출력에 나온 SD 전체 디스크를 `SD`에, 이름이 `crz-install`인 3번 파티션을 `DATA`에 적습니다. 아래 예시는 `/dev/sdb`와 `/dev/sdb3`입니다. `mkfs.ext4`는 선택한 3번 파티션을 포맷합니다.

```sh
SD=/dev/sdb
DATA=/dev/sdb3
CRZ="${CRZ:-$HOME/crz-android16-install}"
CRZ_KIT="$HOME/Downloads/CRZ-AM625-Android16-install-kit-v4"
CRZ_DATA="$HOME/crz-android16-sd-data-v4"
(
  set -e
  if [ ! -b "$DATA" ]; then
    printf '3번 파티션 %s이 보이지 않습니다. 3.2에서 먼저 crz-install을 만드세요.\n' "$DATA" >&2
    exit 1
  fi
  if [ "$(lsblk -dn -o PKNAME -- "$DATA")" != "$(basename "$SD")" ] ||
     [ "$(lsblk -dn -o PARTLABEL -- "$DATA")" != crz-install ]; then
    printf '%s\n' '같은 SD 아래의 3번 파티션과 crz-install 이름을 다시 확인하세요.' >&2
    exit 1
  fi
  if [ -n "$(lsblk -dn -o MOUNTPOINTS -- "$DATA")" ] ||
     findmnt -rn --mountpoint /mnt/crz-install-data >/dev/null; then
    printf '%s\n' '3번 파티션과 설치 데이터의 마운트 경로를 확인하고 해제하세요.' >&2
    exit 1
  fi
  python3 "$CRZ_KIT/tools/prepare-sd-emmc.py" "$CRZ" "$CRZ_DATA"
  sudo mkfs.ext4 -L crz-install -O ^64bit,^metadata_csum "$DATA"
  sudo mkdir -p /mnt/crz-install-data
  sudo mount "$DATA" /mnt/crz-install-data
)
```

마운트가 성공하면 파일을 복사하고 읽어 검증합니다.

```sh
sudo cp "$CRZ_DATA"/{install.scr,payload.bin,SHA256SUMS} /mnt/crz-install-data/ &&
(cd /mnt/crz-install-data && sha256sum -c SHA256SUMS) &&
sync
```

모두 `OK`면 같은 파티션의 `app/`에 APK·모델·설치 스크립트·시험용 WAV를 넣습니다. **Ubuntu 터미널**에서 실행합니다.

```sh
CRZ_KIT="$HOME/Downloads/CRZ-AM625-Android16-install-kit-v4"
CRZ_APP="$HOME/crz-audio-app"
CRZ_MODEL="$HOME/crz-yamnet"
SD_APP=/mnt/crz-install-data/app
test "$(findmnt -rn -o SOURCE --mountpoint /mnt/crz-install-data)" = "$DATA" &&
sudo install -d "$SD_APP" &&
sudo install -m 0644 "$CRZ_APP/crz-audio-event-debug.apk" \
  "$CRZ_KIT/app/tools/install_from_sd.sh" "$CRZ_MODEL/YAMNet.tflite" \
  "$CRZ_MODEL/yamnet_class_map.csv" "$CRZ_KIT/app/test/CRZ-YAMNet-test.wav" "$SD_APP/" &&
(
  set -o pipefail
  cd "$SD_APP" &&
  sha256sum crz-audio-event-debug.apk YAMNet.tflite yamnet_class_map.csv install_from_sd.sh CRZ-YAMNet-test.wav |
    sudo tee SHA256SUMS >/dev/null
) &&
(cd "$SD_APP" && sha256sum -c SHA256SUMS) &&
sync &&
sudo umount /mnt/crz-install-data
```

다섯 파일이 모두 `OK`이고 마운트가 해제되면 microSD를 꺼냅니다.

## 4. SD에서 U-Boot 확인

1. **보드 전원을 끕니다.** 설치 SD를 넣고 SW1을 번호 **1→4 순서로 ON–ON–ON–OFF**로 맞춥니다.
2. 보드의 **디버그 UART 콘솔**에 어댑터를 연결하고, 어댑터 USB 쪽을 Mac에 꽂습니다. 핀형 TTL 어댑터는 보드 사양과 신호 전압을 맞춘 뒤 GND·TX·RX 세 선을 연결합니다. GND는 공통, TX와 RX는 교차 연결합니다. UART의 속도는 115200입니다.
3. **Mac 터미널**에서 `ls /dev/cu.*`를 실행합니다. 실제 어댑터 경로를 입력해 `screen`을 열거나 이미 열린 UART 창을 사용합니다.

```sh
printf 'Mac의 UART 어댑터 전체 경로: '
read -r UART
screen -S crz-uart "$UART" 115200
```

4. UART 창을 열어 둔 상태에서 보드 전원을 켭니다. 카운트다운이 보이면 키를 눌러 **`=>`** 프롬프트로 들어갑니다.
5. **보드 UART**에서 아래를 한 줄씩 실행합니다.

```text
mmc list
fatls mmc 1:1 /
fatload mmc 1:1 0x82000000 boot0.img
crc32 0x82000000 0x400000
```

eMMC가 `0`, SD가 `1`이고 `4194304 bytes read`와 CRC32 **`67b09326`**이 나오면 설치 SD 확인을 마친 것입니다. 기존 복구용 SD로 비교 중이라면 `=>`와 `mmc list`까지 확인합니다. 초기 `mmc block read error`나 EEPROM 경고 후에도 위 확인이 통과하면 진행할 수 있습니다. 두 번째 SPL에서 `-110`으로 멈추고 `=>`가 나오지 않으면 UART 로그를 보존합니다.

## 5. 새 보드의 eMMC에 Android 쓰기

**보드 UART**에서 `mmc dev 0 0`과 `mmc info`를 실행해 eMMC가 `0`이고 블록 길이가 512바이트, boot 파티션이 4 MiB인지 확인합니다. 이번에 확인한 보드의 eMMC는 7.3 GiB입니다. 설치용 SD의 FAT 파티션에는 검증된 `boot0.img`가 있어야 합니다.

### 5.1 쓰기 전 시험

**보드 UART**에서 아래를 한 줄씩 실행합니다. 시험은 SD에 있는 설치 데이터 전체를 CRC로 확인합니다. 데이터 양에 따라 몇 분이 걸릴 수 있습니다. eMMC에는 쓰지 않습니다.

```text
setenv crz_confirm
ext4load mmc 1:3 0x81000000 /install.scr && source 0x81000000:installer
```

처음에 `CRZ_INSTALL_A_ONLY`, 마지막에 `CRZ_SD_PREFLIGHT_OK`가 나와야 합니다. 첫 문구가 빠지면 최신 설치 키트로 3절의 설치 데이터를 다시 준비합니다.

### 5.2 첫 설치 실행

**처음 받은 보드의 eMMC에 설치할 때 실행합니다.** UART의 `mmc info`에서 대상이 eMMC인지 확인합니다. 이 단계는 eMMC의 파티션 표와 기존 Android·사용자 데이터를 초기화합니다. U-Boot가 SD 데이터 전체를 먼저 검사한 뒤 eMMC에 기록합니다. 기록한 데이터는 바로 다시 읽어 비교합니다. 쓰기 중에는 전원과 SD를 그대로 둡니다. 중간의 `CRZ_SD_PREFLIGHT_OK`는 읽기 검사 통과를 뜻합니다. 마지막에 `CRZ_EMMC_IMAGES_OK`와 `=>`가 나올 때까지 기다립니다.

```text
setenv crz_confirm CRZ-WIPE-EMMC
ext4load mmc 1:3 0x81000000 /install.scr && source 0x81000000:installer
```

`CRZ_*_FAILED` 또는 쓰기 오류가 나오면 `setenv crz_confirm`으로 쓰기 확인값을 지우고 마지막 출력을 확인합니다. TI의 기본 userdata 이미지는 펼치면 약 9.9 GiB로 이 보드의 eMMC보다 큽니다. 설치 데이터는 새 userdata를 위한 빈 헤더를 기록합니다. 첫 Android 부팅에서 이 보드 용량에 맞춰 F2FS를 새로 만들고 파일 암호화를 초기화하는 것을 실물에서 확인했습니다.

## 6. eMMC의 부트로더 기록

**보드 UART**에서 `CRZ_EMMC_IMAGES_OK`를 확인한 뒤 아래를 한 줄씩 실행합니다.

```text
mmc dev 0 0
mmc info
fatload mmc 1:1 0x82000000 boot0.img
crc32 0x82000000 0x400000
```

`mmc info`에서 eMMC의 512바이트 블록과 4 MiB boot 파티션을 확인합니다. `fatload`는 `4194304 bytes read`, CRC32는 **`67b09326`**이어야 합니다.

**보드 UART**에서 `mmc dev 0 1`을 먼저 실행합니다. **`mmc0(part 1)` 또는 `partitions #1`** 출력으로 하드웨어 파티션 1이 선택된 뒤에만 아래 네 줄을 한 줄씩 실행합니다.

```text
mmc write 0x82000000 0 0x2000
mmc read 0x83000000 0 0x2000
crc32 0x83000000 0x400000
cmp.b 0x82000000 0x83000000 0x400000
```

읽어 온 CRC32가 **`67b09326`**이고 `cmp.b`에서 4,194,304바이트가 일치하면 **보드 UART**에서 부팅 대상을 설정하고 슬롯 상태를 확인합니다.

```text
mmc dev 0 0
mmc bootbus 0 2 0 0
mmc partconf 0 1 1 0
mmc partconf 0
bcb ab_select crz_slot mmc 0#misc --no-dec
printenv crz_slot
bcb ab_dump mmc 0#misc
```

`BOOT_ACK=1`, `BOOT_PARTITION_ENABLE=1`, `PARTITION_ACCESS=0`과 선택 슬롯 A를 확인합니다. 새 설치는 `misc`에 A 슬롯만 부팅 가능하게 기록합니다. `bcb ab_dump`에서 CRC `Valid`, A 우선순위 15·잔여 7·성공 표시 0, B 우선순위 0·잔여 0을 확인합니다. `Invalid CRC-32 ... re-initializing A/B metadata`가 나오거나 B의 우선순위가 0이 아니면 3절의 설치 데이터와 `CRZ_INSTALL_A_ONLY` 출력부터 확인합니다. 이 SDK의 B에는 부팅에 필요한 `system_b`가 없습니다. A가 부팅에 실패해 성공 표시가 0이고 잔여 2가 되면, 다음 시도 전에 원인 확인과 잔여 시도 복구를 먼저 진행합니다.

## 7. SD 없이 Android 첫 부팅

1. 쓰기가 끝난 `=>` 상태에서 보드 전원을 끕니다. **SD를 빼고 SW1을 1→4 순서로 OFF–ON–ON–OFF**로 맞춥니다.
2. UART를 연결한 채 보드 전원을 켭니다. 처음 설치한 경우 Android의 저장공간 초기화가 끝날 때까지 기다립니다. 이 이미지 조합은 CRZ GP 보드의 AVB unlocked 상태에서 확인했습니다. SD를 뺀 상태에서 SPL의 `MMC: no card present`는 이후 `Trying to boot from MMC1`을 거쳐 eMMC 부팅으로 이어지면 정상입니다.
3. **보드 UART의 Android 셸**에서 아래 값을 확인합니다.

```sh
getprop sys.boot_completed
getprop ro.build.version.release
getprop ro.boot.slot_suffix
getprop ro.crypto.state
```

결과가 각각 **`1`, `16`, `_a`, `encrypted`**이고 LCD가 켜지면 부팅 확인을 마친 것입니다. 새 저장공간의 앱 초기화에는 약 2분 이상 걸릴 수 있습니다.

`enablefilecrypto_failed` 또는 재부팅 반복이 나타나면 UART 로그를 남기고 그 지점에서 멈춥니다. 이전 보드의 암호화 키나 userdata를 복사하기 전에 현재 보드의 오류를 확인합니다. [기존 복구 기록](verification/porting-history.md)

첫 부팅 중 화면이 검고 UART 출력까지 멈춘 경우, `enablefilecrypto`가 상태 0으로 끝났는지 로그에서 확인합니다. 파일 암호화 초기화가 끝났다면 eMMC 모드에서 U-Boot까지만 다시 들어가 `bcb ab_dump mmc 0#misc`로 슬롯 상태와 횟수를 확인한 뒤 U-Boot에서 `run bootcmd`로 기본 부팅을 한 번 재시도할 수 있습니다.

### 7.1 10.1인치 LCD의 홈 화면 설정

새 사용자 영역의 기본 밀도는 240입니다. 아래 명령을 **보드 UART의 Android 셸**에서 실행해 1280×800 LCD에 160 밀도와 3버튼 내비게이션을 적용합니다.

```sh
su 0 cmd overlay enable-exclusive --category com.android.internal.systemui.navbar.threebutton
su 0 wm density 160
wm density
```

`Override density: 160`과 화면 하단의 뒤로·홈·최근 앱 버튼을 확인합니다. 홈 아이콘이 보이지 않으면 **설정이 완전히 열린 뒤** 홈으로 돌아옵니다. 또는 아래 두 줄을 UART에서 한 줄씩 실행합니다. 첫 명령의 `Complete`를 본 다음 두 번째 줄을 실행합니다.

```sh
am start -W -a android.settings.SETTINGS
input keyevent KEYCODE_HOME
```

실물에서 이 전환 뒤 홈 검색창 또는 기본 앱 아이콘이 다시 보였습니다. 냉간 부팅 직후 빈 홈 화면은 다시 나타날 수 있습니다.


## 8. 같은 SD에서 오디오 앱 설치

1. Android 홈이 뜨고 `getprop sys.boot_completed`가 `1`이면, 전원과 eMMC 스위치는 유지한 채 **같은 설치 microSD를 보드에 다시 넣습니다.**
2. **보드 UART의 Android 셸**에서 SD를 확인합니다. 이 보드에서는 순서대로 `MMC`, `SD`가 나오고 `/dev/block/mmcblk1p3`가 있어야 합니다.

```sh
su 0 cat /sys/class/block/mmcblk0/device/type /sys/class/block/mmcblk1/device/type
ls -l /dev/block/mmcblk1p3
```

3. **보드 UART**에서 SD의 세 번째 파티션을 읽기 전용으로 열고 설치합니다. 마운트가 성공한 뒤 다음 줄을 실행합니다.

```sh
su 0 mkdir -p /mnt/crz-install-sd
su 0 mount -t ext4 -o ro,noload /dev/block/mmcblk1p3 /mnt/crz-install-sd
su 0 sh /mnt/crz-install-sd/app/install_from_sd.sh /mnt/crz-install-sd
```

설치 스크립트가 APK와 모델 파일을 검증한 뒤 `Success`를 출력하고 **CRZ Audio Events**를 엽니다. 화면 상단의 장치 이름은 공용 설정의 값이므로 기본값에 `(Linux)`가 표시될 수 있습니다. 테스트 WAV를 앱 내부에 `replay.wav`로 복사한 뒤 SD를 마운트 해제합니다. 앱·모델·테스트 WAV는 Android 내부 저장공간에 저장됩니다. 마운트 해제 뒤 SD를 꺼냅니다.

```sh
(
  set -o pipefail
  su 0 cat /mnt/crz-install-sd/app/CRZ-YAMNet-test.wav |
    run-as kr.crz.audio sh -c 'cat > files/replay.wav' >/dev/null 2>&1
) &&
su 0 umount /mnt/crz-install-sd
```

### 8.1 동작 확인

- **데모** · 첫 실행에 전체 화면 안내가 뜨면 **Got it**을 누릅니다. 앱에서 **시뮬레이션 → 예시 이벤트**를 눌러 빨간 `SIREN` 경고 화면을 확인합니다. 경고 화면을 터치해 닫습니다.
- **YAMNet 모델 확인** · 시뮬레이션을 실행 중이면 **정지**를 누른 뒤 **WAV 비교**를 누릅니다. 준비해 둔 3초 무음의 `replay.wav`로 추론합니다. 성공하면 `WAV 완료 · 5 프레임 · wav_scores.csv`가 표시됩니다.
- **실시간 인식** · USB 마이크를 보드 USB-A에 꽂고 앱에서 녹음 권한을 허용합니다. USB 마이크 한 대를 연결한 상태에서 앱의 **USB 녹음 시작**을 누릅니다. 등록된 소리를 재생해 감지 결과가 표시되는지 확인합니다.
### 8.2 MQTT 브로커 실행과 Mac·iPhone 수신 확인

Android 앱은 보드 안의 `127.0.0.1:1883`으로 이벤트를 보냅니다. 보드에서 별도 브로커를 실행하면 Mac과 iPhone이 보드의 LAN 주소로 접속해 `audio-event` 토픽을 구독할 수 있습니다. 시험에는 보드의 유선 LAN, 기존 UART와 같은 로컬 네트워크에 연결된 Mac·iPhone을 사용합니다.

**1. 보드의 IP와 MQTT 포트 확인**

**보드 UART**에서 Android가 실행 중이고 `console:/ $`가 보일 때 실행합니다.

```sh
ip -4 addr show
su 0 ss -ltn | grep ':1883'
```

`eth0` 또는 `eth1`의 `inet` 값을 확인합니다. 아래 Mac 명령에서 이 주소를 입력합니다. `ss` 출력이 비어 있으면 2단계에서 브로커를 준비합니다. 이미 `0.0.0.0:1883`으로 실행 중이면 그 브로커를 사용해 3단계부터 연결을 확인합니다. 마이크 없이 시뮬레이션을 시험하려면 2단계에서 앱의 테스트 발행을 켭니다. 기존에 이 매뉴얼의 방법으로 브로커를 실행했다면 UART 창에서 `Ctrl+C`를 눌러 Android 프롬프트로 돌아온 뒤 2단계를 진행합니다.

**2. Mac에서 브로커를 보내고 보드 UART에서 실행**

**Mac 터미널**에서 GitHub의 MQTT 추가 패키지를 한 번 내려받고 홈 폴더에 풉니다. 이 ZIP에는 ARM64 브로커, `broker.ini`, 전송 스크립트, Mac 수신 클라이언트가 들어 있습니다. [MQTT 추가 패키지 ZIP](https://raw.githubusercontent.com/13oris/CRZ_AM62x_Android/main/packages/CRZ-AM625-MQTT.zip)

```sh
CRZ_MQTT_ZIP="$HOME/CRZ-AM625-MQTT.zip"
curl -fL -o "$CRZ_MQTT_ZIP" \
  'https://raw.githubusercontent.com/13oris/CRZ_AM62x_Android/main/packages/CRZ-AM625-MQTT.zip' &&
printf '%s  %s\n' 'e3f68f1867f90995197855bc1e088ff8de05c85713d8f410ab5288568a2244fb' "$CRZ_MQTT_ZIP" | shasum -a 256 -c - &&
unzip -n "$CRZ_MQTT_ZIP" -d "$HOME" &&
(cd "$HOME/CRZ-AM625-MQTT" && shasum -a 256 -c SHA256SUMS)
```

마지막에 패키지 안의 모든 파일이 `OK`로 표시되면 준비가 끝난 것입니다. 브로커가 이미 실행 중인 경우에도 Mac에서 Python 클라이언트를 처음 사용할 때는 이 다운로드 명령을 실행한 뒤 3단계로 이동합니다. Mac 터미널에서 `python3 --version`으로 Python 3이 설치된 것도 확인합니다.

UART 창을 Android 프롬프트에 둡니다. **별도의 Mac 터미널**에서 아래를 실행합니다. `screen -ls` 결과의 세션 이름이 `crz-uart`와 다르면 `--session` 값을 바꿉니다.

```sh
printf '1단계에서 확인한 보드 IPv4: '
read -r CRZ_BOARD_IP
cd "$HOME/CRZ-AM625-MQTT" &&
screen -ls &&
python3 send_broker.py "$CRZ_BOARD_IP" --session crz-uart --simulation
```

파일 두 개의 `Verified on board`가 나오면 전송과 읽기 검증이 끝난 것입니다. `--simulation`은 앱에 예시 이벤트의 MQTT 발행을 설정하고 앱을 다시 엽니다. USB 마이크로 실시간 감지를 시험할 때는 이 옵션을 생략해도 됩니다.

**보드 UART**에서 실행합니다.

```sh
/data/local/tmp/crz-aer-broker -c /data/local/tmp/crz-broker.ini
```

`MQTT broker listening on 0.0.0.0:1883`이 나오면 UART 창을 열어 둡니다. 시험을 마칠 때 UART 창에서 `Ctrl+C`를 누르면 브로커가 종료됩니다. 보드를 재부팅한 뒤에는 같은 실행 명령으로 브로커를 다시 시작합니다.

**3. Mac과 iPhone에서 구독**

- **Mac** · 별도의 Mac 터미널에서 아래를 실행하고 `subscribed to audio-event`가 나오면 창을 열어 둡니다. 파일은 바탕화면 접근 권한이 필요 없는 홈 폴더 경로에 있습니다.

  ```sh
  printf '1단계에서 확인한 보드 IPv4: '
  read -r CRZ_BOARD_IP
  python3 -u "$HOME/CRZ-AM625-MQTT/mqtt_client.py" "$CRZ_BOARD_IP" 1883
  ```

- **iPhone** · MQTTAnalyzer에서 브로커를 추가합니다. 호스트는 **보드 IPv4**, 포트는 **1883**, 프로토콜은 **MQTT 3.1.1 over TCP**를 선택합니다. 이 LAN 데모 설정에서는 TLS를 끄고 사용자명과 비밀번호는 비웁니다. 로컬 네트워크 권한을 허용한 뒤 **`audio-event`**를 구독합니다. [MQTTAnalyzer](https://apps.apple.com/kr/app/mqttanalyzer/id1493015317)

**4. 예시 이벤트 발행과 결과 확인**

구독을 켜 둔 상태로 보드 앱에서 **시뮬레이션 → 예시 이벤트**를 누릅니다. Mac에서는 `Siren detected` 팝업과 음성, iPhone에서는 `class: Siren`, `event_id`, `score`가 들어 있는 JSON을 확인합니다. 시뮬레이션을 이미 시작했다면 앱 오른쪽 아래 MQTT 상태가 연결로 바뀐 후 예시 이벤트를 발생시킵니다. 실시간 시험에서는 **USB 녹음 시작**을 누르고 관심 소리가 감지되는지 확인합니다. WAV 비교는 파일 추론 시험에 사용합니다.

Mac에서 `Connection refused`가 나오면 보드 UART에서 브로커가 대기 중인지 확인합니다. `Operation not permitted`가 나오면 Mac 명령의 클라이언트 경로가 `$HOME/CRZ-AM625-MQTT/mqtt_client.py`인지 확인합니다. 구독은 되는데 메시지가 없으면 보드 IP와 토픽, `--simulation` 적용 여부를 확인합니다. [MQTT 메시지 명세](https://github.com/yoonchulroh/CRZ_AM62x_Linux/blob/fdf119554cb6485c70a18982274c2a107b8566a4/overlay/audio-event-recognition/spec/mqtt_spec.md)

Mac에서 실물 보드 브로커에 연결해 `audio-event` 구독 응답까지 확인했습니다. 별도 ARM64 시험에서는 `Siren` JSON의 발행과 구독을 확인했습니다. iPhone 실물 수신 결과는 이 절의 마지막 단계에서 확인할 항목입니다.

## 검증 범위

- 이전 CRZ 실물에서 SD 부트로더를 확인했고, 같은 구성으로 SD 없는 eMMC 냉간 부팅을 검증했습니다.
- 2026-12-02 · TI 원본으로 설치 폴더를 다시 만들어 확인했습니다. 부트로더 및 Android 이미지 열 개가 기존 릴리스와 바이트 단위로 일치했습니다.
- 2026-12-02 · 기존 보드에서 SD를 빼고 eMMC로 냉간 부팅했습니다. UART에서 `sys.boot_completed=1`, Android `16`, 슬롯 `_a`, 암호화 `encrypted`를 확인했습니다.
- 2026-12-02 · 격리된 Ubuntu 22.04에서 가상 USB 카드에 TI 스크립트로 SD를 기록하고, FAT 파일 4개와 raw `tiboot3`를 읽어 검증했습니다.
- 2026-12-02 · 복원한 부트로더로 만든 실물 SD에서 CRZ U-Boot `=>`에 도달했습니다. MMC 번호, FAT 파일 4개, `boot0.img` CRC `67b09326`을 읽어 확인했습니다.
- 2026-12-02 · 같은 SD와 보드로 설치 데이터 2,075,579,392바이트를 708개 구간으로 읽어 CRC를 모두 확인했습니다. UART에서 `CRZ_SD_PREFLIGHT_OK`를 확인했습니다. Mac의 첫 번째 기록은 USB가 끊겨 452,984,832바이트에서 멈췄고, 리더를 다시 연결해 전체 기록한 뒤 시험을 통과했습니다.
- 2026-12-02 · 같은 보드의 eMMC를 다시 설치했습니다. Android 데이터 708개 구간의 읽기 대조, boot0 4 MiB 전량 대조, 새 F2FS 포맷과 `enablefilecrypto` 종료 상태 0을 실물에서 확인했습니다.
- 2026-12-02 · 첫 A 부팅은 사용자 영역 초기화 뒤 멈췄습니다. 재시도 중 동일 우선순위였던 B가 선택돼 `/system` 마운트에 실패했고, 이어 A에서 부팅을 완료했습니다. 이를 반영해 새 키트는 초기 `misc`에서 A만 부팅 가능하게 생성합니다. 새 키트의 `misc`와 CRC를 검증했고, 실물에서는 Android에서 B를 부팅 불가로 표시해 해당 상태를 확인했습니다.
- 2026-12-02 · SD 없이 전원을 끄고 다시 켰습니다. `sys.boot_completed=1`, Android 16, 슬롯 A 성공, B 부팅 불가, 암호화 유지, 화면 밀도 160을 확인했습니다. 3버튼과 터치는 재부팅 후 정상으로 확인했고, 홈 아이콘은 설정이 열린 뒤 홈으로 돌아오는 과정에서 표시를 복구했습니다.
- 2026-12-02 · 같은 설치 SD를 Android에서 읽기 전용으로 마운트해 APK와 YAMNet 모델·클래스 맵을 앱 저장공간에 설치했습니다. 앱 실행, 시뮬레이션 `SIREN` 경고, 무음 WAV의 YAMNet 추론 5프레임과 `wav_scores.csv` 생성을 실물에서 확인했습니다. 실시간 USB 마이크 입력은 별도 시험 항목입니다.
