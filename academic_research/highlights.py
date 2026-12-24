"""Highlights: passages marked while reading, with a colour and a note. They live in the database of the application: no PDF is changed.

Those made in Zotero are copied here at each update, read only: Zotero stays the place to change them."""
import colorsys
import json
import re
import sqlite3
import subprocess

from . import core as N
from . import words as P
from .i18n import tr

# The same colours as Zotero, in the same order.
CORES = {'#ffd400': tr('Yellow'), '#ff6666': tr('Red'), '#5fb236': tr('Green'), '#2ea8e5': tr('Blue'), '#a28ae5': tr('Purple'),
         '#e56eee': tr('Magenta'), '#f19837': tr('Orange'), '#aaaaaa': tr('Gray')}
PADRAO = '#ffd400'


def _hls(cor):
    return colorsys.rgb_to_hls(*(int(cor[i:i+2], 16)/255 for i in (1, 3, 5)))


def cor_proxima(cor):
    """The colour of the palette closest to this one: highlights made in other programs may have any colour."""
    cor = (cor or '').lower()
    if cor in CORES:
        return cor
    if not re.fullmatch('#[0-9a-f]{6}', cor):
        return PADRAO
    h, _, s = _hls(cor)
    if s < .15:
        return '#aaaaaa'
    return min((c for c in CORES if c != '#aaaaaa'), key=lambda c: min(abs(_hls(c)[0]-h), 1-abs(_hls(c)[0]-h)))


# ---------- database ----------
TABELA = '''CREATE TABLE IF NOT EXISTS grifos(id INTEGER PRIMARY KEY, obra_id INTEGER, pdf_pag INTEGER, pdf_fim INTEGER,
  caixas TEXT, texto TEXT, cor TEXT, anotacao TEXT DEFAULT '', tipo TEXT DEFAULT '', criado TEXT, zotero TEXT UNIQUE, bruto TEXT, obra TEXT);
CREATE INDEX IF NOT EXISTS ix_grifos_obra ON grifos(obra_id);
CREATE TABLE IF NOT EXISTS temas_zotero(zotero TEXT PRIMARY KEY, temas TEXT);'''


def preparar(c):
    """The themes of the user are in “temas”; the tags given in Zotero, in “etiquetas”. The themes of a highlight from Zotero have their
    own table: they wait there if it has not arrived yet, or if it goes away and comes back."""
    c.executescript(TABELA)
    colunas = {r[1] for r in c.execute('PRAGMA table_info(grifos)')}
    for coluna in ('temas', 'etiquetas'):
        if coluna not in colunas:
            c.execute(f"ALTER TABLE grifos ADD COLUMN {coluna} TEXT DEFAULT ''")


def listar(banco=None, obra_id=None):
    """The highlights as passages (work, page, text), in reading order within each work."""
    with N.conectar(banco or N.BANCO) as c:
        linhas = [dict(r) for r in c.execute('SELECT * FROM grifos'+(' WHERE obra_id=?' if obra_id is not None else ''), (obra_id,) if obra_id is not None else ())]
        obras = {r['id']: dict(r) for r in c.execute('SELECT * FROM obras WHERE id IN (SELECT obra_id FROM grifos)')}
        do_zotero = dict(map(tuple, c.execute('SELECT zotero,temas FROM temas_zotero')))
    numeros, saida = {}, []
    for g in linhas:
        obra = obras.get(g['obra_id']) or json.loads(g['obra'])
        if obra['id'] not in numeros:
            numeros[obra['id']] = N.numeracao(obra, banco or N.BANCO)
        # “grifo” and not “id”: in the other lists, “id” is the passage of the basket.
        p = {'grifo': g['id'], 'obra': obra, 'pdf_pag': g['pdf_pag'], 'pdf_fim': g['pdf_fim'], 'trecho': g['texto'], 'cor': g['cor'], 'anotacao': g['anotacao'] or '',
             'tipo': g['tipo'] or '', 'criado': g['criado'] or '', 'zotero': bool(g['zotero']), 'caixas': {int(k): v for k, v in json.loads(g['caixas']).items()}}
        p['impressa'] = impressa(p, numeros[obra['id']])
        p['temas'] = json.loads((do_zotero.get(g['zotero']) if g['zotero'] else g['temas']) or '[]')
        p['etiquetas'] = [t for t in json.loads(g['etiquetas'] or '[]') if t.casefold() not in {x.casefold() for x in p['temas']}]
        saida.append(p)
    return sorted(saida, key=lambda p: (N.normalizar(p['obra'].get('titulo') or ''), p['obra']['id'], p['pdf_pag'], topo(p)))


def topo(p):
    """Height of the first line in its page (0 = top)."""
    return min((c[1] for c in p['caixas'].get(p['pdf_pag'], ())), default=0)


def impressa(p, numero):
    a, b = numero(p['pdf_pag']), numero(p['pdf_fim'])
    return a if a == b else f'{a}-{b}' if a and b else ''


def guardar(passagem, caixas, cor=PADRAO, banco=None):
    """Keeps a highlight and returns its number. Marking the same words again only changes the colour."""
    obra, texto = passagem['obra'], passagem['trecho'].strip()
    paginas = sorted(caixas)
    if not texto or not paginas:
        raise ValueError(tr('Select some text first.'))
    with N.conectar(banco or N.BANCO) as c:
        for r in c.execute('SELECT id,texto,caixas FROM grifos WHERE obra_id=? AND pdf_pag=? AND zotero IS NULL', (obra['id'], paginas[0])):
            if N.normalizar(r['texto']) == N.normalizar(texto) and _mesmo_lugar(json.loads(r['caixas']), caixas):
                c.execute('UPDATE grifos SET cor=? WHERE id=?', (cor, r['id']))
                return r['id']
        return c.execute("INSERT INTO grifos(obra_id,pdf_pag,pdf_fim,caixas,texto,cor,criado,obra) VALUES(?,?,?,?,?,?,datetime('now','localtime'),?)",
                         (obra['id'], paginas[0], paginas[-1], _json(caixas), texto, cor, json.dumps(obra, ensure_ascii=False))).lastrowid


def _json(caixas):
    return json.dumps({str(p): [[round(x, 5) for x in c] for c in cs] for p, cs in caixas.items()})


def primeira_caixa(caixas):
    """Where a highlight starts, rounded: tells apart the same words in two places of a page."""
    caixas = json.loads(caixas or '{}')
    return [round(x, 2) for x in caixas[min(caixas, key=int)][0]] if caixas else []


def _mesmo_lugar(antes, agora):
    """The same words may appear twice in a page."""
    a, b = antes[min(antes, key=int)][0], agora[min(agora)][0]
    return abs(a[0]-b[0]) < .01 and abs(a[1]-b[1]) < .01


def editar(ident, campo, valor, banco=None):
    if campo not in ('cor', 'anotacao'):
        raise ValueError(campo)
    with N.conectar(banco or N.BANCO) as c:
        c.execute(f'UPDATE grifos SET {campo}=? WHERE id=? AND zotero IS NULL', (valor, ident))


# ---------- themes ----------
def temas_de(p):
    """All the themes of a highlight: those written here and the tags it has in Zotero."""
    return [*p.get('temas', ()), *p.get('etiquetas', ())]


def temas_digitados(texto, conhecidos=()):
    """“free will, Ethics” in a list, without repetitions. A theme already in use keeps the way it was written the first time."""
    escrita, saida = {t.casefold(): t for t in reversed(list(conhecidos))}, {}
    for t in re.split(r'[,;\n]', texto):
        t = ' '.join(t.split()).lstrip('#').strip()
        if t:
            saida.setdefault(t.casefold(), escrita.get(t.casefold(), t))
    return list(saida.values())


def definir_temas(ident, temas, banco=None):
    """Zotero highlights may also have themes: they are kept here, and nothing is written in Zotero."""
    valor = json.dumps(temas, ensure_ascii=False) if temas else ''
    with N.conectar(banco or N.BANCO) as c:
        r = c.execute('SELECT zotero FROM grifos WHERE id=?', (ident,)).fetchone()
        if r and r[0] and valor:
            c.execute('INSERT OR REPLACE INTO temas_zotero VALUES(?,?)', (r[0], valor))
        elif r and r[0]:
            c.execute('DELETE FROM temas_zotero WHERE zotero=?', (r[0],))
        else:
            c.execute('UPDATE grifos SET temas=? WHERE id=?', (valor, ident))


# ---------- use in the manuscript ----------
SEGUIDAS = 7


class NoTexto:
    """Tells whether a passage is already in the manuscript: seven words in a row are enough, or all of them in a shorter one."""
    def __init__(self, texto):
        self.texto, palavras = f' {texto} ', texto.split()
        self.sequencias = {tuple(palavras[i:i+SEGUIDAS]) for i in range(len(palavras)-SEGUIDAS+1)}

    def tem(self, trecho):
        palavras = N.normalizar(trecho).split()
        if len(palavras) < SEGUIDAS:
            return len(palavras) > 3 and f" {' '.join(palavras)} " in self.texto
        return any(tuple(palavras[i:i+SEGUIDAS]) in self.sequencias for i in range(len(palavras)-SEGUIDAS+1))


def remover(ident, banco=None):
    """Removes and returns the row, so that it can be undone. Those of Zotero stay."""
    with N.conectar(banco or N.BANCO) as c:
        linhas = [dict(r) for r in c.execute('SELECT * FROM grifos WHERE id=? AND zotero IS NULL', (ident,))]
        c.execute('DELETE FROM grifos WHERE id=? AND zotero IS NULL', (ident,))
    return linhas


def devolver(linhas, banco=None):
    with N.conectar(banco or N.BANCO) as c:
        for l in linhas:
            c.execute('INSERT OR IGNORE INTO grifos('+','.join(l)+') VALUES('+','.join('?' for _ in l)+')', list(l.values()))


def filtrar(lista, texto='', cores=(), obra_id=None):
    """Highlights with all the typed words, in the passage, in the note, in the themes or in the data of the work. Inflections also count."""
    alvos = [(a, set(P.radicais(a))) for a in N.normalizar(texto).split()]
    saida = []
    for p in lista:
        if cores and cor_proxima(p['cor']) not in cores or obra_id is not None and p['obra']['id'] != obra_id:
            continue
        if alvos:
            o = p['obra']
            if 'procura' not in p:
                tudo = ' '.join(filter(None, (p['trecho'], p['anotacao'], *temas_de(p), o.get('titulo'), o.get('autor'))))
                p['procura'] = N.normalizar(tudo), {r for i in {None, o.get('idioma')} for r in P.radicais(tudo, i)}
            escrito, radicais = p['procura']
            if not all(a in escrito or rs and rs <= radicais for a, rs in alvos):
                continue
        saida.append(p)
    return saida


# ---------- Zotero ----------
def do_zotero(z):
    """{key of the PDF in Zotero: [annotation]} with the highlighted and underlined passages."""
    saida = {}
    try:
        linhas = z.execute('SELECT pdf.key, i.key, a.type, a.text, a.comment, a.color, a.position, i.dateAdded FROM itemAnnotations a '
                           'JOIN items i ON i.itemID=a.itemID JOIN items pdf ON pdf.itemID=a.parentItemID '
                           "WHERE a.type IN (1,5) AND COALESCE(a.text,'')<>'' AND a.itemID NOT IN (SELECT itemID FROM deletedItems) "
                           'AND a.parentItemID NOT IN (SELECT itemID FROM deletedItems) ORDER BY a.sortIndex').fetchall()
    except sqlite3.OperationalError:                   # a database from before Zotero 6 has no annotations
        return saida
    etiquetas = {}
    try:
        for chave, nome in z.execute('SELECT i.key, t.name FROM itemTags x JOIN tags t ON t.tagID=x.tagID JOIN items i ON i.itemID=x.itemID '
                                     'JOIN itemAnnotations a ON a.itemID=x.itemID ORDER BY t.name'):
            etiquetas.setdefault(chave, []).append(nome)
    except sqlite3.OperationalError:
        pass
    for pdf, chave, tipo, texto, comentario, cor, posicao, criado in linhas:
        saida.setdefault(pdf, []).append({'zotero': chave, 'texto': ' '.join(texto.split()), 'anotacao': (comentario or '').strip(), 'cor': cor or PADRAO,
                                          'tipo': 'sublinhado' if tipo == 5 else '', 'bruto': posicao, 'criado': criado,
                                          'etiquetas': json.dumps(etiquetas[chave], ensure_ascii=False) if chave in etiquetas else ''})
    return saida


def marca_do_zotero(banco=None):
    """Changes whenever something from Zotero changes here."""
    with N.conectar(banco or N.BANCO) as c:
        return sorted(map(tuple, c.execute('SELECT zotero,cor,texto,anotacao,bruto,etiquetas FROM grifos WHERE zotero IS NOT NULL')))


def folhas(arquivo):
    """{page: (left, bottom, width, height, rotation)} of the visible area of each page, in points."""
    r = subprocess.run(['pdfinfo', '-f', '1', '-l', '100000', '-box', str(arquivo)], capture_output=True, timeout=60)
    texto, saida = r.stdout.decode('utf-8', 'replace'), {}
    giros = {int(p): int(g) for p, g in re.findall(r'^Page\s+(\d+) rot:\s+(\d+)', texto, re.M)}
    for p, *lados in re.findall(r'^Page\s+(\d+) CropBox:\s+(-?[\d.]+)\s+(-?[\d.]+)\s+(-?[\d.]+)\s+(-?[\d.]+)', texto, re.M):
        x0, y0, x1, y1 = map(float, lados)
        saida[int(p)] = x0, y0, x1-x0, y1-y0, giros.get(int(p), 0) % 360
    return saida


def caixas_do_zotero(posicao, paginas):
    """Boxes in fractions of the page, from the top, as the reader uses them."""
    posicao = json.loads(posicao)
    primeira, saida = posicao['pageIndex']+1, {}
    for pagina, retangulos in ((primeira, posicao.get('rects')), (primeira+1, posicao.get('nextPageRects'))):
        if not retangulos or pagina not in paginas:
            continue
        x, y, w, h, giro = paginas[pagina]
        for x0, y0, x1, y1 in retangulos:
            a, b, c, d = (x0-x)/w, 1-(y1-y)/h, (x1-x)/w, 1-(y0-y)/h
            if giro == 90:
                a, b, c, d = 1-d, a, 1-b, c
            elif giro == 180:
                a, b, c, d = 1-c, 1-d, 1-a, 1-b
            elif giro == 270:
                a, b, c, d = b, 1-c, d, 1-a
            saida.setdefault(pagina, []).append([max(0., min(1., v)) for v in (a, b, c, d)])
    return saida


def trazer_do_zotero(z, c, anexos):
    """Copies what changed in the highlights of Zotero. anexos: {key of the work: key of its PDF in Zotero}. Returns how many changed."""
    todos = do_zotero(z)
    guardados = {r['zotero']: dict(r) for r in c.execute('SELECT * FROM grifos WHERE zotero IS NOT NULL')}
    obras = {r['chave']: dict(r) for r in c.execute('SELECT * FROM obras')}
    vistos, mudaram = set(), 0
    for chave, anexo in anexos.items():
        obra, grifos = obras.get(chave), todos.get(anexo)
        if not obra or not grifos:
            continue
        paginas = None
        for g in grifos:
            vistos.add(g['zotero'])
            velho = guardados.get(g['zotero'])
            if velho and velho['obra_id'] == obra['id'] and all((velho[k] or '') == g[k] for k in ('texto', 'anotacao', 'cor', 'tipo', 'bruto', 'etiquetas')):
                continue
            try:
                paginas = folhas(obra['arquivo']) if paginas is None else paginas
                caixas = caixas_do_zotero(g['bruto'], paginas)
                pagina = json.loads(g['bruto'])['pageIndex']+1
            except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError):
                continue
            dados = {**g, 'obra_id': obra['id'], 'pdf_pag': pagina, 'pdf_fim': max(caixas, default=pagina), 'caixas': _json(caixas),
                     'obra': json.dumps(obra, ensure_ascii=False)}
            if velho:
                c.execute('UPDATE grifos SET '+','.join(k+'=?' for k in dados)+' WHERE id=?', [*dados.values(), velho['id']])
            else:
                c.execute('INSERT INTO grifos('+','.join(dados)+') VALUES('+','.join('?' for _ in dados)+')', list(dados.values()))
            mudaram += 1
    for sobra in guardados.keys()-vistos:
        c.execute('DELETE FROM grifos WHERE zotero=?', (sobra,))
        mudaram += 1
    return mudaram
