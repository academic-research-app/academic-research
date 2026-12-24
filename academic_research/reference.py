"""Joins what is known about a work (Zotero, what was completed by hand, the PDF itself) to build its .bib entry."""
import re

from . import bibtex as B
from . import core as N
from . import export as E
from . import front_matter as F
from . import settings as S
from .i18n import tr
from .manuscript import limpar_tex

NOMES = ('autor', 'contribuidor', 'organizador', 'tradutor')
LIVRO = ('titulo', 'subtitulo', 'autor', 'tradutor', 'editora', 'local', 'edicao', 'ano')
ARTIGO = ('titulo', 'subtitulo', 'autor', 'periodico', 'volume', 'numero', 'paginas', 'ano', 'doi')
EXTRAS = ('organizador', 'livro', 'serie', 'volume', 'paginas', 'isbn', 'doi', 'url', 'nota')
TODOS = tuple(dict.fromkeys((*LIVRO, *ARTIGO, *EXTRAS, 'contribuidor')))
ROTULOS = {'titulo': tr('Title'), 'subtitulo': tr('Subtitle'), 'autor': tr('Author'), 'organizador': tr('Editor'),
           'tradutor': tr('Translator'), 'editora': tr('Publisher'), 'local': tr('City'), 'edicao': tr('Edition'), 'ano': tr('Year'),
           'periodico': tr('Journal'), 'volume': tr('Volume'), 'numero': tr('Number'), 'paginas': tr('Pages'), 'doi': 'DOI', 'url': tr('Address (URL)'),
           'isbn': 'ISBN', 'livro': tr('In the book'), 'serie': tr('Series'), 'nota': tr('Note')}
DO_BIB = {'titulo': ('title',), 'subtitulo': ('subtitle',), 'autor': ('author',), 'tradutor': ('translator',), 'editora': ('publisher', 'institution'),
          'local': ('address', 'location'), 'edicao': ('edition',), 'ano': ('year', 'date'), 'serie': ('series',)}


def rotulo(campo):
    return S.contributor()[0] or tr('Other role') if campo == 'contribuidor' else ROTULOS[campo]


def campos_do_tipo(tipo):
    """(always on the screen, the others) for the type of the work."""
    if tipo in ('journalArticle', 'magazineArticle', 'newspaperArticle'):
        return ARTIGO, ('url', 'nota')
    principais = LIVRO[:3]+('contribuidor',)*bool(S.contributor()[0])+LIVRO[3:]
    if tipo in ('bookSection', 'conferencePaper'):
        principais = principais[:3]+('livro', 'organizador')+principais[3:]+('paginas',)
    return principais, tuple(c for c in EXTRAS if c not in principais and c != 'livro')


def sugerir(obra, lido=None):
    """{field: (value, origin)}. Origin: 'voce' (typed by the user), 'zotero', 'pdf', 'name' or the number of the PDF page. Unknown fields stay empty."""
    ficha, da_pasta, dados = N.ficha_da(obra), N.de_pasta(obra), {}
    lido = F.ler_pdf(obra) if lido is None else lido
    for campo in TODOS:
        if campo in ficha:
            dados[campo] = (str(ficha[campo] or ''), 'voce')
        elif obra.get(campo) and not (da_pasta and lido):     # without Zotero, the columns are a copy of what is read again here
            dados[campo] = (str(obra[campo]), '' if da_pasta else 'zotero')
    if 'subtitulo' not in dados and 'titulo' in dados and 'titulo' not in ficha:
        (titulo, origem), sub = dados['titulo'], ''
        titulo, dois, sub = titulo.partition(': ')
        if dois and titulo.strip() and sub.strip():
            dados.update(titulo=(titulo.strip(), origem), subtitulo=(sub.strip(), origem))
    for campo, (valor, pagina) in lido.items():
        if campo not in dados and campo in TODOS and not (campo == 'subtitulo' and dados.get('titulo', ('', ''))[1] == 'voce'):
            dados[campo] = (valor, pagina)
    # Some records already give this person as the author: not to repeat the name.
    if dados.get('contribuidor', ('', 'voce'))[1] != 'voce' and _mesma(dados['contribuidor'][0], dados.get('autor', ('',))[0]):
        del dados['contribuidor']
    return {c: dados.get(c, ('', '')) for c in TODOS}


def _mesma(a, b):
    a, b = ({w for w in E.norm(x).split() if len(w) > 2} for x in (a, b))
    return bool(a and b and (a <= b or b <= a))


def nomes_digitados(texto, conhecidos=()):
    """Accepts “Ana Lima Souza” and returns “Souza, Ana Lima”. Institutions and names already in use stay as they are."""
    saida = []
    for nome in filter(None, (n.strip() for n in texto.split(';'))):
        saida.append(nome if ',' in nome or nome in conhecidos or not F.nome_valido(nome) else F.inverter(F.nome_valido(nome)))
    return '; '.join(saida)


def do_bib(campos):
    """The fields of a .bib entry with the names used here."""
    dados = {}
    for nosso, deles in DO_BIB.items():
        valor = next((campos[d] for d in deles if campos.get(d)), '')
        if nosso in ('autor', 'tradutor'):
            dados[nosso] = '; '.join(filter(None, (limpar_tex(n) if n.strip().startswith('{') else F.inverter(limpar_tex(n))
                                                   for n in re.split(r'\s+and\s+', valor) if n.strip())))
        elif valor:
            dados[nosso] = limpar_tex(valor)
    papel = S.contributor()[1]
    if papel and campos.get('editor') and (campos.get('editortype') or '').casefold() in map(str.casefold, papel):
        dados['contribuidor'] = do_bib({'author': campos['editor']}).get('autor', '')
    return {k: v for k, v in dados.items() if v}


def irma(dados, registros):
    """(key, {field: value}) of another entry of the .bib file with the same title and with what is missing here (another volume, for example).
    Year, edition and subtitle never come: they belong to each copy."""
    titulo, melhor = E.norm(dados.get('titulo', '')), None
    for chave, campos in registros if titulo else ():
        if E.norm(campos.get('title')) != titulo:
            continue
        dela = do_bib(campos)
        if any(dados.get(c) and dela.get(c) and not _mesma(dados[c].split(';')[0], dela[c].split(';')[0]) for c in ('autor', 'tradutor')):
            continue
        serve = {c: dela[c] for c in ('autor', 'tradutor', 'editora', 'local', 'serie') if dela.get(c) and not dados.get(c)}
        if serve and (not melhor or len(serve) > len(melhor[1])):
            melhor = chave, serve
    return melhor


def conferir(dados, tipo, chave, usadas):
    """(what prevents saving, what is missing, warnings), in short sentences."""
    erros, avisos = [], []
    if not dados.get('titulo'):
        erros.append(tr('The title is missing.'))
    if chave is not None:
        if not re.fullmatch(r'[A-Za-z0-9_:.+/-]+', chave):
            erros.append(tr('The key can only have letters without accents, digits and the signs - _ : . + /'))
        elif chave.casefold() in {u.casefold() for u in usadas}:
            erros.append(tr('The key {key} already exists in your .bib file.').format(key=chave))
    pedidos = (('autor', 'periodico', 'ano') if tipo == 'journalArticle' else ('autor', 'ano') if tipo in ('document', 'webpage', 'report', 'thesis', 'preprint')
               else ('autor', 'editora', 'local', 'ano'))
    faltam = [rotulo(c).lower() for c in pedidos if not dados.get(c) and not (c == 'autor' and dados.get('organizador'))]
    ano = dados.get('ano', '')
    if ano and not re.fullmatch(r'\d{3,4}(?:[-/]\d{1,4}){0,2}', ano):
        avisos.append(tr('The year usually has only digits, like 2019.'))
    do_titulo = re.search(r'\b(1[5-9]\d\d|20\d\d)\b', dados.get('titulo', '')+' '+dados.get('subtitulo', ''))
    if do_titulo and not ano:
        avisos.append(tr('{year} appears in the title and may not be the year of this edition, so the year was left empty.').format(year=do_titulo[1]))
    if re.fullmatch(r'\d+\D+', dados.get('edicao', '')):
        avisos.append(tr('In the edition, write only the number: 4, not 4th ed.'))
    return erros, faltam, avisos


def montar(dados, tipo, chave):
    return B.entrada(chave, E.metadados_bib({**dados, 'tipo': tipo}))


def conhecidos(obras, registros):
    """{field: values already used in the library and in the .bib file}, to complete while typing."""
    listas = {c: set() for c in (*NOMES, 'editora', 'local', 'periodico', 'serie')}
    for fonte in [{**o, **N.ficha_da(o)} for o in obras]+[do_bib(campos) for _, campos in registros]:
        for campo, valores in listas.items():
            valor = fonte.get(campo) or ''
            valores.update(filter(None, (v.strip() for v in valor.split(';'))) if campo in NOMES else {valor.strip()} - {''})
    return {c: sorted(v, key=N.normalizar) for c, v in listas.items()}
