"""The bundled film stock list (NegPy's, over a hundred stocks) and what picking a film fills in: its ISO, format and colour type."""
import json
from pathlib import Path

import pytest

from photoeditor.features.library import query as lib_query
from photoeditor.features.metadata import presets, suggest
from photoeditor.features.metadata.gear_models import FilmColorType, FilmFormat
from photoeditor.features.metadata.models import MetadataConfig
from photoeditor.features.metadata.roll import KNOWN_FILMS, RollCard, compose, known_film

LIST = Path(__file__).resolve().parents[1] / "src" / "photoeditor" / "assets" / "gear" / "film_stocks.json"
EFAS_ORIGINAL = {
    "film-portra-400": "Kodak Portra 400", "film-portra-160": "Kodak Portra 160", "film-gold-200": "Kodak Gold 200", "film-tri-x-400": "Kodak Tri-X 400", "film-hp5-400": "Ilford HP5 Plus",
    "film-kentmere-100": "Kentmere 100", "film-kentmere-400": "Kentmere 400", "film-cinestill-800t": "CineStill 800T", "film-vision3-500t-remjet": "Kodak Vision3 500T",
}


@pytest.fixture(scope="module")
def stocks():
    return json.loads(LIST.read_text(encoding="utf-8"))


def test_the_list_is_negpys_with_every_entry_complete_and_none_twice(stocks):
    assert len(stocks) == 142
    ids = [s["id"] for s in stocks]
    assert len(set(ids)) == len(ids), "no id twice"
    names = [s["displayName"].casefold() for s in stocks]
    assert len(set(names)) == len(names), "no name twice, so the film menu has no doubles"
    formats, colour_types = {f.value for f in FilmFormat}, {c.value for c in FilmColorType}
    for s in stocks:
        assert s["iso"] > 0 and s["format"] in formats and s["colorType"] in colour_types and s["manufacturer"] and s["stockName"] and s["displayName"], s["id"]
    assert sum(1 for s in stocks if s["colorType"] == "ColorNegative") > 50 and sum(1 for s in stocks if s["colorType"] == "B&W Negative") > 50
    assert sum(1 for s in stocks if "edge" in s) == 68, "NegPy's rebate edge-print data comes with the stocks it has it for, the ones EFAS had before included"


def test_the_stocks_efas_already_had_keep_their_ids_and_names(stocks):
    by_id = {s["id"]: s for s in stocks}
    for ident, name in EFAS_ORIGINAL.items():
        assert by_id[ident]["displayName"] == name, ident
    assert by_id["film-ektacolor-pro-800"]["displayName"] == "Kodak Portra 800", "Portra keeps Kodak's old name here, as the Portra 160 and 400 entries do"
    assert sorted(s["displayName"] for s in stocks if s["stockName"].startswith("Portra")) == ["Kodak Portra 160", "Kodak Portra 400", "Kodak Portra 800"]


def test_a_film_is_known_by_its_name_or_its_makers_name(stocks):
    assert known_film("Kodak Ektar 100") == (100, "35mm", "ColorNegative")
    assert known_film("  kodak ektar 100 ") == (100, "35mm", "ColorNegative"), "case and spaces do not matter"
    assert known_film("Fujifilm Velvia 50") == (50, "35mm", "ColorSlide") and known_film("Kodak Ektachrome E100") == (100, "35mm", "ColorSlide")
    assert known_film("Ilford HP5 Plus") == (400, "35mm", "B&W Negative")
    assert known_film("Fomapan 200") == KNOWN_FILMS["Fomapan 200"], "the three films EFAS has canisters for are answered first"
    assert known_film("Lomography Lady Grey 400") == (400, "35mm", "B&W Negative") and known_film("Lomography Redscale XR") == (200, "35mm", "ColorNegative")
    assert known_film("Nothing Special 9000") is None and known_film("") is None and known_film("   ") is None and known_film(None) is None
    slide = next(s for s in stocks if s["colorType"] == "ColorSlide")
    assert known_film(slide["displayName"])[2] == "ColorSlide"


def test_naming_the_film_on_a_roll_gives_its_iso_and_colour_type(monkeypatch, tmp_path):
    monkeypatch.setenv("PHOTOEDITOR_DATA_DIR", str(tmp_path))
    config = compose(MetadataConfig(), RollCard(film="Kodak Ektar 100"))
    assert config.film == "Kodak Ektar 100" and config.film_iso == 100 and config.film_color_type == "ColorNegative"
    typed = compose(MetadataConfig(), RollCard(film="Kodak Ektar 100", iso=160))
    assert typed.film_iso == 160, "an ISO typed on the roll card wins"
    unknown = compose(MetadataConfig(), RollCard(film="My own cross-processed mix"))
    assert unknown.film == "My own cross-processed mix" and unknown.film_iso is None
    assert presets.film_info("Kodak Ektar 100") == (100, "35mm") and presets.film_info("ilford hp5 plus") == (400, "35mm") and presets.film_info("who knows") == (None, "")


def test_the_workbench_reads_the_iso_of_a_roll_from_its_film(monkeypatch, tmp_path):
    rec = {"path": "/r/a.jpg", "folder": "/r", "name": "a", "ext": "jpg", "taken": "2026-01-01 10:00:00", "taken_exif": 1, "camera": "", "lens": "", "iso": 0, "make": ""}
    meta = lib_query.Meta()
    meta.rolls[lib_query.norm("/r")] = {"film": "Kodak Ektar 100"}
    row = lib_query.build_rows([rec], meta)[0]
    assert row["iso"] == 100 and row["iso_from_film"] is True
    meta.rolls[lib_query.norm("/r")] = {"film": "Kodak Ektar 100", "iso": 160}
    assert lib_query.build_rows([rec], meta)[0]["iso"] == 160


def test_the_film_menu_lists_the_whole_bundled_list(monkeypatch, tmp_path):
    monkeypatch.setenv("PHOTOEDITOR_DATA_DIR", str(tmp_path))
    names = suggest.suggestions("film")
    folded = {n.casefold() for n in names}
    assert {"kodak ektar 100", "fujifilm velvia 50", "rollei rpx 400", "cinestill 800t", "kodak portra 800"} <= folded
    assert len(names) >= 140 and len(folded) == len(names)
