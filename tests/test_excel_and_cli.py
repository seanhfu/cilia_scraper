import json
from types import SimpleNamespace

from openpyxl import load_workbook

from cilia_scraper.cli import build_parser, run
from cilia_scraper.excel import write_workbook
from cilia_scraper.llm import FIELDS, NO_ABSTRACT, Annotator


def test_write_workbook(tmp_path, articles):
    out = write_workbook(
        tmp_path / "out.xlsx",
        articles,
        indications={"39000001": "BBS"},
        llm_results={"39000001": {"Summary": "S", "Gene/Protein": "IFT88", "Effect on Primary Cilia": "E"}},
    )
    wb = load_workbook(out)
    assert wb.sheetnames == ["One-to-one data", "Authors", "MeSH Terms"]
    rows = list(wb["One-to-one data"].iter_rows(values_only=True))
    header = rows[0]
    assert header[:4] == ("PubMed ID", "DOI Link", "PMC Link", "Article Title")
    assert header[-3:] == ("Summary", "Gene/Protein", "Effect on Primary Cilia")
    assert len(rows) == 4
    first = dict(zip(header, rows[1]))
    assert first["PubMed ID"] == "39000001"
    assert first["Potential Indications"] == "BBS"
    assert first["Gene/Protein"] == "IFT88"
    # Authors: Smith (1 affiliation) + Doe (2) + Lee (none) + Consortium (none)
    assert wb["Authors"].max_row == 1 + 3 + 2
    assert wb["MeSH Terms"].max_row == 1 + 3 + 1


class FakeClient:
    def __init__(self, xml):
        self.xml = xml

    def search(self, query, start, end, max_results=None):
        self.args = (query, start, end)
        return ["39000001", "39000002", "39000003"]

    def fetch(self, pmids):
        yield self.xml


class FakeOpenAI:
    """Stands in for openai.OpenAI; returns a fixed JSON answer."""

    def __init__(self):
        self.calls = 0
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.calls += 1
        assert kwargs["response_format"] == {"type": "json_object"}
        content = json.dumps({key: f"{key} answer" for key in FIELDS})
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])


def test_end_to_end_with_fakes(tmp_path, sample_xml, monkeypatch):
    monkeypatch.chdir(tmp_path)  # no data/ tables here, so the tag columns are empty
    args = build_parser().parse_args(["--start", "2024/01/01", "--end", "2024-12-31", "-o", "res.xlsx"])
    fake_openai = FakeOpenAI()
    annotator = Annotator(client=fake_openai, model="test-model")
    client = FakeClient(sample_xml)

    out = run(args, client=client, annotator=annotator)

    assert client.args[1:] == ("2024/01/01", "2024/12/31")
    assert fake_openai.calls == 2  # one request per article with an abstract
    rows = list(load_workbook(out)["One-to-one data"].iter_rows(values_only=True))
    rec = {r[0]: dict(zip(rows[0], r)) for r in rows[1:]}
    assert rec["39000001"]["Summary"] == "Summary answer"
    assert rec["39000002"]["Summary"] == NO_ABSTRACT


def test_no_llm(tmp_path, sample_xml):
    args = build_parser().parse_args(["--start", "2024/01/01", "--no-llm", "-o", str(tmp_path / "r.xlsx")])
    out = run(args, client=FakeClient(sample_xml))
    header = next(load_workbook(out)["One-to-one data"].iter_rows(values_only=True))
    assert header[-1] == "Pubmed Link"


def test_missing_openai_key(monkeypatch):
    import pytest

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="--no-llm"):
        Annotator()
