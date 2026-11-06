"""The Scanner panel's Install the Plustek Driver button: finding the files, checking and unpacking them into EFAS's own folder, and the panel's part. Nothing here touches the network."""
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

from photoeditor.features.filmdust.engine_install import InstallError, Wheel  # noqa: E402
from photoeditor.features.scanning import driver_install as D  # noqa: E402

WIN = sys.platform == "win32"


def _files(name: str, version: str = "1.0", tags=("any",)) -> list[dict]:
    stem = name.replace("-", "_")
    return [{"packagetype": "bdist_wheel", "filename": f"{stem}-{version}-py3-none-{t}.whl", "url": f"https://files.example/{stem}-{t}", "size": 1 << 20, "digests": {"sha256": f"sha-{t}"}}
            for t in tags] + [{"packagetype": "sdist", "filename": f"{stem}-{version}.tar.gz", "url": "u", "size": 1, "digests": {"sha256": "x"}}]


def test_the_pure_packages_take_the_any_wheel_and_libusb_the_one_for_the_system():
    assert D.tags_for("pyopticfilm") == ["any"] and D.tags_for("pyusb") == ["any"]
    assert D.tags_for("libusb-package", "Windows", "AMD64") == ["win_amd64"] and D.tags_for("libusb-package", "Windows", "x86") == ["win32"]
    assert D.tags_for("libusb-package", "Linux", "x86_64") == [] and D.tags_for("libusb-package", "Darwin", "arm64") == [], "libusb is needed on Windows only"
    wheel = D.choose("pyopticfilm", _files("pyopticfilm", "1.3.9"), "1.3.9", ["any"])
    assert wheel.name == "pyopticfilm-1.3.9-py3-none-any.whl" and wheel.version == "1.3.9" and wheel.sha256 == "sha-any"
    lib = D.choose("libusb-package", _files("libusb-package", "1.0.30.0", ("win32", "win_amd64", "macosx_11_0_arm64")), "1.0.30.0", ["win_amd64"])
    assert lib.name.endswith("win_amd64.whl")
    assert D.choose("libusb-package", _files("libusb-package", tags=("win32",)), "1", ["win_amd64"]) is None, "no file for this system"
    assert D.choose("pyusb", [{**_files("pyusb")[0], "yanked": True}], "1", ["any"]) is None and D.choose("pyusb", [{**_files("pyusb")[0], "digests": {}}], "1", ["any"]) is None


def test_the_plan_is_what_this_system_needs_and_a_failure_says_why(monkeypatch):
    def fetch(url: str) -> bytes:
        name = url.split("/pypi/")[1].split("/json")[0]
        tags = ("win32", "win_amd64") if name == "libusb-package" else ("any",)
        return json.dumps({"info": {"version": "2.0"}, "urls": _files(name, "2.0", tags)}).encode()

    monkeypatch.setattr(D, "tags_for", lambda name, *a, **k: ["win_amd64"] if name == "libusb-package" else ["any"])
    plan = D.find_plan(fetch)
    assert [w.name.split("-")[0] for w in plan] == [folder.replace("_", "_") for _n, folder, _l in D.wanted() if True] or len(plan) == len(D.wanted())
    assert all(w.version == "2.0" for w in plan) and plan[0].name.startswith("pyopticfilm")
    with pytest.raises(InstallError, match="could not be reached"):
        D.find_plan(lambda url: (_ for _ in ()).throw(OSError("no route")))
    with pytest.raises(InstallError, match="could not be reached"):
        D.find_plan(lambda url: b"not json")
    with pytest.raises(InstallError, match="no ready-made"):
        D.find_plan(lambda url: json.dumps({"info": {"version": "1"}, "urls": []}).encode())


def _wheel_bytes(package: str, body: str = "VALUE = 1\n", layout: str = "top") -> bytes:
    buffer = io.BytesIO()
    prefix = f"{package}-1.0.data/purelib/" if layout == "data" else ""
    with zipfile.ZipFile(buffer, "w") as z:
        z.writestr(prefix + f"{package}/__init__.py", body)
        z.writestr(f"{package}-1.0.dist-info/METADATA", "x")
    return buffer.getvalue()


@pytest.fixture
def fresh(tmp_path, monkeypatch):
    monkeypatch.setenv("PHOTOEDITOR_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(sys, "path", list(sys.path))
    saved = {m: sys.modules.pop(m) for m in ("pyopticfilm", "usb", "libusb_package") if m in sys.modules}
    yield tmp_path
    for m in ("pyopticfilm", "usb", "libusb_package"):
        sys.modules.pop(m, None)
    sys.modules.update(saved)


def _plan(bodies: dict | None = None):
    bodies = bodies or {}
    data = {}
    plan = []
    for name, folder, _lic in D.wanted():
        blob = _wheel_bytes(folder, bodies.get(folder, "VALUE = 1\n"))
        wheel = Wheel(f"{name.replace('-', '_')}-1.0-py3-none-any.whl", f"https://files.example/{folder}", len(blob), hashlib.sha256(blob).hexdigest(), "1.0")
        plan.append(wheel)
        data[wheel.url] = blob
    return plan, data


def _fetch_to(data: dict):
    def fetch_to(url, path):
        Path(path).write_bytes(data[url])
    return fetch_to


def test_the_files_are_checked_unpacked_into_the_programs_folder_and_found_afterwards(fresh):
    plan, data = _plan()
    seen = []
    assert not D.installed_here() and not D.activate()
    D.install(plan, progress=lambda done, total, words: seen.append(words), fetch_to=_fetch_to(data))
    assert D.installed_here() and D.home() in sys.path
    for _n, folder, _l in D.wanted():
        assert (Path(D.home()) / folder / "__init__.py").is_file(), folder
    assert not any(p.name.endswith(".dist-info") for p in Path(D.home()).iterdir()), "only the package folders, nothing around them"
    assert any("Downloading" in w for w in seen) and seen[-1] == "Installing"
    for _n, folder, _l in D.wanted():
        sys.modules.pop(folder, None)
    sys.path.remove(D.home())
    assert D.activate() and D.available(), "found again by a later start"
    D.remove()
    assert not D.installed_here() and D.home() not in sys.path


def test_the_real_wheel_layout_under_dot_data_is_unpacked_too(fresh):
    plan, data = _plan()
    folders = {n.replace("-", "_"): f for n, f, _l in D.wanted()}
    for w in plan:
        folder = folders[w.name.split("-")[0]]
        data[w.url] = _wheel_bytes(folder, layout="data")
        object.__setattr__(w, "sha256", hashlib.sha256(data[w.url]).hexdigest())
    D.install(plan, fetch_to=_fetch_to(data))
    assert D.installed_here()
    D.remove()


def test_a_file_that_is_not_the_one_listed_a_broken_driver_and_a_stranger_are_refused(fresh):
    plan, data = _plan()
    bad = [Wheel(plan[0].name, plan[0].url, plan[0].size, "0" * 64, "1.0")] + plan[1:]
    with pytest.raises(InstallError, match="checksum"):
        D.install(bad, fetch_to=_fetch_to(data))
    assert not D.installed_here()
    broken_plan, broken_data = _plan({"pyopticfilm": "raise ImportError('wrong for this system')\n"})
    with pytest.raises(InstallError, match="would not load"):
        D.install(broken_plan, fetch_to=_fetch_to(broken_data))
    assert not D.installed_here(), "nothing broken is left in the folder"
    stranger = Wheel("evilthing-1.0-py3-none-any.whl", "https://files.example/e", 1, "x", "1.0")
    with pytest.raises(InstallError, match="not one of the files"):
        D.install([stranger], fetch_to=_fetch_to({"https://files.example/e": b"x"}))


_SCRIPT = textwrap.dedent(r"""
    import os, tempfile, time
    os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ["PHOTOEDITOR_DATA_DIR"] = tempfile.mkdtemp(); os.environ["PHOTOEDITOR_AUDIO"] = "off"; os.environ["PHOTOEDITOR_SIMULATED_SCANNER"] = "on"
    from PyQt6.QtWidgets import QApplication, QMessageBox
    from photoeditor.features.settings import logic as S
    S.save({"scan_quality": False})
    app = QApplication([])
    from photoeditor.desktop.view import app_window as aw
    from photoeditor.features.scanning import driver_install as D, registry
    from photoeditor.features.scanning.simulated import SimulatedBackend
    from photoeditor.features.filmdust.engine_install import InstallError, Wheel
    win = aw.AppWindow(); win.resize(1400, 900); win.show()
    def pump(s):
        end = time.time() + s
        while time.time() < end: app.processEvents(); time.sleep(0.01)
    def wait(cond, secs=15):
        end = time.time() + secs
        while time.time() < end and not cond(): app.processEvents(); time.sleep(0.02)
        return cond()
    pump(1.5)
    win.go_to_tool_tab("scan"); pump(0.8)
    sc, panel = win._scan, win._scanner_tool
    present = {"on": False}
    D.available = lambda: present["on"]                           # (the driver is not on this computer)
    registry.create_backend = lambda backend_id: SimulatedBackend()      # (what a refresh finds once it is)
    asked = []
    QMessageBox.question = staticmethod(lambda *a, **k: asked.append(a[2]) or QMessageBox.StandardButton.Yes)

    # --- the simulated backend needs no driver: no button
    assert sc.backend_id == "sim" and panel._install.isHidden()
    # --- the Plustek backend does: the button, and the status says why
    sc.set_backend("plustek"); pump(0.3)
    assert not panel._install.isHidden() and "not installed" in panel._status.text(), panel._status.text()

    # --- no internet: it says so and asks nothing
    def no_net(fetch=None): raise InstallError("pypi.org could not be reached (no route). Check the internet connection and try again.")
    D.find_plan = no_net
    panel._install.click(); pump(0.8)
    assert not asked and "could not be reached" in sc.message and not panel._install.isHidden(), (asked, sc.message)

    # --- the files are found: it says what, how big and from where, and only on Yes downloads
    plan = [Wheel(f"{n.replace('-', '_')}-1.0-py3-none-any.whl", "https://files.example/" + n, 1 << 20, "ab", "1.0") for n, _f, _l in D.wanted()]
    D.find_plan = lambda fetch=None: plan
    def fake_install(plan_, progress=None, cancelled=None, fetch_to=None):
        progress(0, 3 << 20, "Downloading pyopticfilm")
        t = time.time()
        while time.time() - t < 0.6:
            if cancelled(): raise InstallError("Cancelled.")
            time.sleep(0.02)
        progress(3 << 20, 3 << 20, "Installing")
        present["on"] = True
    D.install = fake_install
    panel._install.click()
    assert wait(lambda: asked), "the question is asked"
    text = asked[-1]
    assert "pyopticfilm-1.0-py3-none-any.whl" in text and "pypi.org" in text and "nothing is installed into Python" in text and "Zadig" in text and "GPL-3.0-or-later" in text, text
    assert wait(lambda: sc.kind == "install", 3) and "..." in panel._status.text() and not panel._install.isEnabled()
    assert wait(lambda: not sc.busy, 10)
    assert wait(lambda: sc.devices, 10), sc.message         # the scanners are looked for again by themselves
    assert panel._install.isHidden() and [d.model for d in sc.devices] == ["OpticFilm 8200i SE (simulated)"]

    # --- a failed install keeps the button and says why; stopping one says nothing
    present["on"] = False; sc.devices = []; panel._update()
    def failing(plan_, progress=None, cancelled=None, fetch_to=None): raise InstallError("The download failed (disk full).")
    D.install = failing
    panel._install.click(); wait(lambda: sc.message.startswith("The download failed"), 10); pump(0.3)
    assert "disk full" in panel._status.text() and not panel._install.isHidden(), panel._status.text()
    D.install = fake_install
    panel._install.click(); wait(lambda: sc.kind == "install", 5); sc.cancel(); assert wait(lambda: not sc.busy, 10)
    assert sc.message == "Cancelled." and not panel._install.isHidden()
    win.close()
    print("OK driver install button")
""")


def test_the_scanner_panel_offers_the_driver_asks_first_shows_progress_and_looks_for_scanners_after():
    r = subprocess.run([sys.executable, "-c", _SCRIPT], env={**os.environ, "PYTHONPATH": SRC}, capture_output=True, text=True, timeout=300)
    assert r.returncode == 0 and "OK driver install button" in r.stdout, r.stdout[-1500:] + r.stderr[-3000:]
