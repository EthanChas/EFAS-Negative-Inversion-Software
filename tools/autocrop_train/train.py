"""Train the autocrop network (CPU). `python train.py [minutes]` - stops at the time limit, keeps the checkpoint with the best validation IoU on rolls it never saw."""
import os
import sys
import time

import numpy as np
import torch
from torch import nn

import common
import augment

torch.set_num_threads(10)
OUT = os.path.join(common.DATA, "run")
os.makedirs(OUT, exist_ok=True)


class AugSet(torch.utils.data.Dataset):
    def __init__(self, items, n):
        self.items, self.n = items, n

    def __len__(self):
        return self.n

    def __getitem__(self, i):
        info = torch.utils.data.get_worker_info()
        seed = (info.seed if info else 0) + i * 7919 + int(time.time() * 1000) % 100000
        x, y = augment.sample(np.random.default_rng(seed), self.items, i % len(self.items))
        return torch.from_numpy(x), torch.from_numpy(y)


def dice_bce(logits, y):
    bce = nn.functional.binary_cross_entropy_with_logits(logits, y)
    p = torch.sigmoid(logits)
    inter = (p * y).sum((1, 2, 3))
    dice = 1 - (2 * inter + 1) / (p.sum((1, 2, 3)) + y.sum((1, 2, 3)) + 1)
    return bce + dice.mean()


def evaluate(net, val):
    net.eval()
    ious, angs = [], []
    with torch.no_grad():
        for img, quad, _f, _n in val:
            x = torch.from_numpy(common.to_tensor_input(img))[None]
            prob = torch.sigmoid(net(x))[0, 0].numpy()
            q = common.quad_from_prob(prob, img.shape[:2])
            if q is None:
                ious.append(0.0)
                angs.append(45.0)
                continue
            ious.append(common.quad_iou(q, quad, img.shape[:2]))
            angs.append(abs(common.tilt_deg(q, img.shape[:2]) - common.tilt_deg(quad, img.shape[:2])))
    net.train()
    return float(np.mean(ious)), float(np.median(angs)), float(np.mean(np.array(ious) > 0.9))


def main():
    minutes = float(sys.argv[1]) if len(sys.argv) > 1 else 30
    items = common.load_set()
    train, val = common.split(items)
    import cv2
    app_views = [(cv2.imread(os.path.join(common.DATA, "images_app", f"{n}.png"))[:, :, ::-1].copy(), q, f, n) for _i, q, f, n in train]        # the picture the app's auto crop looks at
    train = train + app_views
    print(f"train {len(train)} (raw scans and the app's inverted views), validation {len(val)} (whole rolls held out)", flush=True)
    net = common.make_net()
    print("parameters", sum(p.numel() for p in net.parameters()), flush=True)
    opt = torch.optim.AdamW(net.parameters(), lr=2e-3, weight_decay=1e-4)
    per_epoch = 640
    loader_args = dict(batch_size=16, num_workers=3, persistent_workers=True)
    t0 = time.time()
    best, epoch = -1.0, 0
    total_epochs_guess = None
    while True:
        elapsed = (time.time() - t0) / 60
        if elapsed > minutes:
            break
        frac = min(1.0, elapsed / minutes)
        for g in opt.param_groups:
            g["lr"] = 2e-3 * (0.5 * (1 + np.cos(np.pi * frac))) + 2e-5
        loader = torch.utils.data.DataLoader(AugSet(train, per_epoch), shuffle=True, **loader_args) if epoch == 0 else loader
        losses = []
        for x, y in loader:
            opt.zero_grad()
            loss = dice_bce(net(x), y)
            loss.backward()
            opt.step()
            losses.append(loss.item())
        epoch += 1
        miou, mang, share = evaluate(net, val)
        print(f"epoch {epoch:3d}  {elapsed:5.1f} min  loss {np.mean(losses):.3f}  val IoU {miou:.3f}  median tilt error {mang:.2f} deg  IoU>0.9 {share:.0%}", flush=True)
        if miou > best:
            best = miou
            torch.save(net.state_dict(), os.path.join(OUT, "best2.pt"))
    torch.save(net.state_dict(), os.path.join(OUT, "last2.pt"))
    print("best validation IoU", round(best, 3), flush=True)


if __name__ == "__main__":
    main()
