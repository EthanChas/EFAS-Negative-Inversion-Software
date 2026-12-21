# The Negative module's layout

The Negative module used to be one long column of about twenty buttons, drop-downs and sliders at the same level. It is now a status line, the Invert button, and numbered steps that fold.

**Status line.** One card at the top says what EFAS found ("Detected: C41 (color negative)", or "Not detected yet."), with a **Detect** button that reads the scan again (only the cropped area, if there is a crop) and changes nothing. Under it, **Invert to Positive**.

**Steps.** Click a step's header to fold it; its controls keep their values, and which steps you folded is remembered between sessions (the same saved list as the other modules' folding sections). Colour trim and Advanced start folded. Each header shows a number, its name and a line saying what it is set to, and the number lights up once the step has what it needs.

1. **Film**: the film type.
2. **Film base**: sample or find the film base, and the scan quality.
3. **Conversion**: the method, and everything that belongs to the chosen method (film, encoding, curve, print stock, the print sliders, the B&W print and per-layer grade; the Noritsu look's and darktable negadoctor's own controls).
4. **Metering**: margin, drawn region, range clip, colour cast, white and black points.
5. **Colour trim**: the red / green / blue trim and the scanning light.
6. **Advanced** (folded away; its number is a cog): the inversion method (standard or curve-informed, with its film profile and camera set-up), Advanced mode (the scientific panels), Compare Methods and the film colour reference.

**Sliding selectors.** Film type (Auto, Colour, B&W, Slide) and the conversion Method (NegPy, Original, 0.56, Noritsu, darktable) are sliders: one highlight glides to the choice. A segment shows a short word; its tooltip and the line under the Method slider give the full name and what the method is for, and that line fades in when the choice changes. They answer like the drop-downs they replaced (`currentData`, `setCurrentIndex`, `itemText` is the full name), so saved settings and presets are unchanged.

Code: `desktop/view/negative_tool_panel.py` (the layout), `desktop/view/step_section.py` (a step), `desktop/view/segmented.py` (the sliding selector; a segment can take a `full` name and the control a `padding`). Tests: `tests/test_negative_steps.py`.

Nothing about the conversions or the settings changed: only where the controls are.
