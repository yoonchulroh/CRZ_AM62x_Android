# Shared paths and messages for the CRZ install scripts. Source it; do not run it.
# Each path can be overridden from the environment, e.g. TI_EMMC=/path/to/file.tgz ./1-prepare-pc.sh

CRZ_KIT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
CRZ=${CRZ:-$HOME/crz-android16-install}
CRZ_DATA=${CRZ_DATA:-$HOME/crz-android16-sd-data-v4}
CRZ_MODEL=${CRZ_MODEL:-$HOME/crz-yamnet}
CRZ_LOGS=${CRZ_LOGS:-$HOME/crz-logs}
# The desktop download folder: ~/Downloads, or ~/다운로드 on a Korean desktop.
TI_EMMC=${TI_EMMC:-$(xdg-user-dir DOWNLOAD 2>/dev/null || echo "$HOME/Downloads")/AM62x_userdebug_11.00.01_emmc.tgz}
SDK=$CRZ/flash/AM62x_userdebug_11.00.01_emmc
BOOT0=$CRZ/CRZ-generated/uboot/boot0.img

APP_FILES=(
    "$CRZ_KIT/app/dist/crz-audio-event-debug.apk"
    "$CRZ_KIT/app/tools/install_from_sd.sh"
    "$CRZ_MODEL/YAMNet.tflite"
    "$CRZ_MODEL/yamnet_class_map.csv"
    "$CRZ_KIT/app/test/CRZ-YAMNet-test.wav"
)
MQTT_FILES=(
    "$CRZ_KIT/app/mqtt/aer-broker"
    "$CRZ_KIT/app/mqtt/broker.ini"
    "$CRZ_KIT/app/config/config.ini"
)

if [[ -t 1 ]]; then
    _crz_tag=$'\033[1;36m[CRZ]\033[0m'
    _crz_err=$'\033[1;31m[CRZ] 오류:\033[0m'
else
    _crz_tag='[CRZ]'
    _crz_err='[CRZ] 오류:'
fi

say() { printf '%s %s\n' "$_crz_tag" "$*"; }
die() { printf '%s %s\n' "$_crz_err" "$*" >&2; exit 1; }

# Re-run the calling script with the dialout group when it was granted after login.
crz_need_dialout() {
    local self=$1
    shift
    if ! id -nG | grep -qw dialout && id -nG "$USER" | grep -qw dialout; then
        exec sg dialout -c "$(printf '%q ' bash "$self" "$@")"
    fi
}
