def test_parses_all_articles(articles):
    assert [a.pmid for a in articles] == ["39000001", "39000002", "39000003"]


def test_full_record(articles):
    a = articles[0]
    assert a.title == "IFT88 is required for ciliogenesis in mouse fibroblasts."
    assert a.journal == "Nat Cell Biol"
    assert a.pub_date == "2024 Mar 5"
    assert a.epub_date == "2024 Feb 1"
    assert a.doi == "10.1038/s41556-024-0001-x"  # not the DOI from the reference list
    assert a.pmc_url == "https://www.ncbi.nlm.nih.gov/pmc/articles/PMC11000001/"
    assert a.abstract.startswith("BACKGROUND: Primary cilia")
    assert "RESULTS: Loss of IFT88" in a.abstract
    assert a.mesh_terms == ["Animals", "Mice", "*Cilia/metabolism/*physiology"]
    assert a.keywords == ["ciliogenesis", "IFT"]
    assert a.grants == ["R01 GM000001/GM/NIGMS NIH HHS/United States"]
    assert a.status == "MEDLINE"
    assert a.reference == "Nat Cell Biol. 2024 Mar 5;26(3):123-130."
    assert a.citation == (
        "Smith JA, Doe J Jr. IFT88 is required for ciliogenesis in mouse fibroblasts. "
        "Nat Cell Biol. 2024 Mar 5;26(3):123-130. doi: 10.1038/s41556-024-0001-x. "
        "Epub 2024 Feb 1. PMID: 39000001."
    )


def test_authors(articles):
    smith, doe = articles[0].authors
    assert smith.full_name == "Smith, Jane A"
    assert smith.orcid == "https://orcid.org/0000-0001-2345-6789"
    assert doe.full_name == "Doe, John Jr"
    assert doe.short_name == "Doe J Jr"
    assert doe.orcid == "https://orcid.org/0000-0002-0000-0000"
    assert doe.emails == ["john.doe@example.edu"]
    assert articles[0].corresponding_authors == "Doe, John Jr"
    assert articles[0].first_last_author == "Smith JA / Doe J Jr"


def test_sparse_record_does_not_crash(articles):
    a = articles[1]
    assert a.doi == "" and a.doi_url == ""
    assert a.abstract == ""
    assert a.pub_date == "2024 Jan-Feb"
    assert [au.full_name for au in a.authors] == ["Lee, Min", "Cilia Consortium"]
    assert a.journal == "Frontiers in cell and developmental biology"  # falls back to full title
    assert a.reference == "Frontiers in cell and developmental biology. 2024 Jan 15;12:1234567."
    assert "eCollection 2024 Jan-Feb." in a.citation


def test_trial_record(articles):
    a = articles[2]
    assert a.title == "A trial in polycystic kidney disease. [Original Title: Un essai.]"
    assert a.trial_ids == ["ClinicalTrials.gov/NCT00000001"]
    assert a.authors == [] and a.first_last_author == ""
    assert a.reference == "J Cilia Res. 2023."
