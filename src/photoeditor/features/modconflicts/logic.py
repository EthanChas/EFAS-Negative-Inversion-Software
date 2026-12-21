"""Modules that are switched on together although they are not meant to be: the warning icon at the top right of the editor says which. No Qt, no picture: it only reads what is switched on.

EFAS lets nearly everything add up (docs/how-modules-stack.md), so this is not about two modules that move the same slider. It is for the few pairs where two modules do the same job and the second
undoes or doubles the first; each rule below says why, and where the docs say so. To add a rule, add a function to RULES: it is given a `Snapshot` and returns a Conflict, or None."""
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Snapshot:
    """What is switched on for the open photo."""

    auto_dust: bool = False                    # Auto Dust Removal
    ai_dust: bool = False                      # AI Dust Detection
    dust_extra: dict = field(default_factory=dict)      # Dust Guard / Film Dust / Infrared Dust: an entry for each that is on
    engine: str = "print"                      # the conversion method (features/negative/metering.ENGINES)
    print_stock: str = ""                      # the NegPy Conversion's print stock id ("" for its own paper)
    lab_response: str = "none"                 # Lab Look > Scanner colour
    lab_response_amount: float = 1.0
    lab_balance: bool = False                  # Lab Look > Balance by tone (warmth or magenta in the shadows, midtones or highlights)
    colour_toning: bool = False                # Color Toning: a hue and a strength for the shadows, midtones or highlights
    alt_process: str = "none"                  # Alternative Processes: "lith", "cyanotype" or "sabattier"


@dataclass(frozen=True)
class Conflict:
    key: str
    modules: tuple[str, ...]       # the modules in the way, as the window names them
    why: str                       # one sentence: what goes wrong, and what to do


# ------------------------------------------------------------------------------------------------ the rules
def dust_finders(s: Snapshot) -> Conflict | None:
    """Auto Dust Removal, AI Dust Detection, Dust Guard and Film Dust each find dust their own way, and each repairs what it finds: with more than one on, a mark is repaired by several of them
    (docs/dust-modules.md: "They find different dust, so use one at a time"). Infrared Dust is left out: it only repairs what the scanner's infrared channel says, and the docs say it works alongside."""
    on = [name for name, active in (("Auto Dust Removal", s.auto_dust), ("AI Dust Detection", s.ai_dust), ("Dust Guard", "dustguard" in s.dust_extra), ("Film Dust", "filmdust" in s.dust_extra)) if active]
    if len(on) < 2:
        return None
    return Conflict("dust", tuple(on), "Each one finds and repairs dust its own way, so a mark is repaired more than once. Use one at a time.")


_SCANNER_STOCKS = {"frontier": "Frontier", "pakon": "Pakon"}             # print stocks that are a minilab scanner's own look
_PAPER_STOCKS = {"fuji_crystal": "Crystal Archive", "fuji_crystal_hd": "Crystal Archive"}


def _stock_name(stock: str) -> str:
    from ..negative import printengine

    info = printengine.stocks().get(stock, {})
    return str(info.get("label") or stock)


def scanner_look_twice(s: Snapshot) -> Conflict | None:
    """Lab Look > Scanner colour is a minilab scanner's colour (Frontier, Noritsu, Pakon, Crystal Archive paper). The Noritsu look conversion, and the print stocks Digital (Frontier) and
    Digital (Pakon), already are one: with the Lab Look's on top, the scanner's colour is put on twice (docs/presets.md: "one setting in one place")."""
    if s.lab_response in ("none", "") or s.lab_response_amount <= 0:
        return None
    from ..colormix import logic as colormix

    response = f"Lab Look > Scanner colour: {colormix.RESPONSE_LABELS.get(s.lab_response, s.lab_response)}"
    if s.engine == "noritsu":
        return Conflict("scanner-look", ("Conversion: Noritsu look", response), "Both put a minilab scanner's colour on the picture, so it is there twice. Set the Scanner colour to None, or pick another conversion.")
    if s.engine == "print" and s.print_stock in _SCANNER_STOCKS:
        return Conflict("scanner-look", (f"Print stock: {_stock_name(s.print_stock)}", response), "Both put a minilab scanner's colour on the picture, so it is there twice. Set the Scanner colour to None, or pick another print stock.")
    if s.engine == "print" and s.print_stock in _PAPER_STOCKS and s.lab_response == "crystal":
        return Conflict("scanner-look", (f"Print stock: {_stock_name(s.print_stock)}", response), "Both put Crystal Archive paper's colour on the picture, so it is there twice. Set the Scanner colour to None, or pick another print stock.")
    return None


_PROCESS_NAMES = {"lith": "Lith", "cyanotype": "Cyanotype", "sabattier": "Sabattier"}


def alt_process_colour(s: Snapshot) -> Conflict | None:
    """An alternative process (Lith, Cyanotype, Sabattier) prints the picture again from its brightness alone and gives it the colour of its own paper, sensitizer or silver. Color Toning and the Lab
    Look's colour (the scanner colour and the balance by tone) come before it, so whatever tint they gave the print is replaced. Color Balance RGB and the other modules after it still add to it,
    and are not counted."""
    name = _PROCESS_NAMES.get(s.alt_process)
    if name is None:
        return None
    on = []
    if s.colour_toning:
        on.append("Color Toning")
    if s.lab_response not in ("none", "") and s.lab_response_amount > 0:
        on.append("Lab Look: Scanner colour")
    if s.lab_balance:
        on.append("Lab Look: Balance by tone")
    if not on:
        return None
    return Conflict("altprocess-colour", (f"Alternative Processes: {name}", *on), "The process gives the print its own colour, so what these tint it with is replaced. Switch them off, or tint the print with Color Balance RGB, which works after it.")


RULES = (dust_finders, scanner_look_twice, alt_process_colour)


# ------------------------------------------------------------------------------------------------ asking
def find(snapshot: Snapshot) -> list[Conflict]:
    """Every rule that is broken, in the order of RULES."""
    return [c for c in (rule(snapshot) for rule in RULES) if c is not None]


def snapshot_of(state) -> Snapshot:
    """A Snapshot of the editor's state (desktop/session.AppState)."""
    metering = getattr(state, "metering", None)
    return Snapshot(
        auto_dust=bool(getattr(state, "dust_auto", False)), ai_dust=bool(getattr(state, "ai_dust", False)), dust_extra=dict(getattr(state, "dust_extra", None) or {}),
        engine=getattr(metering, "engine", "print"), print_stock=getattr(metering, "print_stock", "") or "",
        lab_response=getattr(state, "lab_response", "none") or "none", lab_response_amount=float(getattr(state, "lab_response_amount", 1.0)),
        lab_balance=any(abs(float(getattr(state, k, 0.0) or 0.0)) > 1e-9 for k in ("lab_by_shadows", "lab_by_mids", "lab_by_highs", "lab_gm_shadows", "lab_gm_mids", "lab_gm_highs")),
        colour_toning=any(abs(float(getattr(state, k, 0.0) or 0.0)) > 1e-9 for k in ("tone_amt_shadows", "tone_amt_mids", "tone_amt_highs")),
        alt_process=str(getattr(state, "ap_process", "none") or "none"),
    )


def tooltip(conflicts: list[Conflict]) -> str:
    """The text of the icon's tool tip: each conflict, the modules that clash, and why."""
    if not conflicts:
        return ""
    lines = ["These modules are on together, and are not meant to be:"]
    for c in conflicts:
        lines.append("")
        lines.append(" + ".join(c.modules))
        lines.append(c.why)
    return "\n".join(lines)
