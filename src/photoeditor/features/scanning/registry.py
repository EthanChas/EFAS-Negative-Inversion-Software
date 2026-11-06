"""Which scanner backends there are, and making one. No Qt imports.

After NegPy's `negpy/infrastructure/scanners/registry.py` (GPL-3.0-or-later): an id, a label and a factory for each, in the order the Scanner panel lists them. The Plustek one (the
pyopticfilm driver) is the one EFAS ships first; it is imported only when it is chosen, so a computer without the driver says what to install and the rest of EFAS is unaffected. The
simulated scanner (a Plustek-like device with no hardware behind it, for trying the tab and for the tests) is listed only when PHOTOEDITOR_SIMULATED_SCANNER is on. SANE, Nikon Coolscan and
PIEUSB, which NegPy also has, are not ported yet."""

import os
from pathlib import Path
from typing import Callable

from ..datadir import app_data_dir
from .base import ScannerBackend, ScannerUnavailable


def simulated_enabled() -> bool:
    return os.environ.get("PHOTOEDITOR_SIMULATED_SCANNER", "").strip().lower() in ("1", "on", "true", "yes")


def driver_missing(backend_id: str) -> bool:
    """Whether a backend's driver is not on this computer (only the Plustek one has a driver to install)."""
    if backend_id != "plustek":
        return False
    from . import driver_install

    return not driver_install.available()


def _make_plustek() -> ScannerBackend:
    from . import driver_install

    driver_install.activate()      # (a copy the Install button put in EFAS's own folder)
    try:
        from .plustek_backend import PlustekBackend
    except ImportError as exc:
        raise ScannerUnavailable(
            "The Plustek driver is not installed. Press Install the Plustek Driver, or install it with: pip install pyopticfilm. "
            "On Windows the scanner must also be bound to WinUSB with Zadig (see docs/scanning.md): 07b3:1825 is the 8200i SE, 07b3:1824 the 8100 V2, "
            "07b3:181f the 8300i SE and 07b3:0c3b the 7600i."
        ) from exc
    return PlustekBackend(calib_cache=Path(app_data_dir()) / "plustek_calib")


def _make_sim() -> ScannerBackend:
    from .simulated import SimulatedBackend

    return SimulatedBackend()


DEFAULT_BACKEND_ID = "plustek"


def backends() -> dict[str, tuple[str, Callable[[], ScannerBackend]]]:
    """id -> (label, factory), in the order they are listed."""
    out: dict[str, tuple[str, Callable[[], ScannerBackend]]] = {}
    if simulated_enabled():
        out["sim"] = ("Simulated (no scanner)", _make_sim)
    out["plustek"] = ("Plustek OpticFilm (pyopticfilm)", _make_plustek)
    return out


def backend_choices() -> list[tuple[str, str]]:
    """(id, label) pairs for the Scanner panel's list."""
    return [(ident, label) for ident, (label, _factory) in backends().items()]


def default_backend_id() -> str:
    return "sim" if simulated_enabled() else DEFAULT_BACKEND_ID


def create_backend(backend_id: str) -> ScannerBackend:
    """The backend for an id; an id that no longer exists (a saved setting) gives the default one."""
    table = backends()
    _label, factory = table.get(backend_id) or table[default_backend_id()]
    return factory()
