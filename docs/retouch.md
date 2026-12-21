# Retouch (Frame & Clean tab)

Retouch is darktable's retouch module (5.4) ported to EFAS, **alongside** the Dust & Scratches tools, which are unchanged. Shapes are drawn on the picture (the [masks](masks.md)); each shape has an **algorithm** and a **wavelet scale**.

## The (?) help

The **?** in Retouch's header opens a help window in sections: the **name**, a **short description**, **when it is used** and **why it is used**, each short and with real examples (a dust speck, a pimple, a bin in a street photo). Under them a button opens the **Advanced** part: the four tools and the shortcuts, how the wavelet scales work with a real case, the equations of the decomposition and of Heal, how a shape is blended, and a graph of how much of a pattern each layer holds by its size in pixels. The words and the graph's numbers are in `features/modulehelp/logic.py`, the window in `desktop/view/module_help_dialog.py`. Only Retouch has it so far; a module without an entry keeps its single block of help text. To give another module sections, add a `ModuleHelp` to `HELP` there, under the module's title.

## The panel (as darktable lays it out)

- **sharp corners**: while you draw a path (smooth nodes by default), **Shift+click** puts a sharp corner (Ctrl+click does too); Shift+click on a node of a path you have drawn switches it between smooth and sharp. In Retouch, plain Shift+click used to set the clone source: while drawing a *path* that is now **Alt+click** (relative to each shape) and **Ctrl+Alt+click** (one spot for all); circles, ellipses and brushes keep Shift+click.
- **retouch tools**: *shapes* (a count), the eye (show and edit the shapes of the current scale on the picture) and the shape buttons brush, path, ellipse, circle (Ctrl+click keeps drawing); *algorithms*: blur, fill, clone, heal (Ctrl+click changes the picked shape: clone and heal swap, blur and fill swap; Shift+click makes it the default).
- **wavelet decompose**: labels for *scales*, *current* and *merge from*, then the scale bar, then the buttons: *display wavelet scale*, *paste* and *cut shapes*, *display masks*, and *temporarily switch off shapes*.
- **preview single scale** (while a scale is displayed): the levels slider with its three markers and the *auto levels* button.
- **shapes**: *shape selected*, then the blur (type, radius) or fill (mode, colour, brightness) settings of the picked shape, and *mask opacity*.

### The scale bar

A box for the picture (**0**), the scales **1** to **N** and, lighter, the **residual**. The **dot** is the scale you are on (click a box to change it). The **bottom arrow** sets the number of scales: drag it, or click along the bottom strip; the **top arrow** sets *merge from*: the layers from there on are added together and acted on as one layer. Scroll over the top strip, the bottom strip or the boxes to step the merge scale, the number of scales or the current scale. The **line along the top** of a box says the scale still has detail at this size of picture; the **orange line along the bottom** says it has shapes. The boxes from *merge from* to the last scale are lighter.

**Display wavelet scale** shows the layer you are on in the picture (it works before there is a shape on it; with no scales set there is only the picture itself, so drag the bottom arrow first). Details are mostly grey, so the layer is put through the preview levels; *auto levels* (on by default) fits them to the layer, and moving a marker takes them over (double-click the slider to reset).

## Algorithms

- **Clone**: copies the picture from the shape's **source** over the shape.
- **Heal**: like clone, but what is copied is the source's *detail*. The difference between shape and source is smoothed by solving the Laplace equation inside the shape (Gauss-Seidel with over-relaxation, red/black checkerboard, at most 2000 iterations, darktable's `heal.c`) with the pixels outside as the fixed edge, and added to the source. A patch from a lighter part of the picture takes on the colour round it and keeps its texture.
- **Blur**: Gaussian, or bilateral (darktable's bilateral grid: only the lightness is smoothed, edge-aware, colour kept). Radius 0.1 to 200 (in scan pixels; it is scaled for the preview).
- **Fill**: *erase* (black, plus Brightness) or *colour* (plus Brightness). The colour is in linear light.

## Drawing

Choose the algorithm, then press a shape button. New shapes start at darktable's "spots" sizes, smaller than the sizes of masks. For clone and heal the shape is placed with its source a little up and to the right, and **the source follows the pointer while the button is held**; later drag the dashed copy to move it. **Shift+click** before placing sets where the source of the shapes to come is (the first shape copies from there; later shapes keep the same distance from theirs); **Ctrl+Shift+click** sets one absolute spot for all. A path or brush gets its source from its first node. Scroll, Shift+scroll and Ctrl+scroll work as for masks.

Click a shape to **pick** it. The blur and fill settings then change that shape (without a shape picked, they are what the next shape starts with). The mask opacity slider (and Ctrl+scroll) is the shape's opacity in Retouch's group; the algorithm's result is mixed in by `shape mask x opacity`.

## Wavelet scales

The picture is split into N layers of detail, fine to coarse, and the residual (an "a trous" wavelet with the hat `[1 2 1]/4` widened by 2^scale pixels per pass, mirrored at the edges: darktable's `dwt.c`); the layers add up to the picture. A shape acts on the layer of the scale it was drawn on. Scale 0 acts on the picture itself, before it is split. Up to 15 scales, and as many as the picture takes. With *merge from* set, the shapes of the scales in the merged range act on the running sum of those layers. **Cut shapes** / **Paste shapes** move all the shapes of one scale onto another.

Scales are counted in **pixels of the picture being made**, as in darktable: the editing preview is the scan made smaller, so it shows a wider area per scale than the export. Judge scale work at 100%.

## Where it sits in EFAS

On the picture after all the tone and colour modules and before Sharpening, on the whole scan before the crop, with the picture held in 8 bits from there on (so a picture with Retouch is made in 8 bits at that point). The picture is worked on as **linear light** (converted from the 8-bit sRGB-like picture and back). A shape's mask is laid on the picture the way the picture was turned, straightened and flipped, and a clone or heal source is found the same way.

Retouch's settings are saved with the photo, are in the undo history, and are not part of presets. Dragging a slider or a shape previews with Retouch included; other sliders' live previews leave it out (it is put back when you let go). Deleting a shape in the Masks panel takes it out of Retouch.

## What is not the same as darktable

- Retouch runs on the whole picture, not tile by tile; the shape's area is cut to what the source also covers (as `rt_intersect_2_rois` does).
- There is no on/off light for Retouch (delete its shapes, or use the "without Retouch" view).
- The mask of a path/brush: see [masks.md](masks.md).

Code: `features/retouchdt/` (`dwt.py`, `heal.py`, `bilateral.py`, `logic.py`), `desktop/view/retouch_panel.py`, `desktop/mask_tool.py` (sources); tests `test_retouchdt_engine.py`, `test_retouch_window.py`.
