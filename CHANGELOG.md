# Changelog

What changed for whoever uses Academic Research, newest first. Version numbers follow [Semantic Versioning](https://semver.org).
Packages are on the [releases page](https://github.com/academic-research-app/academic-research/releases).

## 1.5.0 – 2026-12-24

### Added

- **No quotes**, in the Check tab: finds the sentences of your text with eight or more words in a row equal to a PDF of the library and without quotation marks, and shows
  the page they come from. What may stay as it is can be accepted, and the list is made again when you correct the text.
- **Review of the `.bib` file:** what is missing in each cited work, what the library knows about it, typing mistakes, repeated works and works never cited. The file is
  not changed; each item opens in your editor.
- **Themes** in the highlights: bring together passages of different works, also those made in Zotero, whose tags appear as themes. A theme can be given at once to everything in the list.
- Highlights and passages of the basket that are already quoted in your manuscript show **✓ In your text**, and can be hidden from the list.

## 1.4.0 – 2026-12-24

### Added

- **Copies of your work:** highlights, notes, basket, page numbers and completed data are copied by themselves whenever they change. If the library file is ever damaged,
  the application starts a new one and brings them back. A copy can also be saved elsewhere or taken to another computer.
- **Scanned PDFs:** the text of the pages that are only images can be recognized with Tesseract, on your computer. Then they can be searched, selected, highlighted and cited.
  The PDF is not changed, and the reading can stop and continue later.
- **From the check to the text:** the line of a citation, or **Open in the editor**, opens the manuscript in TeXstudio or another editor at the right place.
- **Report of the check:** what to correct, with the place in the manuscript, and the cited works whose PDF you do not have yet. It can be copied or saved.
- The check warns when the key of a citation is not in your `.bib` file, and suggests the most similar one. Other names of an entry (`ids`) are understood.
- A **menu** at the top (<kbd>F10</kbd>) with the preferences, the copies, the guide and an About window.

### Changed

- Searches for very common words and for exact phrases are faster in large libraries, and the window opens sooner.

### Fixed

- The distance between the words was cut off in the filters, and a word between the years was in Portuguese in the English interface.

## 1.3.0 – 2026-12-24

### Added

- **Highlights:** select a passage, choose a color, and it stays painted on the page and listed in a tab of its own, with search, colors and notes. The PDF is not changed.
- Highlights and underlines made in Zotero appear in the same tab and can be searched, cited and sent to the basket.
- **Paraphrases** in the Check tab: your sentence beside the cited page, with the words in common marked and other pages suggested. You decide, and the application remembers.
- Printed page numbers are also worked out from the table of contents, when the pages do not show them.
- **Without page numbers** in the Library tab: numbers the remaining works one by one, by asking for the number of a single page. A citation copied as `p. ?` offers the same.
- An additional role in the reference data, such as an illustrator, set in Preferences.

### Changed

- The pencil beside the printed page can number the whole document, not only from that page on. Passages in the basket without a page are filled in.

### Fixed

- Search marks over notes embedded in a PDF made the text hard to read.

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
