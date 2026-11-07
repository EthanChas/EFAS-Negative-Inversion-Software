"""The Scan tab: scanner backends and settings ported from NegPy, a simulated Plustek-like scanner, scans saved as RGB + infrared TIFFs, and the tab itself."""
import importlib.util
import os
import subprocess
import sys
import tempfile
import textwrap
import threading
from pathlib import Path

import numpy as np
import pytest
import tifffile

SRC = str(Path(__file__).resolve().parents[1] / "src")

from photoeditor.features.irdust import logic as IR  # noqa: E402
from photoeditor.features.scanning import options, registry, writer  # noqa: E402
from photoeditor.features.scanning.base import ScannerCapabilities, ScannerUnavailable  # noqa: E402
from photoeditor.features.scanning.params import (  # noqa: E402
    FILM_TYPES,
    MultiExposureMode,
    ScanMode,
    clamp_scan_area,
    crop_to_scan_window,
    film_passes_infrared,
)
from photoeditor.features.scanning.result import ScanResult  # noqa: E402

CAPS = ScannerCapabilities(ir_channel=True, supported_dpi=(900, 1800, 3600, 7200), supported_depths=(8, 16), sources=(ScanMode.TRANSPARENCY,), max_area_mm=(36.0, 24.0),
                           dpi_fixed=True, prescan=True, prescan_dpi=300, multi_exposure=True, max_n_passes=3)
NO_IR = ScannerCapabilities(ir_channel=False, supported_dpi=(600, 1200), supported_depths=(16,), sources=(ScanMode.TRANSPARENCY,), max_area_mm=(36.0, 24.0))


@pytest.fixture
def sim(monkeypatch, tmp_path):
    monkeypatch.setenv("PHOTOEDITOR_SIMULATED_SCANNER", "on")
    monkeypatch.setenv("PHOTOEDITOR_DATA_DIR", str(tmp_path / "data"))
    return registry.create_backend("sim")


def test_the_settings_are_brought_into_range():
    d = options.clean({"film_type": "x", "dpi": 99999, "depth": 12, "passes": 99, "multi_exposure": "sideways", "window": [0.9, 0.9, 0.1, 0.1], "infrared": False})
    assert d["film_type"] == "negative" and d["dpi"] == 9600 and d["depth"] == 16 and d["passes"] == 9 and d["multi_exposure"] == "off" and d["infrared"] is False
    assert d["window"][2] > d["window"][0] and d["window"][3] > d["window"][1], "a crop turned inside out is put right"
    assert options.clean(None) == options.DEFAULTS and options.clean({"window": "all"})["window"] is None and options.clean({"window": [0, 0, 1]})["window"] is None


def test_the_choices_become_a_scan_the_device_can_do_and_what_changed_is_said():
    p, said = options.params_for({"dpi": 3500, "depth": 16, "infrared": True, "film_type": "negative"}, CAPS)
    assert p.dpi == 3600 and p.depth == 16 and p.capture_ir and p.autofocus is False and p.film_type == "negative" and any("3600" in s for s in said)
    p, said = options.params_for({"film_type": "mono", "infrared": True}, CAPS)
    assert not p.capture_ir and any("infrared" in s for s in said), "silver blocks infrared: it is not scanned"
    p, said = options.params_for({"infrared": True}, NO_IR)
    assert not p.capture_ir and any("no infrared" in s for s in said) and p.dpi in (600, 1200)
    p, _ = options.params_for({"infrared": False, "multi_exposure": "adaptive", "passes": 3}, CAPS)
    assert p.multi_exposure_mode == MultiExposureMode.ADAPTIVE and p.n_passes == 3
    p, said = options.params_for({"infrared": True, "passes": 3}, CAPS)
    assert p.n_passes == 1 and any("cannot be combined" in s for s in said)
    p, said = options.params_for({"infrared": False, "multi_exposure": "adaptive", "passes": 3}, NO_IR)
    assert p.multi_exposure_mode == MultiExposureMode.OFF and p.n_passes == 1
    assert film_passes_infrared("negative") and film_passes_infrared("positive") and not film_passes_infrared("mono") and not film_passes_infrared("kodachrome") and set(FILM_TYPES) >= {"negative", "mono"}


def test_a_crop_drawn_on_the_preview_is_the_scan_window_and_back():
    crop = (0.1, 0.2, 0.6, 0.9)
    assert crop_to_scan_window(crop, mirror_x=False) == pytest.approx(crop)
    mirrored = crop_to_scan_window(crop, mirror_x=True)
    assert mirrored == pytest.approx((0.4, 0.2, 0.9, 0.9)) and crop_to_scan_window(mirrored, mirror_x=True) == pytest.approx(crop), "image-left is sensor-right: the mapping is its own inverse"
    assert clamp_scan_area((-1, -1, 2, 2)) == (0.0, 0.0, 1.0, 1.0) and clamp_scan_area((0.5, 0.5, 0.5, 0.5))[2] > 0.5


def test_the_backends_are_listed_and_the_simulated_one_only_when_asked(monkeypatch):
    monkeypatch.delenv("PHOTOEDITOR_SIMULATED_SCANNER", raising=False)
    ids = [i for i, _l in registry.backend_choices()]
    assert ids == ["plustek"] and registry.default_backend_id() == "plustek"
    monkeypatch.setenv("PHOTOEDITOR_SIMULATED_SCANNER", "on")
    assert [i for i, _l in registry.backend_choices()] == ["sim", "plustek"] and registry.default_backend_id() == "sim"


@pytest.mark.skipif(importlib.util.find_spec("pyopticfilm") is not None, reason="the Plustek driver is installed here")
def test_without_the_plustek_driver_the_person_is_told_what_to_install(monkeypatch):
    with pytest.raises(ScannerUnavailable, match="pip install pyopticfilm"):
        registry.create_backend("plustek")


@pytest.mark.skipif(importlib.util.find_spec("pyopticfilm") is None, reason="the Plustek driver is not installed here")
def test_with_the_plustek_driver_the_adapter_reads_the_scanners_capabilities_and_finds_none_attached(monkeypatch, tmp_path):
    from pyopticfilm.device.model_8200i import MODEL_8200I

    from photoeditor.features.scanning import plustek_backend

    monkeypatch.setenv("PHOTOEDITOR_DATA_DIR", str(tmp_path))
    caps = plustek_backend._caps_for(MODEL_8200I)
    assert caps.ir_channel and 7200 in caps.supported_dpi and 16 in caps.supported_depths and caps.sources == (ScanMode.TRANSPARENCY,)
    backend = registry.create_backend("plustek")
    try:
        devices = backend.list_devices()
    except ScannerUnavailable as exc:      # (a driver problem on this computer is a sentence, not a crash)
        assert str(exc)
    else:
        assert isinstance(devices, list)


def test_the_simulated_scanner_scans_the_window_it_is_asked_for_and_can_be_cancelled(sim):
    device = sim.list_devices()[0]
    assert device.capabilities.prescan and device.capabilities.ir_channel and device.capabilities.supported_dpi == (900, 1800, 3600, 7200)
    full, _ = options.params_for({"dpi": 900, "infrared": True}, device.capabilities)
    a = sim.scan(device.id, full, lambda f, p="": None, threading.Event())
    assert a.rgb.dtype == np.uint16 and a.rgb.shape[:2] == a.ir.shape and a.device_model.startswith("Plustek") and a.dpi == 900
    half, _ = options.params_for({"dpi": 900, "infrared": True, "window": [0.0, 0.0, 0.5, 0.5]}, device.capabilities)
    b = sim.scan(device.id, half, lambda f, p="": None, threading.Event())
    assert b.rgb.shape[0] == pytest.approx(a.rgb.shape[0] / 2, abs=2) and b.rgb.shape[1] == pytest.approx(a.rgb.shape[1] / 2, abs=2), "a crop is that part of the frame"
    eight, _ = options.params_for({"dpi": 900, "depth": 8, "infrared": False}, device.capabilities)
    c = sim.scan(device.id, eight, lambda f, p="": None, threading.Event())
    assert c.rgb.dtype == np.uint8 and c.ir is None
    stop = threading.Event()
    stop.set()
    with pytest.raises(RuntimeError, match="cancelled"):
        sim.scan(device.id, full, lambda f, p="": None, stop)
    with pytest.raises(RuntimeError, match="Unknown"):
        sim.scan("nope", full, lambda f, p="": None, threading.Event())


def test_a_scan_is_saved_as_an_rgb_tiff_with_the_infrared_channel_and_the_scanners_name(sim, tmp_path):
    device = sim.list_devices()[0]
    params, _ = options.params_for({"dpi": 1800, "infrared": True}, device.capabilities)
    result = sim.scan(device.id, params, lambda f, p="": None, threading.Event())
    first = writer.write_scan(result, str(tmp_path / "roll"), "frame_", "Color negative")
    second = writer.write_scan(result, str(tmp_path / "roll"), "frame_")
    assert os.path.basename(first) == "frame_0001.tif" and os.path.basename(second) == "frame_0002.tif", "the next number that is not used"
    assert IR.has_infrared(first) and IR.scanner_of(first) == "plustek-opticfilm-8200i", "Infrared Dust finds the channel and the scanner is recognised"
    data = tifffile.imread(first)
    assert data.shape[2] == 4 and data.dtype == np.uint16 and np.array_equal(data[..., :3], result.rgb) and np.array_equal(data[..., 3], result.ir)
    with tifffile.TiffFile(first) as t:
        codes = [tag.code for tag in t.pages[0].tags.values()]
        assert all(a < b for a, b in zip(codes, codes[1:])), "the tags are in the order TIFF asks for"
        assert "1800 dpi, with the infrared channel; Color negative" in t.pages[0].tags["ImageDescription"].value and t.pages[0].tags["Make"].value == "Plustek"
    noir = ScanResult(rgb=result.rgb, ir=None, dpi=1800, device_model="Plustek OpticFilm 8200i SE")
    third = writer.write_scan(noir, str(tmp_path / "roll"), "frame_")
    assert not IR.has_infrared(third) and tifffile.imread(third).shape[2] == 3
    small = ScanResult(rgb=(result.rgb >> 8).astype(np.uint8), ir=result.ir, dpi=1800, device_model="X")
    fourth = writer.write_scan(small, str(tmp_path / "roll"), "e_")
    d8 = tifffile.imread(fourth)
    assert d8.dtype == np.uint8 and d8.shape[2] == 4 and np.array_equal(d8[..., 3], (result.ir >> 8).astype(np.uint8)), "the infrared is brought to the colour's depth"
    with pytest.raises(writer.WriteError):
        writer.write_scan(ScanResult(rgb=np.zeros((4, 4), np.uint16), ir=None, dpi=1, device_model="X"), str(tmp_path), "bad_")
    assert writer.make_and_model("Plustek OpticFilm 8200i SE") == ("Plustek", "OpticFilm 8200i SE") and writer.make_and_model("Solo") == ("", "Solo")


_SCRIPT = textwrap.dedent(r"""
    import os, tempfile, time
    os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ["PHOTOEDITOR_DATA_DIR"] = tempfile.mkdtemp(); os.environ["PHOTOEDITOR_AUDIO"] = "off"; os.environ["PHOTOEDITOR_SIMULATED_SCANNER"] = "on"
    import numpy as np, tifffile
    from PyQt6.QtWidgets import QApplication
    from photoeditor.features.settings import logic as S
    S.save({"scan_quality": False})
    app = QApplication([])
    from photoeditor.desktop.view import app_window as aw
    from photoeditor.desktop.view.scan_panels import PrescanDialog
    from photoeditor.desktop.scan_controller import ScanController
    win = aw.AppWindow(); win.resize(1500, 950); win.show()
    def pump(s):
        end = time.time() + s
        while time.time() < end: app.processEvents(); time.sleep(0.01)
    def wait(cond, secs=60):
        end = time.time() + secs
        while time.time() < end and not cond(): app.processEvents(); time.sleep(0.02)
        return cond()
    pump(1.5)

    # --- the tab is there, second in the rail, and opens
    order = list(win._tool_rail._buttons)
    assert order[:4] == ["active", "quick", "scan", "negative"], order
    win.go_to_tool_tab("scan"); pump(1.0)
    assert win._scan_panel._is_open and "scan" in win._tool_tab_panels()
    sc = win._scan

    # --- no scanner yet: the scan button waits, then Refresh finds the simulated one
    assert not win._scan_output_tool._scan_button.isEnabled() and sc.device() is None
    win._scanner_tool._refresh.click()
    assert wait(lambda: sc.devices)
    assert [d.model for d in sc.devices] == ["OpticFilm 8200i SE (simulated)"] and win._scanner_tool._device.count() == 1 and "1 scanner found" in win._scanner_tool._status.text()
    setup = win._scan_setup_tool
    assert [setup._dpi.itemData(i) for i in range(setup._dpi.count())] == [900, 1800, 3600, 7200] and not setup._preview.isHidden() and not setup._me.isHidden()

    # --- what is changed in the panels reaches the options, and is kept
    setup._dpi.setCurrentIndex(setup._dpi.findData(900)); setup._infrared.setChecked(True)
    setup._film.setCurrentIndex(setup._film.findData("mono"))
    assert sc.options["dpi"] == 900 and sc.options["film_type"] == "mono" and "stops infrared" in setup._notes.text(), setup._notes.text()
    setup._film.setCurrentIndex(setup._film.findData("negative"))
    again = ScanController()
    assert again.options["dpi"] == 900 and again.options["film_type"] == "negative" and again.backend_id == "sim", "kept for the next time"

    # --- a prescan, a crop drawn on it, and a scan of the crop
    out = tempfile.mkdtemp()
    win._scan_output_tool._folder.setText(out); win._scan_output_tool._prefix.setText("frame_")
    dialog = PrescanDialog(sc, win); dialog.show()
    assert wait(lambda: dialog._label._image is not None), "the preview arrives"
    assert dialog._label._image.width() > 100 and dialog._apply.isEnabled()
    dialog._label.set_crop((0.25, 0.25, 0.75, 0.75))
    dialog.accept()
    sc.window_from_crop(dialog.crop())
    assert sc.options["window"] == [0.25, 0.25, 0.75, 0.75] and "Crop: 50% by 50%" in setup._window.text() and not setup._clear.isHidden()
    win._scan_output_tool._scan_button.click()
    assert wait(lambda: sc.last_path), sc.message
    cropped = tifffile.imread(sc.last_path)
    sc.window_from_crop(None)
    assert sc.options["window"] is None and setup._clear.isHidden()
    full_path_before = sc.last_path
    sc.last_path = ""
    win._scan_output_tool._scan_button.click()
    assert wait(lambda: sc.last_path), sc.message
    whole = tifffile.imread(sc.last_path)
    assert os.path.basename(full_path_before) == "frame_0001.tif" and os.path.basename(sc.last_path) == "frame_0002.tif"
    assert abs(cropped.shape[0] * 2 - whole.shape[0]) <= 4 and abs(cropped.shape[1] * 2 - whole.shape[1]) <= 4 and cropped.shape[2] == 4, (cropped.shape, whole.shape)

    # --- the scan opens in the editor with Infrared Dust on, and says which scanner it was
    assert wait(lambda: win.controller.state.image_path == sc.last_path, 30)
    pump(4)
    c = win.controller
    info = c.dust_module_info("irdust")
    assert "irdust" in c.state.dust_extra and info["state"] == "ready" and info["scanner"] == "Plustek OpticFilm 8200i", info

    # --- a scan can be cancelled, and a missing folder is said
    sc.last_path = ""
    win._scan_output_tool._scan_button.click()
    pump(0.15)
    assert sc.busy and win._scan_output_tool._cancel.isVisibleTo(win._scan_output_tool), "scanning: Cancel is there"
    win._scan_output_tool._cancel.click()
    idle = wait(lambda: not sc.busy, 10)
    assert idle and sc.last_path == "" and sc.message == "Cancelled.", (idle, sc.last_path, sc.message, sc.error)
    win._scan_output_tool._folder.setText("")
    win._scan_output_tool._scan_button.click(); pump(0.3)
    assert "folder" in sc.message.lower()

    # --- a scanner that is not there says what to do
    sc.set_backend("plustek"); win._scanner_tool._refresh.click(); pump(2.5)
    assert sc.devices == [] and sc.message and ("pip install pyopticfilm" in sc.message or "No scanner" in sc.message), sc.message
    win.close()
    print("OK scan tab")
""")


def test_the_scan_tab_scans_with_the_simulated_scanner_crops_saves_and_opens_the_result():
    r = subprocess.run([sys.executable, "-c", _SCRIPT], env={**os.environ, "PYTHONPATH": SRC}, capture_output=True, text=True, timeout=600)
    assert r.returncode == 0 and "OK scan tab" in r.stdout, r.stdout[-1500:] + r.stderr[-3500:]
