# cilia_scraper

[![DOI](https://img.shields.io/badge/DOI-10.3390%2Fbiomedicines14020265-blue)](https://doi.org/10.3390/biomedicines14020265)

Search PubMed for new research on **primary cilia** and get the results as a tidy Excel
spreadsheet. Each article comes with links, authors, affiliations, MeSH terms, keyword tags,
and (optionally) an AI-written summary, the gene/protein studied, and its effect on primary cilia.

```
$ cilia-scraper --start 2025/01/01
1/4 Searching PubMed for articles published 2025/01/01 to 2026/12/16
    Found 412 articles
2/4 Downloading records
3/4 Generating AI annotations with gpt-4o-mini
4/4 Writing output/Publication_data_2026-12-16.xlsx
Done in 95s: 412 articles written to output/Publication_data_2026-12-16.xlsx
```

---

## Quick start

You need **Python 3.9 or newer** ([download](https://www.python.org/downloads/)).

**1. Get the code**

```bash
git clone https://github.com/seanhfu/cilia_scraper.git
cd cilia_scraper
```

**2. Create a virtual environment and install**

macOS / Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

Windows (PowerShell):

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e .
```

This installs the `cilia-scraper` command. Activate the environment again (the
`activate` line) each time you open a new terminal.

**3. Add your API keys**

```bash
cp .env.example .env        # Windows: copy .env.example .env
```

Open `.env` in a text editor and paste in your
[OpenAI API key](https://platform.openai.com/api-keys) after `OPENAI_API_KEY=`.
You can skip this if you don't want the AI columns (use `--no-llm`).

**4. Run it**

```bash
cilia-scraper --start 2025/01/01
```

The spreadsheet appears in the `output/` folder. Try a small run first to check everything works:

```bash
cilia-scraper --start 2025/01/01 --max-results 10
```

---

## Usage

```
cilia-scraper --start YYYY/MM/DD [options]
```

| Option | What it does |
| --- | --- |
| `--start 2025/01/01` | Earliest publication date. If you leave it out you'll be asked. |
| `--end 2025/06/30` | Latest publication date. Default: today. |
| `-o results.xlsx` | Where to save the spreadsheet. Default: `output/Publication_data_<today>.xlsx`. |
| `--no-llm` | Skip the OpenAI columns. No API key or cost needed. |
| `--max-results 20` | Only fetch the first N articles. Good for testing. |
| `--model gpt-4o` | Which OpenAI model to use. Default: `$OPENAI_MODEL`, or `gpt-4o-mini`. |
| `--workers 4` | How many OpenAI requests to run at once. |
| `--query-file my_query.txt` | Use your own PubMed search instead of the built-in one. |
| `--indications FILE` | Indication lookup table. Default: `data/indications.csv`. |
| `--research-types FILE` | Research-type lookup table. Default: `data/research_types.csv`. |
| `--save-xml xml/` | Also keep the raw PubMed XML. |
| `-v` | Show detailed logging. |

Dates can be written as `2025/01/01` or `2025-01-01`.

`python -m cilia_scraper ...` works the same as `cilia-scraper ...`.

---

## What's in the spreadsheet

**Sheet "One-to-one data"**: one row per article.

| Column | Notes |
| --- | --- |
| PubMed ID | Links to the PubMed page |
| DOI Link, PMC Link | Links to the publisher and the free full text, when available |
| Article Title, Author List, First / Last Author | |
| Corresponding Author(s) | Authors whose affiliation includes an email address |
| Article Reference | e.g. `Nat Cell Biol. 2024 Mar 5;26(3):123-130.` |
| Potential Indications | Diseases matched from `data/indications.csv` (see below) |
| Potential R/T Types | Research types matched from `data/research_types.csv` |
| Publication Date / Type / Status | |
| Clinical Trial ID(s), Grant(s), Conflicts of Interest | |
| Abstract | |
| Website Page | Left blank for you to fill in |
| Consolidated Web Info | A full NLM-style citation, ready to paste |
| Pubmed Link | |
| **Summary** | AI: ~3-sentence summary |
| **Gene/Protein** | AI: gene or protein found to affect primary cilia |
| **Effect on Primary Cilia** | AI: what that gene/protein does to cilia |

**Sheet "Authors"**: one row per author per affiliation, with email and ORCID.

**Sheet "MeSH Terms"**: one row per article per MeSH term. A `*` marks a major topic.

The AI columns are generated from the **title and abstract only**. They can be wrong, so
check anything important against the paper. Articles with no abstract get "No abstract available".

---

## Customizing

### The search query

The built-in query (in [`src/cilia_scraper/query.py`](src/cilia_scraper/query.py)) finds
ciliogenesis papers about assembly, disassembly, axonemes or IFT that mention words like
"required for", "loss of" or "knockout", and leaves out reviews, case reports and errata.

To use a different search, write it in a text file using normal
[PubMed search syntax](https://pubmed.ncbi.nlm.nih.gov/help/#search-tags) and pass `--query-file`.
See [`queries/example_ift.txt`](queries/example_ift.txt). Tip: test the query on the
[PubMed website](https://pubmed.ncbi.nlm.nih.gov/) first. Don't put dates in the file; use `--start`/`--end`.

### Indication and research-type tags

These columns come from two simple tables in `data/`, which you can edit in Excel or any text editor:

- **`data/indications.csv`** (`indication,synonym`): if the *synonym* text appears in an
  article, it is tagged with the *indication*. The tool checks MeSH terms, then keywords,
  then title, then abstract, and uses the first of those with any match.
- **`data/research_types.csv`** (`term,type`): if the *term* appears in the MeSH terms or title,
  the article is tagged with the *type*. Clinical trials, studies and case reports are always
  tagged "Clinical Research (Publication Type)".

Matching ignores case and also matches inside words (`cilia` matches `ciliary`).

The bundled tables are **starter examples**. Edit them to suit your project.
`.xlsx` files work too. Spreadsheets from the original script (no header row; columns
*indication, synonym* and *term, type*) are still read correctly.

### The AI questions

Edit `FIELDS` in [`src/cilia_scraper/llm.py`](src/cilia_scraper/llm.py). Each entry is a
column name and the instruction for that column. Add, remove, or reword entries and the
spreadsheet columns follow automatically.

---

## API keys, limits and cost

| Key | Needed? | Where to get it |
| --- | --- | --- |
| `OPENAI_API_KEY` | Only for the AI columns | <https://platform.openai.com/api-keys> |
| `NCBI_API_KEY` | Optional. Raises the PubMed limit from 3 to 10 requests/second | NCBI account settings → API Key Management: <https://account.ncbi.nlm.nih.gov/settings/> |
| `NCBI_EMAIL` | Optional. NCBI asks API users to give a contact address | |

Put them in `.env` (see `.env.example`). `.env` is git-ignored, so your keys don't end up on GitHub.

- **PubMed** is free. The tool stays inside NCBI's rate limits and retries automatically
  if a request fails. PubMed returns at most 10,000 results per search; if you hit that,
  you'll get a warning and should split the date range.
- **OpenAI** charges per request. The tool sends **one request per article** (title + abstract,
  capped at 4,000 characters). With `gpt-4o-mini` a few hundred articles cost a few cents.
  Use `--max-results` to try it out cheaply.

---

## Troubleshooting

| Problem | Fix |
| --- | --- |
| `cilia-scraper: command not found` | Activate the virtual environment (step 2), or run `pip install -e .` again. |
| `OPENAI_API_KEY is not set` | Create `.env` from `.env.example` and add your key, or use `--no-llm`. |
| `... is open in another program` | Close the spreadsheet in Excel and run again. |
| `HTTP 429` / rate-limit warnings | Retried automatically. Adding an `NCBI_API_KEY` makes it rarer. |
| Many cells say `ERROR: ...` in the AI columns | Check your OpenAI key, billing, and model name. Try `--workers 1`. |
| `PubMed rejected the query` | There's a syntax error in your query file. Test it on the PubMed website. |

---

## Project layout

```
cilia_scraper/
├── src/cilia_scraper/
│   ├── cli.py         # command-line interface; runs the steps below in order
│   ├── query.py       # default PubMed query and --query-file loading
│   ├── pubmed.py      # NCBI E-utilities client (search + fetch, rate limiting, retries)
│   ├── parser.py      # PubMed XML -> Article / Author objects
│   ├── classify.py    # indication and research-type tagging from data/ tables
│   ├── llm.py         # OpenAI summary / gene / effect annotations
│   └── excel.py       # writes the 3-sheet workbook
├── data/              # editable lookup tables
├── queries/           # example custom query
├── tests/             # pytest suite (runs offline with a sample PubMed XML file)
├── .env.example       # copy to .env and add your keys
└── pyproject.toml     # package metadata and dependencies
```

## Development

```bash
pip install -e ".[dev]"
pytest              # run the tests (offline, no API keys needed)
ruff check .        # lint
ruff format .       # auto-format
```

The tests use a sample PubMed XML file (`tests/fixtures/sample_records.xml`) and fake PubMed and
OpenAI clients, so they make no network calls. GitHub Actions runs them on every push.

## Citation

If you use this tool in your research, please cite:

> Fu SH, Park C, Shah NA, Limerick A, Powers EW, Mann CB, Hyun EM, Zhang Y, Brautigan DL, Hao S,
> Abounader R, Fu Z. Use of Small-Molecule Inhibitors of CILK1 and AURKA as Cilia-Promoting Drugs to
> Decelerate Medulloblastoma Cell Replication. *Biomedicines*. 2026;14(2):265.
> doi: [10.3390/biomedicines14020265](https://doi.org/10.3390/biomedicines14020265).
> PMID: [41751164](https://pubmed.ncbi.nlm.nih.gov/41751164/).
> PMCID: [PMC12938322](https://pmc.ncbi.nlm.nih.gov/articles/PMC12938322/).

<details>
<summary>BibTeX</summary>

```bibtex
@article{fu2026cilk1,
  title   = {Use of Small-Molecule Inhibitors of {CILK1} and {AURKA} as Cilia-Promoting Drugs
             to Decelerate Medulloblastoma Cell Replication},
  author  = {Fu, Sean H. and Park, Chelsea and Shah, Niyathi A. and Limerick, Ana and
             Powers, Ethan W. and Mann, Cassidy B. and Hyun, Emily M. and Zhang, Ying and
             Brautigan, David L. and Hao, Sijie and Abounader, Roger and Fu, Zheng},
  journal = {Biomedicines},
  year    = {2026},
  volume  = {14},
  number  = {2},
  pages   = {265},
  doi     = {10.3390/biomedicines14020265}
}
```

</details>

GitHub's **"Cite this repository"** button (in the sidebar) gives the same citation, generated
from [`CITATION.cff`](CITATION.cff).

## License

MIT. See [LICENSE](LICENSE).
