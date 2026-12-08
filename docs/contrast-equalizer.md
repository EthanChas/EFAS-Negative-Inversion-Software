# Contrast Equalizer (Detail tab)

darktable's **contrast equalizer** (`atrous`): it adds or removes contrast, sharpness and acutance at each *size* of detail, as an audio equalizer sets a gain for each pitch. It is a port of darktable's source (`src/iop/atrous.c`, `src/common/eaw.c`, and the Catmull-Rom spline of `src/common/curve_tools.c`, release 5.6.0, GPL-3), in `features/contrasteq/logic.py`.

## How it works

The picture, in CIE Lab, is cut into bands of detail by an **edge-avoiding "a trous" wavelet**. For each scale (a 5 x 5 filter whose taps are 1, 2, 4, 8... pixels apart) every pixel becomes the average of its neighbours, weighted by the filter *and* by how alike the neighbour is, so a strong edge is not smeared across; what the average left out is that scale's detail. Each scale's detail is given back multiplied by a **boost**, after a soft **threshold** that drops the smallest values (noise). What is left after the last scale is added back as it is.

The boost, the threshold and the edge sharpness of each scale are read off a **curve** at the point that is that scale's size (the coarsest scales on the left of the graph, the finest on the right). There are five curves, and the *curve* menu in the module chooses which one the graph shows and edits:

* **luma** and **chroma**: the boost. A curve above the middle line gives that size of detail more contrast (the boost is (2 x the curve)^2, so the middle line is 1 and does nothing), below it softens it.
* **edges**: how strongly the weights keep an edge apart from its surroundings when the bands are made (0.0025 x the curve). It only matters while a boost or a threshold is changing something.
* **luma noise** and **chroma noise**: the thresholds. Detail smaller than the curve (10 x luma, 20 x chroma, scaled with the scale's size) is dropped; at the bottom nothing is.

Drag a point to change a curve; the four inner points also slide sideways, between their neighbours. Double-click to put the curve back. **mix** pushes every point away from where it started (above 1) or toward it (below 1), and a mix of 0 puts every curve back.

The module does nothing while both boost curves are flat at the middle and both threshold curves are at the bottom. It works on the whole picture before the crop, keeps the picture at 8 bits from there, and has the **Mask** box and an on/off light like the other darktable modules.

## The presets

The Presets menu lists darktable's, **less the three about denoising** (*denoise*, *denoise & sharpen*, *denoise chroma*): **coarse**, **sharpen**, **bloom**, **clarity** and the nine **deblur** ones (large, medium and fine blur at strength 3, 2 and 1; they carry a small noise threshold of their own, as in darktable). Each is computed from the formulas in darktable's `init_presets`.

## How far it can be trusted

It was checked against darktable itself: the same picture and the same curves through `darktable-cli` and through the port give the same result to within a few levels of 16 bits (the largest difference over six settings, one of them with a mix of 1.5, was 7 levels in 65535, far smaller than the change the module itself makes to the picture). `tests/test_contrast_equalizer.py` keeps four of darktable's outputs for a small deterministic picture (`tests/data/contrasteq`).

What is different from darktable: darktable's Lab comes from its working RGB; here it comes from the picture's sRGB through the same D50 Lab, so a colour has the same Lab in both. The scales (and the colour conversions to and from Lab) run on the graphics card when there is one (`features/gpu/contrasteq.py`), and give the processor's picture to within one level; without a card the processor does it, slowly: see below.

## Speed

It is a heavy module: every scale reads 25 neighbours of every pixel.

* **With a graphics card** (Settings > Graphics card, on by default): the clarity preset takes about 0.1 s on a preview-size picture (1600 pixels wide) and about 1.6 s on a 24 megapixel one, so a point follows the mouse while it is dragged. The card needs room for three float buffers of the picture (16 bytes a pixel each, 384 MB each at 24 megapixels), so EFAS asks for buffers of up to 1 GiB when it opens the card; a picture that does not fit, or any trouble with the card, goes to the processor.
* **On the processor**: the same preset takes about 8 s on the preview and about 173 s on 24 megapixels. So a point is not drawn while it is dragged but once it is let go, HQ and Export wait for it, and the window never does it on its own thread: a photo that is opened (or has its conversion method changed) is first shown without the module and then made again in the background.

The scales a picture has depend on its size (darktable's `get_scales`): the editing preview, which is a smaller picture, has fewer fine scales than the full picture, so the preview is a close look but not the same picture as the export.

Code: `features/contrasteq/logic.py`, `features/contrasteq/presets.py`, `desktop/view/contrast_equalizer_panel.py`, `features/gpu/contrasteq.py`, `tests/test_contrast_equalizer.py`.
