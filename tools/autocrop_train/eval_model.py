"""Score the trained network on the held-out rolls, next to the app's two auto-crops (eval_baseline.py): on the untouched scan, and on the picture the app would hand it (inverted and
coloured by the app's own pipeline, since that is what auto crop looks at). `python eval_model.py [checkpoint]`"""
import dataclasses
import os
import sys

import numpy as np
import torch

os.environ.setdefault("PHOTOEDITOR_GPU", "off")
os.environ.setdefault("PHOTOEDITOR_DATA_DIR", os.path.join(os.environ.get("TEMP", "."), "autocrop-eval-data"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src"))
import common  # noqa: E402
from photoeditor.desktop.render import EditParams, Renderer  # noqa: E402
from photoeditor.desktop.session import AppState  # noqa: E402
from photoeditor.features.negative.logic import ProcessMode, detect_process_mode  # noqa: E402

CKPT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(common.DATA, "run", "best.pt")


def app_view(img):
    mode = detect_process_mode(img)
    base = dataclasses.replace(EditParams.from_state(AppState()), negative_inverted=mode != ProcessMode.E6)
    return Renderer().render(img, base, "eval", img.shape[1], want_stats=False)[1]


def score(net, pairs, label):
    ious, angs, missed = [], [], 0
    with torch.no_grad():
        for img, quad in pairs:
            prob = torch.sigmoid(net(torch.from_numpy(common.to_tensor_input(img))[None]))[0, 0].numpy()
            q = common.quad_from_prob(prob, img.shape[:2])
            if q is None:
                missed += 1
                ious.append(0.0)
                continue
            ious.append(common.quad_iou(q, quad, img.shape[:2]))
            angs.append(abs(common.tilt_deg(q, img.shape[:2]) - common.tilt_deg(quad, img.shape[:2])))
    ious = np.array(ious)
    print(f"{label:34s} mean IoU {ious.mean():.3f}  median IoU {np.median(ious):.3f}  IoU>0.9 {np.mean(ious > 0.9):.0%}  IoU>0.8 {np.mean(ious > 0.8):.0%}  "
          f"median tilt error {np.median(angs):.2f} deg  no frame {missed}/{len(pairs)}", flush=True)
    return ious


def main():
    items = common.load_set()
    _train, val = common.split(items)
    net = common.make_net()
    net.load_state_dict(torch.load(CKPT, map_location="cpu"))
    net.eval()
    quads = [common.order_quad(q) for _i, q, _f, _n in val]
    score(net, [(it[0], q) for it, q in zip(val, quads)], "on the untouched scan")
    score(net, [(app_view(it[0]), q) for it, q in zip(val, quads)], "on the app's picture (inverted)")


if __name__ == "__main__":
    main()
