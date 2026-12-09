#!/usr/bin/env python3
"""CRZ AM625 Android 16 source build.

setup: unpack the TI SDK 11.00.01 downloads into a work folder and apply the CRZ patches.
build: build U-Boot, the CRZ kernel modules and DTB, repack the CRZ Android images and
       assemble an install kit from the work folder, so edits there reach the kit.
"""

import argparse
import hashlib
import importlib.util
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from crzlib.common import CrzError, require, run, say, sha256  # noqa: E402
from crzlib.firmware import boot_components, fit_images, split_cert  # noqa: E402
from crzlib.image_formats import Ext4Text, LogicalPartition, SparseImage, VendorBoot, align, le  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
SDK = REPO / "sdk"
TOOLS = SDK / "tools"
STOCK_NAME = "AM62x_userdebug_11.00.01_emmc"
TI_URL = "https://dr-download.ti.com/software-development/software-development-kit-sdk/MD-8cVNlmT7Aa/11.00.01/"
CLANG_URL = ("https://android.googlesource.com/platform/prebuilts/clang/host/linux-x86/+archive/"
             "77c95e8253c2c82ffd4fee92c0ad9f5ac1e8ca04/clang-r536225.tar.gz")
# name: (download file, SHA-256 of the file or None, URL)
DOWNLOADS = {
    "stock": ("AM62x_userdebug_11.00.01_emmc.tgz",
              "6bc8b8ff45aa57828b2f341b9d84e6c1d6eda6d09cabc54507fefeca9f69fbb4", TI_URL),
    "u-boot": ("AM62x_11.00.01_Uboot_ef2eb76b65.tgz",
               "19934b5241944a7b41f3124da2cba59a3b5d96df64ce64d4cf84c6710cf144d2", TI_URL),
    "kernel": ("AM62x_11.00.01_Kernel_e9a61e5d36.tgz",
               "806aeb1e57fd9b3a0704a68a6feb7b4b4b9b598c665b0fc8e3c254fff9f33eaa", TI_URL),
    # googlesource builds this archive on request, so its bytes may change; the content is checked instead.
    "clang": ("clang-r536225.tar.gz", None, CLANG_URL),
}
CLANG_BINARY_SHA = ("bin/clang-19", "93d88cfd3d346b0ba009ff4119f9c3b4e642bddedbd08e547bfbe7e27fffa1ed")
TI_CONFIG = SDK / "ti-kernel/kernel_aarch64_dot_config"
TI_SYMVERS = SDK / "ti-kernel/kernel_aarch64_Module.symvers"
TI_KERNEL_SHA = {
    TI_CONFIG: "3bca19bec4dc0ff41f56a3f06ba6e9a49ddd4873950c872c05c60a712d4d2f79",
    TI_SYMVERS: "75e0f16f94c03080a45572ad64535208dbeb433c8232398434051092be1526a1",
}
KERNELRELEASE = "6.12.23-android16-5-gaf4cb0e2168b-4k"
KERNEL_FRAGMENT = "arch/arm64/configs/crz-am625-modules.config"
KERNEL_MODULES = {
    "panel-simple.ko": "drivers/gpu/drm/panel/panel-simple.ko",
    "pwm_bl.ko": "drivers/video/backlight/pwm_bl.ko",
}
KERNEL_DTB = "ti/k3-am625-crz.dtb"
# Symbols that differ only because this build has no Rust toolchain or Android sysroot.
# They change built-in kernel code, which this build never ships, not the module ABI.
TOOLCHAIN_SYMBOLS = re.compile(
    r"CC_VERSION_TEXT|CC_CAN_LINK(_STATIC)?|(CLANG|AS|LD|LLD|GCC|PAHOLE)_VERSION|RUSTC_.*|RUST(_.*)?|"
    r"BINDGEN_VERSION_TEXT|HAVE_RUST|HAVE_CFI_ICALL_NORMALIZE_INTEGERS_RUSTC|ANDROID_BINDER_IPC_RUST|"
    r"ASHMEM_RUST|ASHMEM_C|SG_SPLIT")
# Patch folder -> folder of the work tree it applies to (patch -p1).
PATCH_TARGETS = (
    ("u-boot", "u-boot"),
    ("kernel", "kernel"),
    ("vendor", "android/vendor"),
    ("vendor-boot-header", "android/vendor_boot"),
    ("vendor-boot-ramdisk", "android/vendor_boot/ramdisk"),
)
SEPOLICY_VERSION = 30
SEPOLICY_INPUTS = (
    "system/etc/selinux/plat_sepolicy.cil",
    "system/etc/selinux/mapping/202504.cil",
    "system/etc/selinux/plat_sepolicy_genfs_202504.cil",
    "system_ext/etc/selinux/system_ext_sepolicy.cil",
    "system_ext/etc/selinux/mapping/202504.cil",
    "product/etc/selinux/product_sepolicy.cil",
    "product/etc/selinux/mapping/202504.cil",
    "vendor/etc/selinux/plat_pub_versioned.cil",
)
VENDOR_POLICY = "etc/selinux/vendor_sepolicy.cil"
PRECOMPILED_POLICY = "etc/selinux/precompiled_sepolicy"
BOOT0_LAYOUT = (("tiboot3.bin", 0), ("tispl.bin", 0x80000), ("u-boot.img", 0x280000))
BOOT0_SIZE = 4 << 20
class Work:
    def __init__(self, path):
        self.root = path
        self.stock = path / "stock" / STOCK_NAME
        self.uboot = path / "u-boot"
        self.kernel = path / "kernel"
        self.clang = path / "toolchains/clang-r536225"
        self.android = path / "android"
        self.out = path / "out"
        self.logs = self.out / "logs"


def work_folder(text, create=False):
    path = Path(text).expanduser().absolute()
    require(not any(c.isspace() for c in str(path)), f"작업 폴더 경로에 공백이 없어야 합니다: {path}")
    require(not path.is_relative_to(REPO) and not REPO.is_relative_to(path),
            f"작업 폴더는 이 저장소 밖에 두어야 합니다: {path}")
    if create:
        path.mkdir(parents=True, exist_ok=True)
    require(path.is_dir(), f"작업 폴더가 없습니다. 먼저 ./setup.sh {path} 를 실행해 주세요.")
    return Work(path.resolve())


def patches(group):
    return sorted((SDK / "patches" / group).glob("[0-9][0-9][0-9][0-9]-*.patch"))


def patched_files(group):
    """Existing files (relative to the patch root) that the patches of a group modify."""
    names = []
    for path in patches(group):
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith("--- a/"):
                names.append(line[6:].split("\t")[0])
    return sorted(set(names))


def apply_patches(group, target):
    for path in patches(group):
        say(f"  패치 적용: {path.relative_to(REPO)}")
        try:
            run("patch", "-p1", "--forward", "--batch", "--no-backup-if-mismatch", "-s", "-d", target, "-i", path)
        except subprocess.CalledProcessError as exc:
            raise CrzError(f"패치가 적용되지 않습니다: {path.relative_to(REPO)}") from exc


def unpack(archive, destination, top=None, strip=False):
    """Extract into destination atomically; top is the archive's single top folder."""
    temp = destination.with_name(destination.name + ".tmp")
    shutil.rmtree(temp, ignore_errors=True)
    temp.mkdir(parents=True)
    run("tar", "-xzf", archive, "-C", temp, "--no-same-owner")
    source = temp / top if top else temp
    require(source.is_dir(), f"압축 파일의 내용이 예상과 다릅니다: {archive}")
    return temp, source


# ---------------------------------------------------------------- setup

def find_download(folder, name):
    """The download, also under the name a browser gives it (e.g. googlesource's
    linux-x86-<commit>-clang-r536225.tar.gz) or with a copy suffix such as " (1)"."""
    if (folder / name).is_file():
        return folder / name
    stem = name.removesuffix(".tar.gz").removesuffix(".tgz")
    suffix = name[len(stem):]
    found = sorted((p for p in folder.glob(f"*{stem}*{suffix}") if p.is_file()),
                   key=lambda p: p.stat().st_mtime, reverse=True)
    return found[0] if found else None


def setup(args):
    work = work_folder(args.work, create=True)
    downloads = Path(args.downloads).expanduser()
    say(f"작업 폴더: {work.root}")
    files = {}
    missing = []
    for key, (name, digest, url) in DOWNLOADS.items():
        files[key] = find_download(downloads, name)
        if files[key] is None:
            missing.append(f"  {name}\n    {url + name if url == TI_URL else url}")
    require(not missing, "다음 파일을 내려받아 " + str(downloads) + " 폴더에 넣어 주세요.\n" + "\n".join(missing))

    say("[1/6] 내려받은 파일을 확인합니다.")
    for key, (name, digest, _) in DOWNLOADS.items():
        if digest:
            require(sha256(files[key]) == digest,
                    f"{name} 파일이 올바르지 않습니다(SHA-256 불일치). 다시 내려받아 주세요.")

    def step(number, label, target, make):
        say(f"[{number}/6] {label}")
        if target.exists():
            say(f"  이미 있으므로 그대로 둡니다: {target}")
            return
        make()

    def stock():
        temp, source = unpack(files["stock"], work.stock.parent, STOCK_NAME)
        temp.rename(work.stock.parent)

    def tree(key, top, target):
        def make():
            temp, source = unpack(files[key], target, top)
            apply_patches(key, source)
            source.rename(target)
            shutil.rmtree(temp)
        return make

    def clang():
        temp, source = unpack(files["clang"], work.clang)
        name, digest = CLANG_BINARY_SHA
        require((source / name).is_file() and sha256(source / name) == digest,
                f"{DOWNLOADS['clang'][0]} 내용이 Clang r536225와 다릅니다. 다시 내려받아 주세요.")
        work.clang.parent.mkdir(parents=True, exist_ok=True)
        temp.rename(work.clang)

    step(2, "TI eMMC 배포본을 풉니다.", work.stock.parent, stock)
    step(3, "TI U-Boot 소스를 풀고 CRZ 패치를 적용합니다.", work.uboot, tree("u-boot", "u-boot-2025.01", work.uboot))
    step(4, "TI 커널 소스를 풀고 CRZ 패치를 적용합니다.", work.kernel, tree("kernel", "android-6.12", work.kernel))
    step(5, "Android Clang r536225를 풉니다.", work.clang, clang)
    step(6, "CRZ가 바꾸는 Android 파일을 순정 이미지에서 꺼내 패치합니다.", work.android, lambda: setup_android(work))
    say(f"준비가 끝났습니다. ./build.sh 로 설치 키트를 만드세요.")


def setup_android(work):
    temp = work.android.with_name("android.tmp")
    shutil.rmtree(temp, ignore_errors=True)
    vendor_dir, boot_dir = temp / "vendor", temp / "vendor_boot"
    with (work.stock / "super.img").open("rb") as stream:
        vendor = Ext4Text(LogicalPartition(SparseImage(stream), "vendor_a"))
        for name in patched_files("vendor"):
            write(vendor_dir / name, vendor.read(name))
    stock_boot = VendorBoot((work.stock / "vendor_boot.img").read_bytes())
    write(boot_dir / "cmdline.txt", (stock_boot.cmdline + "\n").encode("ascii"))
    records = {name: data for name, _, _, data in stock_boot.records()}
    for name in patched_files("vendor-boot-ramdisk"):
        write(boot_dir / "ramdisk" / name, records[name])
    for group, target in PATCH_TARGETS[2:]:
        apply_patches(group, temp / Path(target).relative_to("android"))
    temp.rename(work.android)


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


# ---------------------------------------------------------------- build helpers

def logged(work, name, *argv, cwd=None, env=None):
    work.logs.mkdir(parents=True, exist_ok=True)
    log = work.logs / f"{name}.log"
    with log.open("a") as stream:
        stream.write("$ " + " ".join(map(str, argv)) + "\n")
        stream.flush()
        result = subprocess.run([str(a) for a in argv], cwd=cwd, env=env, stdout=stream, stderr=subprocess.STDOUT)
    if result.returncode:
        tail = log.read_text(errors="replace").splitlines()[-25:]
        raise CrzError("빌드 명령이 실패했습니다. 전체 기록: " + str(log) + "\n" + "\n".join(tail))


def check_tools():
    needed = ("make", "gcc", "arm-linux-gnueabihf-gcc", "aarch64-linux-gnu-gcc", "bison", "flex", "swig",
              "debugfs", "e2fsck", "lz4", "secilc", "openssl", "pahole")
    missing = [tool for tool in needed if not shutil.which(tool)]
    require(not missing, "필요한 프로그램이 없습니다: " + ", ".join(missing) + ". ./setup.sh를 다시 실행해 주세요.")


def extract_firmware(work, target):
    """TI's own TF-A, OP-TEE, DM, TIFS and TIFS stub, taken from the stock SK bootloader files."""
    tispl = fit_images((work.stock / "tispl-am62x-sk.bin").read_bytes())
    stub_cert, stub_enc = split_cert(tispl["tifsstub-fs"])
    files = {
        "bl31.bin": split_cert(tispl["atf"])[1],
        "tee-raw.bin": split_cert(tispl["tee"])[1],
        "ti-dm/am62xx/ipc_echo_testb_mcu1_0_release_strip.xer5f": split_cert(tispl["dm"])[1],
        "ti-sysfw/ti-fs-stub-firmware-am62x-gp.bin": split_cert(tispl["tifsstub-gp"])[1],
        "ti-sysfw/ti-fs-stub-firmware-am62x-hs-cert.bin": stub_cert,
        "ti-sysfw/ti-fs-stub-firmware-am62x-hs-enc.bin": stub_enc,
    }
    tifs = [data for kind, data in boot_components((work.stock / "tiboot3-am62x-sk.bin").read_bytes()) if kind == 2]
    require(len(tifs) == 1, "순정 tiboot3에서 TIFS 펌웨어를 찾지 못했습니다.")
    files["ti-sysfw/ti-fs-firmware-am62x-gp.bin"] = tifs[0]
    shutil.rmtree(target, ignore_errors=True)
    for name, data in files.items():
        write(target / name, data)
    return files


def build_uboot(work, jobs):
    firmware = work.out / "firmware"
    inputs = extract_firmware(work, firmware)
    r5, a53 = work.out / "u-boot-r5", work.out / "u-boot-a53"
    common = ["make", "-C", work.uboot, "ARCH=arm", f"BINMAN_INDIRS={firmware}", "BINMAN_ALLOW_MISSING=1"]
    r5_make = [*common, f"O={r5}", "CROSS_COMPILE=arm-linux-gnueabihf-"]
    logged(work, "u-boot-r5", *r5_make, "am62x_evm_r5_defconfig")
    logged(work, "u-boot-r5", *r5_make, f"-j{jobs}")
    a53_make = [*common, f"O={a53}", "CROSS_COMPILE=aarch64-linux-gnu-",
                f"BL31={firmware / 'bl31.bin'}", f"TEE={firmware / 'tee-raw.bin'}"]
    logged(work, "u-boot-a53", *a53_make, "am62x_evm_a53_defconfig", "am62x_a53_android.config",
           "am62x_crz_android.config")
    # The CRZ board has 1 GiB RAM (0x80000000-0xbfffffff); TI's SK defaults assume 2 GiB.
    config = config_values((a53 / ".config").read_text())
    for name in ("FASTBOOT_BUF", "AVB_BUF"):
        start, size = int(config.get(f"{name}_ADDR", "0"), 16), int(config.get(f"{name}_SIZE", "0"), 16)
        require(0x80000000 <= start and start + size <= 0xC0000000,
                f"U-Boot CONFIG_{name}_ADDR/SIZE({start:#x}+{size:#x})가 1 GiB RAM 밖입니다. "
                "u-boot/configs/am62x_crz_android.config를 확인해 주세요.")
    logged(work, "u-boot-a53", *a53_make, f"-j{jobs}")
    built = {"tiboot3.bin": r5 / "tiboot3-am62x-gp-evm.bin", "tispl.bin": a53 / "tispl.bin",
             "u-boot.img": a53 / "u-boot.img"}
    # Missing HS-only blobs are allowed, so check that the GP images carry the real TI firmware.
    components = dict(boot_components(built["tiboot3.bin"].read_bytes()))
    require(components.get(2) == inputs["ti-sysfw/ti-fs-firmware-am62x-gp.bin"],
            "만든 tiboot3에 TI TIFS 펌웨어가 들어가지 않았습니다.")
    fit = fit_images(built["tispl.bin"].read_bytes())
    for image, name in (("atf", "bl31.bin"), ("tee", "tee-raw.bin"),
                        ("dm", "ti-dm/am62xx/ipc_echo_testb_mcu1_0_release_strip.xer5f"),
                        ("tifsstub-gp", "ti-sysfw/ti-fs-stub-firmware-am62x-gp.bin")):
        require(split_cert(fit[image])[1] == inputs[name], f"만든 tispl.bin의 {image}가 TI 펌웨어와 다릅니다.")
    return built


def config_values(text):
    values = {}
    for line in text.splitlines():
        if line.startswith("CONFIG_"):
            name, _, value = line.partition("=")
            values[name[7:]] = value
        elif line.startswith("# CONFIG_") and line.endswith(" is not set"):
            values[line[9:-11]] = "n"
    return values


def check_kernel_config(path):
    ti = config_values(TI_CONFIG.read_text())
    new = config_values(path.read_text())
    bad = []
    for name in sorted(set(ti) | set(new)):
        before, after = ti.get(name, "n"), new.get(name, "n")
        if before != after and not (before == "n" and after == "m") and not TOOLCHAIN_SYMBOLS.fullmatch(name):
            bad.append(f"  CONFIG_{name}: TI {before} -> {after}")
    require(not bad, "커널 설정이 TI 순정 커널과 달라집니다. 새 모듈(=m)만 추가할 수 있습니다.\n" + "\n".join(bad))


def kernel_exports():
    symbols = {}
    for line in TI_SYMVERS.read_text().splitlines():
        crc, name, *_ = line.split()
        symbols[name] = int(crc, 16)
    return symbols


def elf_sections(blob):
    require(blob[:6] == b"\x7fELF\x02\x01" and le("HH", blob, 16) == (1, 183), "AArch64 커널 모듈이 아닙니다.")
    at, = le("Q", blob, 40)
    width, count, names_at = le("HHH", blob, 58)
    headers = [le("IIQQQQIIQQ", blob, at + n * width) for n in range(count)]
    names = blob[headers[names_at][4]:headers[names_at][4] + headers[names_at][5]]
    return {names[h[0]:].split(b"\0", 1)[0].decode(): blob[h[4]:h[4] + h[5]] for h in headers if h[1] != 8}


def check_module(blob, filename, exports):
    """Every imported symbol CRC must match TI's GKI kernel, and vermagic its release."""
    data = elf_sections(blob)
    imports = {}
    versions = data.get("__versions", b"")
    for i in range(0, len(versions), 64):
        imports[versions[i + 8:i + 64].split(b"\0", 1)[0].decode()] = le("Q", versions, i)[0]
    if "__version_ext_crcs" in data:
        names = data["__version_ext_names"].rstrip(b"\0").split(b"\0")
        for i, name in enumerate(names):
            imports[name.decode()] = le("I", data["__version_ext_crcs"], i * 4)[0]
    wrong = sorted(name for name, crc in imports.items() if exports.get(name) != crc)
    require(imports and not wrong, f"{filename}가 TI 커널과 맞지 않습니다(심볼 CRC): {', '.join(wrong)}")
    info = data[".modinfo"].split(b"\0")
    require(f"vermagic={KERNELRELEASE} SMP preempt mod_unload modversions aarch64".encode() in info,
            f"{filename}의 vermagic이 TI 커널과 다릅니다.")


def build_kernel(work, jobs):
    out, gki = work.out / "kernel", work.out / "kernel-gki"
    for path, digest in TI_KERNEL_SHA.items():
        require(sha256(path) == digest, f"TI 커널 ABI 파일이 바뀌었습니다: {path.relative_to(REPO)}")
    # Android mixed build: modules and DTB from this tree against TI's prebuilt GKI kernel.
    out.mkdir(parents=True, exist_ok=True)
    gki.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(TI_SYMVERS, gki / "vmlinux.symvers")
    (gki / "System.map").touch()
    make = ["make", "-C", work.kernel, f"O={out}", "ARCH=arm64", f"LLVM={work.clang}/bin/", "HOSTCC=gcc",
            "HOSTCXX=g++", f"KERNELRELEASE={KERNELRELEASE}", f"KBUILD_MIXED_TREE={gki}",
            # Module BTF needs TI's vmlinux, which TI does not publish; the kernel loads modules without it.
            "CONFIG_DEBUG_INFO_BTF_MODULES=", f"-j{jobs}"]
    wanted = TI_CONFIG.read_bytes() + (work.kernel / KERNEL_FRAGMENT).read_bytes()
    stamp = out / ".crz-config-input"
    if not (out / ".config").is_file() or not stamp.is_file() or stamp.read_bytes() != wanted:
        write(out / ".config", wanted)
        logged(work, "kernel", *make, "olddefconfig")
        write(stamp, wanted)
    check_kernel_config(out / ".config")
    # Inputs Kleaf normally generates: the KMI symbol list and the GKI protected-module list.
    # Both only shape vmlinux's own exports; the modules built here export nothing.
    write(out / "abi_symbollist.raw", "".join(line.split()[1] + "\n" for line in
                                             TI_SYMVERS.read_text().splitlines()).encode())
    (out / "protected_module_names_list").touch()
    logged(work, "kernel", *make, "modules_prepare")
    logged(work, "kernel", *make, *KERNEL_MODULES.values(), KERNEL_DTB)
    exports = kernel_exports()
    modules = {}
    for name, path in KERNEL_MODULES.items():
        modules[name] = (out / path).read_bytes()
        check_module(modules[name], name, exports)
    return modules, (out / "arch/arm64/boot/dts" / KERNEL_DTB).read_bytes()


# ---------------------------------------------------------------- Android images

def load_avb():
    spec = importlib.util.spec_from_file_location("crz_avbtool", TOOLS / "avb/avbtool.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def build_fec(work):
    target = work.out / "host/fec"
    source = TOOLS / "fec.c"
    if not target.is_file() or target.stat().st_mtime < source.stat().st_mtime:
        target.parent.mkdir(parents=True, exist_ok=True)
        logged(work, "host", "gcc", "-std=c11", "-O2", "-Wall", source, "-lfec", "-lcrypto", "-o", target)
    return target.parent


def tree_files(root):
    return {path.relative_to(root).as_posix(): path.read_bytes()
            for path in sorted(root.rglob("*")) if path.is_file()}


def ramdisk_contents(work, stock_boot, built, super_image):
    """Files to replace or add in the vendor ramdisk; missing modules come from the stock dlkm images."""
    stock = {name for name, *_ in stock_boot.records()}
    files = {name: data for name, data in tree_files(work.android / "vendor_boot/ramdisk").items()}
    load = files.get("lib/modules/modules.load")
    require(load is not None, "android/vendor_boot/ramdisk/lib/modules/modules.load가 없습니다.")
    for module in load.decode().split():
        name = f"lib/modules/{module}"
        if name in files or name in stock:
            continue
        if module in built:
            files[name] = built[module]
            continue
        for partition in ("vendor_dlkm_a", "system_dlkm_a"):
            try:
                files[name] = Ext4Text(LogicalPartition(super_image, partition)).read(name)
                break
            except FileNotFoundError:
                pass
        require(name in files, f"modules.load의 {module}를 빌드 결과나 TI dlkm 이미지에서 찾지 못했습니다.")
    for module, data in built.items():
        name = f"lib/modules/{module}"
        require(name in files, f"빌드한 {module}가 modules.load에 없습니다.")
        files[name] = data
    replacements = {k: v for k, v in files.items() if k in stock}
    additions = {k: v for k, v in files.items() if k not in stock}
    return replacements, additions


def logged_quiet(*argv, env=None):
    result = subprocess.run([str(a) for a in argv], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    require(result.returncode == 0, "명령 실패: " + " ".join(map(str, argv)) + "\n" + result.stdout.decode(errors="replace")[-2000:])


def update_vendor(stock_fs, files, temp):
    """Write changed or new files into the stock vendor ext4 image, keeping metadata and labels."""
    fs = temp / "vendor.img"
    write(fs, stock_fs)
    epoch, = le("I", stock_fs, 1024 + 48)
    env = os.environ | {"LC_ALL": "C", "E2FSPROGS_FAKE_TIME": str(epoch), "SOURCE_DATE_EPOCH": str(epoch)}
    logged_quiet("e2fsck", "-fn", fs, env=env)
    ext4 = Ext4Text(stock_fs)

    def debug(command, modify=False):
        return subprocess.run(["debugfs", *(["-w"] if modify else []), "-R", command, str(fs)], cwd=temp,
                              env=env, check=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout.decode()

    changed = []
    for i, (name, blob) in enumerate(sorted(files.items())):
        target = "/" + name
        try:
            if ext4.read(name) == blob:
                continue
            exists = True
        except FileNotFoundError:
            exists = False
        if exists:
            stat = debug(f"stat {target}")
            mode = re.search(r"Mode:\s+0([0-7]+)", stat)
            owner = re.search(r"User:\s+(\d+)\s+Group:\s+(\d+)", stat)
            require("Type: regular" in stat and mode and owner, f"vendor 파일 정보를 읽지 못했습니다: {name}")
            mode = "0" + format(int(mode.group(1), 8) | 0o100000, "o")
            uid, gid = owner.groups()
            debug(f"ea_get -f {i}.label {target} security.selinux")
            debug(f"rm {target}", modify=True)
        else:
            # A new file takes its folder's SELinux label, root ownership and mode 0644.
            parent = "/" + str(Path(name).parent)
            require("Type: directory" in debug(f"stat {parent}"),
                    f"새 vendor 파일은 이미 있는 폴더에만 추가할 수 있습니다: {name}")
            debug(f"ea_get -f {i}.label {parent} security.selinux")
            mode, uid, gid = "0100644", "0", "0"
        label = (temp / f"{i}.label").read_bytes()
        require(label.startswith(b"u:object_r:"), f"SELinux 라벨을 읽지 못했습니다: {name}")
        write(temp / f"{i}.new", blob)
        debug(f"write {i}.new {target}", modify=True)
        for field, value in (("mode", mode), ("uid", uid), ("gid", gid)):
            debug(f"set_inode_field {target} {field} {value}", modify=True)
        debug(f"ea_set -f {i}.label {target} security.selinux", modify=True)
        debug(f"dump {target} {i}.read")
        require((temp / f"{i}.read").read_bytes() == blob, f"vendor 파일 쓰기 확인 실패: {name}")
        changed.append(name)
    logged_quiet("e2fsck", "-fn", fs, env=env)
    require(fs.stat().st_size == len(stock_fs), "vendor ext4 크기가 달라졌습니다.")
    return fs, changed


def compile_policy(work, super_image, vendor_ext4, temp):
    system = Ext4Text(LogicalPartition(super_image, "system_a"))
    inputs = []
    for name in SEPOLICY_INPUTS:
        if name.startswith("vendor/"):
            data = vendor_ext4.read(name.removeprefix("vendor/"))
        else:
            data = system.read(name if name.startswith("system/") else "system/" + name)
        write(temp / "policy" / name, data)
        inputs.append(temp / "policy" / name)
    policy = temp / "precompiled_sepolicy"
    logged(work, "android", "secilc", "-m", "-M", "true", "-G", "-c", SEPOLICY_VERSION, "-o", policy,
           "-f", temp / "file_contexts", *inputs, work.android / "vendor" / VENDOR_POLICY)
    return policy.read_bytes()


def replace_in_super(source, target, super_image, name, data):
    """Write a copy of a sparse super image with one logical partition's bytes replaced.

    Chunks are split at the partition's extent edges; the replaced ranges become RAW chunks.
    """
    part = LogicalPartition(super_image, name)
    require(len(data) == len(part), f"{name} 크기가 super 파티션과 다릅니다.")
    block = super_image.block
    ranges = []
    for offset, length, physical in part.extents:
        require(physical is not None and physical % block == 0 and length % block == 0,
                f"{name} extent 형식을 지원하지 않습니다.")
        ranges.append((physical, physical + length, offset))
    count = 0
    with source.open("rb") as src, target.open("wb") as dst:
        dst.write(bytes(28))

        def chunk(kind, size, payload=b""):
            nonlocal count
            dst.write(struct.pack("<HHII", kind, 0, size // block, 12 + len(payload)))
            dst.write(payload)
            count += 1

        def raw(read, lo, hi):
            step = 16 << 20
            for at in range(lo, hi, step):
                chunk(0xCAC1, min(step, hi - at), read(at, min(step, hi - at)))

        for index, (end, kind, pos) in enumerate(super_image.chunks):
            start = super_image.starts[index]
            cuts = sorted({start, end} | {x for a, b, _ in ranges for x in (a, b) if start < x < end})
            for lo, hi in zip(cuts, cuts[1:]):
                hit = next((r for r in ranges if r[0] <= lo < r[1]), None)
                if hit:
                    raw(lambda at, n, h=hit: data[h[2] + at - h[0]:h[2] + at - h[0] + n], lo, hi)
                elif kind == 0xCAC1:
                    def read(at, n, pos=pos, start=start):
                        src.seek(pos + at - start)
                        return src.read(n)
                    raw(read, lo, hi)
                elif kind == 0xCAC2:
                    src.seek(pos)
                    chunk(0xCAC2, hi - lo, src.read(4))
                else:
                    chunk(0xCAC3, hi - lo)
        dst.seek(0)
        dst.write(struct.pack("<I4H4I", 0xED26FF3A, 1, 0, 28, 12, block, super_image.size // block, count, 0))


def build_android(work, modules, dtb, images):
    avb = load_avb()
    parser = avb.Avb()
    stock = work.stock

    def parse(path):
        _, header, items, _ = parser._parse_image(avb.ImageHandler(str(path), read_only=True))
        found = {}
        for item in items:
            key = type(item).__name__, getattr(item, "partition_name", getattr(item, "key", ""))
            found[key] = item
        return header, found

    def avbtool(*argv):
        logged(work, "android", sys.executable, TOOLS / "avb/avbtool.py", *argv, env=env)

    env = os.environ | {"PATH": f"{build_fec(work)}{os.pathsep}{os.environ['PATH']}"}
    root_header, root_items = parse(stock / "vbmeta.img")
    boot_id, vendor_id = ("AvbHashDescriptor", "vendor_boot"), ("AvbHashtreeDescriptor", "vendor")
    boot_desc, vendor_desc = root_items[boot_id], root_items[vendor_id]
    android = images / "CRZ-generated/android"
    android.mkdir(parents=True)
    with tempfile.TemporaryDirectory(prefix=".crz-images-", dir=work.out) as scratch, \
            (stock / "super.img").open("rb") as super_stream:
        temp = Path(scratch)
        super_image = SparseImage(super_stream)
        stock_boot = VendorBoot((stock / "vendor_boot.img").read_bytes())
        replacements, additions = ramdisk_contents(work, stock_boot, modules, super_image)
        cmdline = (work.android / "vendor_boot/cmdline.txt").read_text(encoding="ascii").strip()
        boot = temp / "vendor_boot.img"
        write(boot, stock_boot.pack(dtb, replacements, additions, cmdline))
        avbtool("add_hash_footer", "--image", boot, "--partition_name", "vendor_boot",
                "--partition_size", (stock / "vendor_boot.img").stat().st_size, "--salt", boot_desc.salt.hex(),
                "--hash_algorithm", boot_desc.hash_algorithm, "--algorithm", "NONE")

        stock_vendor = LogicalPartition(super_image, "vendor_a")[:]
        vendor_fs = stock_vendor[:vendor_desc.image_size]
        files = tree_files(work.android / "vendor")
        files[PRECOMPILED_POLICY] = compile_policy(work, super_image, Ext4Text(vendor_fs), temp)
        vendor, changed = update_vendor(vendor_fs, files, temp)
        avbtool("add_hashtree_footer", "--image", vendor, "--partition_name", "vendor",
                "--partition_size", len(stock_vendor), "--salt", vendor_desc.salt.hex(),
                "--hash_algorithm", vendor_desc.hash_algorithm, "--block_size", vendor_desc.data_block_size,
                "--fec_num_roots", vendor_desc.fec_num_roots, "--algorithm", "NONE")
        root = android / "vbmeta_a.img"
        avbtool("make_vbmeta_image", "--output", root, "--algorithm", "SHA256_RSA4096",
                "--key", TOOLS / "avb/testkey_rsa4096.pem",
                "--include_descriptors_from_image", stock / "vbmeta.img",
                "--include_descriptors_from_image", boot, "--include_descriptors_from_image", vendor,
                "--rollback_index", root_header.rollback_index,
                "--rollback_index_location", root_header.rollback_index_location,
                "--flags", root_header.flags, "--padding_size", (stock / "vbmeta.img").stat().st_size)
        _, new_items = parse(root)
        require(new_items.keys() == root_items.keys(), "새 vbmeta의 descriptor 목록이 순정과 다릅니다.")
        shutil.copyfile(boot, android / "vendor_boot_a.img")
        for name in ("boot", "init_boot", "dtbo"):
            shutil.copyfile(stock / f"{name}.img", android / f"{name}_a.img")

        super_out = images / "flash" / STOCK_NAME / "super.img"
        super_out.parent.mkdir(parents=True)
        new_vendor = vendor.read_bytes()
        replace_in_super(stock / "super.img", super_out, super_image, "vendor_a", new_vendor)
    with super_out.open("rb") as stream:
        require(hashlib.sha256(LogicalPartition(SparseImage(stream), "vendor_a")[:]).digest() ==
                hashlib.sha256(new_vendor).digest(), "super의 vendor_a 쓰기 확인에 실패했습니다.")
    return changed


def assemble_images(work, bootloaders, images):
    uboot = images / "CRZ-generated/uboot"
    uboot.mkdir(parents=True)
    boot0 = bytearray(BOOT0_SIZE)
    limits = [offset for _, offset in BOOT0_LAYOUT[1:]] + [BOOT0_SIZE]
    for (name, offset), limit in zip(BOOT0_LAYOUT, limits):
        data = bootloaders[name].read_bytes()
        require(offset + len(data) <= limit, f"{name}가 boot0의 자리보다 큽니다.")
        boot0[offset:offset + len(data)] = data
        shutil.copyfile(bootloaders[name], uboot / name)
    write(uboot / "boot0.img", bytes(boot0))
    flash = images / "flash" / STOCK_NAME
    crz = {"tiboot3-am62x-sk.bin": "tiboot3.bin", "tispl-am62x-sk.bin": "tispl.bin", "u-boot-am62x-sk.img": "u-boot.img"}
    for source in sorted(work.stock.iterdir()):
        target = flash / source.name
        if source.name in crz:
            shutil.copyfile(bootloaders[crz[source.name]], target)
        elif not target.exists():
            try:
                os.link(source, target)
            except OSError:
                shutil.copy2(source, target)


def build(args):
    work = work_folder(args.work)
    for path in (work.stock, work.uboot, work.kernel, work.clang, work.android):
        require(path.is_dir(), f"준비되지 않은 작업 폴더입니다({path.name} 없음). 먼저 ./setup.sh {work.root} 를 실행해 주세요.")
    check_tools()
    jobs = args.jobs or os.cpu_count() or 1
    shutil.rmtree(work.logs, ignore_errors=True)
    say(f"작업 폴더: {work.root} (기록: {work.logs})")
    say("[1/4] U-Boot(R5, A53)를 빌드합니다.")
    bootloaders = build_uboot(work, jobs)
    say("[2/4] 커널 모듈과 CRZ 장치 트리를 빌드합니다.")
    modules, dtb = build_kernel(work, jobs)
    say("[3/4] Android 이미지(vendor_boot, vendor, vbmeta, super)를 만듭니다.")
    images = work.out / "images"
    shutil.rmtree(images, ignore_errors=True)
    changed = build_android(work, modules, dtb, images)
    say("  vendor에서 바뀐 파일: " + ", ".join(changed))
    assemble_images(work, bootloaders, images)
    say("[4/4] 설치 키트를 만듭니다.")
    kit = work.root / "CRZ-AM625-Android16-install-kit"
    logged(work, "kit", "bash", REPO / "scripts/package_kit.sh", "--images", images, "--output", kit)
    say(f"설치 키트를 만들었습니다: {kit}")
    say(f"이 폴더에서 설치 안내서 1단계부터 진행하세요: cd {kit} && ./1-prepare-pc.sh")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("setup", help="작업 폴더 준비")
    p.add_argument("work")
    p.add_argument("--downloads", required=True)
    p.set_defaults(func=setup)
    p = commands.add_parser("build", help="설치 키트 빌드")
    p.add_argument("work")
    p.add_argument("--jobs", type=int, default=0)
    p.set_defaults(func=build)
    args = parser.parse_args()
    try:
        args.func(args)
    except CrzError as exc:
        tag = "\033[1;31m[CRZ] 오류:\033[0m" if sys.stderr.isatty() else "[CRZ] 오류:"
        print(f"{tag} {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
