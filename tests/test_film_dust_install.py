"""The Film Dust panel's Install button: finding the right file for this computer, checking and unpacking it into EFAS's own folder, and the panel's part. Nothing here touches the network."""
import hashlib
import io
import json
import os
import subprocess
import sys
import textwrap
import zipfile
from pathlib import Path

import pytest

SRC = str(Path(__file__).resolve().parents[1] / "src")

from photoeditor.features.filmdust import engine_install as E  # noqa: E402
from photoeditor.features.filmdust import logic as F  # noqa: E402

FILES = [
    {"packagetype": "bdist_wheel", "filename": "mini_racer-0.14.1-py3-none-macosx_10_9_x86_64.whl", "url": "u/mx", "size": 19 << 20, "digests": {"sha256": "a"}},
    {"packagetype": "bdist_wheel", "filename": "mini_racer-0.14.1-py3-none-macosx_11_0_arm64.whl", "url": "u/ma", "size": 17 << 20, "digests": {"sha256": "b"}},
    {"packagetype": "bdist_wheel", "filename": "mini_racer-0.14.1-py3-none-manylinux_2_27_x86_64.whl", "url": "u/lx", "size": 21 << 20, "digests": {"sha256": "c"}},
    {"packagetype": "bdist_wheel", "filename": "mini_racer-0.14.1-py3-none-musllinux_1_2_x86_64.whl", "url": "u/mlx", "size": 21 << 20, "digests": {"sha256": "d"}},
    {"packagetype": "bdist_wheel", "filename": "mini_racer-0.14.1-py3-none-win_amd64.whl", "url": "u/w", "size": 15 << 20, "digests": {"sha256": "e"}},
    {"packagetype": "sdist", "filename": "mini_racer-0.14.1.tar.gz", "url": "u/s", "size": 1000, "digests": {"sha256": "f"}},
]


def test_the_right_file_is_chosen_for_each_system():
    cases = [(("Windows", "AMD64", None), "win_amd64"), (("Darwin", "arm64", None), "macosx_11_0_arm64"), (("Darwin", "x86_64", None), "macosx_10_9_x86_64"),
             (("Linux", "x86_64", "glibc"), "manylinux_2_27_x86_64"), (("Linux", "x86_64", "musl"), "musllinux_1_2_x86_64")]
    for (system, machine, libc), tag in cases:
        wheel = E.choose_wheel(FILES, "0.14.1", E.platform_tags(system, machine, libc))
        assert wheel is not None and wheel.name.endswith(f"-py3-none-{tag}.whl"), (system, machine, wheel)
    w = E.choose_wheel(FILES, "0.14.1", ["win_amd64"])
    assert w.size_mb == 15.0 and w.sha256 == "e" and w.url == "u/w" and w.version == "0.14.1"
    assert E.platform_tags("Windows", "x86") == [] and E.platform_tags("Linux", "riscv64", "glibc") == [] and E.platform_tags("Plan9", "x") == []
    assert E.choose_wheel(FILES, "0.14.1", ["win_arm64"]) is None, "no file for this computer"
    yanked = [{**FILES[4], "yanked": True}]
    assert E.choose_wheel(yanked, "0.14.1", ["win_amd64"]) is None, "a withdrawn release is not offered"
    assert E.choose_wheel([{**FILES[4], "digests": {}}], "0.14.1", ["win_amd64"]) is None, "and nothing without a checksum to check it against"


def test_finding_the_file_says_what_went_wrong(monkeypatch):
    page = json.dumps({"info": {"version": "0.14.1"}, "urls": FILES}).encode()
    monkeypatch.setattr(E, "platform_tags", lambda *a, **k: ["win_amd64"])
    found = E.find_wheel(lambda url: page)
    assert found.version == "0.14.1" and found.name.endswith("win_amd64.whl") and found.size_mb == 15.0
    with pytest.raises(E.InstallError, match="could not be reached"):
        E.find_wheel(lambda url: (_ for _ in ()).throw(OSError("no route")))
    with pytest.raises(E.InstallError, match="could not be reached"):
        E.find_wheel(lambda url: b"not json")
    with pytest.raises(E.InstallError, match="no ready-made"):
        E.find_wheel(lambda url: json.dumps({"info": {"version": "1"}, "urls": []}).encode())


def _wheel_bytes(extra: dict | None = None, package: bool = True, layout: str = "top") -> bytes:
    """A wheel with a stand-in package: at the top of the file, or - as the real mini-racer wheels have it - under <name>.data/purelib/."""
    buffer = io.BytesIO()
    prefix = "mini_racer-0.0.data/purelib/" if layout == "data" else ""
    with zipfile.ZipFile(buffer, "w") as z:
        if package:
            z.writestr(prefix + "py_mini_racer/__init__.py", "class MiniRacer:\n    def eval(self, code):\n        return 3\n    def close(self):\n        pass\n")
            z.writestr(prefix + "py_mini_racer/lib.bin", b"\0" * 10)
        z.writestr("mini_racer-0.0.dist-info/METADATA", "x")
        for name, data in (extra or {}).items():
            z.writestr(name, data)
    return buffer.getvalue()


@pytest.fixture
def fresh(tmp_path, monkeypatch):
    """A data folder of its own, and the import path and modules put back after."""
    monkeypatch.setenv("PHOTOEDITOR_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(sys, "path", list(sys.path))
    had = sys.modules.pop("py_mini_racer", None)
    yield tmp_path
    sys.modules.pop("py_mini_racer", None)
    if had is not None:
        sys.modules["py_mini_racer"] = had


def _fetch_of(data: bytes):
    def fetch_to(url, path):
        Path(path).write_bytes(data)
    return fetch_to


def test_only_the_package_folder_is_unpacked_and_a_bad_path_is_refused(fresh):
    wheel = fresh / "w.whl"
    wheel.write_bytes(_wheel_bytes())
    target = fresh / "out"
    assert E.unpack(str(wheel), str(target)) == 2 and (target / "py_mini_racer" / "__init__.py").is_file() and not (target / "mini_racer-0.0.dist-info").exists()
    wheel.write_bytes(_wheel_bytes({"py_mini_racer/../../evil.py": "x"}))
    with pytest.raises(E.InstallError, match="path it should not"):
        E.unpack(str(wheel), str(fresh / "out2"))
    assert not (fresh / "evil.py").exists()
    wheel.write_bytes(_wheel_bytes(package=False))
    with pytest.raises(E.InstallError, match="no mini-racer package"):
        E.unpack(str(wheel), str(fresh / "out3"))


def test_the_real_wheels_layout_under_dot_data_purelib_is_unpacked_too(fresh):
    """The mini-racer wheels on PyPI keep the package under <name>.data/purelib/ (pip moves it into place); the first version of the installer looked only at the top and refused them."""
    wheel = fresh / "w.whl"
    wheel.write_bytes(_wheel_bytes(layout="data"))
    target = fresh / "out"
    assert E.unpack(str(wheel), str(target)) == 2
    assert (target / "py_mini_racer" / "__init__.py").is_file() and (target / "py_mini_racer" / "lib.bin").is_file()
    assert not (target / "mini_racer-0.0.data").exists() and not (target / "mini_racer-0.0.dist-info").exists(), "the package folder is what ends up in the target, nothing around it"
    data = _wheel_bytes(layout="data")
    wheel2 = E.Wheel("mini_racer-0.0-py3-none-test.whl", "http://example.invalid/w", len(data), hashlib.sha256(data).hexdigest(), "0.0")
    E.install(wheel2, fetch_to=_fetch_of(data))
    assert E.installed_here() and F.available() is True
    E.remove()


def test_a_download_is_checked_unpacked_into_the_programs_folder_and_found_afterwards(fresh):
    data = _wheel_bytes()
    wheel = E.Wheel("mini_racer-0.0-py3-none-test.whl", "http://example.invalid/w", len(data), hashlib.sha256(data).hexdigest(), "0.0")
    seen = []
    assert not E.installed_here() and not E.activate()
    E.install(wheel, progress=lambda done, total, words: seen.append(words), fetch_to=_fetch_of(data))
    assert E.installed_here() and E.home() in sys.path and (Path(E.home()) / "py_mini_racer" / "__init__.py").is_file()
    assert any("Downloading" in w for w in seen) and seen[-1] == "Installing"
    sys.modules.pop("py_mini_racer", None)
    sys.path.remove(E.home())
    assert E.activate() and E.home() in sys.path, "found again by a later start"
    assert F.available() is True, "and the engine's own check finds it"
    E.remove()
    assert not E.installed_here() and E.home() not in sys.path


def test_a_file_that_is_not_the_one_listed_is_not_used(fresh):
    data = _wheel_bytes()
    wheel = E.Wheel("mini_racer-0.0-py3-none-test.whl", "http://example.invalid/w", len(data), "0" * 64, "0.0")
    with pytest.raises(E.InstallError, match="checksum"):
        E.install(wheel, fetch_to=_fetch_of(data))
    assert not E.installed_here()


def test_a_copy_that_will_not_start_is_taken_out_again(fresh):
    broken = _wheel_bytes()
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        z.writestr("py_mini_racer/__init__.py", "raise ImportError('wrong library for this system')\n")
    data = buffer.getvalue()
    wheel = E.Wheel("mini_racer-0.0-py3-none-test.whl", "http://example.invalid/w", len(data), hashlib.sha256(data).hexdigest(), "0.0")
    with pytest.raises(E.InstallError, match="would not start"):
        E.install(wheel, fetch_to=_fetch_of(data))
    assert not E.installed_here(), "nothing broken is left in the folder"
    assert broken


_SCRIPT = textwrap.dedent(r"""
    import os, tempfile, time
    os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ["PHOTOEDITOR_DATA_DIR"] = tempfile.mkdtemp(); os.environ["PHOTOEDITOR_AUDIO"] = "off"
    import numpy as np
    from PIL import Image
    from PyQt6.QtWidgets import QApplication, QMessageBox
    from photoeditor.features.settings import logic as S
    S.save({"scan_quality": False})
    work = tempfile.mkdtemp(); folder = os.path.join(work, "roll"); os.makedirs(folder)
    p = os.path.join(folder, "a.png"); Image.fromarray(np.full((200, 300, 3), 120, np.uint8)).save(p)
    app = QApplication([])
    from photoeditor.desktop.view import app_window as aw
    from photoeditor.features.filmdust import engine_install as E, logic as F
    win = aw.AppWindow(); win.resize(1400, 900); c = win.controller; win.show(); win.open_folder(folder, prefer=p)
    def pump(s):
        end = time.time() + s
        while time.time() < end: app.processEvents(); time.sleep(0.01)
    pump(2)
    panel = win._film_dust_tool
    present = {"on": False}
    F.available = lambda: present["on"]                     # (the engine is not on this computer)
    asked = []
    QMessageBox.question = staticmethod(lambda *a, **k: asked.append(a[2]) or QMessageBox.StandardButton.Yes)
    QMessageBox.information = staticmethod(lambda *a, **k: asked.append("INFO " + a[2]) or QMessageBox.StandardButton.Ok)
    win._refresh_dust_module_panels()
    assert c.dust_module_info("filmdust")["state"] == "missing"
    assert not panel._install.isHidden() and "not installed" in panel._status.text() and not panel._enable.isEnabled(), panel._status.text()

    # --- no internet / no file: it says so and asks nothing
    def no_net(fetch=None): raise E.InstallError("pypi.org could not be reached (no route). Check the internet connection and try again.")
    E.find_wheel = no_net
    panel._install.click(); pump(0.5)
    assert asked and asked[-1].startswith("INFO pypi.org could not be reached"), asked
    asked.clear()

    # --- a file is found: it says what, how big and from where, and only on Yes downloads
    E.find_wheel = lambda fetch=None: E.Wheel("mini_racer-0.14.1-py3-none-win_amd64.whl", "http://example.invalid/w", 15 << 20, "ab", "0.14.1")
    def fake_install(wheel, progress=None, cancelled=None, fetch_to=None):
        progress(1 << 20, 15 << 20, "Downloading mini_racer (15.0 MB)")
        t = time.time()
        while time.time() - t < 0.6:
            if cancelled(): raise E.InstallError("Cancelled.")
            time.sleep(0.02)
        progress(15 << 20, 15 << 20, "Installing")
        present["on"] = True
    E.install = fake_install
    panel._install.click()
    assert asked and "mini_racer-0.14.1-py3-none-win_amd64.whl (15.0 MB)" in asked[-1] and "pypi.org" in asked[-1] and "nothing is installed into Python" in asked[-1], asked
    pump(0.3)
    assert c.dust_module_info("filmdust")["state"] == "installing" and not panel._progress.isHidden() and "Installing the engine" in panel._status.text() and panel._cancel.text() == "Cancel Install", panel._status.text()
    pump(1.5)
    assert c.dust_module_info("filmdust")["state"] == "off" and panel._enable.isEnabled() and panel._install.isHidden(), c.dust_module_info("filmdust")

    # --- a failed install leaves the button and says why; stopping one says nothing
    present["on"] = False
    def failing(wheel, progress=None, cancelled=None, fetch_to=None): raise E.InstallError("The download failed (disk full).")
    E.install = failing
    panel._install.click(); pump(1)
    assert c.dust_module_info("filmdust")["state"] == "missing" and "disk full" in panel._status.text() and not panel._install.isHidden(), panel._status.text()
    E.install = fake_install
    panel._install.click(); pump(0.2); c.cancel_film_dust(); pump(1.2)
    assert c.dust_module_info("filmdust")["state"] == "missing" and "failed" not in panel._status.text(), panel._status.text()
    win.close()
    print("OK install button")
""")


def test_the_panel_offers_the_install_asks_first_shows_progress_and_reports_a_failure():
    r = subprocess.run([sys.executable, "-c", _SCRIPT], env={**os.environ, "PYTHONPATH": SRC}, capture_output=True, text=True, timeout=300)
    assert r.returncode == 0 and "OK install button" in r.stdout, r.stdout[-1500:] + r.stderr[-3000:]
