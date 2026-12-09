#!/usr/bin/env bash
# 1단계: PC에서 설치에 필요한 파일을 모두 준비합니다. 보드와 SD는 필요 없습니다.
# 다시 실행하면 이미 끝난 작업은 건너뜁니다.
set -euo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/tools/crz-env.sh"

[[ $# == 0 ]] || { echo "사용법: ./1-prepare-pc.sh (인자 없이 실행해 주세요)" >&2; exit 2; }

TI_URL=https://dr-download.ti.com/software-development/software-development-kit-sdk/MD-8cVNlmT7Aa/11.00.01/AM62x_userdebug_11.00.01_emmc.tgz
MODEL_URL=https://raw.githubusercontent.com/yoonchulroh/CRZ_AM62x_Linux/fdf119554cb6485c70a18982274c2a107b8566a4/overlay/audio-event-recognition/model
# Everything step 1-5 and TI's flashall.sh run that is not on every Ubuntu install.
PACKAGES=(zstd python3 wget parted dosfstools mtools gdisk e2fsprogs u-boot-tools)

# Download $1 to $2 unless $2 already has SHA-256 $3.
fetch() {
    local url=$1 dest=$2 sha=$3
    if [[ -f $dest ]] && printf '%s  %s\n' "$sha" "$dest" | sha256sum -c --status -; then
        return
    fi
    wget -q --show-progress -O "$dest.part" "$url" || die "파일을 내려받지 못했습니다. 인터넷 연결을 확인한 뒤 다시 실행해 주세요. ($url)"
    printf '%s  %s\n' "$sha" "$dest.part" | sha256sum -c --status - ||
        die "내려받은 파일이 올바르지 않습니다(SHA-256 불일치). 다시 실행해 주세요. ($url)"
    mv -- "$dest.part" "$dest"
}

say "[1/6] 필요한 Ubuntu 패키지를 설치합니다."
missing=()
for package in "${PACKAGES[@]}"; do
    dpkg-query -W -f='${Status}' "$package" 2>/dev/null | grep -q 'ok installed' || missing+=("$package")
done
if (( ${#missing[@]} )); then
    # A freshly installed Ubuntu often runs automatic updates first; wait for them instead of failing.
    apt=(sudo apt-get -o DPkg::Lock::Timeout=600)
    "${apt[@]}" update
    "${apt[@]}" install -y "${missing[@]}"
fi

say "[2/6] UART를 쓸 수 있도록 사용자를 dialout 그룹에 추가합니다."
if ! id -nG "$USER" | grep -qw dialout; then
    sudo usermod -aG dialout "$USER"
fi

say "[3/6] 설치 키트 파일을 확인합니다."
(cd "$CRZ_KIT" && sha256sum -c --quiet SHA256SUMS) ||
    die "설치 키트 파일이 손상되었습니다. 키트 ZIP을 다시 내려받아 압축을 풀어 주세요."

MARK=$CRZ/.crz-kit-images
if [[ -d $CRZ_KIT/images ]]; then
    # A kit made by build.sh from source carries its images; no TI download is needed.
    say "[4/6] 키트에 들어 있는 소스 빌드 이미지를 준비합니다."
    want=$(cd "$CRZ_KIT" && grep '  images/' SHA256SUMS | sha256sum | cut -d' ' -f1)
    if [[ -f $MARK && $(cat "$MARK") == "$want" ]]; then
        say "이전에 준비한 결과를 그대로 사용합니다. ($CRZ)"
    else
        # Results of an earlier step 1 from another kit would not match these images.
        rm -rf -- "$CRZ" "$CRZ.part" "$CRZ_DATA"
        cp -a -- "$CRZ_KIT/images" "$CRZ.part"
        echo "$want" > "$CRZ.part/.crz-kit-images"
        mv -- "$CRZ.part" "$CRZ"
    fi
else
    say "[4/6] TI 배포본을 내려받아 CRZ 패치를 적용합니다. 몇 분 걸립니다."
    if [[ -f $MARK ]]; then
        # Made from a source-built kit: rebuild from TI's release for this kit.
        rm -rf -- "$CRZ" "$CRZ_DATA"
    fi
    if [[ -d $CRZ ]]; then
        say "이전에 만든 결과를 그대로 사용합니다. ($CRZ)"
    else
        if [[ ! -f $TI_EMMC ]]; then
            mkdir -p -- "$(dirname -- "$TI_EMMC")"
            wget -c -O "$TI_EMMC.part" "$TI_URL" || die "TI 배포본을 내려받지 못했습니다. 인터넷 연결을 확인한 뒤 다시 실행해 주세요. 받던 파일은 이어서 받습니다."
            mv -- "$TI_EMMC.part" "$TI_EMMC"
        fi
        bash "$CRZ_KIT/source-porting/prepare-crz-sdk.sh" "$TI_EMMC" "$CRZ" | sed '/매뉴얼/d'
    fi
fi

say "[5/6] SD에 쓸 Android 설치 데이터를 만듭니다."
if [[ ! -d $CRZ_DATA ]]; then
    python3 "$CRZ_KIT/tools/prepare-sd-emmc.py" "$CRZ" "$CRZ_DATA" >/dev/null
fi
(cd "$CRZ_DATA" && sha256sum -c --quiet SHA256SUMS) ||
    die "설치 데이터가 손상되었습니다. $CRZ_DATA 폴더를 지운 뒤 다시 실행해 주세요."

say "[6/6] 오디오 앱에서 쓰는 YAMNet 모델을 내려받습니다."
mkdir -p -- "$CRZ_MODEL"
fetch "$MODEL_URL/YAMNet.tflite" "$CRZ_MODEL/YAMNet.tflite" \
    141fba1cdaae842c816f28edc4937e8b4f0af4c8df21862ccc6b52dc567993c3
fetch "$MODEL_URL/yamnet_class_map.csv" "$CRZ_MODEL/yamnet_class_map.csv" \
    cdf24d193e196d9e95912a2667051ae203e92a2ba09449218ccb40ef787c6df2

say "PC 준비가 끝났습니다. microSD를 USB 카드 리더에 넣어 PC에 연결한 뒤 ./2-make-sd.sh를 실행해 주세요."
