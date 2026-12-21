"""How today's two auto-crops do on the same held-out photos, judged against Ethan's own crops: the app's own pipeline (inversion, colour) makes the picture they look at, and the
auto-crop steps of AppController.auto_crop are followed (detect, straighten, detect again). Compares frame quads in the untouched scan's frame: IoU and tilt error."""
import dataclasses
import os
import sys

import numpy as np

os.environ.setdefault("PHOTOEDITOR_GPU", "off")
os.environ.setdefault("PHOTOEDITOR_DATA_DIR", os.path.join(os.environ.get("TEMP", "."), "autocrop-eval-data"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src"))
import common  # noqa: E402
from photoeditor.desktop.render import EditParams, Renderer  # noqa: E402
from photoeditor.desktop.session import AppState  # noqa: E402
from photoeditor.features.geometry.autocrop import AUTO_STRAIGHTEN_MAX, AUTO_STRAIGHTEN_MIN, detect_frame  # noqa: E402
from photoeditor.features.geometry.gradientcrop import detect_gradient_frame  # noqa: E402
from photoeditor.features.geometry.logic import FINE_ROTATION_LIMIT, map_display_to_raw  # noqa: E402
from photoeditor.features.negative.logic import ProcessMode, detect_process_mode  # noqa: E402


def app_auto_crop(img, method):
    """-> quad in fractions of the scan, or None when the auto-crop finds no frame."""
    mode = detect_process_mode(img)
    base = dataclasses.replace(EditParams.from_state(AppState()), negative_inverted=mode != ProcessMode.E6)
    r = Renderer()

    def render(params):
        return r.render(img, params, f"{method}-{params.fine_rotation}", img.shape[1], want_stats=False)[1]

    def detect(pre, upright=False):
        if method == "gradient":
            return detect_gradient_frame(pre, max_skew=0.0 if upright else AUTO_STRAIGHTEN_MAX)
        return detect_frame(pre)

    fine = 0.0
    pre = render(base)
    det = detect(pre)
    if det is None:
        return None
    if AUTO_STRAIGHTEN_MIN <= abs(det.skew_deg) <= AUTO_STRAIGHTEN_MAX:
        fine = round(max(-FINE_ROTATION_LIMIT, min(FINE_ROTATION_LIMIT, fine - det.skew_deg)), 2)
        pre = render(dataclasses.replace(base, fine_rotation=fine))
        again = detect(pre, upright=True)
        if again is not None:
            det = again
    h, w = pre.shape[:2]
    return np.array([map_display_to_raw(u, v, det.rect, (h, w), 0, False, False, fine, 0.0, 0.0, 0.0) for u, v in ((0, 0), (1, 0), (1, 1), (0, 1))])


def main():
    items = common.load_set()
    _train, val = common.split(items)
    out = {}
    for method in ("color", "gradient"):
        ious, angs, missed = [], [], 0
        for img, quad, _f, _n in val:
            q = app_auto_crop(img, method)
            if q is None:
                missed += 1
                ious.append(0.0)
                angs.append(np.nan)
                continue
            q = common.order_quad(np.clip(q, -0.5, 1.5))
            ious.append(common.quad_iou(q, common.order_quad(quad), img.shape[:2]))
            angs.append(abs(common.tilt_deg(q, img.shape[:2]) - common.tilt_deg(quad, img.shape[:2])))
        ious, angs = np.array(ious), np.array(angs)
        out[method] = (float(ious.mean()), float(np.nanmedian(angs)), float((ious > 0.9).mean()), missed)
        print(f"{method:9s} mean IoU {ious.mean():.3f}  median tilt error {np.nanmedian(angs):.2f} deg  IoU>0.9 {np.mean(ious > 0.9):.0%}  found no frame on {missed}/{len(val)}", flush=True)
    return out


if __name__ == "__main__":
    main()
