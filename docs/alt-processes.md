# Alternative processes

**Alternative Processes** (the Color tab) prints the finished picture the way an old darkroom process would have. Pick one: **Lith**, **Cyanotype** or **Sabattier**. They are ported from NegPy 0.71.1 (GPL-3.0; `negpy/features/lith`, `cyanotype`, `sabattier`, and its `altprocess` core), with the same curves and constants (`src/photoeditor/features/altprocess/logic.py`).

All three read only the brightness of the picture (Rec. 709 weights on linear light) and give back a picture in the colour of the process, so a colour negative can be printed this way too. NegPy offers them for black and white film only.

## Lith

Creamy, warm highlights and deep blacks in the paper's own colour. **Exposure** (stops) is extra exposure: more gives warmer, more colourful highlights and softer tones. **Snatch point** is when the print leaves the developer: higher gives deeper, colder blacks. **Abruptness** is how suddenly the shadows turn black. **Paper** sets the deepest black and the colour path (Generic, Fomatone, Fomabrom).

## Cyanotype

A blue print with green highlights. **Sensitizer**: Classic (Herschel) is light, New (Ware) is deeper and cleaner. **Exposure** and **Exposure scale** set the UV exposure and the contrast. **Bleach** takes the blue out, highlights first; **Tannin** turns the bleached areas brown, so it shows most after Bleach.

## Sabattier

A flash of light during development: the light tones reverse and a light line (the Mackie line) is drawn along the edges. **Strength** is the second exposure (above 1 the light tones reverse), **Re-exposure** is where the reversal starts, **Agitation** is the tray rocking after the flash: less rocking gives wider lines. The line width is a share of the picture's short side, so a preview and an export match.

## Where it works, and what it does not mix with

It works on the whole picture after the colour modules and before the crop, like Tone Equalizer, so it has a Mask box and can have copies. Color Balance RGB, Tone Equalizer and the modules after it still work on the result, so the print can be tinted. **Color Toning** and the **Lab Look's** colour work before it and are replaced; the warning icon says so (see [how modules stack](how-modules-stack.md)).

Not included: NegPy's chemical toners (selenium, sepia and the like), Split Grade, Preflash and Soft Proof.
