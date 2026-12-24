# Changelog

What changed for whoever uses Academic Research, newest first. Version numbers follow [Semantic Versioning](https://semver.org).
Packages are on the [releases page](https://github.com/academic-research-app/academic-research/releases).

## 1.2.1 – 2026-12-23

### Changed

- New address: https://github.com/academic-research-app/academic-research. The old links lead there.
- New icon: a quotation mark that becomes the highlighted passage.

## 1.2.0 – 2026-12-23

### Added

- **Zotero is now optional.** Choose one or more folders with PDFs (subfolders included), add single files, or drag both to the window. Folders and Zotero can be used together, and the same PDF does not come in twice.
- For PDFs outside Zotero, the title, authors, year, DOI, publisher and other data are read from the file itself. Folder names work as collections in the filters.
- **Reference data:** a form with the fields of the work, instead of only the text of the `.bib` entry. What Zotero does not give is looked up in the title page, the copyright page and the cataloging record, and each value shows the page it came from, with the PDF on the side.
- In the form: names and publishers already in use are suggested, data can be copied from another volume, and a warning tells what is still missing. **Reference data…** also opens it without saving to the `.bib` file.
- Entries can now have a subtitle, editor, series, volume and note.
- This changelog.

### Changed

- What you complete by hand is kept, also when Zotero is updated or when a PDF is moved or renamed.
- A work that leaves the library and comes back finds its basket, corrected page numbers and completed data again.
- **Update from Zotero** is now **Update**, because it also reads the folders. If a disk is disconnected, its works stay in the search.

## 1.1.1 – 2026-12-23

### Fixed

- Crash on Debian 13, with versions of PySide6 older than 6.10.

## 1.1.0 – 2026-12-23

Not published as a package, because of the crash fixed in 1.1.1.

### Added

- Switch between manuscripts in the **Check** tab. The title, the chapters and the `.bib` file are read from the `.tex` files.
- Check the whole text, one chapter, one cited work, or one work in one chapter; see the quotations before the check, and stop it at any time.
- Look for a single quotation in the whole library, in the open work, in the works you cite or in works chosen by hand.
- Manuscripts with several `.bib` files.

### Changed

- Chapters follow the order of the document, also when it is divided into several files. Folders with old copies are ignored.
- Large `.bib` files open much faster.

### Fixed

- In a narrow window, the buttons of the reader are no longer cut.

## 1.0.0 – 2026-12-23

First public version: full-text search of the PDFs in Zotero, reader, quotations copied to LaTeX with the key and the printed page, check of the quotations of a manuscript,
additions to the `.bib` file, basket, and interface in English and Portuguese.
