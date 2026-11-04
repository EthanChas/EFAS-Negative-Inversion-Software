"""Film Dust - magholmes/film-dust's dust finder (MIT, Magnus Holmes), run as it is. No Qt imports.

film dust is a Photoshop plugin: a few thousand lines of JavaScript that find the dust, hairs and fibres on a film scan and decide, mark by mark, which are dust and which are the picture
(rules, and small networks trained on film scans). The engine is copied here unchanged (assets/filmdust/engine, see ORIGIN.txt there) and run in an embedded V8 (the `mini-racer`
package): the picture is handed over as a 16-bit array shared with the script, and the mask of every pixel the engine would heal comes back. Nothing of its own is rewritten, so what it
decides is what the plugin decides. EFAS then repairs under that mask with its own repair, in the scan, like the other dust tools (the plugin's own heal works on the finished picture).

The engine was tuned on 60 to 70 megapixel scans; a smaller one gets its careful pass (only marks that are clearly dust), and a scan over MAX_FULL_MP is looked at on a copy averaged down
by a whole factor, as the plugin does. About 6 seconds and 55 MB per megapixel in the plain JavaScript filters (a 24 MP scan: 2 minutes, 1.3 GB), so it runs on a worker and the result is kept on disk."""

import gc
import hashlib
import json
import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

import numpy as np

from ..datadir import FILM_DUST_CACHE_DIR, app_data_dir

ENGINE_DIR = Path(__file__).resolve().parents[2] / "assets" / "filmdust" / "engine"
POLARITIES = ("auto", "bright", "dark")
POLARITY_NAMES = {"auto": "Find out which", "bright": "White specks (a negative)", "dark": "Black specks (a slide)"}
SENSITIVITY_RANGE = (0.5, 2.0)
DEFAULT_SENSITIVITY = 1.0
TARGET_MP = 45.0          # the plugin works on 65 MP and averages down above 100; here above 60, to a copy nearest 45, to keep the memory of a long run down
MAX_FULL_MP = 60.0
_CACHE_KEEP = 200
_POLL = 0.25

_PRELUDE = """
var __defs = {}, __cache = {};
function __define(name, fn) { __defs[name] = fn; }
function require(name) {
  const key = name.replace(/^[.][/]/, "").replace(/[.]js$/, "");
  if (__cache[key]) return __cache[key].exports;
  const fn = __defs[key];
  if (!fn) throw new Error("Cannot find module " + name);
  const module = { exports: {} };
  __cache[key] = module;
  fn(module, module.exports, require);
  return module.exports;
}
var console = { log() {}, error() {}, warn() {} };
globalThis.CANCEL = false; globalThis.PROG = 0; globalThis.SAY = ""; globalThis.OUT = null; globalThis.ERR = null;
"""

_RUN = """
(async () => {
  try {
    const { cleanScan } = require("./pipeline");
    const r = await cleanScan(IMG, %(w)d, %(h)d, 3, %(opts)s, {
      progress: (f, words) => { PROG = f; SAY = words || ""; },
      tick: () => new Promise((resolve, reject) => setTimeout(() => (CANCEL ? reject(new Error("cancelled")) : resolve()), 1)),      // (a timer, so the host can ask for progress and say stop between slices)
      log: () => {},
    });
    globalThis.MASK = r.mask;
    globalThis.OUT = JSON.stringify(r.stats);
  } catch (e) { globalThis.ERR = String((e && e.message) || e); }
})();
"""


def clean(raw) -> dict:
    """The settings of the module as stored: {"polarity", "sensitivity"}, each brought into range (a bad one becomes its default)."""
    raw = raw if isinstance(raw, dict) else {}
    polarity = raw.get("polarity") if raw.get("polarity") in POLARITIES else "auto"
    try:
        sensitivity = min(max(float(raw.get("sensitivity", DEFAULT_SENSITIVITY)), SENSITIVITY_RANGE[0]), SENSITIVITY_RANGE[1])
    except (TypeError, ValueError):
        sensitivity = DEFAULT_SENSITIVITY
    return {"polarity": polarity, "sensitivity": round(sensitivity, 3)}


def available() -> bool:
    """True when the engine's files are there and the V8 package can be imported."""
    if not (ENGINE_DIR / "pipeline.js").is_file():
        return False
    try:
        import py_mini_racer  # noqa: F401
    except ImportError:
        from . import engine_install

        if not engine_install.activate():      # (a copy the Install button put in EFAS's own folder)
            return False
        try:
            import py_mini_racer  # noqa: F401,F811
        except ImportError:
            return False
    return True


class Cancelled(Exception):
    pass


@dataclass
class Analysis:
    mask: np.ndarray                              # uint8 H x W, 1 where the engine heals, at the size of the picture it was given
    stats: dict = field(default_factory=dict)     # what the engine reports: healed, left_alone, by_kind, polarity, seconds, small_scan...


def working_factor(width: int, height: int) -> int:
    """The whole factor the picture is averaged down by before it is looked at (the plugin's engine/scale.js, with this module's sizes): 1 up to MAX_FULL_MP."""
    mp = width * height / 1e6
    if mp <= MAX_FULL_MP:
        return 1
    return max(2, int(round((mp / TARGET_MP) ** 0.5)))


def average_down(img: np.ndarray, k: int) -> np.ndarray:
    """Plain k x k box mean, rounded half up, whole blocks only (a last partial row or column is dropped), a strip of rows at a time."""
    h, w = img.shape[:2]
    hd, wd = h // k, w // k
    out = np.empty((hd, wd, img.shape[2]), dtype=img.dtype)
    step = max(1, (1 << 24) // max(1, w * img.shape[2] * k))
    for y in range(0, hd, step):
        y1 = min(hd, y + step)
        block = img[y * k:y1 * k, :wd * k].astype(np.uint32).reshape(y1 - y, k, wd, k, img.shape[2]).sum(axis=(1, 3))
        out[y:y1] = ((block + (k * k) // 2) // (k * k)).astype(img.dtype)
    return out


def enlarge_mask(mask: np.ndarray, k: int, height: int, width: int) -> np.ndarray:
    """A working-size mask at full size; the rows and columns past the last whole block copy their neighbour."""
    big = np.repeat(np.repeat(mask, k, axis=0), k, axis=1)
    if big.shape[0] < height or big.shape[1] < width:
        big = np.pad(big, ((0, height - big.shape[0]), (0, width - big.shape[1])), mode="edge")
    return np.ascontiguousarray(big[:height, :width])


def to_u16(positive8: np.ndarray) -> np.ndarray:
    """An 8-bit positive as the engine's 16-bit input (values times 257, as the plugin does for an 8-bit document)."""
    return positive8.astype(np.uint16) * np.uint16(257)


def run_engine(img16: np.ndarray, polarity: str = "auto", sensitivity: float = DEFAULT_SENSITIVITY, scan_mp: float | None = None,
               progress: Optional[Callable[[float, str], None]] = None, cancelled: Optional[Callable[[], bool]] = None) -> Analysis:
    """The engine's find-and-heal on a positive-looking 16-bit picture (uint16 H x W x 3) as it is: the mask of what it heals at the picture's own size. `scan_mp` is the size of the scan
    the picture is a copy of (the engine's small-scan guard goes by it). Raises Cancelled when `cancelled` says so."""
    from . import engine_install

    engine_install.activate()
    from py_mini_racer import MiniRacer

    h, w = img16.shape[:2]
    if img16.dtype != np.uint16 or img16.ndim != 3 or img16.shape[2] != 3:
        raise ValueError("the picture must be uint16, H x W x 3")
    ctx = MiniRacer()
    try:
        ctx.eval(_PRELUDE)
        for path in sorted(ENGINE_DIR.glob("*.js")):
            ctx.eval("__define(%s, function(module, exports, require){%s\n});" % (json.dumps(path.stem), path.read_text(encoding="utf-8")))
        ctx.eval("globalThis.IMG = new Uint16Array(%d);" % (h * w * 3))
        buffer = ctx.eval("IMG.buffer")
        np.frombuffer(buffer, dtype=np.uint16)[:] = np.ascontiguousarray(img16).reshape(-1)
        opts = {"polarity": polarity if polarity in POLARITIES else "auto", "sensitivity": float(min(max(sensitivity, SENSITIVITY_RANGE[0]), SENSITIVITY_RANGE[1]))}
        if scan_mp:
            opts["scanMp"] = float(scan_mp)
        ctx.eval(_RUN % {"w": w, "h": h, "opts": json.dumps(opts)})
        said = ""
        while True:
            if cancelled is not None and cancelled():
                ctx.eval("CANCEL = true;")
            state = ctx.eval("OUT !== null ? 1 : (ERR !== null ? 2 : 0)")
            if progress is not None:
                words = ctx.eval("SAY")
                progress(float(ctx.eval("PROG")), words or said)
                said = words or said
            if state:
                break
            time.sleep(_POLL)
        if state == 2:
            message = ctx.eval("ERR")
            if "cancelled" in message:
                raise Cancelled()
            raise RuntimeError(f"the film dust engine failed: {message}")
        stats = json.loads(ctx.eval("OUT"))
        mask = np.frombuffer(ctx.eval("MASK.buffer"), dtype=np.uint8)[:h * w].reshape(h, w).copy()
        return Analysis((mask > 0).astype(np.uint8), stats)
    finally:
        try:
            ctx.close()
        except Exception:
            pass
        del ctx
        gc.collect()


def analyse(positive8: np.ndarray, polarity: str = "auto", sensitivity: float = DEFAULT_SENSITIVITY,
            progress: Optional[Callable[[float, str], None]] = None, cancelled: Optional[Callable[[], bool]] = None) -> Analysis:
    """A positive-looking 8-bit picture (uint8 H x W x 3, what AI Dust is shown too) looked at as a whole scan: averaged down first when it is bigger than MAX_FULL_MP, the mask drawn back
    at the picture's own size."""
    h, w = positive8.shape[:2]
    k = working_factor(w, h)
    img = to_u16(positive8)
    if k > 1:
        img = average_down(img, k)
    result = run_engine(img, polarity, sensitivity, scan_mp=(w * h / 1e6) if k > 1 else None, progress=progress, cancelled=cancelled)
    if k > 1:
        result = Analysis(enlarge_mask(result.mask, k, h, w), {**result.stats, "worked_on": f"a copy averaged down by {k}"})
    return result


def mask_for_source(mask: np.ndarray, shape: tuple[int, int]) -> np.ndarray:
    """The mask at a source's own size (h, w)."""
    if mask.shape == tuple(shape):
        return mask
    import cv2

    return (cv2.resize(mask.astype(np.float32), (shape[1], shape[0]), interpolation=cv2.INTER_AREA) > 0).astype(np.uint8)


# ---------------------------------------------------------------- kept on disk, so a photo is looked at once
def _engine_signature() -> str:
    try:
        st = (ENGINE_DIR / "pipeline.js").stat()
        return f"{st.st_size}-{int(st.st_mtime)}-{sum(p.stat().st_size for p in ENGINE_DIR.glob('*.js'))}"
    except OSError:
        return "none"


def cache_dir() -> str:
    return os.path.join(app_data_dir(), FILM_DUST_CACHE_DIR)


def cache_file(path: str, inverted: bool, mono: bool, polarity: str, sensitivity: float) -> str:
    """Where the analysis of one photo (as it is shown to the engine, with these settings) is kept; changes when the file or the engine does."""
    try:
        st = os.stat(path)
        sig = f"{st.st_size}-{st.st_mtime_ns}"
    except OSError:
        sig = "gone"
    key = f"{os.path.normcase(os.path.abspath(path))}|{sig}|{int(inverted)}|{int(mono)}|{polarity}|{round(float(sensitivity), 3)}|{_engine_signature()}"
    return os.path.join(cache_dir(), hashlib.sha1(key.encode("utf-8")).hexdigest() + ".npz")


def load_cached(path: str, inverted: bool, mono: bool, polarity: str, sensitivity: float) -> Optional[Analysis]:
    try:
        with np.load(cache_file(path, inverted, mono, polarity, sensitivity)) as data:
            return Analysis(data["mask"], json.loads(str(data["stats"])))
    except (OSError, ValueError, KeyError):
        return None


def save_cached(path: str, inverted: bool, mono: bool, polarity: str, sensitivity: float, analysis: Analysis) -> None:
    try:
        os.makedirs(cache_dir(), exist_ok=True)
        target = cache_file(path, inverted, mono, polarity, sensitivity)
        tmp = target + ".part"
        with open(tmp, "wb") as f:
            np.savez_compressed(f, mask=analysis.mask, stats=np.array(json.dumps(analysis.stats)))
        os.replace(tmp, target)
        files = sorted((os.path.join(cache_dir(), n) for n in os.listdir(cache_dir()) if n.endswith(".npz")), key=os.path.getmtime)
        for old in files[:-_CACHE_KEEP]:
            os.remove(old)
    except OSError:
        pass


def analysis_of(path: str, raw: np.ndarray, inverted: bool, mono: bool, polarity: str, sensitivity: float,
                progress: Optional[Callable[[float, str], None]] = None, cancelled: Optional[Callable[[], bool]] = None) -> Optional[Analysis]:
    """The analysis of a photo: from the cache when it has been done, else made (and cached)."""
    from ..aidust import logic as ai

    cached = load_cached(path, inverted, mono, polarity, sensitivity)
    if cached is not None and cached.mask.shape == raw.shape[:2]:
        return cached
    try:
        analysis = analyse(ai.positive_view(raw, inverted, mono), polarity, sensitivity, progress, cancelled)
    except Cancelled:
        return None
    save_cached(path, inverted, mono, polarity, sensitivity, analysis)
    return analysis
