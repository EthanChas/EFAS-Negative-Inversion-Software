"""The Favorites tab: the modules (and the modules plugins add) a person uses a lot, kept together in the order they choose.

Every module's header has a star. Press it and the module is on the Favorites tab; press it again and it is off. The tab gathers those modules from whichever tab they live in, as the Enabled
tab and the search do (module_search.py moves the module widgets themselves, so their sliders, power lights and presets work as ever, and sends them home when another tab is chosen).
While a module is shown there, two arrows in its header move it up or down the list; the right-click menu on any module header has the same choices (and "Move to top"). The list is kept
in the settings, so it is there the next time, and a module that is not there now (a plugin that is switched off) keeps its place in the list for when it comes back."""
from PyQt6 import sip
from PyQt6.QtCore import QObject

from ...features.quicktab import logic
from ...features.settings import logic as app_settings

EMPTY = "Your Favorites tab is empty. Press the star in a module's header to put the modules you use most here."


class QuickTab(QObject):
    def __init__(self, module_search, is_showing, key_of, parent: QObject | None = None):
        """`module_search` gathers the modules; `is_showing()` says whether the Favorites list is what is on screen; `key_of(panel)` is a module's key (None for a panel that is not one)."""
        super().__init__(parent)
        self._search = module_search
        self._is_showing = is_showing
        self._key_of = key_of
        self.keys: list[str] = logic.clean(app_settings.get("quick_modules"))
        self._panels: dict[str, object] = {}
        self.open = False

    # ------------------------------------------------------------ the modules there are
    def _alive(self, key: str):
        panel = self._panels.get(key)
        return panel if panel is not None and not sip.isdeleted(panel) else None

    def sync(self) -> None:
        """Give every module that is in a tab (and not yet known) its star and arrows, and forget the ones that are gone. Called once the window is built and whenever a plugin adds or
        takes away a module."""
        for panel, _layout, _index in self._search._origins():
            key = self._key_of(panel)
            if key and self._panels.get(key) is not panel:
                self._register(panel, key)
        for key in [k for k in self._panels if self._alive(k) is None]:
            del self._panels[key]
        self.refresh()

    def _register(self, panel, key: str) -> None:
        self._panels[key] = panel
        panel.enable_quick_button().clicked.connect(lambda _c=False, k=key: self.toggle(k))
        panel.quick_up_button.clicked.connect(lambda _c=False, k=key: self.move(k, -1))
        panel.quick_down_button.clicked.connect(lambda _c=False, k=key: self.move(k, 1))
        panel.set_context_actions(lambda k=key: self._menu_actions(k))
        panel.set_quick_state(key in self.keys, False)

    def shown(self) -> list[str]:
        """The keys of the list whose module is there now, in the list's order."""
        return [k for k in self.keys if self._alive(k) is not None]

    def titles(self) -> list[str]:
        return [self._alive(k)._title for k in self.shown()]

    # ------------------------------------------------------------ changing the list
    def _save(self) -> None:
        app_settings.save({"quick_modules": self.keys})

    def contains(self, key: str) -> bool:
        return key in self.keys

    def toggle(self, key: str) -> None:
        self.keys = logic.remove(self.keys, key) if key in self.keys else logic.add(self.keys, key)
        self._save()
        self.refresh()

    def move(self, key: str, step: int) -> None:
        self.keys = logic.move(self.keys, key, step, self.shown())
        self._save()
        self.refresh()

    def to_top(self, key: str) -> None:
        self.keys = logic.to_top(self.keys, key)
        self._save()
        self.refresh()

    def _menu_actions(self, key: str) -> list:
        on = key in self.keys
        actions = [("Remove from the Favorites tab" if on else "Add to the Favorites tab", lambda: self.toggle(key))]
        if on and self.showing():
            shown = self.shown()
            if shown.index(key) > 0:
                actions += [("Move up in the Favorites tab", lambda: self.move(key, -1)), ("Move to the top of the Favorites tab", lambda: self.to_top(key))]
            if shown.index(key) < len(shown) - 1:
                actions.append(("Move down in the Favorites tab", lambda: self.move(key, 1)))
        return actions

    # ------------------------------------------------------------ the tab
    def showing(self) -> bool:
        return self.open and bool(self._is_showing())

    def open_tab(self) -> None:
        self.open = True
        self._gather()
        self._update_stars()

    def close_tab(self) -> None:
        self.open = False
        self._update_stars()

    def _gather(self) -> None:
        members = {k: n for n, k in enumerate(self.keys)}
        self._search.show_modules(lambda panel: self._key_of(panel) in members, noun="module", order=lambda panel: members.get(self._key_of(panel), len(members)), empty=EMPTY)

    def refresh(self) -> None:
        """Bring the stars (and the list, while it is on screen) up to date with the list of keys."""
        if self.showing():
            self._gather()
        self._update_stars()

    def _update_stars(self) -> None:
        showing = self.showing()
        for key in list(self._panels):
            panel = self._alive(key)
            if panel is not None:
                on = key in self.keys
                panel.set_quick_state(on, showing and on)
