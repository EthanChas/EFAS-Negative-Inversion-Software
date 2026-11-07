# The Favorites tab

The **Favorites** tab (the star on the tool rail, second from the top; **Ctrl+Shift+Q**) is one place for the modules you use most, in the order you want them. Instead of opening Tone, then Color, then Detail to reach the same three modules every time, star them once and they are all on the Favorites tab.

## Putting a module on it, and taking it off

Every module has a **star** in its header. Press it and the module is on the Favorites tab (the star is filled); press it again and it is off. The right-click menu on a module's header has the same choice: **Add to the Favorites tab** / **Remove from the Favorites tab**.

This works for **plugin modules** too: a module a plugin adds has the same star, so the tools your plugins give you can sit beside EFAS's own. If a plugin is switched off, its module leaves the tab but keeps its place in your list; switch the plugin on again and it comes back where it was.

## Putting them in order

The tab lists your modules **in your order**: a newly starred module goes at the bottom. While a module is on the Favorites tab, two small arrows in its header move it **up** or **down**, and its right-click menu has **Move up**, **Move down** and **Move to the top of the Favorites tab**. The order is kept: it is there the next time you start EFAS.

## How it works

The Favorites tab does not make copies. It gathers the modules themselves, from whichever tab each lives in, as the Enabled modules tab and the module search do: their sliders, power lights, presets and masks work exactly as they do in their own tab, and a change you make there is the same change. When you go to another tab, or type in the search box, the modules go back to their own tabs where they were.

- A module you star is remembered whether or not a photo is open; the list is a setting (`quick_modules`), not part of a photo's edit.
- Copies of a module made for one photo (a second Retouch, say) are not kept on the tab, as they belong to that photo.
- A theme that lists its tabs (`--layout-tool-tabs`, see themes.md) needs `quick` in the list (that is the Favorites tab's name there) to show the tab.
- The tab is empty to begin with, and says so: press the star in a module's header.
