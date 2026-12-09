"""Build the Android image set with the default directory layout."""

import argparse
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace

from lib.common import MANIFEST, ROOT, ensure_separate, expect_hash, require, sha256, verify_stock
from lib.device import verify_images
from lib.image_build import build_images
from lib.image_formats import Ext4Text, LogicalPartition, SparseImage, VendorBoot
from lib.module_abi import REBUILT_MODULES, kernel_exports, verify_module_abi
from lib.prepare import prepare


def stage_modules(stock, inputs, output):
    profile = MANIFEST["reference_release"]["ramdisk_modules_sha256"]
    reference_boot = inputs / "reference-vendor_boot.img"
    exports_file = inputs / "Module.symvers"
    exports = None
    reference = {}
    if reference_boot.is_file():
        reference = {
            Path(name).name: data for name, _, _, data in VendorBoot(reference_boot.read_bytes()).records()
            if name in {f"lib/modules/{module}" for module in REBUILT_MODULES}
        }
    for name in sorted(REBUILT_MODULES):
        local = inputs / name
        data = local.read_bytes() if local.is_file() else reference.get(name)
        require(data is not None,
                f"{name} 없음. 검증된 CRZ 모듈 2개 또는 reference-vendor_boot.img를 "
                f"{inputs}에 준비하세요. docs/install.md의 모듈 준비를 참고하세요.")
        staged = output / name
        staged.write_bytes(data)
        expected = profile[f"lib/modules/{name}"]
        if not local.is_file():
            expect_hash(staged, expected)
        elif sha256(staged) != expected:
            require(exports_file.is_file(),
                    f"재빌드한 {name} 검증에는 {exports_file}이 필요합니다.")
            if exports is None:
                exports = kernel_exports(exports_file)
            verify_module_abi(data, name, exports)

    with (stock / "super.img").open("rb") as stream:
        sparse = SparseImage(stream)
        for partition, names in (
            ("vendor_dlkm_a", ("edt-ft5x06.ko",)),
            ("system_dlkm_a", ("zram.ko", "zsmalloc.ko")),
        ):
            fs = Ext4Text(LogicalPartition(sparse, partition))
            for name in names:
                path = f"lib/modules/{name}"
                dest = output / name
                dest.write_bytes(fs.read(path))
                expect_hash(dest, profile[path])
    return exports_file if exports is not None else None


def main():
    parser = argparse.ArgumentParser(prog="./build.sh",
                                     description="TI 순정 이미지 기준 검사와 CRZ Android 이미지 재생성")
    parser.add_argument("target", choices=("check", "android"), help="check는 패치 검사, android는 이미지 생성")
    args = parser.parse_args()
    workspace = Path(os.environ.get("CRZ_WORKSPACE") or f"{ROOT}-work").expanduser().resolve()
    stock = workspace / "stock"
    inputs = workspace / "inputs"
    tools = workspace / "tools"
    output = workspace / "android"

    try:
        ensure_separate(workspace, [])
        require((tools / "dtc").is_file(), "./setup.sh를 먼저 실행하세요.")
        os.environ["PATH"] = f"{tools}{os.pathsep}{os.environ['PATH']}"
        require(stock.is_dir(), f"TI 배포본에서 boot.img와 super.img가 있는 내용을 {stock}에 준비하세요.")
        options = dict(android_root=stock, images=None, images_only=True, uboot=None,
                       uboot_archive=None, kernel=None, kernel_archive=None)

        if args.target == "check":
            prepare(SimpleNamespace(**options, check=True, work_dir=None))
            return 0

        require(sys.platform.startswith("linux"), "Android 이미지 재생성은 Ubuntu에서 실행하세요.")
        require(not output.exists(), f"출력 보존 중: {output}. 재빌드하려면 기존 android 폴더를 옮기세요.")
        avbtool = tools / "avbtool.py"
        avb_key = tools / "avb-testkey-rsa4096.pem"
        require(avbtool.is_file() and avb_key.is_file() and shutil.which("fec"),
                "AVB 도구 준비가 완료되지 않았습니다. ./setup.sh를 실행하세요.")
        verify_stock(stock)
        with tempfile.TemporaryDirectory(prefix=".android-", dir=workspace) as temp:
            scratch = Path(temp)
            modules = scratch / "modules"
            modules.mkdir()
            symvers = stage_modules(stock, inputs, modules)
            prepared = scratch / "prepared"
            prepare(SimpleNamespace(**options, check=False, work_dir=prepared))
            build_images(SimpleNamespace(work_dir=prepared, images=stock, modules=modules,
                                         avbtool=avbtool, avb_key=avb_key, output=output,
                                         policy_inputs=None, module_symvers=symvers))
        verify_images(SimpleNamespace(images=output))
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        if isinstance(exc, subprocess.CalledProcessError):
            print(f"오류: {Path(exc.cmd[0]).name} 종료 코드 {exc.returncode}", file=sys.stderr)
        else:
            print(f"오류: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
