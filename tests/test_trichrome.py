"""Trichrome: three filtered black-and-white frames become one colour picture (features/trichrome/logic.py)."""
import numpy as np
import pytest

from photoeditor.features.trichrome import logic


def _scene(h=240, w=360, seed=3):
    """A coloured test scene with sharp shapes and soft texture, as float 0..1."""
    rng = np.random.default_rng(seed)
    import cv2
    tex = cv2.GaussianBlur(rng.random((h, w, 3)).astype(np.float32), (0, 0), 3)
    tex = (tex - tex.min()) / (tex.max() - tex.min())
    img = 0.25 + 0.5 * tex
    img[40:120, 60:160] = (0.9, 0.2, 0.2)          # a red block: bright in the red frame, dark in the others
    img[130:210, 180:300] = (0.1, 0.8, 0.3)
    img[20:70, 250:330] = (0.2, 0.3, 0.95)
    return np.clip(img, 0, 1)


def _frames(scene, shifts=((0, 0), (0, 0), (0, 0))):
    """The grey frame shot through each filter, moved by `shifts` (dx, dy) as a sloppy filter change would."""
    import cv2
    out = []
    for c, (dx, dy) in enumerate(shifts):
        plane = scene[..., c]
        m = np.float32([[1, 0, dx], [0, 1, dy]])
        moved = cv2.warpAffine(plane, m, (plane.shape[1], plane.shape[0]), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        g = np.round(moved * 255).astype(np.uint8)
        out.append(np.stack([g, g, g], axis=-1))        # a grey frame as an RGB picture, as EFAS renders one
    return out


def test_aligned_frames_become_the_channels():
    scene = _scene()
    r, g, b = _frames(scene)
    res = logic.combine(r, g, b)
    assert res.rgb16.dtype == np.uint16 and res.rgb16.shape == (240, 360, 3)
    assert not any(res.trimmed) and not res.warnings
    assert np.abs(res.rgb16 / 65535.0 - scene).max() < 0.01


def test_frames_that_moved_are_put_back_and_the_edges_trimmed():
    scene = _scene()
    r, g, b = _frames(scene, shifts=((6.0, -4.0), (0, 0), (-5.0, 7.0)))
    res = logic.combine(r, g, b)
    assert not res.warnings, res.warnings
    assert res.shifts[0] == pytest.approx((6.0, -4.0), abs=0.4) and res.shifts[2] == pytest.approx((-5.0, 7.0), abs=0.4)
    left, top, right, bottom = res.trimmed
    assert left > 0 and right > 0 and top > 0 and bottom > 0
    h, w = res.rgb16.shape[:2]
    assert (w, h) == (360 - left - right, 240 - top - bottom)
    ref = scene[top:240 - bottom, left:360 - right]
    assert np.abs(res.rgb16 / 65535.0 - ref).mean() < 0.01, "after alignment the colours sit where the scene's colours are"
    no_align = logic.combine(r, g, b, align=False)
    assert np.abs(no_align.rgb16 / 65535.0 - scene).mean() > 3 * np.abs(res.rgb16 / 65535.0 - ref).mean(), "without alignment the colours are fringed"


def test_different_sizes_are_refused_in_plain_words():
    r, g, b = _frames(_scene())
    with pytest.raises(logic.TrichromeError, match="not the same size"):
        logic.combine(r[:200], g, b)


def test_frames_that_cannot_be_matched_are_left_alone_and_reported():
    scene = _scene()
    r, g, b = _frames(scene)
    r = np.random.default_rng(9).integers(0, 255, r.shape, dtype=np.uint8)       # nothing in common with the green frame
    res = logic.combine(r, g, b)
    assert any("red frame could not be matched" in w for w in res.warnings)


def test_balance_makes_the_channel_medians_equal_without_clipping():
    scene = _scene()
    r, g, b = _frames(scene)
    res = logic.combine(r, g, b, balance=True)
    med = np.median(res.rgb16.reshape(-1, 3), axis=0)
    assert med.max() / med.min() < 1.02 and max(res.gains) == pytest.approx(1.0)
    assert logic.combine(r, g, b).gains == (1.0, 1.0, 1.0)


def test_sixteen_bit_and_grey_inputs_and_the_tiff(tmp_path):
    import cv2
    scene = _scene()
    r, g, b = [np.round(scene[..., c] * 65535).astype(np.uint16) for c in range(3)]       # 16-bit, one channel
    res = logic.combine(r, g, b)
    assert np.abs(res.rgb16 / 65535.0 - scene).max() < 0.001
    path = str(tmp_path / "caf\u00e9" / "x_trichrome.tif")
    (tmp_path / "caf\u00e9").mkdir()
    logic.write_tiff(res.rgb16, path)
    back = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_UNCHANGED)
    assert back.dtype == np.uint16 and np.array_equal(back[..., ::-1], res.rgb16)
    assert logic.suggested_output(str(tmp_path / "a.cr2")).endswith("a_trichrome.tif")
    assert "16-bit colour picture" in logic.summarise(res)
