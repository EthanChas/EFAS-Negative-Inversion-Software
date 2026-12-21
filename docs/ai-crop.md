# AI Crop & Rotate

A small neural network (AutoCropNet) that finds the film frame in a scan, levels it and crops to it.

**Where:** Edit menu > "AI Crop & Rotate", and the "AI Crop & Rotate" button in the Crop panel. Both only appear when `src/photoeditor/assets/models/autocropnet.onnx` is there (and onnxruntime is installed). No keyboard shortcut. Ctrl+Z undoes it; the Crop panel's slider nudges the result (negative = wider).

**What it does:** the controller (`auto_crop(method="ai")`) finds the tilt, straightens by it (only between 0.2 and 6 degrees, like the other auto crops), finds the frame again in the upright picture and sets the crop.

**How it works:** the picture is squashed to 160 x 160, the U-Net says how likely each point is to be inside the frame, and the smallest rotated rectangle round the likely points is fitted in the picture's real proportions (`features/geometry/aicrop.py`). 0.64 M parameters, 2.5 MB, about 60 to 150 ms.

**What it learned from:** Ethan's own saved crops (249 photos with a crop, 3 dropped because the crop did not fit the picture), mapped back onto the untouched scans; so it crops like him: tight to the picture, sometimes with a thin edge of border. Training pictures were flipped, turned, tilted, zoomed, re-lit, re-coloured, inverted and pasted onto made-up backdrops. Scripts: `tools/autocrop_train/` (data and checkpoints stay outside the repo, they are private photos).

**How good it is** (50 photos from 5 rolls never trained on, scored against his own crops through the app's own pipeline; IoU = overlap with his crop):

| | mean IoU | IoU > 0.9 | median tilt error | no frame found |
|---|---|---|---|---|
| Colour auto crop | 0.16 | 2% | 0.34 deg | 37 / 50 |
| Gradient border crop | 0.75 | 24% | 0.20 deg | 4 / 50 |
| AI crop (on the app's picture) | 0.83 | 36% | 0.25 deg | 0 / 50 |

The ceiling is partly his own crops: how tight he cuts varies from photo to photo, so even a perfect model would not reach IoU 1. Only 249 examples: expect it to follow his framing habits and to be weaker on film types or scanners he has not cropped much. Re-train with `tools/autocrop_train/train.py`, export with `export_onnx.py`.
