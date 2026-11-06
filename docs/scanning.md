# The Scan tab

**Scan** (the second tab of the tool rail, Ctrl+0) scans film with a film scanner from inside EFAS, and opens the result in the editor. It is built from NegPy's scanning ([NegPy](https://github.com/marcinz606/NegPy), GPL-3.0-or-later): its scanner backends, the adapter for the Plustek driver, its scan settings and its prescan-then-crop flow, laid out as three EFAS modules.

## What is in it

- **Scanner.** The **backend** (the driver a scanner is reached through) and the **scanner**, and **Refresh** to look for scanners that are plugged in and powered. A backend whose driver is not installed says what to install.
- **Scan Setup.**
  - **Film**: color negative, B&W negative, slide, Kodachrome. This decides whether the infrared channel means anything: the dyes of colour film are clear to infrared, so dust shows in it; silver black-and-white film and Kodachrome block infrared as they block light, so it is not scanned for them.
  - **Resolution** and **Depth**: only what the scanner offers.
  - **Scan the infrared channel**: saved as a fourth channel in the TIFF, which the Infrared Dust module (Frame & Clean) uses.
  - **Multi-exposure** (a short and a long exposure merged, for the shadows of a dense negative) and **Passes** (the scan repeated and stacked, to lower the noise), where the scanner has them. Not together with infrared, yet.
  - **Preview and Crop...**: the whole frame scanned quickly, a rectangle dragged on it, and **Apply Crop** (keep it) or **Scan** (keep it and scan now). Only the crop is then scanned; **Scan the Whole Frame** clears it.
- **Scan.** The folder, the name and **Scan**, with a progress bar and **Cancel Scan**. The scan is saved as `<name><number>.tif` (the next number not used): 16-bit RGB with the infrared channel as a fourth channel, losslessly compressed, with the scanner's name in the Make and Model tags (so Infrared Dust can say which scanner it came from). **Open the scan when it is done** opens it in the editor, with Infrared Dust on.

What the tab is set to is remembered.

## The Plustek OpticFilm

NegPy talks to Plustek OpticFilm scanners through the [pyopticfilm](https://github.com/jboneng/pyopticfilm) driver (GPL-3.0-or-later, USB through libusb), which EFAS does not include: install it with

```
pip install pyopticfilm
```

(or `pip install -e .[scanners]` from a source copy), or press **Install the Plustek Driver...** in the Scanner panel, which shows while the driver is missing. The button looks up the files on pypi.org, tells you what it will download (the driver, pyusb and, on Windows, libusb-package: under 1 MB in all, with their licences, and from where), and downloads them only when you say Yes. Each file is checked against the checksum pypi.org lists, and only the packages' own folders are unpacked, into EFAS's own folder (`engines/plustek` in the data folder): nothing is installed into Python. When it is done the scanners are looked for again. The Windows build of EFAS already carries the driver, so there the button does not show. It names these scanners: the OpticFilm **8200i SE** (USB id 07B3:1825), **8100 V2** (07B3:1824), **8300i SE** (07B3:181F) and the **7600i** (07B3:0C3B, two versions). It scans at the resolutions the model has (the 8200i: 900 to 7200 dpi), in 16 bits, with infrared.

**On Windows the scanner has to be handed to a different driver first.** pyopticfilm reaches the scanner through libusb, which needs the scanner bound to **WinUSB** (or libusbK), not Plustek's own driver:

1. Check the scanner's hardware id in Device Manager: it should contain `VID_07B3` and one of the product ids above.
2. Run [Zadig](https://zadig.akeo.ie/), choose *Options > List All Devices*, pick the Plustek film scanner, and replace its driver with **WinUSB**.
3. Press **Refresh** in the Scan tab. The scanner appears.

While WinUSB owns the scanner, Plustek's own software (SilverFast, VueScan) cannot see it. To give it back: unplug the scanner, uninstall the WinUSB device in Device Manager (tick "delete the driver software"), reinstall the Plustek or VueScan driver, and plug it in again. This changes a driver on your computer; EFAS does not do it for you, and if you would rather not, scan with the Plustek software, save a TIFF with the infrared channel, and open the folder in EFAS (see dust-modules.md).

If the list is empty: the wrong product id, the scanner unplugged or off, or the old driver still owns it. An access-denied or link error: WinUSB is not bound, another program holds the scanner, or the cable or hub is at fault (try a port on the computer itself).

## Trying it without a scanner

Set the environment variable `PHOTOEDITOR_SIMULATED_SCANNER=on` before starting EFAS. A **Simulated (no scanner)** backend appears: a Plustek-like scanner (900 to 7200 dpi, 8 or 16 bits, infrared, prescan, multi-exposure and passes) that "scans" one fixed colour negative with a rebate, grain and dust that shows in both the colour and the infrared channel. It is what the tests use, and it shows every part of the tab, including Infrared Dust finding the dust in the scan it just made.

## What is not ported yet

NegPy's scanning has more than the first version here: the **SANE** backend (Linux and macOS), **Nikon Coolscan** (nkscan) and **PIEUSB** scanners, **roll and strip scanning** (frame detection, per-frame offsets, batch scanning of a strip, eject), the exposure **meter**, hardware dust cleaning, **tethered camera scanning** with gphoto2, narrowband **Scanlight** captures and the **Trichrome** merge. Canon tethering with live view already exists in EFAS (Extra > Canon Tether and Live View).

## What has and has not been tried

The scanner model, the options, the writer, the Preview and Crop flow, the tab and the simulated scanner are tested, and the Plustek adapter is tested against the real pyopticfilm package: it loads, reads the 8200i's capabilities and finds no scanner when none is attached. **It has not been run against a real scanner**: the scan itself, the calibration the driver does first and the WinUSB step have not been tried here.
