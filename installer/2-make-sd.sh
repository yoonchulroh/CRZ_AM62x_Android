#!/usr/bin/env bash
# 2단계: USB 리더에 넣은 microSD를 설치 SD로 만듭니다. 선택한 SD의 데이터는 모두 지워집니다.
# 사용법: ./2-make-sd.sh [/dev/sdX]
set -euo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/tools/crz-env.sh"

BOOT_MNT=/mnt/crz-install-sd
DATA_MNT=/mnt/crz-install-data

for file in "$SDK/flashall.sh" "$BOOT0" "$CRZ_DATA/install.scr" "$CRZ_DATA/payload.bin" \
    "${APP_FILES[@]}" "${MQTT_FILES[@]}"; do
    [[ -f $file ]] || die "$file 파일이 없습니다. 먼저 ./1-prepare-pc.sh를 실행해 주세요."
done

part() { [[ $1 =~ [0-9]$ ]] && printf '%sp%s\n' "$1" "$2" || printf '%s%s\n' "$1" "$2"; }

# Unmount desktop automounts of the SD; refuse anything mounted elsewhere.
release_sd() {
    local dev mount
    sudo udevadm settle
    while read -r dev mount; do
        [[ -n $mount ]] || continue
        mount=$(printf '%b' "$mount")
        case $mount in
            /media/*|/run/media/*|"$BOOT_MNT"|"$DATA_MNT") sudo umount -- "$dev" ;;
            *) die "$dev이(가) $mount에 마운트되어 있어 중단했습니다. 선택한 디스크가 SD가 맞는지 확인해 주세요." ;;
        esac
    done < <(lsblk -rnpo NAME,MOUNTPOINT -- "$SD")
    [[ -z $(lsblk -rno MOUNTPOINT -- "$SD" | tr -d '\n') ]] || die "SD의 마운트를 해제하지 못했습니다. SD를 쓰고 있는 프로그램을 닫은 뒤 다시 실행해 주세요."
}

cleanup() {
    sudo umount "$BOOT_MNT" "$DATA_MNT" 2>/dev/null || true
    [[ -z ${work:-} ]] || sudo rm -rf -- "$work"
}
trap cleanup EXIT

mapfile -t disks < <(lsblk -dnpo NAME,TYPE,TRAN,SIZE | awk '$2 == "disk" && $3 == "usb" && $4 != "0B" { print $1 }')
(( ${#disks[@]} )) || die "USB 카드 리더의 SD가 보이지 않습니다. 카드를 리더에 끝까지 넣고 리더를 다시 연결해 주세요."

SD=${1:-}
if [[ -z $SD ]]; then
    say "연결된 USB 디스크 목록입니다."
    lsblk -dpo NAME,SIZE,MODEL,TRAN -- "${disks[@]}"
    read -rp "지울 SD의 장치 이름을 입력해 주세요 (예: ${disks[0]#/dev/}): " SD
fi
[[ $SD == /dev/* ]] || SD=/dev/$SD
listed=no
for disk in "${disks[@]}"; do [[ $disk == "$SD" ]] && listed=yes; done
[[ $listed == yes ]] || die "$SD은(는) USB 디스크 목록에 없습니다. 목록에 있는 장치 이름을 입력해 주세요."
say "$SD ($(lsblk -dno SIZE,MODEL -- "$SD" | xargs))의 데이터가 모두 지워집니다."
read -rp "계속하려면 yes를 입력해 주세요: " answer
[[ $answer == yes ]] || die "취소했습니다. SD는 바뀌지 않았습니다."

say "[1/4] SD를 지우고 부트로더를 씁니다."
release_sd
work=$(mktemp -d)
cp -- "$SDK"/{tiboot3-am62x-sk.bin,tispl-am62x-sk.bin,u-boot-am62x-sk.img} "$work/"
# TI's own SD routine, without its final eject so the reader does not need to be reconnected.
sudo bash -c 'set -e; cd "$1"; source "$2"; eject() { :; }; run_sdcard_creation "$3" am62x-sk tiboot3-am62x-sk.bin true' \
    crz "$work" "$SDK/flashall.sh" "$SD" >/dev/null || die "SD에 부트로더를 쓰지 못했습니다. 카드 리더를 다시 연결한 뒤 다시 실행해 주세요."
sync
sudo partprobe -- "$SD"
release_sd

say "[2/4] eMMC에 설치할 부트로더(boot0.img)를 복사합니다."
sudo mkdir -p "$BOOT_MNT"
sudo mount -- "$(part "$SD" 1)" "$BOOT_MNT"
cmp -- "$SDK/tiboot3-am62x-sk.bin" "$BOOT_MNT/tiboot3.bin" &&
cmp -- "$SDK/tispl-am62x-sk.bin" "$BOOT_MNT/tispl.bin" &&
cmp -- "$SDK/u-boot-am62x-sk.img" "$BOOT_MNT/u-boot.img" ||
    die "SD에 쓴 부트로더 파일이 원본과 다릅니다. 다른 microSD로 다시 실행해 주세요."
sudo cp -- "$BOOT0" "$BOOT_MNT/boot0.img"
sync
sudo umount "$BOOT_MNT"

say "[3/4] 설치 데이터 파티션을 만듭니다."
sudo sgdisk -e "$SD" >/dev/null
sudo sgdisk -n 3:32768:0 -t 3:8300 -c 3:crz-install "$SD" >/dev/null
sudo partprobe -- "$SD"
release_sd
DATA=$(part "$SD" 3)
[[ $(lsblk -no PARTLABEL -- "$DATA") == crz-install ]] || die "설치 데이터 파티션(3번)을 만들지 못했습니다. 카드 리더를 다시 연결한 뒤 다시 실행해 주세요."
sudo mkfs.ext4 -q -F -L crz-install -O ^64bit,^metadata_csum -- "$DATA"

say "[4/4] 설치 데이터와 오디오 앱을 복사합니다. 약 2 GB라 몇 분 걸립니다."
sudo mkdir -p "$DATA_MNT"
sudo mount -- "$DATA" "$DATA_MNT"
sudo cp -- "$CRZ_DATA/install.scr" "$CRZ_DATA/SHA256SUMS" "$DATA_MNT/"
sudo dd if="$CRZ_DATA/payload.bin" of="$DATA_MNT/payload.bin" bs=4M oflag=dsync status=progress
sudo install -d "$DATA_MNT/app" "$DATA_MNT/mqtt"
sudo install -m 0644 -- "${APP_FILES[@]}" "$DATA_MNT/app/"
sudo install -m 0644 -- "${MQTT_FILES[@]}" "$DATA_MNT/mqtt/"
sha256sum -- "${APP_FILES[@]}" | sed 's#  .*/#  #' | sudo tee "$DATA_MNT/app/SHA256SUMS" >/dev/null
sha256sum -- "${MQTT_FILES[@]}" | sed 's#  .*/#  #' | sudo tee "$DATA_MNT/mqtt/SHA256SUMS" >/dev/null
sync
sudo umount "$DATA_MNT"

say "SD에 쓴 내용을 다시 읽어 확인합니다."
sudo mount -o ro -- "$DATA" "$DATA_MNT"
for dir in "$DATA_MNT" "$DATA_MNT/app" "$DATA_MNT/mqtt"; do
    (cd "$dir" && sha256sum -c --quiet SHA256SUMS) || die "SD에서 다시 읽은 파일이 원본과 다릅니다. 다른 microSD로 다시 실행해 주세요."
done
sudo umount "$DATA_MNT"
sudo mount -o ro -- "$(part "$SD" 1)" "$BOOT_MNT"
cmp -- "$BOOT0" "$BOOT_MNT/boot0.img" || die "SD에서 다시 읽은 boot0.img가 원본과 다릅니다. 다른 microSD로 다시 실행해 주세요."
sudo umount "$BOOT_MNT"

say "설치 SD가 준비되었습니다."
say "1) 보드 전원이 꺼져 있는지 확인한 뒤, SD를 카드 리더에서 빼서 보드에 넣어 주세요."
say "2) 보드 전원은 아직 켜지 마세요. ./3-install-emmc.sh를 실행하면 전원을 켤 때를 안내합니다."
