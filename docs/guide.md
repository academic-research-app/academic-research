# Guide

**English** · [Português](guide.pt-BR.md) · [Back to the README](../README.md)

On the left there are five tabs: **Search**, **Highlights**, **Basket**, **Check** and **Library**. On the right, always the open document.
Drag the divider to change the widths; <kbd>F9</kbd> hides the left column.

The button with three lines, above the left column, opens the menu (<kbd>F10</kbd>): preferences, synonyms, copies of your work, shortcuts and this guide.

## Preferences

**Preferences…** in the menu, or <kbd>Ctrl</kbd>+<kbd>,</kbd>.

<img src="images/en/preferences.png" width="480" alt="Preferences window">

- **Bibliography (.bib):** the file of your current work. If you type a new name in an existing folder, an empty file is created.
- **Manuscript folder:** where the `.tex` files are. Leave it empty if they are next to the `.bib` file. Subfolders are included.
  To go from one manuscript to another, it is easier to use **Switch** in the [Check](#check) tab, which changes both fields.
- **Zotero data folder:** found automatically. Change it only if you use another one.
- **Citation command:** choose one or write your own, with `PAGE` and `KEY` in the right places.
- **Quotation marks:** <code>``…''</code> works in any document; the other two need the `csquotes` package.
- **Additional role:** for bibliographies that name someone besides author, editor and translator, such as an illustrator. Say the name of the role and how it is written
  (`Illustrated by`; other forms after semicolons). It becomes a field of the [reference data](#reference-data), is looked up in the PDF and goes to the `editor` field.
- **Text editor:** the one that opens the manuscript at the line of a citation. The first one found on your computer is used (TeXstudio, Texmaker, Kile, VS Code and others).
  For another, write its command with `FILE` and `LINE`, as in `myeditor +LINE FILE`.
- **Interface language:** English or Portuguese.

| Command | Result |
|---|---|
| `\autocite[PAGE]{KEY}` | follows the style of your document (biblatex) |
| `\footcite[PAGE]{KEY}` | footnote (biblatex) |
| `\citep[p.~PAGE]{KEY}` | natbib |

## Where the PDFs are

On the first screen, or in **Library → Folders and PDFs…**, choose one or more sources:

- **Zotero library:** all the works with a PDF, with their collections.
- **Folders:** all the PDFs inside, including subfolders. Hidden folders are ignored.
- **Single PDFs:** files chosen one by one.

You can also drag folders and PDFs from the file manager to the window. Nothing is copied, moved or changed.

<img src="images/en/sources.png" width="480" alt="Window with the folders and files in use">

Without Zotero, the title, the authors, the year, the DOI and other data come from the PDF itself or, when it does not help, from the name of the file.
A name like `Author - Title.pdf` is understood. When there is doubt, the field stays empty: complete it in [Reference data](#reference-data).

- You can move, rename or annotate a PDF inside your folders: the basket, the page numbers and the data you completed are kept.
- The same PDF in two places, or also in Zotero, comes in only once.
- If a disk is disconnected, its works stay in the search, but cannot be opened until it is back.

## Search

Type the words and press Enter.

- `sleep memory` finds pages with both ideas, including synonyms. Pages where they are close together come first.
- `"working memory"`, in quotation marks, finds the exact phrase. The hyphen makes no difference.

The blue labels below the search box show the synonyms in use. Click one to turn off those that get in the way.

**Filters** limits the search by author, Zotero collection or folder, year, distance between the words, works already cited in your manuscript or works
chosen by hand. **Works** shows how many pages each work has; click one to see only its passages.

The list shows the 300 best pages. The count above it includes all of them.

## Read

The document scrolls from one page to the next. Strong yellow marks the words of the search; light yellow, the passage found.

- **Select:** drag the mouse, also from one page to another. Two clicks take the word; three, the line; <kbd>Shift</kbd>+click extends.
- **Zoom:** <kbd>Ctrl</kbd>+wheel, or the button on the right. **Fit text** cuts the paper margins.
- **Contents** appears when the PDF has a table of contents.

### Scanned PDFs

Some PDFs are only images: you can read them, but not search or select. **Read … scanned PDFs…**, in the **Library** tab, recognizes their text with
[Tesseract](https://github.com/tesseract-ocr/tesseract), on your computer and without the network. Then they work like the others: search, selection, highlights and citations.

- It takes a few seconds for each page. You can keep using the application, stop at any time and continue another day.
- The PDF is not changed: the text is kept in the library of the application.
- The recognition makes mistakes, more so in old or faint prints. Always check the quotation against the page.
- Each language needs its package. For example, for Portuguese and French: `sudo apt install tesseract-ocr-por tesseract-ocr-fra`.
  If the language of a work was missing, the application says which package to install; then right-click the work in **Library** and choose **Recognize the text again…**

To read only one work, use **More → Recognize the text…**. Type `image only` in the filter to see which ones are still without text.

## Highlights

Select a passage and click a color in the small bar, or press <kbd>Ctrl</kbd>+<kbd>H</kbd> to repeat the last color. The passage is painted on the page and kept in the
**Highlights** tab. The PDF file is not changed.

![Highlights in three colors, with a note, and the passage painted on the page](images/en/highlights.png)

- **Find:** type any words of the passage, of your note, of the title or of the author. The colored circles filter by color; use them as you like, for example one color
  per subject or per chapter. **This work** shows only those of the open document.
- **Go to the page:** click a highlight in the list. The other way round, click a highlight on the page to choose it in the list, change its color or remove it.
- **Note:** write below the list. It is saved automatically, and a small balloon marks the page.
- **Use:** **Copy citation** and **+ Basket** work as in the search. **Export** gives all the highlights in view, with the citations and your notes.

The basket is for the passages that go into the text; the highlights are your reading. A highlight remains until you remove it.

Highlights and underlines made in Zotero appear in the same list, marked **Zotero**, and follow what you do there. They can be searched, copied and sent to the basket;
to change them, use Zotero.

### Themes

Write one or more themes below the list, separated by commas, as in `method, memory`. The menu above the list then shows only the highlights of a theme, from all the works,
or those still without one. The search also finds themes, and **Export** includes them.

To give the same theme to many highlights, search first, click any of them with the right button and choose **Theme for the … highlights of the list…**. Highlights from
Zotero may also have themes: they are kept in this application, and Zotero is not changed. The tags they already have there appear as themes too.

### What is already in your text

A highlight that you have already quoted in the manuscript shows **✓ In your text**, as do the passages of the basket. **Not in my text yet** hides them and leaves only what you have
not used. The original words are what counts: a translation or a paraphrase is not recognized.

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

If the page comes out as `?`, the printed number was not detected. **Say the number…**, in the message, opens the page and asks for it; then you can copy the citation again.

## Printed page

At the top of the reader there are two numbers: the **page of the file** and the **printed page**. The citation uses the printed one.
You can type in both fields to go straight to a page.

The number is read on the pages. When they do not show it, it is worked out from the table of contents, if several chapters agree.

If the printed number is wrong or missing, click the **pencil** and type the number you see on the page:

- **Apply to the whole document** counts all the other pages from this one. This is usually what you want.
- **Apply from here on** is for documents whose numbering changes midway.
- **It has no printed numbers** uses the page count of the file.

The correction is remembered, and also fills in the passages that were in the basket without a page.

To solve several at once, click **Without page numbers** in the [Library](#library) tab and then **Number them one by one**: each work opens on a page and asks for its number.

## Works in the `.bib` file

At the top right, a label shows the situation of the open work:

- **✓ key**: it is in your `.bib` file, and that is the key the citations use.
- **+ .bib**: it is not. Click to check the data of the work, complete what is missing and add it.
- **Check the edition**: the same work is there, but in another edition, year or translation. The page may not match.

The file changes only when you confirm. A copy is kept first, in `~/.local/share/academic-research/bib-backups/`. The entry goes to the end, and
nothing that already exists is touched. **Undo** restores the file, as long as you have not edited it since.

### Review of the file

**Review .bib…**, in the **Check** tab, or **Review the .bib file…** in the menu, goes through the whole file:

- **Mistake:** names separated by `;`, a year that is not a number, a wrong ISBN, a DOI written as an address, a sign that stops LaTeX;
- **Not in .bib** and **Repeated key:** what would come out wrong in the printed text;
- **Incomplete:** cited works without publisher, place, year or journal. If your library knows it, the answer is shown;
- **Repeated work:** two entries for the same edition;
- **Never cited:** only for your information. They are not printed.

Nothing is changed in the file. Double-click an item to open it in the editor at the right line; when you come back, the list is made again. What each type of work needs
depends on the style you use: take **Incomplete** as a reminder.

### Reference data

The form shows the fields of the work, and beside each one where it came from: **Zotero**, **you**, the **file name** or the **page of the PDF**. Click the page to see it.
What was missing is looked up in the title page, the copyright page and the cataloging record. The application prefers an empty field to a wrong one,
so a warning lists what is still missing.

![Form with the data of a work, the text of the entry and the page of the PDF](images/en/bibliography.png)

- **Names:** `Surname, Name`, separated by semicolons. If you type `Name Surname`, it is inverted for you.
- **More fields** shows editor, series, volume, ISBN, note and others.
- **Copy from…** appears when your `.bib` file has another volume of the same work.
- The text of the entry can also be edited directly. In that case, the text is what will be saved.

What you complete is kept in the application, not in Zotero, and is used again the next time. To complete a work without adding it to the `.bib` file, use
**More → Reference data…** in the **Library** tab.

## Basket

Keeps passages for the section you are writing. Use **+ Basket** or <kbd>Ctrl</kbd>+<kbd>D</kbd>. Drag to change the order, write a note, correct the page.
Everything is saved automatically.

![Basket with three passages, and the note of the selected one](images/en/basket.png)

**Export** gives you the passages with their citations, only the citations, the works missing from the `.bib` file or a summary with your notes.
You can copy the result or save it. The application refuses to write over the files of your manuscript.

## Check

**My manuscript** compares the quotations and the paraphrases of your text with the PDFs. **One quotation** finds out where a passage comes from.
Nothing is changed in your text.

![Check tab with a manuscript, and the differences found in one quotation](images/en/check.png)

### My manuscript

The box at the top shows the manuscript in use. **Switch** lists the last ones, and **Choose another folder…** opens the folder of any other paper or thesis.
The title, the chapters and the `.bib` file are read from the `.tex` files; the application asks only if it cannot find the `.bib` file, or if there is more than
one manuscript in the folder. The choice applies to the whole application: copied citations, additions to the `.bib` file and the filter of the works you cite.

The list shows all the direct quotations. To check only a part of them, choose a **chapter** (a section, in an article), a **cited work**, or both. The numbers in
parentheses are the quotations in each one. The button says how many will be compared; during the check, it becomes **Stop**.

| Status | What it means |
|---|---|
| **Matches** | The text is right, and so is the page, if the citation gives one |
| **Text matches** | The text is right; the PDF does not show the printed page number, so check the page yourself |
| **Different page** | The text is right, but on another page |
| **Other edition** | The text is right, but the PDF is not the edition in your `.bib` file |
| **Text differs** | Some words are different; they are marked below the list |
| **Not found** | The text is not in the PDF of the cited work |
| **Not in .bib** | The key is not in your `.bib` file: a typing mistake, or an entry still missing. The most similar key is suggested |
| **No PDF**, **Translated**, **Too short** | It could not be checked; click to see why |

Those that need attention come first. Click one to see the comparison and open the page of the PDF; <kbd>F3</kbd> goes to the next. To correct it, double-click it or
use **Open in the editor**: the `.tex` file opens at that line. Then come back to the application: the list is already up to date, and the quotations you changed go back to **To check**.

**Report…** gathers the results in view: what to correct, with the file and the line, and the cited works that are not in your library with a PDF. Copy it or save it
(Markdown), to print, to send to your adviser or to tick off as you go.

<img src="images/en/report.png" width="520" alt="Report with the citations to correct and where each one is">

It understands text in quotation marks, `\enquote` and the environments `quote`, `quotation` and `displayquote`, followed by the usual citation commands of
biblatex and natbib. Translated quotations are skipped when the citation says `our translation`, unless the note
includes `Original text: …`; then the original is compared.

Files are read in the order of the main document, through `\input`, `\include`, `\subfile` and `\import`. Folders called `build`, `out`, `tmp`, `temp`, `old`,
`backup`, `backups` or `archive`, and those that start with a dot or an underscore, are ignored. If the manuscript has several `.bib` files, all of them are read, and new
entries go to the first.

### Paraphrases

A citation that goes with your own words cannot be compared word by word. **Paraphrases** shows your sentence beside the cited page, with the words in common marked, and
lists other pages of the same work that use the same words. Click any of them to open it.

![A sentence of the manuscript beside the cited page, with the words in common marked](images/en/paraphrases.png)

| Status | What it means |
|---|---|
| **Page fits** | The cited page is among those with most words in common with your sentence |
| **Look again** | Other pages have more words in common |
| **Page not located**, **No page** | The page could not be opened; see the suggested ones |
| **Other language**, **No words in common** | The words cannot be compared: read the cited page |
| **Read by you** | You read the page and approved it |

These are only clues, because a good paraphrase changes the words. The decision is yours: read the page and click **I read it: the page supports my sentence**.
The application remembers it until you change the sentence or the page.

### Without quotation marks

**No quotes** looks for the opposite: sentences of yours with eight or more words in a row equal to a PDF of the library, but without quotation marks, usually left behind while
taking notes. Text in quotation marks, blocks, epigraphs and footnotes are left out. Click **Search**; it takes a few seconds.

| Status | What it means |
|---|---|
| **No quotes** | The paragraph cites the work, but the reader cannot tell that these words are not yours |
| **Not cited** | The paragraph cites another work, or none. The same words may come from an older source: look before correcting |
| **Accepted** | You said that it is fine: a common expression, the title of a law, a definition everyone uses |

![A sentence with the words of the cited article and no quotation marks, and the same words marked on the page](images/en/unquoted.png)

Correct the text in the editor and come back: the search is repeated by itself. It compares only with the PDFs of your library, on your computer. It does not find
translations or sentences with the words changed, and does not replace the similarity check of a university or journal. If a PDF of your own manuscript is in the library, it is left out.

### One quotation

Paste the text. The application shows which work and page it comes from, and what differs from the original. The button beside **Check** says where to look: in the whole
library, in the open work, in the works you cite or in works chosen by hand.

Not finding a passage does not prove that it is false: it may be another edition, another translation or a PDF that is only an image.

## Library

Lists the works. **Without page numbers** shows those whose citations would come out as `p. ?`. **More → Leave out of the search** ignores a work without touching Zotero or the PDF; **Works left out of the search** brings it back.

When something changes in Zotero or in your folders, the tab shows a dot (**Library •**). Click **Update**. You can keep searching during the update.

## Synonyms

The **Synonyms** button opens your dictionary. Each line is a group, separated by commas. The application starts with a short example: replace it with the terms
of your field. Inflections do not need to be listed.

## Data and backup

Everything is in `~/.local/share/academic-research`:

| File | Content |
|---|---|
| `library.sqlite3` | index of the PDFs, highlights, basket, approved paraphrases, corrected page numbers and completed reference data |
| `synonyms.txt` | your dictionary |
| `excluded.txt` | works left out of the search |
| `settings.json` | preferences, with the list of folders and files |
| `bib-backups/` | copies of the `.bib` file, made before each change |
| `academic-research.log` | errors |
| `backups/` | copies of your work |

### Copies of your work

The highlights, the notes, the basket, the corrected page numbers and the completed data cannot be read again from the PDFs. That is why the application copies them to a small
file whenever they change: the last 20 copies are kept, and one for each earlier month. They are in **Copies of my work…**, in the menu.

- **Bring back** adds what is missing. Nothing you have now is removed or replaced.
- **Save a copy elsewhere…** makes a file to keep on another disk. **Use another file…** brings it back, also on another computer.
- If the library file is ever damaged, the application puts it aside when it opens, starts a new one and brings back the last copy. Then click **Update** to read the PDFs again.

For a complete backup, close the application and copy the whole folder. To start again from scratch, delete it: Zotero, the PDFs and the manuscript are not affected.
The variable `ACADEMIC_RESEARCH_HOME` selects another folder, which is useful to keep separate projects.

<kbd>F1</kbd> shows all the keyboard shortcuts.
