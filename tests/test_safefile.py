"""Replacing and removing files that an antivirus scanner, the indexer, OneDrive or Adobe Bridge may be holding for a moment (features/safefile.py; after NegPy 0.68)."""
import errno
import os
import stat

import numpy as np
import pytest

from photoeditor.features import safefile
from photoeditor.features.export.logic import ExportOptions, save_image


@pytest.fixture()
def windows(monkeypatch):
    monkeypatch.setattr(safefile, "IS_WINDOWS", True)
    monkeypatch.setattr(safefile.time, "sleep", lambda _s: None)


def _flaky(real, failures: int, code: int = errno.EACCES):
    """A stand-in for a function that fails `failures` times because the file is held, then works."""
    calls = {"n": 0}

    def fake(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] <= failures:
            raise OSError(code, "the file is in use by another process")
        return real(*args, **kwargs)
    return fake, calls


def test_a_file_held_for_a_moment_is_replaced_once_it_is_let_go(windows, monkeypatch, tmp_path):
    src, dst = tmp_path / "new.part", tmp_path / "photo.jpg"
    src.write_text("new"); dst.write_text("old")
    fake, calls = _flaky(os.replace, failures=3)
    monkeypatch.setattr(safefile.os, "replace", fake)
    safefile.replace_file(str(src), str(dst))
    assert dst.read_text() == "new" and not src.exists() and calls["n"] == 4, "tried again until it worked"


def test_a_busy_file_is_also_waited_for(windows, monkeypatch, tmp_path):
    src, dst = tmp_path / "a.part", tmp_path / "a.jpg"
    src.write_text("x")
    fake, calls = _flaky(os.replace, failures=2, code=errno.EBUSY)
    monkeypatch.setattr(safefile.os, "replace", fake)
    safefile.replace_file(str(src), str(dst))
    assert dst.read_text() == "x" and calls["n"] == 3


def test_it_gives_up_when_the_file_stays_held(windows, monkeypatch, tmp_path):
    src, dst = tmp_path / "a.part", tmp_path / "a.jpg"
    src.write_text("x")
    clock = iter(float(i) * 0.5 for i in range(1000))
    monkeypatch.setattr(safefile.time, "monotonic", lambda: next(clock))
    fake, calls = _flaky(os.replace, failures=10 ** 6)
    monkeypatch.setattr(safefile.os, "replace", fake)
    with pytest.raises(OSError) as err:
        safefile.replace_file(str(src), str(dst), timeout=2.0)
    assert err.value.errno == errno.EACCES and 2 <= calls["n"] <= 8, "after the time was up, the error is the real one"


def test_another_error_is_not_waited_for(windows, monkeypatch, tmp_path):
    fake, calls = _flaky(os.replace, failures=10, code=errno.ENOENT)
    monkeypatch.setattr(safefile.os, "replace", fake)
    with pytest.raises(OSError) as err:
        safefile.replace_file(str(tmp_path / "missing.part"), str(tmp_path / "a.jpg"))
    assert err.value.errno == errno.ENOENT and calls["n"] == 1


def test_a_read_only_copy_does_not_stop_an_export_over_it(windows, tmp_path):
    src, dst = tmp_path / "a.part", tmp_path / "a.jpg"
    src.write_text("new"); dst.write_text("old")
    os.chmod(dst, stat.S_IREAD)
    safefile.replace_file(str(src), str(dst))
    assert dst.read_text() == "new"
    os.chmod(dst, stat.S_IWRITE | stat.S_IREAD)


def test_on_other_systems_it_is_a_plain_replace(monkeypatch, tmp_path):
    monkeypatch.setattr(safefile, "IS_WINDOWS", False)
    src, dst = tmp_path / "a.part", tmp_path / "a.jpg"
    src.write_text("new")
    fake, calls = _flaky(os.replace, failures=1)
    monkeypatch.setattr(safefile.os, "replace", fake)
    with pytest.raises(OSError):
        safefile.replace_file(str(src), str(dst))
    assert calls["n"] == 1, "no waiting where the problem does not happen"


def test_removing_a_file_that_is_not_there_or_is_held(windows, monkeypatch, tmp_path):
    safefile.safe_unlink(None); safefile.safe_unlink(""); safefile.safe_unlink(str(tmp_path / "nothing.part"))
    held = tmp_path / "held.part"; held.write_text("x")
    fake, calls = _flaky(os.unlink, failures=2)
    monkeypatch.setattr(safefile.os, "unlink", fake)
    safefile.safe_unlink(str(held))
    assert not held.exists() and calls["n"] == 3
    readonly = tmp_path / "ro.part"; readonly.write_text("x"); os.chmod(readonly, stat.S_IREAD)
    safefile.safe_unlink(str(readonly))
    assert not readonly.exists(), "a read-only leftover is removed too"


def test_a_removal_that_cannot_be_done_is_quiet(windows, monkeypatch, tmp_path):
    stuck = tmp_path / "stuck.part"; stuck.write_text("x")
    clock = iter(float(i) for i in range(1000))
    monkeypatch.setattr(safefile.time, "monotonic", lambda: next(clock))
    monkeypatch.setattr(safefile.os, "unlink", lambda _p: (_ for _ in ()).throw(OSError(errno.EACCES, "held")))
    safefile.safe_unlink(str(stuck))          # no exception: a leftover temporary file must never turn an export into an error
    assert stuck.exists()


def test_an_export_into_a_folder_something_is_watching_still_lands(windows, monkeypatch, tmp_path):
    dest = tmp_path / "out.png"
    fake, calls = _flaky(os.replace, failures=2)
    monkeypatch.setattr(safefile.os, "replace", fake)
    pixels = np.full((20, 30, 3), 128, np.uint8)
    save_image(pixels, str(dest), ExportOptions(fmt="png"))
    assert dest.is_file() and dest.stat().st_size > 0 and not (tmp_path / "out.png.part").exists() and calls["n"] == 3
