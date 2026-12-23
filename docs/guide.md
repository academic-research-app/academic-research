# Guide

**English** · [Português](guide.pt-BR.md) · [Back to the README](../README.md)

On the left there are four tabs: **Search**, **Basket**, **Check** and **Library**. On the right, always the open document.
Drag the divider to change the widths; <kbd>F9</kbd> hides the left column.

## Preferences

The button with the sliders, or <kbd>Ctrl</kbd>+<kbd>,</kbd>.

<img src="images/en/preferences.png" width="480" alt="Preferences window">

- **Bibliography (.bib):** the file of your current work. If you type a new name in an existing folder, an empty file is created.
- **Manuscript folder:** where the `.tex` files are. Leave it empty if they are next to the `.bib` file. Subfolders are included.
- **Zotero data folder:** found automatically. Change it only if you use another one.
- **Citation command:** choose one or write your own, with `PAGE` and `KEY` in the right places.
- **Quotation marks:** <code>``…''</code> works in any document; the other two need the `csquotes` package.
- **Interface language:** English or Portuguese.

| Command | Result |
|---|---|
| `\autocite[PAGE]{KEY}` | follows the style of your document (biblatex) |
| `\footcite[PAGE]{KEY}` | footnote (biblatex) |
| `\citep[p.~PAGE]{KEY}` | natbib |

## Search

Type the words and press Enter.

- `sleep memory` finds pages with both ideas, including synonyms. Pages where they are close together come first.
- `"working memory"`, in quotation marks, finds the exact phrase. The hyphen makes no difference.

The blue labels below the search box show the synonyms in use. Click one to turn off those that get in the way.

**Filters** limits the search by author, Zotero collection, year, distance between the words, works already cited in your manuscript or works
chosen by hand. **Works** shows how many pages each work has; click one to see only its passages.

The list shows the 300 best pages. The count above it includes all of them.

## Read

The document scrolls from one page to the next. Strong yellow marks the words of the search; light yellow, the passage found.

- **Select:** drag the mouse, also from one page to another. Two clicks take the word; three, the line; <kbd>Shift</kbd>+click extends.
- **Zoom:** <kbd>Ctrl</kbd>+wheel, or the button on the right. **Fit text** cuts the paper margins.
- **Contents** appears when the PDF has a table of contents.

Some PDFs are only images: you can read them, but not search or select. In the **Library** tab, type `image only` in the filter to see which.

## Copy

When you release the mouse, a small bar shows the options. With the keyboard:

| Shortcut | What it copies |
|---|---|
| <kbd>Ctrl</kbd>+<kbd>C</kbd> | Only the text, ready for LaTeX |
| <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>C</kbd> | Quotation with the citation |
| <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>C</kbd> | Block quotation |
| <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>Shift</kbd>+<kbd>C</kbd> | Plain text, without LaTeX |

A selection across two pages is cited as `80--81`. No ellipses are added at the ends; to mark a cut, use the option for `[\ldots]`
in the menu of the right button.

If the page comes out as `?`, the printed number was not detected: fix it before using the quotation.

## Printed page

At the top of the reader there are two numbers: the **page of the file** and the **printed page**. The citation uses the printed one.
You can type in both fields to go straight to a page.

If the printed number is wrong or missing, click the **pencil**, type the number you see on the page and confirm. The correction applies from there on,
in that document, and is remembered.

## Works in the `.bib` file

At the top right, a label shows the situation of the open work:

- **✓ key**: it is in your `.bib` file, and that is the key the citations use.
- **+ .bib**: it is not. Click to see the entry, correct whatever you like and add it.
- **Check the edition**: the same work is there, but in another edition, year or translation. The page may not match.

The file changes only when you confirm. A copy is kept first, in `~/.local/share/academic-research/bib-backups/`. The entry goes to the end, and
nothing that already exists is touched. **Undo** restores the file, as long as you have not edited it since.

<img src="images/en/bibliography.png" width="480" alt="Review of an entry before it is added to the .bib file">

## Basket

Keeps passages for the section you are writing. Use **+ Basket** or <kbd>Ctrl</kbd>+<kbd>D</kbd>. Drag to change the order, write a note, correct the page.
Everything is saved automatically.

![Basket with three passages, and the note of the selected one](images/en/basket.png)

**Export** gives you the passages with their citations, only the citations, the works missing from the `.bib` file or a summary with your notes.
You can copy the result or save it. The application refuses to write over the files of your manuscript.

## Check

- **One quotation:** paste the text. The application shows which work and page it comes from, and what differs from the original.
- **The whole manuscript:** **Check every quotation in my manuscript** compares each direct quotation of your `.tex` files with the PDFs. Those that need attention come first.

It understands text in quotation marks, `\enquote` and the environments `quote`, `quotation` and `displayquote`, followed by the usual citation commands of
biblatex and natbib. Paraphrases are not checked. Translated quotations are skipped when the citation says `our translation`, unless the note
includes `Original text: …`; then the original is compared.

Not finding a passage does not prove that it is false: it may be another edition, another translation or a PDF that is only an image. Nothing is changed in your text.

## Library

Lists the works. **More → Leave out of the search** ignores a work without touching Zotero; **Works left out of the search** brings it back.

When something changes in Zotero, the tab shows a dot (**Library •**). Click **Update from Zotero**. You can keep searching during the update.

## Synonyms

The **Synonyms** button opens your dictionary. Each line is a group, separated by commas. The application starts with a short example: replace it with the terms
of your field. Inflections do not need to be listed.

## Data and backup

Everything is in `~/.local/share/academic-research`:

| File | Content |
|---|---|
| `library.sqlite3` | index of the PDFs, basket and corrected page numbers |
| `synonyms.txt` | your dictionary |
| `excluded.txt` | works left out of the search |
| `settings.json` | preferences |
| `bib-backups/` | copies of the `.bib` file, made before each change |
| `academic-research.log` | errors |

For a backup, close the application and copy this folder. To start again from scratch, delete it: Zotero, the PDFs and the manuscript are not affected.
The variable `ACADEMIC_RESEARCH_HOME` selects another folder, which is useful to keep separate projects.

<kbd>F1</kbd> shows all the keyboard shortcuts.
