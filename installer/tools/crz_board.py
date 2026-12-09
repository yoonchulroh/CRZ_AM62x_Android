#!/usr/bin/env python3
"""CRZ AM625 보드 작업을 디버그 UART로 진행합니다 (Python 표준 라이브러리만 사용).

emmc     설치 SD로 부팅한 U-Boot에서 eMMC에 Android와 부트로더를 씁니다.
android  eMMC로 부팅한 Android에서 화면, 오디오 앱, MQTT 브로커를 설정합니다.
"""

import argparse
import codecs
import datetime
import fcntl
import glob
import hashlib
import os
import re
import select
import shlex
import stat
import sys
import termios
import time
import uuid
import zlib

PACKAGE = "kr.crz.audio"
ACTIVITY = f"{PACKAGE}/.MainActivity"
SD_MOUNT = "/mnt/crz-install-sd"
BOARD_TMP = "/data/local/tmp"
BROKER = f"{BOARD_TMP}/crz-aer-broker"
BROKER_INI = f"{BOARD_TMP}/crz-broker.ini"
BOOT0_SIZE = 4 * 1024 * 1024
ANDROID_PROMPT = re.compile(r"[\w.-]+:/\S* [$#] $")
ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")  # the Android console colours some output
# A kernel message that the console printed into the middle of a shell output line.
KERNEL_NOISE = re.compile(r"\[\s*\d+\.\d+\](?:\[\s*[TC]\d+\])?.*$")
SIMULATION_TAIL = "[mqtt]|simulation_publish = 1|"
# Appends simulation_publish to the app's config, as send_broker.py of the MQTT package does.
SIMULATION_EDIT = (
    "set -eu; "
    "orig=files/config.ini; defaults=files/crz-mqtt-default.ini; base=$defaults; "
    '[ ! -f "$orig" ] || base="$orig"; '
    'if [ "$(tail -n 2 "$base")" = "$(printf \'[mqtt]\\nsimulation_publish = 1\')" ]; '
    'then rm -f "$defaults"; exit 0; fi; '
    'tmp=$(mktemp files/crz-mqtt-config.XXXXXX); '
    '{ cat "$base" && printf "\\n[mqtt]\\nsimulation_publish = 1\\n"; } >"$tmp" '
    '&& mv "$tmp" "$orig" && rm -f "$defaults"'
)
TTY = sys.stdout.isatty()
CONSOLE = None


class BoardError(Exception):
    pass


class BoardTimeout(BoardError):
    """The board did not answer in time; the UART itself is still there."""


def paint(code, text):
    return f"\033[{code}m{text}\033[0m" if TTY else text


class Messages:
    """Script messages, plus one status line that is redrawn in place on a terminal."""

    def __init__(self):
        self.verbose = False
        self.status_shown = False

    def _end_status(self):
        if self.status_shown:
            sys.stdout.write("\r\033[K")
            self.status_shown = False

    def say(self, text, code="1;36", label="[CRZ]"):
        self._end_status()
        print(("\n" if self.verbose else "") + paint(code, label), text, flush=True)

    def warn(self, text):
        self.say(text, "1;33", "[CRZ] 주의:")

    def error(self, text):
        self.say(text, "1;31", "[CRZ] 오류:")

    def status(self, text):
        if TTY and not self.verbose:
            sys.stdout.write("\r\033[K" + paint("1;36", "[CRZ]") + " " + text)
            sys.stdout.flush()
            self.status_shown = True


out = Messages()


def ask_yes(prompt):
    out.say(prompt)
    if input("계속하려면 yes를 입력해 주세요: ").strip() != "yes":
        raise BoardError("취소했습니다.")


class Console:
    """The board's debug UART: 115200 8N1, raw, logged to a file."""

    def __init__(self, port, log_path, verbose):
        self.verbose = verbose
        try:
            self.fd = os.open(port, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
        except PermissionError:
            raise BoardError(f"{port}에 접근할 권한이 없습니다. ./1-prepare-pc.sh를 실행한 뒤 다시 시도해 주세요.") from None
        except OSError as error:
            raise BoardError(f"{port}을(를) 열 수 없습니다({error.strerror}). UART 어댑터 연결을 확인해 주세요.") from None
        if not os.isatty(self.fd):
            os.close(self.fd)
            raise BoardError(f"{port}은(는) UART 장치가 아닙니다. 장치 이름을 확인해 주세요.")
        self.port = port
        fcntl.ioctl(self.fd, termios.TIOCEXCL)
        attrs = termios.tcgetattr(self.fd)
        attrs[0] = 0
        attrs[1] = 0
        attrs[2] = termios.CS8 | termios.CREAD | termios.CLOCAL
        attrs[3] = 0
        attrs[4] = attrs[5] = termios.B115200
        attrs[6][termios.VMIN] = 0
        attrs[6][termios.VTIME] = 0
        termios.tcsetattr(self.fd, termios.TCSANOW, attrs)
        termios.tcflush(self.fd, termios.TCIOFLUSH)
        os.makedirs(os.path.dirname(log_path), exist_ok=True)
        self.log = open(log_path, "ab")
        self.log_path = log_path
        self.decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
        self.lines = []
        self.cursor = 0
        self.partial = ""
        self.last_rx = time.monotonic()
        self.boots = 0  # "U-Boot SPL" lines seen: the board has (re)started

    def tail(self):
        """The unfinished last line as the terminal would show it."""
        return ANSI.sub("", self.partial).rsplit("\r", 1)[-1]

    def pump(self, timeout):
        try:
            ready, _, _ = select.select([self.fd], [], [], max(0.0, timeout))
        except InterruptedError:
            return
        if not ready:
            return
        try:
            data = os.read(self.fd, 4096)
        except BlockingIOError:
            return
        except OSError as error:
            raise BoardError(f"UART 연결이 끊어졌습니다({error.strerror}). 어댑터의 USB 연결을 확인한 뒤 다시 실행해 주세요.") from None
        if not data:
            raise BoardError("UART 연결이 끊어졌습니다. 어댑터의 USB 연결을 확인한 뒤 다시 실행해 주세요.")
        self.last_rx = time.monotonic()
        self.log.write(data)
        self.log.flush()
        text = self.decoder.decode(data)
        if self.verbose:
            sys.stdout.write(text)
            sys.stdout.flush()
        pieces = (self.partial + text).split("\n")
        self.partial = pieces.pop()
        for line in pieces:
            line = ANSI.sub("", line).rstrip("\r").rsplit("\r", 1)[-1]
            if "U-Boot SPL" in line:
                self.boots += 1
            self.lines.append(line)

    def drain(self, seconds):
        deadline = time.monotonic() + seconds
        while (left := deadline - time.monotonic()) > 0:
            self.pump(left)

    def quiet(self, seconds, limit):
        """Read until the board has been silent for `seconds` (at most `limit` seconds)."""
        end = time.monotonic() + limit
        while time.monotonic() < end and time.monotonic() - self.last_rx < seconds:
            self.pump(0.1)

    def mark(self):
        if len(self.lines) > 20000:
            del self.lines[:10000]
        self.cursor = len(self.lines)
        return self.cursor

    def write(self, data):
        view = memoryview(data)
        while view:
            try:
                view = view[os.write(self.fd, view):]
            except BlockingIOError:
                select.select([], [self.fd], [], 1.0)

    def send_line(self, text):
        # Small paced chunks so neither U-Boot nor the Android console drops input.
        data = text.encode() + b"\r"
        for start in range(0, len(data), 16):
            self.write(data[start:start + 16])
            self.drain(0.015)

    def wait_line(self, pattern, timeout, what, fail=None, stall=None, on_line=None):
        regex = re.compile(pattern)
        failure = re.compile(fail) if fail else None
        deadline = time.monotonic() + timeout
        while True:
            while self.cursor < len(self.lines):
                line = self.lines[self.cursor]
                self.cursor += 1
                if on_line:
                    on_line(line)
                if failure and failure.search(line):
                    raise BoardError(f"보드가 오류를 알렸습니다({line.strip()}). 실행한 명령: {what}")
                match = regex.search(line)
                if match:
                    return match
            now = time.monotonic()
            if now > deadline:
                raise BoardTimeout(f"보드의 응답을 기다리다 시간이 초과되었습니다. 실행한 명령: {what}")
            if stall and now - self.last_rx > stall:
                raise BoardError(f"보드의 UART 출력이 {stall // 60}분 동안 없습니다. 실행한 명령: {what}")
            self.pump(min(1.0, deadline - now))

    def wait_tail(self, predicate, timeout):
        deadline = time.monotonic() + timeout
        while not predicate(self.tail()):
            if time.monotonic() > deadline:
                return False
            self.pump(0.1)
        return True

    def recent(self, count=12):
        lines = self.lines[-count:]
        return lines + [self.tail()] if self.tail().strip() else lines


def uboot_prompt(tail):
    return tail.endswith("=> ")


def android_prompt(tail):
    return bool(ANDROID_PROMPT.search(tail))


class UBoot:
    def __init__(self, console):
        self.con = console

    def stop_autoboot(self, timeout=300):
        out.say("보드 전원을 켜 주세요. 스크립트가 U-Boot 자동 부팅을 멈추고 설치를 진행합니다.")
        start = time.monotonic()
        last_key = 0.0
        hinted = False
        while not uboot_prompt(self.con.tail()):
            now = time.monotonic()
            if now - start > timeout:
                raise BoardError(
                    "U-Boot 프롬프트(=>)가 나오지 않았습니다. SW1의 1-2-3-4가 ON–ON–ON–OFF인지, 설치 SD와 UART가 제대로 "
                    "연결되어 있는지 확인한 뒤 다시 실행해 주세요. 두 번째 SPL에서 -110 오류로 멈췄다면 로그를 보관해 주세요.")
            if now - last_key > 0.25:
                self.con.write(b"\r")
                last_key = now
            self.con.pump(0.1)
            if not hinted and android_prompt(self.con.tail()):
                out.warn("보드에서 Android가 실행 중입니다. 전원을 끄고 SW1의 1-2-3-4를 ON–ON–ON–OFF로 맞춘 뒤 다시 켜 주세요.")
                hinted = True
            out.status(f"U-Boot를 기다리고 있습니다 ({int(now - start)}초)")
        self.con.quiet(1.0, 10)
        self.con.mark()
        self.con.send_line("")
        if not self.con.wait_tail(uboot_prompt, 5):
            raise BoardError("U-Boot 프롬프트가 응답하지 않습니다. 보드 전원을 껐다 켠 뒤 다시 실행해 주세요.")
        out.say("U-Boot에 연결했습니다.")

    def run(self, command, timeout=30, check=True, **wait):
        tag = "CRZM_" + uuid.uuid4().hex[:8]
        first = self.con.mark()
        self.con.send_line(f"if {command}; then echo {tag}:0; else echo {tag}:1; fi")
        match = self.con.wait_line(rf"^{tag}:([01])$", timeout, command, **wait)
        output = "\n".join(line for line in self.con.lines[first:self.con.cursor - 1] if tag not in line)
        self.con.wait_tail(uboot_prompt, 5)
        ok = match.group(1) == "0"
        if check and not ok:
            raise BoardError(f"U-Boot 명령이 실패했습니다. 실행한 명령: {command}\n{output}")
        return ok, output


class Android:
    def __init__(self, console):
        self.con = console

    def run(self, command, timeout=60, check=True):
        # The marker is split by "" so the echoed command line can never match it.
        tag = "CRZM_" + uuid.uuid4().hex[:8]
        first = self.con.mark()
        self.con.send_line(f'{command}; echo {tag}""=$?')
        # Not anchored: during boot a kernel message can share the marker's line.
        match = self.con.wait_line(rf"{tag}=(\d+)", timeout, command)
        output = "\n".join(line for line in self.con.lines[first:self.con.cursor - 1] if tag not in line)
        self.con.wait_tail(android_prompt, 5)
        ok = match.group(1) == "0"
        if check and not ok:
            raise BoardError(f"Android 명령이 실패했습니다. 실행한 명령: {command}\n{output}")
        return ok, output

    def get(self, expression, timeout=60):
        tag = "CRZV_" + uuid.uuid4().hex[:8]
        self.con.mark()
        self.con.send_line(f'echo "{tag}""=$({expression})"')
        match = self.con.wait_line(rf"{tag}=(.*)$", timeout, expression)
        self.con.wait_tail(android_prompt, 5)
        return KERNEL_NOISE.sub("", match.group(1)).strip()


def sha256_file(path):
    with open(path, "rb") as stream:
        return hashlib.sha256(stream.read()).hexdigest()


def port_users(port):
    target = os.path.realpath(port)
    users = set()
    for link in glob.glob("/proc/[0-9]*/fd/*"):
        try:
            if os.readlink(link) == target:
                users.add(int(link.split("/")[2]))
        except (OSError, ValueError):
            pass
    users.discard(os.getpid())
    names = []
    for pid in sorted(users):
        try:
            with open(f"/proc/{pid}/comm") as stream:
                names.append(stream.read().strip())
        except OSError:
            names.append(str(pid))
    return names


def serial_devices():
    """USB serial devices, each with its /dev/serial/by-id name when udev gives one."""
    names = {os.path.realpath(link): os.path.basename(link) for link in glob.glob("/dev/serial/by-id/*")}
    return [(device, names.get(device, "")) for device in
            sorted(glob.glob("/dev/ttyUSB*") + glob.glob("/dev/ttyACM*"))]


def choose_port(port, script):
    """The UART the user named; never one picked on their behalf."""
    if not port:
        devices = serial_devices()
        if not devices:
            raise BoardError("UART 어댑터가 보이지 않습니다. 어댑터를 PC의 USB 포트에 연결해 주세요.")
        out.say("연결된 UART 장치 목록입니다.")
        for device, name in devices:
            print(f"  {device}  {name}".rstrip())
        try:
            port = input(f"보드에 연결한 UART의 장치 이름을 입력해 주세요 (예: {os.path.basename(devices[0][0])}): ").strip()
        except EOFError:
            port = ""
        if not port:
            raise BoardError(f"UART 장치를 지정해 주세요. 예: ./{script} /dev/ttyUSB0")
    if not port.startswith("/"):
        port = "/dev/" + port
    real = os.path.realpath(port)
    try:
        is_device = real.startswith(("/dev/tty", "/dev/pts/")) and stat.S_ISCHR(os.stat(real).st_mode)
    except OSError:
        is_device = False
    if not is_device:
        raise BoardError(f"{port}은(는) UART 장치가 아닙니다. 장치 이름을 확인해 주세요.")
    users = port_users(port)
    if users:
        raise BoardError(f"{port}을(를) 다른 프로그램({', '.join(users)})이 사용하고 있습니다. 그 프로그램을 닫은 뒤 다시 실행해 주세요.")
    return port


def open_console(args, name):
    global CONSOLE
    port = choose_port(args.port, f"{name}.sh")
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    log_path = os.path.join(args.log_dir, f"{name}-{stamp}.log")
    CONSOLE = Console(port, log_path, args.verbose)
    out.say(f"UART 장치 {port}에 연결합니다. 로그는 {log_path}에 저장됩니다.")
    return CONSOLE


# ---------------------------------------------------------------- emmc stage

def duration(seconds):
    seconds = int(seconds)
    return f"{seconds}초" if seconds < 60 else f"{seconds // 60}분 {seconds % 60}초"


class InstallProgress:
    """Rough progress of the board's install script, for a status line that shows it is not stuck.

    The chunks run from 4 KiB to 16 MiB, so a chunk count says little about time left.
    Each chunk is weighted by its size plus a fixed cost for the commands it runs."""

    CHUNK_COST = 256 * 1024

    def __init__(self, script):
        checks, _, writes = script.partition(b"echo CRZ_SD_PREFLIGHT_OK")
        self.totals = {False: self.weight(checks), True: self.weight(writes)}
        self.started = False
        self.writing = False
        self.done = 0
        self.since = time.monotonic()

    @classmethod
    def weight(cls, part):
        return sum(int(size, 16) + cls.CHUNK_COST for size in re.findall(rb"setenv crz_len ([0-9a-fA-F]+);", part))

    def __call__(self, line):
        # U-Boot ends the FIT hash check on the same line, e.g. "sha256+ CRZ_INSTALL_A_ONLY".
        if "CRZ_INSTALL_A_ONLY" in line:
            self.started = True
            self.since = time.monotonic()
        elif "CRZ_SD_PREFLIGHT_OK" in line:
            self.writing = True
            self.done = 0
            self.since = time.monotonic()
            out.say("[4/5] 설치 데이터를 모두 확인했습니다. 이제 eMMC에 Android를 씁니다. "
                    "끝날 때까지 보드 전원을 끄거나 SD를 빼지 말아 주세요.")
        elif not self.started:
            return
        else:
            read = re.search(r"(\d+) bytes read in", line)
            if read:
                self.done += int(read.group(1)) + self.CHUNK_COST
        self.show()

    def show(self):
        elapsed = time.monotonic() - self.since
        label = "eMMC에 Android를 쓰고 있습니다" if self.writing else "설치 데이터를 확인하고 있습니다"
        total = self.totals[self.writing]
        if not total:
            out.status(f"{label} ({duration(elapsed)} 경과)")
            return
        share = min(self.done / total, 1.0)
        detail = f"{duration(elapsed)} 경과"
        if share >= 0.1:
            left = elapsed * (1 - share) / share
            detail += ", 곧 끝납니다" if left < 60 else f", 약 {round(left / 60)}분 남음"
        out.status(f"{label}: 약 {int(share * 20) * 5}% ({detail})")


def check_crc(uboot, address, crc, message):
    _, text = uboot.run(f"crc32 {address} 0x400000")
    if not re.search(rf"==>\s*{crc}\b", text):
        raise BoardError(message)


def load_boot0(uboot, crc):
    ok, text = uboot.run("fatload mmc 1:1 0x82000000 boot0.img", check=False)
    if "no card present" in text:
        raise BoardError("보드가 설치 SD를 찾지 못했습니다(MMC: no card present). "
                         "보드 전원을 끄고 설치 SD를 끝까지 넣은 뒤 다시 실행해 주세요.")
    message = "SD의 boot0.img가 원본과 다릅니다. ./2-make-sd.sh로 SD를 다시 만들어 주세요."
    if not ok or "4194304 bytes read" not in text:
        raise BoardError(message)
    check_crc(uboot, "0x82000000", crc, message)


def install_emmc(args):
    with open(args.boot0, "rb") as stream:
        boot0 = stream.read()
    if len(boot0) != BOOT0_SIZE:
        raise BoardError("PC에 준비된 boot0.img의 크기가 4 MiB가 아닙니다. 파일이 손상되었을 수 있습니다.")
    crc = f"{zlib.crc32(boot0):08x}"
    with open(args.install_scr, "rb") as stream:
        script = stream.read()

    con = open_console(args, "3-install-emmc")
    out.say("보드 eMMC의 파티션과 데이터를 모두 지우고 Android를 설치합니다.")
    out.say("1) 보드 전원이 꺼져 있고 설치 SD가 보드에 들어 있는지 확인한 뒤, SW1의 1-2-3-4를 ON–ON–ON–OFF로 맞춰 주세요.")
    out.say("2) 디버그 UART 어댑터가 보드와 PC에 연결되어 있는지 확인해 주세요.")
    ask_yes("준비가 되면 설치를 시작합니다.")
    termios.tcflush(con.fd, termios.TCIFLUSH)
    started = time.monotonic()
    uboot = UBoot(con)
    out.say("[1/5] U-Boot에 연결합니다.")
    uboot.stop_autoboot()

    out.say("[2/5] eMMC와 설치 SD를 확인합니다.")
    uboot.run("mmc dev 0 0")
    _, info = uboot.run("mmc info")
    if not (re.search(r"Rd Block Len:\s*512\b", info) and re.search(r"Boot Capacity:\s*4 MiB", info)):
        out.warn("eMMC 정보(mmc info)에서 512바이트 블록과 4 MiB boot 파티션을 확인하지 못했습니다.")
        print(info)
        ask_yes("위 장치(mmc 0)가 이 보드의 eMMC가 맞을 때만 계속해 주세요.")
    load_boot0(uboot, crc)

    out.say("[3/5] 설치 SD의 Android 데이터(약 2 GB)를 모두 읽어 확인합니다. 이 단계에서는 아직 eMMC에 쓰지 않습니다.")
    uboot.run("setenv crz_confirm CRZ-WIPE-EMMC")
    try:
        ok, text = uboot.run("ext4load mmc 1:3 0x81000000 /install.scr && source 0x81000000:installer",
                             timeout=4 * 3600, check=False, fail=r"CRZ_\w*FAILED", stall=600,
                             on_line=InstallProgress(script))
        if not ok or "CRZ_EMMC_IMAGES_OK" not in text:
            raise BoardError("보드의 설치 스크립트가 끝까지 실행되지 않았습니다.")
    except BoardError as error:
        if con.wait_tail(uboot_prompt, 60):
            uboot.run("setenv crz_confirm", check=False)
        raise BoardError(f"eMMC 설치에 실패했습니다. {error}") from None
    out.say("Android 이미지를 eMMC에 모두 썼습니다 (CRZ_EMMC_IMAGES_OK).")

    out.say("[5/5] eMMC에 부트로더(boot0)를 쓰고 부팅 설정을 기록합니다.")
    uboot.run("mmc dev 0 0")
    load_boot0(uboot, crc)
    _, text = uboot.run("mmc dev 0 1")
    if not re.search(r"mmc0\(part 1\) is current device|partitions #1, OK", text):
        raise BoardError("eMMC 부트 파티션(하드웨어 파티션 1)을 선택했는지 확인하지 못해 부트로더(boot0) 쓰기를 멈췄습니다. ./3-install-emmc.sh를 다시 실행해 주세요.")
    uboot.run("mmc write 0x82000000 0 0x2000", timeout=120)
    uboot.run("mmc read 0x83000000 0 0x2000", timeout=120)
    check_crc(uboot, "0x83000000", crc, "eMMC에서 다시 읽은 부트로더(boot0)가 원본과 다릅니다. ./3-install-emmc.sh를 다시 실행해 주세요.")
    uboot.run("cmp.b 0x82000000 0x83000000 0x400000", timeout=60)

    uboot.run("mmc dev 0 0")
    uboot.run("mmc bootbus 0 2 0 0")
    uboot.run("mmc partconf 0 1 1 0")
    warnings = []
    _, text = uboot.run("mmc partconf 0")
    for name, value in (("BOOT_ACK", 1), ("BOOT_PARTITION_ENABLE", 1), ("PARTITION_ACCESS", 0)):
        if not re.search(rf"\b{name}\s*[:=]\s*(0x)?{value}\b", text):
            warnings.append(f"eMMC 부팅 설정(mmc partconf 0)에서 {name}={value}을(를) 확인하지 못했습니다.")
    uboot.run("bcb ab_select crz_slot mmc 0#misc --no-dec")
    _, text = uboot.run("printenv crz_slot")
    if not re.search(r"^crz_slot=_?a$", text, re.M):
        warnings.append("선택된 부팅 슬롯(crz_slot)이 A가 아닙니다.")
    _, text = uboot.run("bcb ab_dump mmc 0#misc")
    if re.search(r"invalid crc", text, re.I):
        raise BoardError("A/B 부팅 정보(misc)가 손상되었습니다(Invalid CRC). ./3-install-emmc.sh를 다시 실행해 주세요.")
    priorities = [int(value) for value in re.findall(r"Priority:\s*(\d+)", text, re.I)]
    tries = [int(value) for value in re.findall(r"(?<!Recovery )Tries Remaining:\s*(\d+)", text, re.I)]
    if priorities[:2] != [15, 0] or tries[:2] != [7, 0]:
        warnings.append("A/B 부팅 정보(bcb ab_dump)에서 A 슬롯 우선순위 15·남은 시도 7, B 슬롯 우선순위 0·남은 시도 0을 확인하지 못했습니다.")
    for warning in warnings:
        out.warn(warning)
    if warnings:
        out.warn(f"보드 출력은 로그에서 확인해 주세요: {con.log_path}")
    out.say(f"eMMC 설치가 끝났습니다 (걸린 시간 {duration(time.monotonic() - started)}).")
    out.say("1) 보드 전원을 꺼 주세요.")
    out.say("2) 보드 전원은 아직 켜지 마세요. ./4-setup-android.sh를 실행하면 전원을 켤 때를 안내합니다.")


# ------------------------------------------------------------- android stage

def wait_for_android(con, since, steps, timeout=900):
    for step in steps:
        out.say(step)
    con.cursor = since  # include anything that arrived while probing the console
    start = time.monotonic()
    kernel = False
    spl = 0
    resumed = False
    last_key = 0.0
    while not android_prompt(con.tail()):
        now = time.monotonic()
        if now - start > timeout:
            raise BoardError("Android 셸이 나타나지 않았습니다. SW1의 1-2-3-4가 OFF–ON–ON–OFF인지, UART가 제대로 연결되어 있는지 확인해 주세요.")
        con.pump(0.5)
        while con.cursor < len(con.lines):
            line = con.lines[con.cursor]
            con.cursor += 1
            if "U-Boot SPL" in line:
                spl += 1
                kernel = resumed = False
                if spl > 3:
                    raise BoardError("보드가 계속 다시 시작해 진행을 멈췄습니다. UART 로그를 보관해 주세요.")
            elif "Starting kernel" in line:
                kernel = True
            elif "enablefilecrypto_failed" in line:
                raise BoardError("저장 공간 암호화 초기화(enablefilecrypto)에 실패해 진행을 멈췄습니다. UART 로그를 보관해 주세요. "
                                 "다른 보드의 암호화 키나 userdata는 복사하지 말아 주세요.")
        at_uboot = uboot_prompt(con.tail())
        if at_uboot and spl and not resumed:
            con.send_line("run bootcmd")  # a key reached the autoboot countdown; boot as normal
            resumed = True
        elif not at_uboot and (kernel or (not spl and now - start > 20)) and now - last_key > 5:
            con.write(b"\r")
            last_key = now
        if kernel and now - con.last_rx > 300:
            raise BoardError("UART 출력이 5분 동안 없습니다. 로그에서 저장 공간 암호화(enablefilecrypto)가 상태 0으로 끝났는지 "
                             "확인하고, 보드 전원을 껐다 켠 뒤 이 스크립트를 다시 실행해 주세요.")
        out.status(f"Android 부팅을 기다리고 있습니다 ({int(now - start)}초)")


def apk_hash(android):
    return android.get(f"p=$(pm path {PACKAGE} 2>/dev/null | sed -n 's/^package://p' | head -n 1); "
                       "[ -n \"$p\" ] && su 0 sha256sum \"$p\" </dev/null 2>/dev/null | cut -d ' ' -f 1")


def file_hash(android, path, app=False):
    reader = f"run-as {PACKAGE} sha256sum" if app else "sha256sum"
    return android.get(f"{reader} {path} </dev/null 2>/dev/null | cut -d ' ' -f 1")


def install_state(android, want):
    return {
        "app": apk_hash(android) == want["apk"]
        and file_hash(android, "files/YAMNet.tflite", True) == want["yamnet"]
        and file_hash(android, "files/yamnet_class_map.csv", True) == want["class_map"],
        "wav": file_hash(android, "files/replay.wav", True) == want["wav"],
        "broker": file_hash(android, BROKER) == want["broker"]
        and file_hash(android, BROKER_INI) == want["broker_ini"],
        "simulation": android.get(f"run-as {PACKAGE} tail -n 2 files/config.ini </dev/null 2>/dev/null | tr '\\n' '|'")
        == SIMULATION_TAIL,
    }


def install_from_sd(android, con, need):
    out.say("같은 설치 SD를 보드에 다시 넣어 주세요. 보드 전원과 SW1은 그대로 두시면 됩니다.")
    start = time.monotonic()
    while android.get("[ -b /dev/block/mmcblk1p3 ] && echo yes") != "yes":
        if time.monotonic() - start > 300:
            raise BoardError("SD의 설치 데이터 파티션(mmcblk1p3)이 보이지 않습니다. SD를 다시 넣고 이 스크립트를 다시 실행해 주세요.")
        out.status(f"SD를 기다리고 있습니다 ({int(time.monotonic() - start)}초)")
        con.drain(3)
    types = android.get("su 0 cat /sys/class/block/mmcblk0/device/type /sys/class/block/mmcblk1/device/type "
                        "</dev/null | tr '\\n' ' '")
    if types.split() != ["MMC", "SD"]:
        raise BoardError(f"보드의 저장 장치(mmcblk0, mmcblk1) 종류가 예상(MMC, SD)과 다릅니다: {types}")
    android.run(f"su 0 umount {SD_MOUNT} 2>/dev/null; su 0 mkdir -p {SD_MOUNT} && "
                f"su 0 mount -t ext4 -o ro,noload /dev/block/mmcblk1p3 {SD_MOUNT}")
    try:
        android.run(f"su 0 sh -c 'cd {SD_MOUNT}/mqtt && sha256sum -c SHA256SUMS'")
        if "app" in need:
            out.say("오디오 앱과 YAMNet 모델을 설치합니다.")
            ok, text = android.run(f"su 0 sh {SD_MOUNT}/app/install_from_sd.sh {SD_MOUNT}", timeout=600, check=False)
            if not ok or "Success" not in text:
                raise BoardError(f"앱 설치에 실패했습니다.\n{text}")
        if "wav" in need:
            android.run(f"(set -o pipefail; su 0 cat {SD_MOUNT}/app/CRZ-YAMNet-test.wav | "
                        f"run-as {PACKAGE} sh -c 'cat > files/replay.wav' >/dev/null 2>&1)")
        if "broker" in need:
            out.say("MQTT 브로커를 보드에 복사합니다.")
            for source, dest, mode in (("aer-broker", BROKER, "755"), ("broker.ini", BROKER_INI, "644")):
                android.run(f"su 0 cat {SD_MOUNT}/mqtt/{source} > {dest}.tmp && chmod {mode} {dest}.tmp && "
                            f"mv {dest}.tmp {dest}")
        if "simulation" in need:
            out.say("시뮬레이션 예시 이벤트를 MQTT로 발행하도록 설정합니다.")
            android.run(f"su 0 cat {SD_MOUNT}/mqtt/config.ini | run-as {PACKAGE} sh -c "
                        "'umask 077; mkdir -p files && cat > files/crz-mqtt-default.ini' >/dev/null 2>&1")
            android.run(f"run-as {PACKAGE} sh -c {shlex.quote(SIMULATION_EDIT)} </dev/null >/dev/null 2>&1")
            android.run(f"am force-stop {PACKAGE}; am start -n {ACTIVITY}")
    finally:
        android.run(f"su 0 umount {SD_MOUNT}", check=False)
    out.say("이제 SD를 빼도 됩니다.")


def broker_listening(android):
    return android.get("su 0 ss -ltn </dev/null 2>/dev/null | grep -c ':1883 '") not in ("", "0")


def while_booting(con, call, limit=900):
    """Run call() on an Android that may still be booting.

    During the first boot the console is flooded with kernel messages and the board may
    restart once, so a command can go unanswered: send it again, and wait out a restart."""
    start = time.monotonic()
    while True:
        boots, since = con.boots, len(con.lines)
        try:
            return call()
        except BoardTimeout:
            if time.monotonic() - start > limit:
                raise
        if con.boots != boots:
            out.warn("보드가 다시 시작했습니다. Android 부팅을 기다립니다.")
            wait_for_android(con, min(since, len(con.lines)), ())
        else:
            out.status(f"Android가 아직 부팅 중입니다. 다시 시도합니다 ({int(time.monotonic() - start)}초)")
            con.send_line("")
            con.wait_tail(android_prompt, 10)


def connect_android(args, name, power_on_steps):
    """Open the UART and return a shell on Android once it has finished booting."""
    con = open_console(args, name)
    android = Android(con)
    since = con.mark()
    con.send_line("")
    con.wait_tail(lambda tail: uboot_prompt(tail) or android_prompt(tail), 3)
    if android_prompt(con.tail()):
        out.say("실행 중인 Android 셸에 연결했습니다.")
    else:
        wait_for_android(con, since, power_on_steps)
        out.say("Android 셸에 연결했습니다.")
    # Keep kernel messages off the console.
    while_booting(con, lambda: android.run("su 0 dmesg -n 1", timeout=20, check=False))

    start = time.monotonic()
    while while_booting(con, lambda: android.get("getprop sys.boot_completed", timeout=20)) != "1":
        if time.monotonic() - start > 900:
            raise BoardError("15분이 지나도 부팅이 끝나지 않았습니다(sys.boot_completed). UART 로그를 보관해 주세요.")
        out.status(f"Android 부팅이 끝나기를 기다리고 있습니다 ({int(time.monotonic() - start)}초)")
        con.drain(5)
    return con, android


def setup_android(args):
    con, android = connect_android(args, "4-setup-android", (
        "1) 보드 전원이 꺼져 있는지 확인한 뒤 설치 SD를 빼 주세요.",
        "2) SW1의 1-2-3-4를 OFF–ON–ON–OFF로 맞춰 주세요.",
        "3) 보드 전원을 켜 주세요. 첫 부팅은 저장 공간을 초기화하느라 몇 분 걸립니다."))
    for prop, value in (("ro.build.version.release", "16"), ("ro.boot.slot_suffix", "_a"),
                        ("ro.crypto.state", "encrypted")):
        got = android.get(f"getprop {prop}")
        if got != value:
            out.warn(f"확인 결과가 예상과 다릅니다: {prop}={got or '(없음)'} (예상 {value})")
    out.say("Android 부팅을 확인했습니다.")

    out.say("10.1인치 LCD에 맞게 화면을 설정합니다 (밀도 160, 3버튼 내비게이션).")
    android.run("su 0 cmd overlay enable-exclusive --category com.android.internal.systemui.navbar.threebutton")
    android.run("su 0 wm density 160")
    _, text = android.run("wm density")
    if "Override density: 160" not in text:
        out.warn("화면 밀도 160을 확인하지 못했습니다.")
    # Opening Settings once and returning home restores the launcher icons.
    android.run("am start -W -a android.settings.SETTINGS", check=False)
    android.run("input keyevent KEYCODE_HOME", check=False)
    out.say("Android 설정이 끝났습니다.")
    out.say("오디오 이벤트 앱이 필요하면(선택) 보드 전원을 켜 둔 채 ./5-install-audio-app.sh를 실행해 주세요. "
            "설치 SD를 다시 쓰므로 보관해 두세요.")


def install_app(args):
    want = {
        "apk": sha256_file(args.apk),
        "yamnet": sha256_file(args.yamnet),
        "class_map": sha256_file(args.class_map),
        "wav": sha256_file(args.wav),
        "broker": sha256_file(args.broker),
        "broker_ini": sha256_file(args.broker_ini),
    }
    con, android = connect_android(args, "5-install-audio-app", (
        "Android가 응답하지 않습니다. SW1의 1-2-3-4가 OFF–ON–ON–OFF인지 확인한 뒤 보드 전원을 켜 주세요.",))

    need = [name for name, ok in install_state(android, want).items() if not ok]
    if need:
        install_from_sd(android, con, need)
        failed = [name for name, ok in install_state(android, want).items() if not ok]
        if failed:
            raise BoardError(f"설치한 뒤 다시 확인했지만 맞지 않는 항목이 있습니다: {', '.join(failed)}. 이 스크립트를 다시 실행해 주세요.")
    else:
        out.say("오디오 앱과 MQTT 브로커 파일이 이미 설치되어 있습니다.")

    if broker_listening(android):
        out.say("MQTT 브로커가 이미 실행 중입니다.")
    else:
        android.run(f"({BROKER} -c {BROKER_INI} </dev/null >{BOARD_TMP}/crz-broker.log 2>&1 &)")
        start = time.monotonic()
        while not broker_listening(android):
            if time.monotonic() - start > 15:
                raise BoardError(f"MQTT 브로커가 시작되지 않았습니다. 보드에서 cat {BOARD_TMP}/crz-broker.log로 확인해 주세요.")
            con.drain(1)
        out.say("MQTT 브로커를 실행했습니다 (포트 1883).")

    addresses = android.get(r"ip -4 -o addr show 2>/dev/null | "
                            r"sed -n 's/^[0-9]*: *\([^ ]*\) *inet \([0-9.]*\).*/\1=\2/p' | grep -v '^lo=' | tr '\n' ' '")
    out.say("오디오 앱 설치가 끝났습니다. 앱에서 시뮬레이션과 예시 이벤트를 차례로 눌러 동작을 확인해 주세요.")
    if addresses:
        for entry in addresses.split():
            name, _, address = entry.partition("=")
            out.say(f"MQTT 접속 주소는 {address}:1883 ({name}), 토픽은 audio-event입니다.")
    else:
        out.warn("보드에 IPv4 주소가 없습니다. LAN 케이블을 연결한 뒤 이 스크립트를 다시 실행하면 주소를 알려 드립니다.")


def main():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("port", nargs="?", help="보드 디버그 UART 장치 (예: /dev/ttyUSB0). 생략하면 목록을 보여 주고 묻습니다.")
    common.add_argument("--log-dir", required=True)
    common.add_argument("--verbose", action="store_true", help="보드 출력을 모두 표시")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    stages = parser.add_subparsers(dest="stage", required=True)
    emmc = stages.add_parser("emmc", parents=[common])
    emmc.add_argument("--boot0", required=True)
    emmc.add_argument("--install-scr", required=True)
    stages.add_parser("android", parents=[common])
    app = stages.add_parser("app", parents=[common])
    for name in ("apk", "yamnet", "class-map", "wav", "broker", "broker-ini"):
        app.add_argument(f"--{name}", required=True)
    args = parser.parse_args()
    out.verbose = args.verbose
    try:
        {"emmc": install_emmc, "android": setup_android, "app": install_app}[args.stage](args)
    except BoardError as error:
        out.error(str(error))
        if CONSOLE:
            if not args.verbose and CONSOLE.recent():
                print(paint("2", "--- 최근 보드 출력 ---"))
                print(paint("2", "\n".join(CONSOLE.recent())))
            out.say(f"전체 로그는 {CONSOLE.log_path}에 있습니다.")
        return 1
    except KeyboardInterrupt:
        out.error("중단했습니다. 보드에서 이미 시작한 명령은 계속 진행될 수 있습니다.")
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
