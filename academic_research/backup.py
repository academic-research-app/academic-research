"""Copies of what cannot be read again from the PDFs: highlights, notes, basket, page numbers and completed data.

The library database is large because of the text of the PDFs, which can always be read again. What the user made is small:
it goes to a plain JSON file, in the folder “backups”, whenever it changes. Works are identified by their keys, and not by the
numbers of the database, so a copy is also good for a new library or for another computer."""
import json
import re
import sqlite3
from datetime import datetime
from pathlib import Path

from . import __version__, core as N
from . import highlights as H
from . import words as P
from . import zotero as O
from .i18n import tr

FORMATO = 1
RECENTES, MESES = 20, 12                              # copies kept: the latest ones, and the last one of each earlier month
NOME = re.compile(r'\d{4}-\d\d-\d\d_\d\d-\d\d-\d\d(?:-\d+)?\.json')
DO_ITEM = ('pdf_pag', 'impressa', 'trecho', 'anotacao')
DO_GRIFO = ('pdf_pag', 'pdf_fim', 'caixas', 'texto', 'cor', 'anotacao', 'tipo', 'criado')


def pasta(banco=None):
    return Path(banco or N.BANCO).parent/'backups'


def _ler(arquivo):
    try:
        return arquivo.read_text(encoding='utf-8')
    except OSError:
        return ''


def reunir(banco=None):
    """Everything the user made, with the key of each work."""
    with N.conectar(banco or N.BANCO) as c:
        c.execute('BEGIN')                            # everything from the same moment
        obras = {r['id']: dict(r) for r in c.execute('SELECT * FROM obras')}
        chaves = {**{r['id']: r['chave'] for r in c.execute('SELECT * FROM retiradas')}, **{i: o['chave'] for i, o in obras.items()}}
        fichas = {**{r['chave']: r['ficha'] for r in c.execute('SELECT * FROM retiradas')}, **{o['chave']: o['ficha'] for o in obras.values()}}

        def com_obra(r, campos):
            obra = obras.get(r['obra_id']) or json.loads(r['obra'] or '{}')
            return {'work': chaves.get(r['obra_id']) or obra.get('chave'), **{k: r[k] for k in campos}, 'data': obra}
        cesta = [com_obra(r, DO_ITEM) for r in c.execute('SELECT * FROM cesta ORDER BY ordem,id')]
        grifos = [{**com_obra(r, DO_GRIFO), **({'themes': json.loads(r['temas'])} if r['temas'] else {})}
                  for r in c.execute('SELECT * FROM grifos WHERE zotero IS NULL ORDER BY id')]
        do_zotero = {r['zotero']: json.loads(r['temas']) for r in c.execute('SELECT * FROM temas_zotero ORDER BY zotero')}
        faixas = [{'work': chaves[r['obra_id']], 'ranges': [r['inicio'], r['fim'], r['deslocamento']]}
                  for r in c.execute('SELECT * FROM faixas ORDER BY obra_id,inicio') if r['obra_id'] in chaves]
        lidas = [[r['marca'], r['quando']] for r in c.execute('SELECT * FROM lidas ORDER BY marca')]
    # The data of each work is written once, however many passages it has.
    dados = {i['work']: i.pop('data') for i in cesta+grifos}
    return {'basket': cesta, 'highlights': grifos, 'pages': faixas, 'read': lidas, 'zotero_themes': do_zotero, 'completed': {k: json.loads(f) for k, f in sorted(fichas.items()) if f},
            'works': {k: {c: v for c, v in o.items() if v not in (None, '')} for k, o in sorted(dados.items(), key=lambda x: str(x[0]))},
            'synonyms': _ler(P.SINONIMOS), 'left_out': _ler(O.EXCLUIDAS)}


def _conteudo(d):
    """What decides whether two copies are the same. The data of the works also change by themselves, when the PDFs are read again."""
    return {k: v for k, v in d.items() if k not in ('format', 'version', 'saved', 'works')}


def quantos(d):
    """How much there is in a copy. Synonyms and works left out do not count: they exist from the start."""
    return {'grifos': len(d['highlights']), 'cesta': len(d['basket']), 'paginas': len({f['work'] for f in d['pages']}),
            'fichas': len(d['completed']), 'lidas': len(d['read']), 'temas': len(d.get('zotero_themes', ()))}      # copies before 1.5 have no themes


def _completa(d):
    """Goes through everything that will be used. A copy cut or changed by hand is refused before it touches the database."""
    quantos(d)
    for lista, campos in ((d['basket'], DO_ITEM), (d['highlights'], DO_GRIFO)):
        for i in lista:
            [i[k] for k in ('work', *campos)]
    for f in d['pages']:
        f['work'], f['ranges'][2]
    for r in d['read']:
        r[0], r[1]
    for obra in (*d['works'].values(), *d['completed'].values()):
        obra.items()
    for temas in (*d.get('zotero_themes', {}).values(), *(g.get('themes', []) for g in d['highlights'])):
        ', '.join(temas)


def abrir(arquivo):
    """The content of a copy, or an explanation of why it cannot be used."""
    try:
        d = json.loads(Path(arquivo).read_text(encoding='utf-8'))
        if d['format'] > FORMATO:
            raise ValueError(tr('This copy was made by a newer version of the application. Update it first.'))
        _completa(d)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError, AttributeError, IndexError):
        raise ValueError(tr('This file is not a copy made by Academic Research, or it is damaged.')) from None
    return d


def copias(banco=None):
    """The automatic copies, from the newest to the oldest."""
    p = pasta(banco)
    return sorted((a for a in p.iterdir() if NOME.fullmatch(a.name)), reverse=True) if p.is_dir() else []


def gravar(arquivo, d):
    arquivo = Path(arquivo)
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    novo = arquivo.with_name(arquivo.name+'.new')
    novo.write_text(json.dumps({'format': FORMATO, 'version': __version__, 'saved': datetime.now().isoformat(' ', 'seconds'), **d}, ensure_ascii=False, indent=1)+'\n', encoding='utf-8')
    novo.replace(arquivo)
    return arquivo


def guardar(banco=None):
    """Makes a copy if something changed since the last one. Returns the file, or None.

    An empty library never makes a copy: it would take the place of a good one after an accident."""
    d = reunir(banco)
    if not any(quantos(d).values()):
        return None
    for anterior in copias(banco)[:1]:
        try:
            if _conteudo(abrir(anterior)) == _conteudo(json.loads(json.dumps(d))):
                return None
        except ValueError:                             # the last copy is damaged: this one replaces it
            break
    base = datetime.now().strftime('%Y-%m-%d_%H-%M-%S')
    arquivo, n = pasta(banco)/f'{base}.json', 2
    while arquivo.exists():
        arquivo, n = pasta(banco)/f'{base}-{n}.json', n+1
    gravar(arquivo, d)
    limpar(banco)
    return arquivo


def limpar(banco=None):
    """Keeps the latest copies and, of the older ones, the last of each month."""
    antigas, meses = copias(banco)[RECENTES:], {}
    for a in antigas:
        meses.setdefault(a.name[:7], a)
    ficam = set(list(meses.values())[:MESES])
    for a in antigas:
        if a not in ficam:
            a.unlink()


def restaurar(d, banco=None):
    """Brings back what is in the copy and is missing here. Nothing that exists now is removed or replaced. Returns how many of each."""
    banco = banco or N.BANCO
    voltaram = dict.fromkeys(('grifos', 'cesta', 'paginas', 'fichas', 'lidas', 'temas'), 0)
    with N.conectar(banco) as c:
        c.execute('BEGIN IMMEDIATE')
        nova = not c.execute('SELECT EXISTS(SELECT 1 FROM obras) OR EXISTS(SELECT 1 FROM cesta) OR EXISTS(SELECT 1 FROM grifos)').fetchone()[0]
        obras = {r['chave']: dict(r) for r in c.execute('SELECT * FROM obras')}
        ids = {**{r['chave']: r['id'] for r in c.execute('SELECT * FROM retiradas')}, **{k: o['id'] for k, o in obras.items()}}

        def dono(chave):
            """The number of the work here. A work that is not in the library yet receives one, and finds its things when it arrives."""
            if chave not in ids:
                ids[chave] = N.proximo_id(c)
                c.execute('INSERT INTO retiradas VALUES(?,?,NULL)', (chave, ids[chave]))
            return ids[chave]

        def copia_da_obra(chave):
            obra = obras.get(chave) or d['works'].get(chave) or {}
            return json.dumps({'titulo': '', 'autor': '', 'ano': '', **obra, 'id': dono(chave), 'chave': chave}, ensure_ascii=False)
        for chave, ficha in d['completed'].items():
            oid = dono(chave)
            tabela = 'obras' if chave in obras else 'retiradas'
            atual = c.execute(f'SELECT ficha FROM {tabela} WHERE id=?', (oid,)).fetchone()[0]
            junta = {**ficha, **json.loads(atual or '{}')}
            if junta != json.loads(atual or '{}'):
                novas = {'ficha': json.dumps(junta, ensure_ascii=False)}
                if chave in obras:
                    novas.update(N.visiveis({'chave': chave, 'ficha': novas['ficha']}))
                    obras[chave].update(novas)
                c.execute(f'UPDATE {tabela} SET '+','.join(k+'=?' for k in novas)+' WHERE id=?', [*novas.values(), oid])
                voltaram['fichas'] += 1
        com_faixas = {r[0] for r in c.execute('SELECT DISTINCT obra_id FROM faixas')}
        for f in d['pages']:
            oid = dono(f['work'])
            if oid not in com_faixas:                  # numbering corrected here is newer than the copy
                c.execute('INSERT INTO faixas(obra_id,inicio,fim,deslocamento) VALUES(?,?,?,?)', (oid, *f['ranges']))
        voltaram['paginas'] = len({f['work'] for f in d['pages']}-{k for k, i in ids.items() if i in com_faixas})
        ja = {(r['obra_id'], r['pdf_pag'], N.normalizar(r['trecho'])) for r in c.execute('SELECT * FROM cesta')}
        for i in d['basket']:
            marca = dono(i['work']), i['pdf_pag'], N.normalizar(i['trecho'])
            if marca not in ja:
                ja.add(marca)
                c.execute('INSERT INTO cesta(obra_id,pdf_pag,impressa,trecho,anotacao,obra,ordem) VALUES(?,?,?,?,?,?,(SELECT COALESCE(MAX(ordem),0)+1 FROM cesta))',
                          (marca[0], *(i[k] for k in DO_ITEM), copia_da_obra(i['work'])))
                voltaram['cesta'] += 1
        lugar = lambda oid, g: (oid, g['pdf_pag'], N.normalizar(g['texto']), json.dumps(H.primeira_caixa(g['caixas'])))
        ja = {lugar(r['obra_id'], r): r['id'] for r in c.execute('SELECT * FROM grifos WHERE zotero IS NULL')}
        for g in d['highlights']:
            marca = lugar(dono(g['work']), g)
            if marca not in ja:
                ja[marca] = c.execute('INSERT INTO grifos(obra_id,'+','.join(DO_GRIFO)+',obra) VALUES('+','.join('?'*(len(DO_GRIFO)+2))+')',
                                      (marca[0], *(g[k] for k in DO_GRIFO), copia_da_obra(g['work']))).lastrowid
                voltaram['grifos'] += 1
            if g.get('themes'):
                c.execute("UPDATE grifos SET temas=? WHERE id=? AND COALESCE(temas,'')=''", (json.dumps(g['themes'], ensure_ascii=False), ja[marca]))
        for chave, temas in d.get('zotero_themes', {}).items():
            voltaram['temas'] += c.execute('INSERT OR IGNORE INTO temas_zotero VALUES(?,?)', (chave, json.dumps(temas, ensure_ascii=False))).rowcount
        for marca, quando in d['read']:
            voltaram['lidas'] += c.execute('INSERT OR IGNORE INTO lidas VALUES(?,?)', (marca, quando)).rowcount
    if nova:                                           # in a library in use, these two lists may have been changed on purpose
        for arquivo, texto in ((P.SINONIMOS, d.get('synonyms')), (O.EXCLUIDAS, d.get('left_out'))):
            if texto:
                arquivo.parent.mkdir(parents=True, exist_ok=True)
                arquivo.write_text(texto, encoding='utf-8')
    return voltaram


def danificado(banco=None):
    """The database exists and cannot be used. A busy or unavailable file is not a damaged one."""
    banco = Path(banco or N.BANCO)
    if not banco.exists():
        return False
    try:
        with N.conectar(banco) as c:
            if _marca(banco).exists() and c.execute('PRAGMA quick_check').fetchone()[0] != 'ok':       # slow in a large library: only after a failure
                return True
            c.execute('SELECT count(*) FROM sqlite_master').fetchone()
            for tabela in ('obras', 'cesta', 'grifos', 'faixas'):
                if c.execute('SELECT 1 FROM sqlite_master WHERE name=?', (tabela,)).fetchone():
                    c.execute(f'SELECT * FROM {tabela}').fetchall()
    except sqlite3.OperationalError:
        return False
    except sqlite3.DatabaseError:
        return True
    _marca(banco).unlink(missing_ok=True)
    return False


def _marca(banco):
    return Path(banco).with_name('check-library')


def parece_dano(mensagem):
    """The messages of SQLite about a damaged file."""
    return any(x in mensagem for x in ('disk image is malformed', 'file is not a database'))


def marcar_dano(banco=None):
    """A failure while in use: the whole file is examined the next time the application opens."""
    _marca(banco or N.BANCO).touch()


def _aproveitar(velho, banco):
    """Hours of reading of scanned PDFs, if that part of the damaged file can still be read. They are too large for the copies."""
    lidas = []
    try:
        with N.conectar(velho) as c:
            for r in c.execute('SELECT chave,pdf_pag,tamanho,linhas FROM reconhecidas'):
                json.loads(r['linhas'])
                lidas.append(tuple(r))
    except (sqlite3.Error, ValueError, TypeError):
        pass                                           # what came before the damage is good
    with N.conectar(banco) as c:
        c.executemany('INSERT OR IGNORE INTO reconhecidas VALUES(?,?,?,?)', lidas)


def recomecar(banco=None):
    """Puts the damaged database aside, starts a new one and brings back the last good copy. Returns what came back, or None without copies."""
    banco = Path(banco or N.BANCO)
    marca = datetime.now().strftime('%Y-%m-%d_%H-%M-%S')
    for final in ('', '-wal', '-shm'):
        velho = Path(str(banco)+final)
        if velho.exists():
            velho.replace(banco.with_name(f'{banco.stem}-damaged-{marca}{banco.suffix}{final}'))
    _marca(banco).unlink(missing_ok=True)
    N.iniciar(banco)
    _aproveitar(banco.with_name(f'{banco.stem}-damaged-{marca}{banco.suffix}'), banco)
    for a in copias(banco):
        try:
            return restaurar(abrir(a), banco)
        except (ValueError, LookupError, TypeError, sqlite3.Error):      # the application must open anyway
            continue
    return None
