"""Putting the film dust engine's one dependency, the mini-racer package (an embedded V8), on this computer when it is not there. No Qt imports.

The Windows build of EFAS carries it. A copy run from source may not have it, and pip may not be there to ask (a built program has none), so this does what pip does for a pure wheel and no more:
asks PyPI which file there is for this system, downloads it (checking its SHA-256 against PyPI's), and unpacks only the `py_mini_racer` folder into EFAS's own folder (`engines/mini-racer` in
the data folder). `activate()` puts that folder on the import path, and `features/filmdust/logic.available()` calls it, so it is found at once and on every later start. Nothing is installed
into Python itself. It downloads only when the person says so (the panel's Install button, after saying what and from where)."""

import hashlib
import json
import os
import platform
import shutil
import sys
import tempfile
import urllib.request
import zipfile
from dataclasses import dataclass
from typing import Callable, Optional

from ..datadir import app_data_dir

PACKAGE = "mini-racer"
IMPORT_NAME = "py_mini_racer"
INDEX_URL = f"https://pypi.org/pypi/{PACKAGE}/json"
USER_AGENT = "EFAS Negative Inversion Software (film dust engine install)"
_TIMEOUT = 30


@dataclass(frozen=True)
class Wheel:
    name: str
    url: str
    size: int
    sha256: str
    version: str

    @property
    def size_mb(self) -> float:
        return round(self.size / (1 << 20), 1)


class InstallError(Exception):
    """Something the person can be told in a sentence."""


def home() -> str:
    return os.path.join(app_data_dir(), "engines", "mini-racer")


def activate() -> bool:
    """Make a copy of the package installed by this module importable. True when there is one."""
    folder = home()
    if os.path.isdir(os.path.join(folder, IMPORT_NAME)):
        if folder not in sys.path:
            sys.path.insert(0, folder)
            import importlib

            importlib.invalidate_caches()
        return True
    return False


def installed_here() -> bool:
    return os.path.isdir(os.path.join(home(), IMPORT_NAME))


def platform_tags(system: str | None = None, machine: str | None = None, libc: str | None = None) -> list[str]:
    """The ends of the wheel file names that run on this system, best first: ["win_amd64"], ["macosx_11_0_arm64"], ["manylinux_2_27_x86_64"]..."""
    system = (system or platform.system()).lower()
    machine = (machine or platform.machine()).lower()
    if system == "windows":
        return {"amd64": ["win_amd64"], "x86_64": ["win_amd64"], "arm64": ["win_arm64"]}.get(machine, [])
    if system == "darwin":
        return {"arm64": ["macosx_11_0_arm64"], "aarch64": ["macosx_11_0_arm64"], "x86_64": ["macosx_10_9_x86_64"], "amd64": ["macosx_10_9_x86_64"]}.get(machine, [])
    if system == "linux":
        arch = {"x86_64": "x86_64", "amd64": "x86_64", "aarch64": "aarch64", "arm64": "aarch64"}.get(machine)
        if arch is None:
            return []
        libc = libc if libc is not None else (platform.libc_ver()[0] or "glibc")
        return [f"musllinux_1_2_{arch}"] if libc and libc != "glibc" else [f"manylinux_2_27_{arch}", f"manylinux_2_28_{arch}", f"manylinux_2_31_{arch}", f"manylinux_2_17_{arch}"]
    return []


def choose_wheel(files: list[dict], version: str, tags: list[str] | None = None) -> Optional[Wheel]:
    """The wheel for this system from PyPI's list of a release's files ({"filename", "url", "size", "digests": {"sha256"}, "yanked"}), or None when there is none."""
    wanted = tags if tags is not None else platform_tags()
    for tag in wanted:
        for f in files:
            name = str(f.get("filename", ""))
            if f.get("packagetype", "bdist_wheel") == "bdist_wheel" and not f.get("yanked") and name.endswith(f"-py3-none-{tag}.whl") and f.get("url") and f.get("digests", {}).get("sha256"):
                return Wheel(name, str(f["url"]), int(f.get("size", 0)), str(f["digests"]["sha256"]), version)
    return None


def find_wheel(fetch: Callable[[str], bytes] | None = None) -> Wheel:
    """Ask PyPI which file is for this computer. Raises InstallError when it cannot be reached or there is none."""
    try:
        raw = (fetch or _fetch)(INDEX_URL)
        data = json.loads(raw)
        wheel = choose_wheel(data.get("urls") or [], str((data.get("info") or {}).get("version", "")))
    except (OSError, ValueError) as exc:
        raise InstallError(f"pypi.org could not be reached ({exc}). Check the internet connection and try again.") from exc
    if wheel is None:
        raise InstallError(f"There is no ready-made {PACKAGE} for this computer ({platform.system()}, {platform.machine()}) on pypi.org. Install it by hand with: pip install {PACKAGE}")
    return wheel


def _fetch(url: str) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": USER_AGENT}), timeout=_TIMEOUT) as response:
        return response.read()


def _safe(name: str) -> bool:
    return bool(name) and not name.startswith(("/", "\\")) and ".." not in name.replace("\\", "/").split("/") and ":" not in name.split("/")[0]


def _package_path(name: str, package: str = IMPORT_NAME) -> str | None:
    """Where a file of the wheel goes inside the package folder's parent, or None for a file that is not the package's. A wheel holds the package either at its top or, as mini-racer's does, under
    `<name>.data/purelib/` (or `platlib/`), which pip moves into place when it installs."""
    parts = name.split("/")
    if len(parts) > 3 and parts[0].endswith(".data") and parts[1] in ("purelib", "platlib") and parts[2] == package:
        return "/".join(parts[2:])
    if parts[0] == package and len(parts) > 1:
        return name
    return None


def unpack(wheel_path: str, target: str, package: str = IMPORT_NAME) -> int:
    """Unpack the `py_mini_racer` folder (or the folder of `package`) of a wheel into `target`. Returns how many files. Refuses a file that would land outside it."""
    count = 0
    with zipfile.ZipFile(wheel_path) as z:
        wanted = [(n, _package_path(n, package)) for n in z.namelist() if not n.endswith("/")]
        wanted = [(n, rel) for n, rel in wanted if rel is not None]
        if not wanted:
            raise InstallError(f"The downloaded file has no {'mini-racer' if package == IMPORT_NAME else package} package in it.")
        for name, rel in wanted:
            if not _safe(rel):
                raise InstallError("The downloaded file holds a path it should not.")
            dest = os.path.join(target, *rel.split("/"))
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with z.open(name) as src, open(dest, "wb") as out:
                shutil.copyfileobj(src, out)
            count += 1
    return count


def install(wheel: Wheel, progress: Optional[Callable[[int, int, str], None]] = None, cancelled: Optional[Callable[[], bool]] = None, fetch_to: Callable | None = None) -> None:
    """Download `wheel`, check it, unpack it into EFAS's folder and check that it runs. progress(done, total, words); raises InstallError to say why not."""
    say = progress or (lambda done, total, words: None)
    work = tempfile.mkdtemp(prefix="efas-engine-")
    try:
        part = os.path.join(work, wheel.name)
        say(0, wheel.size, f"Downloading {wheel.name} ({wheel.size_mb} MB)")
        digest = hashlib.sha256()
        done = 0
        try:
            if fetch_to is not None:
                fetch_to(wheel.url, part)
                with open(part, "rb") as f:
                    digest.update(f.read())
                done = os.path.getsize(part)
            else:
                request = urllib.request.Request(wheel.url, headers={"User-Agent": USER_AGENT})
                with urllib.request.urlopen(request, timeout=_TIMEOUT) as response, open(part, "wb") as out:
                    while True:
                        if cancelled is not None and cancelled():
                            raise InstallError("Cancelled.")
                        chunk = response.read(1 << 18)
                        if not chunk:
                            break
                        out.write(chunk)
                        digest.update(chunk)
                        done += len(chunk)
                        say(done, max(wheel.size, done), f"Downloading {wheel.name} ({wheel.size_mb} MB)")
        except OSError as exc:
            raise InstallError(f"The download failed ({exc}). Check the internet connection and try again.") from exc
        if digest.hexdigest() != wheel.sha256:
            raise InstallError("The downloaded file is not the one pypi.org lists (its checksum differs), so it was not used.")
        say(done, done, "Installing")
        staging = os.path.join(work, "staged")
        unpack(part, staging)
        target = home()
        os.makedirs(os.path.dirname(target), exist_ok=True)
        old = None
        if os.path.isdir(target):
            old = target + ".old"
            shutil.rmtree(old, ignore_errors=True)
            os.replace(target, old)
        os.replace(staging, target)
        if old:
            shutil.rmtree(old, ignore_errors=True)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    activate()
    try:
        from py_mini_racer import MiniRacer

        context = MiniRacer()
        try:
            ok = context.eval("1 + 2") == 3
        finally:
            context.close()
    except Exception as exc:
        shutil.rmtree(home(), ignore_errors=True)
        raise InstallError(f"It was installed but would not start on this computer ({type(exc).__name__}: {exc}), so it was taken out again.") from exc
    if not ok:
        shutil.rmtree(home(), ignore_errors=True)
        raise InstallError("It was installed but gave a wrong answer, so it was taken out again.")


def remove() -> None:
    shutil.rmtree(home(), ignore_errors=True)
    if home() in sys.path:
        sys.path.remove(home())
