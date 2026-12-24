# Academic Research

**English** · [Português](README.pt-BR.md)

[![Tests](https://github.com/academic-research-app/academic-research/actions/workflows/build.yml/badge.svg)](https://github.com/academic-research-app/academic-research/actions/workflows/build.yml)
[![Release](https://img.shields.io/github/v/release/academic-research-app/academic-research)](https://github.com/academic-research-app/academic-research/releases/latest)
[![License: GPL v3+](https://img.shields.io/badge/license-GPL--3.0--or--later-blue)](LICENSE)

A Linux desktop application for people who write in **LaTeX** and keep their sources in **Zotero** or in **folders of PDFs**.
It searches the full text of your PDFs, opens each passage on its page, copies it as a finished LaTeX quotation
with the right key and page number, and checks every direct quotation of your manuscript against the original.

Everything runs on your computer: no account, no network, no AI.

![Search results on the left; on the right, the PDF open at the passage found](docs/images/en/search.png)

## What it does

**Finds the passage, not just the paper.** Type a topic in your own words. The search covers inflections and synonyms,
puts first the pages where your words are close together, and shows the sentence and the page. Quotation marks search for an
exact phrase. Inflections work in English, Portuguese, Spanish, French, German and Italian, even in a mixed library.

**Copies a quotation that is ready to paste.** Select text in the PDF and press <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>C</kbd>:

```latex
``A large study in the United Kingdom found a significant increase in the prevalence of burnout
among healthcare personnel'' \autocite[2]{chen2022relationships}
```

Broken lines and hyphens are joined, LaTeX symbols are escaped, and running headers and footnote numbers are left out.
The page is the one **printed** in the publication, which is rarely the page number of the PDF file.

![A sentence selected in the PDF, with the options to copy the quotation](docs/images/en/selection.png)

**Keeps what you highlight.** Paint a passage in one of eight colors, add a note, and find it later by word, color or work, next to the highlights
you already made in Zotero. The PDF file is not changed.

![Highlights in three colors, with a note, and the passage painted on the page](docs/images/en/highlights.png)

**Checks the quotations of your manuscript.** It reads your `.tex` files, finds each direct quotation in the cited PDF and
tells you which ones match, which cite the wrong page and which differ from the original, word by word. Check the whole text,
one chapter or one cited work, and switch between your papers and your thesis whenever you need. Paraphrases are shown beside the cited page, for you to judge.
It also finds sentences with the words of a PDF that were left without quotation marks, and reviews your `.bib` file: missing data, mistakes and repeated works.

![The manuscript in use, the filters by section and by work, the status of each quotation and the differences from the PDF](docs/images/en/check.png)

**Works with your `.bib` file.** It recognizes the works you already have there, whatever the citation keys (Better BibTeX included).
Missing entries are added only after you review them in a form, with a backup and an undo button. The publisher, the translator, the year
and other data that are missing are looked up in the title and copyright pages of the PDF, shown beside the form.

![The form with the data of an article, where each one was found, and the first page of the PDF](docs/images/en/bibliography.png)

**Does not depend on Zotero.** Point to one or more folders, or drag PDFs to the window. The title, authors, year and DOI are read from the
files, and you correct whatever is needed.

**Collects passages while you write.** The basket keeps quotations with your notes, in the order you want, and exports them to
LaTeX or Markdown.

## Install

### Debian 13, Ubuntu 25.04 or later, and derivatives

Download the `.deb` file from the [latest release](https://github.com/academic-research-app/academic-research/releases/latest) and,
in the folder where it was saved, run:

```bash
sudo apt install ./academic-research_*_all.deb
```

The application appears in the menu as **Academic Research**. To remove it: `sudo apt remove academic-research`.

### Other Linux distributions

You need Python 3.11 or later, [pipx](https://pipx.pypa.io) and Poppler (`poppler-utils` and `libpoppler-glib`, names vary):

```bash
pipx install git+https://github.com/academic-research-app/academic-research
```

```bash
academic-research --install-launcher
```

The second command adds the application to the menu.

## First steps

1. Open the application and click **Load my Zotero library** or **Choose folders or PDFs…**. The first time takes a while, because every PDF is read; after that, only what changed.
2. Open **Preferences** (<kbd>Ctrl</kbd>+<kbd>,</kbd>) and choose your `.bib` file, your citation command and the style of the quotation marks.
3. Search.

The [guide](docs/guide.md) explains each part of the application, and the [changelog](CHANGELOG.md) tells what is new.

## Good to know

- Zotero and the PDFs are only read, never changed. The application works on a temporary copy of the Zotero database, so Zotero can stay open.
- Scanned PDFs need [Tesseract](https://github.com/tesseract-ocr/tesseract) to be searched, and the recognized text may have mistakes: check it against the page.
- Printed page numbers are detected automatically. When a number is wrong or missing, you fix it once and it applies to the rest of the document.
- A quotation that is not found is not necessarily wrong: it may come from another edition or translation, or from a PDF with poor text.
- Your data stays in `~/.local/share/academic-research`.

## Development

```bash
git clone https://github.com/academic-research-app/academic-research
cd academic-research
python3 -m venv .venv && .venv/bin/pip install -e .
.venv/bin/python -m tests
```

`packaging/build-deb.sh` builds the `.deb`. The interface texts are in English in the code, and each file in
`academic_research/locale/` translates them, so a new language is one JSON file. Names of variables, functions and database
columns are in Portuguese, the language the application was born in; comments and documentation are in English.

| Files | What they do |
|---|---|
| `app.py`, `dialogs.py`, `widgets.py` | Window, dialogs and visual pieces |
| `reader.py`, `reader_panel.py`, `pdf_engine.py` | PDF reader; Poppler runs in a separate process |
| `core.py`, `words.py` | Search, basket and page numbers, on SQLite FTS5 |
| `indexer.py`, `zotero.py`, `folders.py` | Reading of Zotero, of the folders and of the PDFs |
| `front_matter.py`, `reference.py`, `record.py` | Reference data printed in the PDF, and the form that completes them |
| `pdf_text.py`, `tex.py` | Selection and conversion to LaTeX |
| `export.py`, `bibtex.py` | `.bib` file and export |
| `manuscript.py`, `checking.py`, `unquoted.py`, `bib_review.py` | Reading of the manuscript, quotation check, passages without quotation marks and review of the `.bib` file |

[Issues](https://github.com/academic-research-app/academic-research/issues) and pull requests are welcome, in English or Portuguese.

## License and credits

[GPL-3.0-or-later](LICENSE). © 2026 Diego Ribeiro de Souza. Built with [Qt for Python](https://doc.qt.io/qtforpython-6/),
[Poppler](https://poppler.freedesktop.org), [SQLite](https://sqlite.org) and [Snowball](https://snowballstem.org).
Not affiliated with Zotero.

The screenshots show open-access articles distributed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/):

- Chen, S. et al. (2022). *Relationships Between Mental Health, Emotion Regulation, and Meaning in Life of Frontline Nurses During the COVID-19 Outbreak.* Frontiers in Psychiatry. [doi:10.3389/fpsyt.2022.798406](https://doi.org/10.3389/fpsyt.2022.798406)
- Guseva Canu, I. et al. (2021). *Harmonized definition of occupational burnout.* Scandinavian Journal of Work, Environment & Health. [doi:10.5271/sjweh.3935](https://doi.org/10.5271/sjweh.3935)
- Springer, A. et al. (2023). *Occupational burnout and chronic fatigue in the work of academic teachers.* PLOS ONE. [doi:10.1371/journal.pone.0280080](https://doi.org/10.1371/journal.pone.0280080)
- Wajda, Z. et al. (2022). *Online group psychodynamic psychotherapy.* Frontiers in Psychiatry. [doi:10.3389/fpsyt.2022.798991](https://doi.org/10.3389/fpsyt.2022.798991)
