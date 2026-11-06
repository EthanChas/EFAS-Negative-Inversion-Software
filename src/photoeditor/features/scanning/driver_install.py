"""Putting the Plustek driver (pyopticfilm) on this computer when it is not there. No Qt imports.

The Plustek backend needs three small packages: pyopticfilm (the driver, GPL-3.0-or-later), pyusb (USB access) and, on Windows, libusb-package (the libusb library itself). A built program
has no pip, so this does what pip does for wheels and no more, as the Film Dust engine's installer does (features/filmdust/engine_install.py): asks PyPI which file there is for this
system, downloads each (checking its SHA-256 against PyPI's) and unpacks only the package folders into EFAS's own folder (`engines/plustek` in the data folder). `activate()` puts that
folder on the import path and the Plustek backend calls it before it imports the driver, so it is found at once and on every later start. Nothing is installed into Python itself, and it
downloads only when the person says so (the Scanner panel's Install button, after saying what and from where). It does not touch the scanner's USB driver: on Windows that is Zadig's
job and the person's (docs/scanning.md)."""

import hashlib
import json
import os
import platform
import shutil
import sys
import tempfile
import urllib.request
from typing import Callable, Optional

from ..datadir import app_data_dir
from ..filmdust import engine_install as base
from ..filmdust.engine_install import InstallError, Wheel

INDEX = "https://pypi.org/pypi/{name}/json"

#: (name on PyPI, the folder it unpacks to, whether this system needs it, the licence)
PACKAGES = (
    ("pyopticfilm", "pyopticfilm", True, "GPL-3.0-or-later"),
    ("pyusb", "usb", True, "BSD-3-Clause"),
    ("libusb-package", "libusb_package", sys.platform == "win32", "Apache-2.0, with libusb itself under LGPL-2.1"),
)


def home() -> str:
    return os.path.join(app_data_dir(), "engines", "plustek")


def wanted() -> list[tuple[str, str, str]]:
    """(name, folder, licence) of what this system needs."""
    return [(name, folder, licence) for name, folder, needed, licence in PACKAGES if needed]


def activate() -> bool:
    """Make a copy of the packages installed by this module importable. True when there is one."""
    folder = home()
    if os.path.isdir(os.path.join(folder, "pyopticfilm")):
        if folder not in sys.path:
            sys.path.insert(0, folder)
            import importlib

            importlib.invalidate_caches()
        return True
    return False


def available() -> bool:
    """Whether the driver can be imported (here, or from the copy this module installed)."""
    import importlib.util

    activate()
    try:
        return importlib.util.find_spec("pyopticfilm") is not None and importlib.util.find_spec("usb") is not None
    except (ImportError, ValueError):
        return False


def installed_here() -> bool:
    return os.path.isdir(os.path.join(home(), "pyopticfilm"))


def tags_for(name: str, system: str | None = None, machine: str | None = None) -> list[str]:
    """The ends of the wheel file names of `name` that run on this system, best first. The pure packages are 'any'; libusb-package has one per system and is needed on Windows only."""
    if name != "libusb-package":
        return ["any"]
    system = (system or platform.system()).lower()
    machine = (machine or platform.machine()).lower()
    if system == "windows":
        return {"amd64": ["win_amd64"], "x86_64": ["win_amd64"], "x86": ["win32"], "i386": ["win32"], "i686": ["win32"]}.get(machine, [])
    return []


def choose(name: str, files: list[dict], version: str, tags: list[str] | None = None) -> Optional[Wheel]:
    """The wheel of `name` for this system from PyPI's list of a release's files, or None."""
    for tag in (tags if tags is not None else tags_for(name)):
        for f in files:
            filename = str(f.get("filename", ""))
            if (f.get("packagetype", "bdist_wheel") == "bdist_wheel" and not f.get("yanked") and filename.endswith(f"-py3-none-{tag}.whl") and f.get("url")
                    and f.get("digests", {}).get("sha256")):
                return Wheel(filename, str(f["url"]), int(f.get("size", 0)), str(f["digests"]["sha256"]), version)
    return None


def find_plan(fetch: Callable[[str], bytes] | None = None) -> list[Wheel]:
    """Ask PyPI for the files this computer needs. Raises InstallError when PyPI cannot be reached or a file is missing."""
    plan: list[Wheel] = []
    for name, _folder, _licence in wanted():
        try:
            data = json.loads((fetch or base._fetch)(INDEX.format(name=name)))
            wheel = choose(name, data.get("urls") or [], str((data.get("info") or {}).get("version", "")))
        except (OSError, ValueError) as exc:
            raise InstallError(f"pypi.org could not be reached ({exc}). Check the internet connection and try again.") from exc
        if wheel is None:
            raise InstallError(f"There is no ready-made {name} for this computer ({platform.system()}, {platform.machine()}) on pypi.org. Install the driver by hand with: pip install pyopticfilm")
        plan.append(wheel)
    return plan


def _download(wheel: Wheel, path: str, progress, cancelled, offset: int, total: int, fetch_to) -> int:
    """Download one wheel to `path`, checking it. Returns the bytes."""
    digest = hashlib.sha256()
    done = 0
    try:
        if fetch_to is not None:
            fetch_to(wheel.url, path)
            with open(path, "rb") as f:
                digest.update(f.read())
            done = os.path.getsize(path)
        else:
            request = urllib.request.Request(wheel.url, headers={"User-Agent": base.USER_AGENT})
            with urllib.request.urlopen(request, timeout=base._TIMEOUT) as response, open(path, "wb") as out:
                while True:
                    if cancelled is not None and cancelled():
                        raise InstallError("Cancelled.")
                    chunk = response.read(1 << 16)
                    if not chunk:
                        break
                    out.write(chunk)
                    digest.update(chunk)
                    done += len(chunk)
                    progress(offset + done, total, f"Downloading {wheel.name}")
    except OSError as exc:
        raise InstallError(f"The download failed ({exc}). Check the internet connection and try again.") from exc
    if digest.hexdigest() != wheel.sha256:
        raise InstallError(f"{wheel.name} is not the file pypi.org lists (its checksum differs), so it was not used.")
    return done


def install(plan: list[Wheel], progress: Optional[Callable[[int, int, str], None]] = None, cancelled: Optional[Callable[[], bool]] = None, fetch_to: Callable | None = None) -> None:
    """Download the plan's files, check them, unpack their packages into EFAS's folder and check that the driver can be imported. progress(done, total, words); raises InstallError."""
    say = progress or (lambda done, total, words: None)
    folders = {name: folder for name, folder, _needed, _licence in PACKAGES}
    total = max(1, sum(w.size for w in plan))
    work = tempfile.mkdtemp(prefix="efas-driver-")
    try:
        staging = os.path.join(work, "staged")
        done = 0
        for wheel in plan:
            name = wheel.name.split("-")[0].replace("_", "-").lower()
            folder = folders.get(name)
            if folder is None:
                raise InstallError(f"{wheel.name} is not one of the files the driver needs.")
            part = os.path.join(work, wheel.name)
            say(done, total, f"Downloading {wheel.name}")
            done += _download(wheel, part, say, cancelled, done, total, fetch_to)
            base.unpack(part, staging, folder)
        say(total, total, "Installing")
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
    import importlib

    try:
        for _name, folder, _licence in wanted():
            importlib.import_module(folder)
    except Exception as exc:
        shutil.rmtree(home(), ignore_errors=True)
        raise InstallError(f"The driver was installed but would not load on this computer ({type(exc).__name__}: {exc}), so it was taken out again.") from exc


def remove() -> None:
    shutil.rmtree(home(), ignore_errors=True)
    if home() in sys.path:
        sys.path.remove(home())
