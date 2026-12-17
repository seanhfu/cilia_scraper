"""Parse PubMed efetch XML into plain Python objects.

PubMed XML format reference: https://www.nlm.nih.gov/bsd/licensee/elements_descriptions.html
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

MONTHS = {
    "01": "Jan", "02": "Feb", "03": "Mar", "04": "Apr", "05": "May", "06": "Jun",
    "07": "Jul", "08": "Aug", "09": "Sep", "10": "Oct", "11": "Nov", "12": "Dec",
}  # fmt: skip

EMAIL_RE = re.compile(r"\S+@\S+")


def _text(el: ET.Element | None) -> str:
    """All text inside *el*, including text in nested tags such as <i> or <sup>."""
    if el is None:
        return ""
    return "".join(el.itertext()).strip()


def _month(value: str) -> str:
    value = value.strip()
    return MONTHS.get(value.zfill(2), value) if value.isdigit() else value


def _day(value: str) -> str:
    value = value.strip()
    return str(int(value)) if value.isdigit() else value


def _format_date(el: ET.Element | None) -> str:
    """Format a PubDate/ArticleDate element like PubMed does, e.g. "2024 Mar 5"."""
    if el is None:
        return ""
    medline = el.findtext("MedlineDate")
    if medline:
        return medline.strip()
    parts = [
        (el.findtext("Year") or "").strip(),
        _month(el.findtext("Month") or ""),
        _day(el.findtext("Day") or ""),
    ]
    return " ".join(p for p in parts if p)


@dataclass
class Author:
    last_name: str = ""
    fore_name: str = ""
    initials: str = ""
    suffix: str = ""
    collective_name: str = ""
    affiliations: list[str] = field(default_factory=list)
    orcid: str = ""

    @property
    def full_name(self) -> str:
        """e.g. "Smith, Jane A Jr" (or the group name for collective authors)."""
        if self.collective_name:
            return self.collective_name
        name = ", ".join(p for p in (self.last_name, self.fore_name) if p)
        return f"{name} {self.suffix}" if self.suffix else name

    @property
    def short_name(self) -> str:
        """e.g. "Smith JA Jr", the style used in PubMed citations."""
        if self.collective_name:
            return self.collective_name
        return " ".join(p for p in (self.last_name, self.initials, self.suffix) if p)

    @property
    def emails(self) -> list[str]:
        return [e for aff in self.affiliations for e in affiliation_emails(aff)]


def affiliation_emails(affiliation: str) -> list[str]:
    return [m.strip(".;,()<>").lower() for m in EMAIL_RE.findall(affiliation)]


@dataclass
class Article:
    pmid: str
    title: str = ""
    authors: list[Author] = field(default_factory=list)
    journal: str = ""
    volume: str = ""
    issue: str = ""
    pages: str = ""
    pub_date: str = ""
    epub_date: str = ""
    pub_model: str = ""
    doi: str = ""
    pmc: str = ""
    status: str = ""
    pub_types: list[str] = field(default_factory=list)
    mesh_terms: list[str] = field(default_factory=list)
    keywords: list[str] = field(default_factory=list)
    abstract: str = ""
    grants: list[str] = field(default_factory=list)
    trial_ids: list[str] = field(default_factory=list)
    coi: str = ""

    @property
    def pubmed_url(self) -> str:
        return f"https://pubmed.ncbi.nlm.nih.gov/{self.pmid}/"

    @property
    def doi_url(self) -> str:
        return f"https://doi.org/{self.doi}" if self.doi else ""

    @property
    def pmc_url(self) -> str:
        return f"https://www.ncbi.nlm.nih.gov/pmc/articles/{self.pmc}/" if self.pmc else ""

    @property
    def author_list(self) -> str:
        return "; ".join(a.full_name for a in self.authors)

    @property
    def short_author_list(self) -> str:
        return ", ".join(a.short_name for a in self.authors)

    @property
    def first_last_author(self) -> str:
        if not self.authors:
            return ""
        if len(self.authors) == 1:
            return self.authors[0].short_name
        return f"{self.authors[0].short_name} / {self.authors[-1].short_name}"

    @property
    def corresponding_authors(self) -> str:
        """Authors with an email address in one of their affiliations."""
        names = [a.full_name for a in self.authors if a.emails]
        return "; ".join(dict.fromkeys(names))

    @property
    def reference(self) -> str:
        """e.g. "Nat Cell Biol. 2024 Mar 5;26(3):123-130." """
        date = self.epub_date if self.pub_model == "Electronic-eCollection" and self.epub_date else self.pub_date
        out = ""
        if self.journal:
            out += f"{self.journal}. "
        out += date
        if self.volume:
            out += f";{self.volume}"
        if self.issue:
            out += f"({self.issue})"
        if self.pages:
            out += f":{self.pages}"
        return out.strip() + "." if out.strip() else ""

    @property
    def citation(self) -> str:
        """A full NLM-style citation, as shown on the PubMed website."""
        pieces = []
        if self.short_author_list:
            pieces.append(f"{self.short_author_list}.")
        if self.title:
            pieces.append(self.title)
        if self.reference:
            pieces.append(self.reference)
        if self.doi:
            pieces.append(f"doi: {self.doi}.")
        if self.pub_model == "Electronic-eCollection" and self.pub_date:
            pieces.append(f"eCollection {self.pub_date}.")
        elif self.pub_model == "Print-Electronic" and self.epub_date and self.epub_date != self.pub_date:
            pieces.append(f"Epub {self.epub_date}.")
        pieces.append(f"PMID: {self.pmid}.")
        return " ".join(pieces)


def _parse_author(el: ET.Element) -> Author:
    author = Author(
        last_name=el.findtext("LastName", "").strip(),
        fore_name=el.findtext("ForeName", "").strip(),
        initials=el.findtext("Initials", "").strip(),
        suffix=el.findtext("Suffix", "").strip(),
        collective_name=_text(el.find("CollectiveName")),
    )
    for aff in el.findall("AffiliationInfo/Affiliation"):
        text = _text(aff)
        if text and text not in author.affiliations:
            author.affiliations.append(text)
    for ident in el.findall("Identifier"):
        value = (ident.text or "").strip()
        if ident.get("Source") == "ORCID" and value:
            value = value.replace("http://", "https://")
            author.orcid = value if "orcid.org" in value else f"https://orcid.org/{value}"
    return author


def _parse_mesh(heading: ET.Element) -> str:
    """Format a MeshHeading as "*Descriptor/Qualifier/*Qualifier" (* = major topic)."""

    def fmt(el: ET.Element) -> str:
        return ("*" if el.get("MajorTopicYN") == "Y" else "") + _text(el)

    parts = [fmt(heading.find("DescriptorName"))] if heading.find("DescriptorName") is not None else []
    parts += [fmt(q) for q in heading.findall("QualifierName")]
    return "/".join(parts)


def _parse_abstract(article: ET.Element) -> str:
    sections = article.findall("Abstract/AbstractText")
    if len(sections) == 1:
        return _text(sections[0])
    out = []
    for sec in sections:
        label = sec.get("Label")
        out.append(f"{label.upper()}: {_text(sec)}" if label else _text(sec))
    return " ".join(out).strip()


def parse_article(pub: ET.Element) -> Article:
    """Parse one <PubmedArticle> element."""
    citation = pub.find("MedlineCitation")
    art = citation.find("Article")

    title = _text(art.find("ArticleTitle")).replace("[", "").replace("]", "")
    vernacular = _text(art.find("VernacularTitle"))
    if vernacular:
        title = f"{title} [Original Title: {vernacular}]"

    journal = art.find("Journal")
    issue = journal.find("JournalIssue") if journal is not None else None
    pages = art.findtext("Pagination/MedlinePgn", "").strip()
    if not pages:
        pii = art.find("ELocationID[@EIdType='pii']")
        pages = _text(pii)

    article = Article(
        pmid=citation.findtext("PMID", "").strip(),
        title=title,
        authors=[_parse_author(a) for a in art.findall("AuthorList/Author")],
        journal=(journal.findtext("ISOAbbreviation") or journal.findtext("Title") or "").strip()
        if journal is not None
        else "",
        volume=(issue.findtext("Volume", "") if issue is not None else "").strip(),
        issue=(issue.findtext("Issue", "") if issue is not None else "").strip(),
        pages=pages,
        pub_date=_format_date(issue.find("PubDate") if issue is not None else None),
        epub_date=_format_date(art.find("ArticleDate[@DateType='Electronic']")),
        pub_model=art.get("PubModel", ""),
        status=citation.get("Status", ""),
        pub_types=[_text(p) for p in art.findall("PublicationTypeList/PublicationType")],
        mesh_terms=[_parse_mesh(h) for h in citation.findall("MeshHeadingList/MeshHeading")],
        keywords=[_text(k) for k in citation.findall("KeywordList/Keyword") if _text(k)],
        abstract=_parse_abstract(art),
        coi=_text(citation.find("CoiStatement")),
    )

    # ArticleIdList holds IDs for this article; ReferenceList (cited papers) is skipped on purpose.
    for aid in pub.findall("PubmedData/ArticleIdList/ArticleId"):
        if aid.get("IdType") == "doi" and not article.doi:
            article.doi = (aid.text or "").strip()
        elif aid.get("IdType") == "pmc" and not article.pmc:
            article.pmc = (aid.text or "").strip()
    if not article.doi:
        article.doi = _text(art.find("ELocationID[@EIdType='doi']"))

    for bank in art.findall("DataBankList/DataBank"):
        name = bank.findtext("DataBankName", "").strip()
        for acc in bank.findall("AccessionNumberList/AccessionNumber"):
            article.trial_ids.append(f"{name}/{_text(acc)}")

    for grant in art.findall("GrantList/Grant"):
        parts = [grant.findtext(tag, "").strip() for tag in ("GrantID", "Acronym", "Agency", "Country")]
        article.grants.append("/".join(p for p in parts if p))

    return article


def parse_xml(xml_text: str | bytes) -> list[Article]:
    """Parse an efetch response (a <PubmedArticleSet>) into a list of Articles."""
    root = ET.fromstring(xml_text)
    return [parse_article(pub) for pub in root.iter("PubmedArticle")]
