from pathlib import Path

from openpyxl import Workbook

from cilia_scraper.classify import (
    load_indications,
    load_research_types,
    tag_indications,
    tag_research_type,
)

REPO = Path(__file__).resolve().parents[1]


def test_bundled_tables_load():
    assert len(load_indications(REPO / "data/indications.csv")) > 5
    types = load_research_types(REPO / "data/research_types.csv")
    assert any(r.match == "Cells, Cultured" for r in types)


def test_indication_tagging(articles):
    rules = load_indications(REPO / "data/indications.csv")
    # No MeSH/keyword/title match, so the abstract match is used
    assert tag_indications(articles[0], rules) == "Bardet-Biedl Syndrome ('Bardet-Biedl' in Abstract)"
    # Title match wins before the abstract is checked
    assert tag_indications(articles[2], rules) == "Polycystic Kidney Disease ('polycystic kidney' in Title)"
    assert tag_indications(articles[1], rules) == ""


def test_research_type_tagging(articles):
    rules = load_research_types(REPO / "data/research_types.csv")
    assert tag_research_type(articles[0], rules) == (
        "Preclinical (Animal) ('Mice' in MeSH Terms); In Vitro ('Fibroblasts' in Title)"
    )
    assert tag_research_type(articles[2], rules) == "Clinical Research (Publication Type)"


def test_legacy_headerless_xlsx(tmp_path):
    # The original script's spreadsheets had no header: A = indication, B = synonym.
    wb = Workbook()
    wb.active.append(["Joubert Syndrome", "Joubert"])
    wb.active.append(["Cancer", "tumor"])
    path = tmp_path / "Indications and synonyms.xlsx"
    wb.save(path)
    rules = load_indications(path)
    assert [(r.label, r.match) for r in rules] == [("Joubert Syndrome", "Joubert"), ("Cancer", "tumor")]
