# Dust Guard, Film Dust and Infrared Dust

Three dust modules beside **Auto Dust Removal** and **AI Dust Detection** (Correction tab). Each is its own module with its own Reset, it is off until you switch it on, and nothing about the older dust tools changes. They find different dust, so use one at a time and look at **Show Detections** (Dust & Scratches) to see what is repaired. The repair is the same for all of them: the nearest clean pixel's real grain is borrowed, so grain stays.

## Dust Guard

Auto Dust Removal repairs every thin, elongated mark it finds as a hair, however long. A power line, a railing, a cable or a spider's web that is thin and lighter than what is behind it is "a hair" to it, and is erased from your photo. **Dust Guard** takes the same candidates (so its **Threshold** and **Size** mean what they mean there) and judges each before repairing it:

- a **speck** is repaired;
- a **hair** is repaired when it is short (up to 12% of the picture's long side) and it **ends**: it does not go on, fainter, past its ends the way a line in the picture does;
- a mark that is **long**, or a straight line that **goes on** past its ends, is left alone (it is a wire, a railing or a scratch);
- a mark **too big for dust**, or one in a textured part that is not clearly above the texture, is left alone.

The panel says what it repaired and what it left alone and why ("Repaired 3 specks, 1 hair. 1 left alone: a long line."). **Leave long lines alone** is on by default; off, long marks are repaired like hairs (then it is Auto Dust Removal with a size limit). A scratch along the whole film is still for the Scratch tool. In a test picture with a long thin line across a sky, specks and two hairs, Dust Guard repairs the specks and hairs and leaves the line exactly as it was, where Auto Dust Removal erases it.

The idea of telling dust from structure in the picture by a mark's shape, and of counting the marks it declines, is after [negaflow](https://github.com/habinsong/negaflow)'s GrainMend (Apache-2.0); the rules are EFAS's own and no code was copied. The code is `features/dustguard/logic.py`.

## Film Dust

The dust finder of **film dust** by Magnus Holmes ([github.com/magholmes/film-dust](https://github.com/magholmes/film-dust), MIT licence), a Photoshop plugin, **run unchanged**. Its engine is JavaScript (a few thousand lines of rules, and small networks trained on film scans) that decides, mark by mark, what is dust, a hair or a fibre and what is the picture: white specks on a negative (or black on a slide), hairs and fibres, and soft out-of-focus dust, leaving catchlights, highlights and the picture's own detail alone. The files are in `src/photoeditor/assets/filmdust/engine`, with the licence and where they came from (`ORIGIN.txt`: the repository and commit), and are run in an embedded V8 through the `mini-racer` package (`features/filmdust/logic.py`). Nothing of the engine was rewritten, so what it decides is what the plugin decides.

- **Which dust.** *Find out which* (the engine decides), *White specks* (a negative) or *Black specks* (a slide).
- **Sensitivity.** Higher finds fainter and smaller marks. Changing it looks at the photo again, so it waits until you let go.
- **How it runs.** The photo is looked at **once**, in the background (about 6 seconds and 55 MB a megapixel: a 24 MP scan takes about two minutes and 1.3 GB), with progress and a Cancel button, and the result is kept on disk (`film-dust-cache` in the data folder) per photo and setting. A scan over 60 MP is looked at on a copy averaged down by a whole factor, as the plugin does for a big one.
- **Small scans.** The engine was tuned on 60 to 70 MP scans. Under about 40 MP it gives the careful pass, which only takes marks that are clearly dust; the panel says so.
- **What is different from the plugin.** EFAS gives the engine the picture the way AI Dust is shown it (a positive; 8 bits, times 257) and takes only the **mask** of what it would heal; the repair is EFAS's own, in the scan, so it stays non-destructive and keeps the scan's depth. The plugin's own heal works on the finished picture and is not used.
- **Export.** A photo with Film Dust on is repaired in an export from the cached analysis; if it was never looked at in the editor, the export runs the engine on it first (minutes for a big scan).
- **Needs** the `mini-racer` package (in the project's dependencies and in the Windows build). Where it is missing the panel says so and offers **Install the Engine...**: it asks pypi.org for the file made for this computer, tells you its name, size and where it comes from, and downloads it only when you say Yes. The download is checked against the checksum pypi.org lists, and only the package's own folder is unpacked, into EFAS's own folder (`engines/mini-racer` in the data folder): nothing is installed into Python, and Film Dust starts looking at the photo as soon as it is done. A copy that will not start on the computer is taken out again. Everything else works without it.

Credit: *film dust* by Magnus Holmes (MIT). The skeleton thinning inside it follows scikit-image (BSD-3-Clause); both notices are in `assets/filmdust`.

## Infrared Dust (scanners with an infrared lamp)

A film scanner with an infrared lamp, the **Plustek OpticFilm 8200i** among them, can save a fourth channel beside red, green and blue: the same frame lit by infrared. The dyes of colour film are clear to infrared, so the picture is not in that channel, but dust, hairs and scratches block it and show as dark marks on a plain field. **Infrared Dust** marks what is dark in that channel and repairs under it with the same repair as the other dust modules, as Digital ICE and iSRD do (no code of theirs, or of any scanner software, was used; `features/irdust/logic.py`).

- **What it needs.** An RGB + infrared TIFF (8 or 16 bits per channel). Switch the infrared channel on in the scanner software and save a TIFF that includes it (often called 64-bit, RGBI or "with infrared"). The module says "This photo has no infrared channel" for a file without one, and then does nothing. The scan itself (RGB) opens as any 48-bit TIFF does; EFAS used to drop the fourth channel.
- **On by default for such a photo.** The first time a photo with an infrared channel is opened it starts with Infrared Dust on, because the scanner saved the channel to be used for this. Switch it off in the module; that choice is kept with the photo.
- **What is a mark.** A mark narrower than about 1.2% of the picture's long side that is darker than its own surroundings by more than **Threshold**. The surroundings are the morphological closing of the channel, which fills a narrow dark mark and leaves a wide dark area (the film holder, a film edge, a sprocket hole) exactly as it was, so those are not repaired. A slow fall-off of the lamp across the frame is not a mark. **Grow** widens each mark by a few pixels so its edge is repaired too.
- **Black-and-white silver film is left alone.** Silver is dark to infrared where the picture is, so there the infrared channel is the picture and not the dust. When the channel's fine detail follows the picture's, the module says so and does not use it (this is the same limit hardware infrared cleaning has; chromogenic black-and-white film, which has dyes, works).
- **Alongside the others.** The marks join the other dust modules' under the same exclusions, and **Show Detections** (Dust & Scratches) shows them. It only repairs what the infrared channel says; a wire or a railing in the picture is not in the infrared and is left alone.
- **Export.** An export reads the infrared channel from the file, so a photo that is not open is cleaned too.

### The scanner it came from

Some scanners' software writes its name into the TIFF's Make, Model or Software tags. When a file says it came from a Plustek OpticFilm, the module shows "Scanner: Plustek OpticFilm 8200i" (the list is `PROFILES` in `features/irdust/logic.py`, with what is known about each from its maker's published specification). A file that does not say is not guessed at. EFAS ships no colour profile for any scanner: it would have to be measured from your scanner, as the colour-target fit under Film Characterization does.

### Scanning with a Plustek OpticFilm 8200i

EFAS does not drive the scanner (there is no live scanning from inside it): scan with the Plustek software (SilverFast or VueScan), save the TIFFs in a folder and open that folder. A 48-bit RGB TIFF opens at its full 16 bits. For the infrared cleaning save the TIFF with the infrared channel included. Under **Convert > Scan encoding** choose *Linear* if the software saved the scan without a curve and *sRGB* if it saved it with one; for a negative, invert in EFAS and not in the scanner software, so the film base is still in the file. If you are not sure the infrared channel is in the file, open it and look at the Infrared Dust panel: it says. This was built and tested on synthetic files in the formats those programs are known to write; it has not been tried on a real scan from the scanner.
