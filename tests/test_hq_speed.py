"""The threaded full-size passes (density codes, flat field) and the 16-to-8-bit rounding give exactly the numbers the single-threaded ones did."""
import numpy as np

from photoeditor.features.flatfield import logic as flat
from photoeditor.features.lut.logic import to_uint8
from photoeditor.features.negative import printengine as pe


def test_to_uint8_matches_the_rounding_for_every_16_bit_level():
    x = np.arange(65536, dtype=np.uint16).reshape(256, 256)
    assert np.array_equal(to_uint8(x), ((x.astype(np.uint32) + 128) // 257).astype(np.uint8))
    im = np.random.default_rng(1).integers(0, 65536, (50, 60, 3), dtype=np.uint16)
    assert np.array_equal(to_uint8(im), ((im.astype(np.uint32) + 128) // 257).astype(np.uint8))
    eight = im[..., 0].astype(np.uint8)
    assert to_uint8(eight) is eight


def _flat_reference(px, gain):
    lin = flat._to_linear(px)
    lin *= gain
    np.clip(lin, 0.0, 1.0, out=lin)
    out = np.power(lin, np.float32(1.0 / flat._GAMMA))
    top = np.float32(65535.0 if px.dtype == np.uint16 else 255.0)
    out *= top
    return (out + np.float32(0.5)).astype(px.dtype)


def test_flatfield_in_bands_equals_one_pass():
    rng = np.random.default_rng(3)
    gain = rng.uniform(0.8, 1.3, (2100, 2100, 3)).astype(np.float32)        # big enough to be split into bands
    for px in (rng.integers(0, 65536, (2100, 2100, 3), dtype=np.uint16), rng.integers(0, 256, (2100, 2100, 3), dtype=np.uint8)):
        assert np.array_equal(flat.apply_flatfield(px, gain), _flat_reference(px, gain))


def test_density_codes_threaded_equals_one_thread(monkeypatch):
    px = np.random.default_rng(5).integers(0, 65536, (2100, 2100, 3), dtype=np.uint16)
    s = pe.Settings()
    threaded = pe.density_codes(px, s)
    monkeypatch.setattr(pe, "_WORKERS", 1)
    assert np.array_equal(threaded, pe.density_codes(px, s))
