"""Opens the manuscript in the text editor of the user, at the line of a citation. The application never writes in the .tex files."""
import shlex
import shutil
import subprocess
from pathlib import Path

from . import settings as S
from .i18n import tr

# Name, program and arguments. An editor that is already open receives the file in the same window.
EDITORES = (('TeXstudio', 'texstudio', '--line LINE FILE'), ('Texmaker', 'texmaker', '-line LINE FILE'), ('Kile', 'kile', '--line LINE FILE'),
            ('VS Code', 'code', '--goto FILE:LINE'), ('VSCodium', 'codium', '--goto FILE:LINE'), ('Kate', 'kate', '--line LINE FILE'),
            ('gedit', 'gedit', '+LINE FILE'), ('GNOME Text Editor', 'gnome-text-editor', 'FILE'))


def encontrado():
    """(name, command) of the first known editor of this computer, or None."""
    return next(((nome, f'{programa} {args}') for nome, programa, args in EDITORES if shutil.which(programa)), None)


def escolhido():
    """(name, command) in use: the one written in Preferences or the one found."""
    comando = S.values['editor'].strip()
    if not comando:
        return encontrado()
    programa = Path(shlex.split(comando)[0]).name
    return next((nome for nome, p, _ in EDITORES if p == programa), programa), comando


def validar(comando):
    """The command as it will be saved. Only the name of a known editor is enough."""
    comando = comando.strip()
    try:
        partes = shlex.split(comando)
    except ValueError:
        raise ValueError(tr('The command of the text editor was not understood.')) from None
    if len(partes) == 1:
        return comando+' '+next((args for nome, p, args in EDITORES if p == Path(partes[0]).name), 'FILE')
    if partes and not any('FILE' in p for p in partes):
        raise ValueError(tr('Opens the manuscript at the line of a citation. In another editor, write its command with FILE and LINE, as in: myeditor +LINE FILE'))
    return comando


def argumentos(comando, arquivo, linha):
    """Each part is replaced after splitting: a path with spaces or quotation marks stays whole."""
    programa, *resto = shlex.split(comando)
    return [programa, *(p.replace('LINE', str(linha)).replace('FILE', str(arquivo)) for p in resto)]


def abrir(arquivo, linha):
    """Opens the file and returns the name of the editor."""
    if not Path(arquivo).is_file():
        raise ValueError(tr('The file is no longer in its place: {path}').format(path=S.short(arquivo)))
    editor = escolhido()
    if not editor:
        raise ValueError(tr('No text editor was found. Choose one in Preferences.'))
    try:
        subprocess.Popen(argumentos(editor[1], arquivo, linha), cwd=Path(arquivo).parent, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError:
        raise ValueError(tr('The editor could not be opened. Check it in Preferences.')) from None
    return editor[0]
