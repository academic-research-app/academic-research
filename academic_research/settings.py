"""Where the application keeps its data, and the choices made in Preferences.

Nothing is written next to the program: everything lives in one folder of the user
(~/.local/share/academic-research, or the folder in the variable ACADEMIC_RESEARCH_HOME).
"""
import json
import os
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
ICON = HERE/'icons/academic-research.svg'
DATA = Path(os.environ.get('ACADEMIC_RESEARCH_HOME')
            or Path(os.environ.get('XDG_DATA_HOME') or Path.home()/'.local/share')/'academic-research')
FILE = DATA/'settings.json'

# PAGE and KEY are replaced in each citation. With biblatex, a bare number gets "p." or "pp." from the package itself.
CITATIONS = (r'\autocite[PAGE]{KEY}', r'\parencite[PAGE]{KEY}', r'\footcite[PAGE]{KEY}', r'\textcite[PAGE]{KEY}',
             r'\cite[p.~PAGE]{KEY}', r'\citep[p.~PAGE]{KEY}', r'\footcite[p.~PAGE]{KEY}')
# folders and files: PDFs outside Zotero, one path per line. use_zotero: 'yes', 'no' or, until the user chooses, ''.
# contributor: name of one more role in the reference data (Illustrator…); contributor_as: how it is written in the .bib file (Illustrated by),
# and after semicolons other ways it may be printed in the document.
# editor: command of the text editor, with FILE and LINE. Empty means the first known one found on this computer.
DEFAULTS = {'language': '', 'use_zotero': '', 'zotero': '', 'folders': '', 'files': '', 'bib': '', 'manuscript': '', 'citation': CITATIONS[0], 'quotes': 'tex',
            'contributor': '', 'contributor_as': '', 'editor': ''}


def load():
    try:
        saved = json.loads(FILE.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        saved = {}
    return {k: saved[k] if isinstance(saved, dict) and isinstance(saved.get(k), str) else v for k, v in DEFAULTS.items()}


values = load()


def get(name):
    return values[name] or DEFAULTS[name]


def contributor():
    """(name of the role, [ways of writing it]) of the additional contributor, or ('', [])."""
    name, forms = values['contributor'].strip(), [f.strip() for f in values['contributor_as'].split(';') if f.strip()]
    return (name, forms or [name]) if name else ('', [])


def save(**changes):
    values.update(changes)
    DATA.mkdir(parents=True, exist_ok=True)
    new = FILE.with_name(FILE.name+'.new')
    new.write_text(json.dumps(values, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    new.replace(FILE)


def detected_zotero_folder(home=None):
    """The data folder set in Zotero itself, or its usual place."""
    home = Path(home or Path.home())
    for prefs in sorted(home.glob('.zotero/zotero/*/prefs.js')):
        try:
            text = prefs.read_text(encoding='utf-8', errors='replace')
        except OSError:
            continue
        custom = re.search(r'user_pref\("extensions\.zotero\.useDataDir", true\)', text)
        folder = re.search(r'user_pref\("extensions\.zotero\.dataDir", ("(?:[^"\\]|\\.)*")\)', text)
        if custom and folder:
            path = Path(json.loads(folder[1]))
            if (path/'zotero.sqlite').exists():
                return path
    return home/'Zotero'


def short(path):
    """The path as the user writes it, with ~ for the home folder."""
    path, home = Path(path), Path.home()
    return f'~/{path.relative_to(home)}' if path.is_relative_to(home) and path != home else str(path)


def zotero_folder():
    return Path(values['zotero']).expanduser() if values['zotero'] else detected_zotero_folder()


def bib_file():
    """The chosen .bib file. Until one is chosen, a path that does not exist."""
    return Path(values['bib']).expanduser() if values['bib'] else DATA/'references.bib'


def manuscript_folder():
    """The chosen folder, or None: then the folder of the .bib file is used."""
    return Path(values['manuscript']).expanduser() if values['manuscript'] else None
