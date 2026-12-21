"""Save, for every photo in the set, the picture the app's auto crop looks at (inverted and coloured by the app's own pipeline, nothing turned or cropped), so the network can be trained on that
view as well as on the raw scan. The frame quad is the same: the pipeline moves no pixel."""
import json
import os
import sys

import cv2

import common
from eval_model import app_view

OUT = os.path.join(common.DATA, "images_app")


def main():
    os.makedirs(OUT, exist_ok=True)
    n = 0
    for img, _quad, _folder, idx in common.load_set():
        view = app_view(img)
        cv2.imwrite(os.path.join(OUT, f"{idx}.png"), view[:, :, ::-1])
        n += 1
    print("rendered", n)


if __name__ == "__main__":
    main()
