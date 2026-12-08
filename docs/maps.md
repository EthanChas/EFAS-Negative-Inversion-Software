# Maps

The **Maps** button (between Slideshow and Classroom) is a world map of where your photos were taken, and the place to put a photo on it. It is darktable's map view brought into EFAS: its map, its markers and groups, the strip of photos you drag from, Find Location, Locations, Map Settings and Geotagging, with the same mouse, the same keys and the same defaults. Its source is `src/photoeditor/desktop/view/map_*.py` and `src/photoeditor/features/maps`; the grouping, the GPX matching, the scale bar and the shapes are ported from darktable's own code (GPL-3.0), and the on-screen controls are drawn the way OSM-GPS-Map, the library darktable draws its map with, draws them.

## What is on the page

- **In the middle**, the map, with the photos that have a place pinned on it, and under it a **strip** of photos (the Workbench's list).
- **On the left**, **Collection** (how many photos are in the list and how many have a place) and **Image Information** (the photo under the pointer, else the first photo picked: name, folder, date/time, camera, lens, latitude, longitude, elevation).
- **On the right**, **Find Location**, **Locations**, **Map Settings** and **Geotagging**.

## The map

| | |
|---|---|
| Left-drag | pan |
| Wheel | zoom, keeping the map near the pointer (zooming in moves the centre half way to the pointer; zooming out mirrors the pointer through the centre) |
| Double-click on the map | zoom in one step, centred there |
| Double-click on a marker | open its photo in the editor |
| Wheel over a marker | leaf through the photos of its group (it never zooms there) |
| Arrow keys, Ctrl+arrows | move the map 10, or 100, pixels |
| The arrows and **-** **+** at the top left | move it 5 pixels a click, zoom out, zoom in |
| Coordinates under the pointer | shown at the bottom of the map as you move |
| **Ctrl+F** | show or hide the strip |

Bottom left is the **scale** (metric over imperial), bottom right the coordinates of the centre, and the map's credit is at the bottom. Turn all of that off with **Show OSD** in Map Settings.

The map pictures (tiles) come from the internet, are kept on disk (`map-tiles` in the EFAS folder) and are fetched again only when they are a month old, so a map you have looked at before still shows without a connection. While a picture is on its way a coarser one is enlarged in its place. EFAS does not use the network for maps while you are in another view.

## Photos on the map

A photo is a **marker**: its thumbnail in a frame, with a pin under its bottom-left corner pointing at its place, and a **count** at the bottom left of the picture. Photos close to each other are grouped into one marker (the count is the number in the group): the count is **white** when every photo in the group has exactly the same place and **yellow** when they do not. A marker with a **white border** has a photo you have picked in the strip.

How photos are grouped follows darktable's: the visible map is cut into squares, a square is a group, and the size of a square follows the zoom and the **Group size factor**. The photos are drawn up to **Max images**.

To **give a photo a place**, drag it from the strip onto the map: its bottom-left corner (the pin) lands where you drop. Drag several picked photos and they all land together. To **move** one, drag its marker (**Shift** drags the whole group). To **take a place off**, drag the photo from the map back onto the strip. **Ctrl+Z** and **Ctrl+Y** undo and redo every move, without a limit, until you leave the view (the Edit menu's Undo and Redo are the map's while you are on the Maps page).

Single-click a photo in the strip to pick it (Shift and Ctrl make several); double-click one to go to it on the map.

## Where a photo's place comes from

A photo's place is the one **saved for it here** (in EFAS's database, like its ratings and tags: it follows the photo when the file is moved or copied), and nothing else. **GPS that a digital camera wrote into the file is discarded**: a camera records where the *scan* was made, not where the film frame was shot, so EFAS does not read it into the library, does not show it on the map or in the Metadata tab, and does not carry it into exports. A photo with no saved place has none until you give it one. (A library made by an older EFAS had those places read in; they are cleared the first time the library opens.)

The place a photo is given goes into its **exports**: it is written as the photo's GPS in the file and in the XMP, as a place typed in the Metadata tab is (a place typed there wins over the one from the map). Taking a place off removes it from the map and from exports; the original file is never changed.

## Find Location

Type a place or an address and press Enter. The list that comes back is from OpenStreetMap's **Nominatim** search (internet needed; one search a second at most, and it says which program is asking). Click a result and the map goes there: an area shows its **outline** and a point shows a **pin**. An outline with more points than **Max polygon points** (a country's has 50,000 to 150,000) is shown as a pin instead.

## Locations

A **location** is a named area on the map: a circle, a rectangle, or the outline of a place. They are a tree: a `|` or `/` in a name makes levels (`Holidays/Cape Town`), and the group above is shown in italics.

- **New Location** puts one in the middle of the map, as big as a photo marker is on the map now, named *new location* (with a number if that is taken) and ready to be renamed; with a location chosen it becomes **New Sub-location**. The button to its left chooses the shape of a new one: circle, rectangle, and **polygon** once an outline is chosen in Find Location (a polygon location is that outline).
- **Click** a location in the list to show it on the map (it is brought into view if it was out of sight); click it again to let it go. **Ctrl+click** a name to rename it: a name that is already used is refused, and clearing the name removes the location and the ones inside it.
- On the map, **drag inside the shape** to move it; the **wheel inside it** resizes it, **Shift+wheel** changes only its width and **Ctrl+wheel** only its height. **Ctrl+click** a photo inside it to move that photo instead of the shape. A polygon is not moved or resized.
- **Show all** draws every location in view, and clicking one chooses it.
- **Right-click** a location: *edit location*, *delete location*, *update filmstrip* (the strip shows only the photos inside it, with a button to go back to the Workbench's list) and *go to collection (Workbench)* (the Workbench searches for them).
- Each location is also a **tag**, `Locations/<its name>`, on the photos inside it, kept up to date as photos and locations move (darktable's locations are tags too), so the Workbench's tag search and the Tagging panel find them.

## Map Settings

| Setting | |
|---|---|
| **Map source** | **OpenStreetMap I** (the default), **OpenTopoMap**, **Public Transport** (ÖPNVKarte), **Maps-For-Free** (relief) |
| **Max polygon points** | the most points of a found place's outline that are drawn (10000) |
| **Show OSD** | the arrows, zoom buttons, scale, coordinates and credit |
| **Filtered images** | only the photos of the Workbench's list are on the map (off: every photo in the library that has a place). **Ctrl+S** |
| **Max images** | the most markers drawn (100) |
| **Group size factor** | how big a square photos are grouped in (25; 100 is about a marker's size) |
| **Min images per group** | how many photos make a group (1); darktable counts the photo a group is built round out of this, so 3 groups two photos in one square |
| **Thumbnail display** | *thumbnails* (the photo and a count), *count* (the count; the thumbnail while the pointer is over it) or *none*. **Shift+S** goes through them |

The settings are kept, and so is where the map was left.

## Geotagging

Put photos on a **GPX track** by their times. A camera writes its own clock and no time zone; a GPS writes UTC. The steps are darktable's:

1. Pick the photos in the strip.
2. If the camera's clock was wrong, give one photo its **true time** in **Date/time** (a photo of a clock or of the GPS's display will do; type the numbers or scroll over a cell, and an overflow carries into the next). The difference from **Original date/time** is the **Date/time offset**. **Lock** it to use the same offset on the next set of photos (picking other photos resets an offset that is not locked).
3. Set the **Camera time zone** (start typing to see the list; press Enter and the asterisk goes). It is kept.
4. **Apply Offset** moves the picked photos' times by the offset; **Apply Date/Time** gives them all exactly the time in Date/time. Both change the time EFAS has for the photo (shown in the Workbench and used here), never the file.
5. **Choose...** a GPX file. Every track segment is listed with its start time (the camera's time), its number of points and how many of the picked photos fall in it; tick a segment to draw it on the map. Hover a row for the start and end in local time (LT) and in UTC. **View all tracks** (or a double-click on a row) fits the map to them.
6. **Preview images** shows on the map, with a red frame, where each matching photo would go. **Select images** picks the matching photos. The count beside it is *matching/picked*.
7. **Apply Geo-location** gives each matching photo the place the track had at its time (between two points it is worked out by interpolation, along the great circle when they are far apart). With an offset typed it says **Apply Offset and Geo-location** and does both: two steps, so **press Ctrl+Z twice** to undo.

A photo before the first point or after the last one of the tracks is left alone.

## What is not the same as darktable's

- darktable keeps places in its database *and* an XMP sidecar next to each photo. EFAS keeps them in its database (and writes them into exports); there is no sidecar for them.
- darktable's right panel also has its **Tagging** module, and the left its **Collections** modules. EFAS has Tagging in the Workbench and the collection is the Workbench's list, so the page has a short **Collection** panel in their place.
- Locations are shapes in the database, and the tags on the photos inside are kept up to date; a polygon's outline is stored as a list of points.
- The map list is shorter: **OpenCycleMap** now draws "API Key Required" over every tile, Google's and Microsoft's tile servers are not for use by other programs, and OpenStreetMap II and OSMC Trails are gone.
- Photos are read from the files with Pillow, so a place is found in JPEG, TIFF and other files Pillow can open, not inside camera RAW files.
- Where a thumbnail comes from is the Workbench's own thumbnail (a negative is shown inverted, as everywhere in EFAS).

## Credits

The maps are **© OpenStreetMap contributors** (and their other makers; the credit is drawn on the map). The search is OpenStreetMap's Nominatim. The design, the grouping and the geotagging are darktable's (GPL-3.0); the DBSCAN the grouping starts from is Gagarine Yaikhom's (MIT). See the README's list.
