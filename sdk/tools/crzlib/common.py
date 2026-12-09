"""Small helpers shared by the CRZ SDK tools."""

import hashlib
import subprocess
import sys


class CrzError(Exception):
    """A problem the user can fix; printed without a traceback."""


def require(condition, message):
    if not condition:
        raise CrzError(message)


def run(*argv, cwd=None, data=None, capture=False, quiet=False, env=None):
    return subprocess.run(
        [str(arg) for arg in argv], cwd=cwd, input=data, check=True, env=env,
        stdout=subprocess.PIPE if capture else (subprocess.DEVNULL if quiet else None),
    ).stdout


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def say(message):
    tag = "\033[1;36m[CRZ]\033[0m" if sys.stdout.isatty() else "[CRZ]"
    print(f"{tag} {message}", flush=True)
