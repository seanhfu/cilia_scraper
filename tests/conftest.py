from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def sample_xml() -> str:
    return (FIXTURES / "sample_records.xml").read_text(encoding="utf-8")


@pytest.fixture
def articles(sample_xml):
    from cilia_scraper.parser import parse_xml

    return parse_xml(sample_xml)
