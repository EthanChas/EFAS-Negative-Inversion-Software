"""Contrast Equalizer on the graphics card (Vulkan, through wgpu) - the same maths as features/contrasteq/logic.py (`_decompose_and_synthesize`), one pass over the whole picture for each scale.

The processor takes 8 seconds on a preview and nearly three minutes on a 24 megapixel picture because every scale reads 25 neighbours of every pixel. Here the Lab picture lives in three float
buffers on the card (the input of the scale, the average it makes, and the sum of the details), each scale is one pass, and the picture comes back once at the end. Any trouble (no card,
a picture too large for its buffers, an error) gives None, and the caller does the work on the processor."""
import logging
import threading
import time
from string import Template

import numpy as np

from . import MIN_PIXELS, enabled, limit
from . import device as gpu_device
from .throttle import Throttle

_log = logging.getLogger("photoeditor.gpu")
_lock = threading.Lock()
_programs: dict = {}
STATS = {"runs": 0, "pixels": 0}
RECORD = 64                      # floats in the parameters of one dispatch (a record is padded to 256 bytes, the offset alignment of a binding)
WORKGROUP = 8

_SOURCE = Template(r"""
@group(0) @binding(0) var<storage, read> a_in: array<vec4<f32>>;
@group(0) @binding(1) var<storage, read_write> b_out: array<vec4<f32>>;
@group(0) @binding(2) var<storage, read_write> sum_out: array<vec4<f32>>;
@group(0) @binding(3) var<storage, read> prm: array<f32>;

fn width() -> i32 { return i32(prm[0]); }
fn height() -> i32 { return i32(prm[1]); }
fn at(x: i32, y: i32) -> u32 { return u32(clamp(y, 0, height() - 1)) * u32(width()) + u32(clamp(x, 0, width() - 1)); }

fn tap(k: i32) -> f32 {
    if (k == 0 || k == 4) { return 1.0; }
    if (k == 1 || k == 3) { return 4.0; }
    return 6.0;
}

// one scale: the edge-avoiding average of a_in (b_out), and what it left out, thresholded and boosted, added to sum_out
@compute @workgroup_size($WG, $WG)
fn scale(@builtin(global_invocation_id) gid: vec3<u32>) {
    let x = i32(gid.x);
    let y = i32(gid.y);
    if (x >= width() || y >= height()) { return; }
    let m = i32(prm[2]);
    let sharpen = prm[3];
    let thr = vec3<f32>(prm[4], prm[5], prm[6]);
    let boost = vec3<f32>(prm[8], prm[9], prm[10]);
    let here = at(x, y);
    let c = a_in[here].xyz;
    var sum_l = 0.0;
    var sum_a = 0.0;
    var sum_b = 0.0;
    var wgt_l = 0.0;
    var wgt_c = 0.0;
    for (var jj = 0; jj < 5; jj = jj + 1) {
        for (var ii = 0; ii < 5; ii = ii + 1) {
            let f = tap(jj) * tap(ii) / 256.0;
            let nb = a_in[at(x + (ii - 2) * m, y + (jj - 2) * m)].xyz;
            let dl = c.x - nb.x;
            let da = c.y - nb.y;
            let db = c.z - nb.z;
            let wl = f * exp(-sharpen * (dl * dl));
            let wc = f * exp(-sharpen * (da * da + db * db));
            wgt_l = wgt_l + wl;
            wgt_c = wgt_c + wc;
            sum_l = sum_l + wl * nb.x;
            sum_a = sum_a + wc * nb.y;
            sum_b = sum_b + wc * nb.z;
        }
    }
    let coarse = vec3<f32>(sum_l / wgt_l, sum_a / wgt_c, sum_b / wgt_c);
    let detail = c - coarse;
    let amount = min(detail + thr, vec3<f32>(0.0)) + max(detail - thr, vec3<f32>(0.0));
    b_out[here] = vec4<f32>(coarse, 0.0);
    let old = sum_out[here].xyz;
    sum_out[here] = vec4<f32>(old + boost * amount, 0.0);
}

// linear sRGB to CIE Lab (D50): a_in -> b_out
@compute @workgroup_size($WG, $WG)
fn to_lab(@builtin(global_invocation_id) gid: vec3<u32>) {
    let x = i32(gid.x);
    let y = i32(gid.y);
    if (x >= width() || y >= height()) { return; }
    let here = at(x, y);
    let c = a_in[here].xyz;
    let xyz = vec3<f32>(dot(vec3<f32>($XR), c), dot(vec3<f32>($YR), c), dot(vec3<f32>($ZR), c)) / vec3<f32>($WHITE);
    var f = vec3<f32>(0.0);
    for (var k = 0; k < 3; k = k + 1) {
        let v = xyz[k];
        if (v > $EPS) { f[k] = pow(v, 1.0 / 3.0); } else { f[k] = ($KAPPA * v + 16.0) / 116.0; }
    }
    b_out[here] = vec4<f32>(116.0 * f.y - 16.0, 500.0 * (f.x - f.y), 200.0 * (f.y - f.z), 0.0);
}

// CIE Lab (D50) to linear sRGB: a_in -> b_out
@compute @workgroup_size($WG, $WG)
fn to_rgb(@builtin(global_invocation_id) gid: vec3<u32>) {
    let x = i32(gid.x);
    let y = i32(gid.y);
    if (x >= width() || y >= height()) { return; }
    let here = at(x, y);
    let lab = a_in[here].xyz;
    let fy = (lab.x + 16.0) / 116.0;
    let fx = fy + lab.y / 500.0;
    let fz = fy - lab.z / 200.0;
    var xr = (116.0 * fx - 16.0) / $KAPPA;
    if (fx * fx * fx > $EPS) { xr = fx * fx * fx; }
    var yr = lab.x / $KAPPA;
    if (lab.x > $KAPPA * $EPS) { yr = fy * fy * fy; }
    var zr = (116.0 * fz - 16.0) / $KAPPA;
    if (fz * fz * fz > $EPS) { zr = fz * fz * fz; }
    let xyz = vec3<f32>(xr, yr, zr) * vec3<f32>($WHITE);
    b_out[here] = vec4<f32>(dot(vec3<f32>($RR), xyz), dot(vec3<f32>($GR), xyz), dot(vec3<f32>($BR), xyz), 0.0);
}

// the residue after the last scale is added back: sum_out += a_in
@compute @workgroup_size($WG, $WG)
fn residue(@builtin(global_invocation_id) gid: vec3<u32>) {
    let x = i32(gid.x);
    let y = i32(gid.y);
    if (x >= width() || y >= height()) { return; }
    let here = at(x, y);
    sum_out[here] = vec4<f32>(sum_out[here].xyz + a_in[here].xyz, 0.0);
}
""")


def _constants() -> dict:
    """The colour matrices and constants of features/contrasteq/logic.py, written into the kernels."""
    from ..contrasteq import logic as C

    row = lambda m, i: ", ".join(repr(float(v)) for v in m[i])
    forward, back = C._SRGB_TO_XYZ_D50, C._XYZ_D50_TO_SRGB
    return {"XR": row(forward, 0), "YR": row(forward, 1), "ZR": row(forward, 2), "RR": row(back, 0), "GR": row(back, 1), "BR": row(back, 2),
            "WHITE": ", ".join(repr(float(v)) for v in C._WHITE_D50), "EPS": repr(float(C._EPS)), "KAPPA": repr(float(C._KAPPA))}


class _Program:
    """The compiled kernels for one opened card (made once)."""

    def __init__(self, device):
        import wgpu

        self.wgpu = wgpu
        self.device = device
        stage = wgpu.ShaderStage.COMPUTE
        kinds = ["read-only-storage", "storage", "storage", "read-only-storage"]
        self.layout = device.create_bind_group_layout(entries=[{"binding": i, "visibility": stage, "buffer": {"type": kind}} for i, kind in enumerate(kinds)])
        module = device.create_shader_module(code=_SOURCE.substitute(WG=WORKGROUP, **_constants()))
        layout = device.create_pipeline_layout(bind_group_layouts=[self.layout])
        self.pipelines = {name: device.create_compute_pipeline(layout=layout, compute={"module": module, "entry_point": name}) for name in ("scale", "residue", "to_lab", "to_rgb")}
        self.wait = device.create_buffer(size=256, usage=wgpu.BufferUsage.STORAGE | wgpu.BufferUsage.COPY_DST | wgpu.BufferUsage.COPY_SRC)


def _program(device) -> _Program:
    key = id(device)
    if key not in _programs:
        _programs.clear()
        _programs[key] = _Program(device)
    return _programs[key]


def usable(shape) -> bool:
    return enabled() and len(shape) == 3 and shape[2] == 3 and shape[0] * shape[1] >= MIN_PIXELS and gpu_device.available()


def warm_up() -> bool:
    """Open the card and compile the kernels now, so the first Contrast Equalizer does not wait for it."""
    if not enabled():
        return False
    try:
        device = gpu_device.get_device()
        if device is None:
            return False
        with _lock:
            _program(device)
        return True
    except Exception as exc:
        gpu_device.disable(f"{exc.__class__.__name__}: {exc}")
        return False


def _fits(device, n: int) -> bool:
    try:
        biggest = int(device.limits.get("max-storage-buffer-binding-size", 128 * 1024 * 1024))
    except Exception:
        biggest = 128 * 1024 * 1024
    return n * 16 <= biggest


def run(lab: np.ndarray, thrs: np.ndarray, boost: np.ndarray, sharp: np.ndarray, max_scale: int, linear: bool = False) -> np.ndarray | None:
    """The scales of `equalize_lab` on the card for a (h, w, 3) float32 picture; the float32 result, or None when the card is not to be used or the picture does not fit. With `linear` the picture
    is linear sRGB and comes back as linear sRGB (the Lab conversions are done on the card too); without it, it is Lab both ways."""
    if lab.dtype != np.float32 or not usable(lab.shape):
        return None
    h, w = lab.shape[:2]
    n = h * w
    try:
        with _lock:
            device = gpu_device.get_device()
            if device is None or not _fits(device, n):
                return None
            prog = _program(device)
            wgpu = prog.wgpu
            queue = device.queue
            usage = wgpu.BufferUsage.STORAGE | wgpu.BufferUsage.COPY_DST | wgpu.BufferUsage.COPY_SRC
            size = n * 16
            ping, pong, total = (device.create_buffer(size=size, usage=usage) for _ in range(3))
            rgba = np.zeros((h, w, 4), dtype=np.float32)
            rgba[..., :3] = lab
            queue.write_buffer(ping, 0, np.ascontiguousarray(rgba))
            del rgba
            table = np.zeros((max_scale + 1, RECORD), dtype=np.float32)
            for s in range(max_scale):
                table[s, 0:4] = (w, h, 1 << s, float(sharp[s]))
                table[s, 4:7] = thrs[s][:3]
                table[s, 8:11] = boost[s][:3]
            table[max_scale, 0:2] = (w, h)
            prm = device.create_buffer(size=max(256, table.nbytes), usage=usage)
            queue.write_buffer(prm, 0, np.ascontiguousarray(table))

            def dispatch(name, a, b, c, record):
                group = device.create_bind_group(layout=prog.layout, entries=[
                    {"binding": 0, "resource": {"buffer": a, "offset": 0, "size": a.size}},
                    {"binding": 1, "resource": {"buffer": b, "offset": 0, "size": b.size}},
                    {"binding": 2, "resource": {"buffer": c, "offset": 0, "size": c.size}},
                    {"binding": 3, "resource": {"buffer": prm, "offset": record * RECORD * 4, "size": RECORD * 4}},
                ])
                encoder = device.create_command_encoder()
                compute = encoder.begin_compute_pass()
                compute.set_pipeline(prog.pipelines[name])
                compute.set_bind_group(0, group)
                compute.dispatch_workgroups((w + WORKGROUP - 1) // WORKGROUP, (h + WORKGROUP - 1) // WORKGROUP, 1)
                compute.end()
                queue.submit([encoder.finish()])

            source, target = ping, pong
            if linear:
                dispatch("to_lab", ping, pong, total, max_scale)
                source, target = pong, ping
            throttle = Throttle(limit())
            for s in range(max_scale):
                started = time.perf_counter()
                dispatch("scale", source, target, total, s)
                if limit() < 100:
                    queue.read_buffer(prog.wait, 0, 4)          # wait for this scale, so the rest can be taken between
                throttle.after_band(time.perf_counter() - started)
                source, target = target, source
            dispatch("residue", source, target, total, max_scale)
            result = total
            if linear:
                dispatch("to_rgb", total, ping if source is not ping else pong, source if source is not ping else ping, max_scale)
                result = ping if source is not ping else pong
            data = queue.read_buffer(result, 0, size)
            out = np.frombuffer(data, dtype=np.float32, count=n * 4).reshape(h, w, 4)[..., :3].copy()
            for b in (ping, pong, total, prm):
                b.destroy()
            STATS["runs"] += 1
            STATS["pixels"] += n
            return out
    except Exception as exc:
        gpu_device.disable(f"{exc.__class__.__name__}: {exc}")
        return None
