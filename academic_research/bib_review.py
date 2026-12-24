"""Looks for what is wrong or missing in the .bib files of the manuscript. Read only: the file is corrected by its owner, in the editor."""
import difflib
import re
from collections import Counter
from pathlib import Path

from . import export as E
from .i18n import tr, trn
from .manuscript import limpar_tex

# What each type needs to be found by the reader; “a|b” means any of them.
LIVRO = ('author|editor|organization', 'title', 'publisher|institution|organization', 'location|address', 'date|year')
PEDIDOS = {'article': ('author', 'title', 'journaltitle|journal', 'date|year'), 'thesis': ('author', 'title', 'institution|school', 'date|year'),
           'report': ('author|editor|institution|organization', 'title', 'institution|organization|publisher', 'date|year'),
           'online': ('title', 'url|doi', 'date|year|urldate'), 'misc': ('title', 'date|year|urldate|note|howpublished'), 'unpublished': ('author', 'title', 'date|year|note'),
           'incollection': ('author', 'title', 'booktitle', *LIVRO[2:]), 'inbook': ('author', 'title', *LIVRO[2:]), 'inproceedings': ('author', 'title', 'booktitle', 'date|year'),
           **dict.fromkeys(('book', 'mvbook', 'collection', 'proceedings', 'booklet', 'manual', 'reference'), LIVRO)}
PEDIDOS.update(phdthesis=PEDIDOS['thesis'], mastersthesis=PEDIDOS['thesis'], techreport=PEDIDOS['report'], conference=PEDIDOS['inproceedings'], electronic=PEDIDOS['online'],
               www=PEDIDOS['online'], suppbook=PEDIDOS['inbook'], bookinbook=PEDIDOS['inbook'])
NOMES = {'author': tr('author'), 'title': tr('title'), 'publisher': tr('publisher'), 'location': tr('place'), 'date': tr('year'), 'journaltitle': tr('journal'),
         'booktitle': tr('title of the book'), 'institution': tr('institution'), 'url': tr('address (URL)')}
# The field of each entry and what the library calls it.
NO_ACERVO = {'author': 'autor', 'publisher': 'editora', 'location': 'local', 'date': 'ano', 'journaltitle': 'periodico'}
SEM_DATA = re.compile(r'\W*(?:s\W*d|n\W*d|sem data|no date|in press|forthcoming|no prelo)\W*', re.I)
ENTRADA = re.compile(r'@(\w+)\s*\{\s*([^,\s]+)\s*,')


def ler(bibs):
    """[{chave, tipo, campos, caminho, linha}], in the order of the files. Repeated keys also come."""
    saida = []
    for bib in bibs:
        try:
            texto = Path(bib).read_text(encoding='utf-8')
        except (OSError, UnicodeDecodeError):
            continue
        texto = '\n'.join('' if l.lstrip().startswith('%') else l for l in texto.split('\n'))      # the lines keep their numbers
        pos, inicios = 0, ENTRADA.finditer(texto)
        for chave, campos in E.entradas(texto):
            m = next((m for m in inicios if m.start() >= pos and m[2] == chave), None)
            if m:
                pos = m.end()
                saida.append({'chave': chave, 'tipo': m[1].lower(), 'campos': campos, 'caminho': str(bib), 'linha': texto.count('\n', 0, m.start())+1})
    return saida


def isbn_certo(s):
    s = re.sub(r'[\s-]', '', s).upper()
    if re.fullmatch(r'\d{13}', s):
        return sum(int(d)*(3 if i % 2 else 1) for i, d in enumerate(s)) % 10 == 0
    if re.fullmatch(r'\d{9}[\dX]', s):
        return sum((10-i)*(10 if d == 'X' else int(d)) for i, d in enumerate(s)) % 11 == 0
    return False


def _faltam(e):
    campos = e['campos']
    if campos.get('crossref') or campos.get('xdata'):      # the rest comes from the other entry
        return []
    pedidos = [p for p in PEDIDOS.get(e['tipo'], ()) if p != LIVRO[3] or not campos.get('url')]      # what is read online has no place
    return [p for p in pedidos if not any(limpar_tex(campos.get(k, '')).strip() for k in p.split('|'))]


def _escrita(campos):
    """Mistakes that LaTeX or biber would not forgive, or would print wrong."""
    avisos = []
    for k in ('author', 'editor', 'translator'):
        nomes = re.sub(r'\{[^{}]*\}', '', campos.get(k, ''))
        if ';' in nomes or nomes.count(',') > 1 and ' and ' not in nomes:
            avisos.append(tr('In “{field}”, the names must be separated by “and”.').format(field=k))
    ano = (campos.get('date') or campos.get('year') or '').strip()
    limpo = limpar_tex(ano).strip()
    if limpo and not re.fullmatch(r'\W*c?a?\.?\s*-?\d{1,4}[a-z]?(?![\da-z])[-/~?.\d\[\]]*\W*', limpo) and not SEM_DATA.fullmatch(limpo):
        avisos.append(tr('The year “{year}” is not a number.').format(year=limpo))
    for isbn in re.split(r'[,;/]|\s{2,}|\s+(?=97[89])', campos.get('isbn', '')):
        if isbn.strip() and not isbn_certo(isbn):
            avisos.append(tr('The ISBN {isbn} has a wrong digit.').format(isbn=isbn.strip()))
    if re.match(r'\s*(?:https?:|doi:|www)', campos.get('doi', ''), re.I):
        avisos.append(tr('In “doi”, write only the number, without the address: 10.…'))
    for k, v in campos.items():
        solto = re.search(r'(?<!\\)[&#]', v) if k not in ('url', 'doi', 'file', 'abstract', 'keywords', 'eprint', 'urldate', 'annotation') else None
        if solto:
            avisos.append(tr('In “{field}”, the sign {sign} needs a backslash before it, or LaTeX stops.').format(field=k, sign=solto[0]))
    return avisos


def _mesma_obra(a, b):
    """The same title, author, translator, volume, edition and year: one of the two entries is probably left over."""
    x, y = a['campos'], b['campos']
    igual = lambda *ks: next((E.norm(x[k]) for k in ks if x.get(k)), '') == next((E.norm(y[k]) for k in ks if y.get(k)), '')
    return (E._titulos(x.get('title'), x.get('subtitle'))[1] == E._titulos(y.get('title'), y.get('subtitle'))[1] != '' and igual('volume') and igual('edition')
            and igual('date', 'year') and igual('booktitle', 'journaltitle', 'journal') and igual('translator')
            and bool(set(E._nomes(x.get('author') or x.get('editor'), r'\s+and\s+')) & set(E._nomes(y.get('author') or y.get('editor'), r'\s+and\s+'))))


def revisar(bibs, citadas=None, obras=()):
    """[{nivel, rotulo, chave, nome, explica, caminho, linha}], first what is wrong, then what is missing and what is left over.

    citadas: the keys used in the text, or None if there is no text. obras: the library, to say what it knows about what is missing."""
    entradas, itens = ler(bibs), []
    registros = [(e['chave'], e['campos']) for e in entradas]
    citadas = None if citadas is None else set(citadas)
    todas = citadas is not None and '*' in citadas       # \nocite{*}
    outros = {}
    for e in entradas:                                 # biblatex accepts other names for the same entry
        for k in (e['chave'], *re.split(r'[\s,]+', e['campos'].get('ids') or '')):
            outros.setdefault(k, e['chave'])
    usadas = {outros.get(k) for k in citadas or ()} | {e['campos'].get(k) for e in entradas for k in ('crossref', 'xdata') if e['chave'] in (citadas or ())}

    def item(e, nivel, rotulo, explica):
        itens.append({'nivel': nivel, 'rotulo': rotulo, 'chave': e['chave'], 'nome': E.nome_curto(e['chave'], e['campos']), 'explica': explica,
                      'caminho': e['caminho'], 'linha': e['linha']})
    for chave in sorted((citadas or set())-set(outros)-{'*'}):
        parecida = difflib.get_close_matches(chave, outros, 1, .75)
        itens.append({'nivel': 'erro', 'rotulo': tr('Not in .bib'), 'chave': chave, 'nome': chave, 'caminho': '', 'linha': 0, 'explica':
                      tr('Your text cites this key, but there is no entry for it.')+(tr(' Did you mean {key}?').format(key=parecida[0]) if parecida else '')})
    vistas = {}
    for e in entradas:
        antes = vistas.setdefault(e['chave'].casefold(), e)
        if antes is not e:
            item(e, 'erro', tr('Repeated key'), tr('The same key is already on line {n}. Only one of the two entries is used.').format(n=antes['linha']))
    por_titulo = {}
    for e in entradas:
        iguais = por_titulo.setdefault(E._titulos(e['campos'].get('title'), e['campos'].get('subtitle'))[1], [])
        gemea = next((x for x in iguais if x['chave'].casefold() != e['chave'].casefold() and _mesma_obra(x, e)), None)
        if gemea:
            item(e, 'aviso', tr('Repeated work'), tr('It is the same work as {key}, on line {n}. Cite only one of them.').format(key=gemea['chave'], n=gemea['linha']))
        iguais.append(e)
    donas = {}
    for o in obras:
        chave = E.existente(o, registros)
        if chave:
            donas.setdefault(chave, o)
    for e in entradas:
        citada = citadas is None or todas or e['chave'] in usadas
        for aviso in _escrita(e['campos']):
            item(e, 'erro' if citada else 'sobra', tr('Mistake'), aviso)
        faltam = _faltam(e)
        if faltam and citada:
            nomes = [NOMES.get(p.split('|')[0], p.split('|')[0]) for p in faltam]
            texto = tr('Missing: {fields}.').format(fields=', '.join(nomes))
            dona = donas.get(e['chave'], {})
            sabe = [(NOMES[p.split('|')[0]], dona.get(NO_ACERVO[p.split('|')[0]])) for p in faltam if p.split('|')[0] in NO_ACERVO]
            sabe = [f'{nome} = {valor}' for nome, valor in sabe if valor]
            no_titulo = re.search(r'\b(1[5-9]\d\d|20\d\d)\b', f"{e['campos'].get('title', '')} {e['campos'].get('subtitle', '')}")
            if sabe:
                texto += tr(' In your library: {data}.').format(data='; '.join(sabe))
            elif 'date|year' in faltam and no_titulo:
                texto += tr(' The title has {year}, which may not be the year of the edition.').format(year=no_titulo[1])
            item(e, 'aviso', tr('Incomplete'), texto)
        if not citada:
            item(e, 'sobra', tr('Never cited'), tr('It is in the file, but your text does not cite it. It will not be printed in the bibliography.'))
    ordem = {'erro': 0, 'aviso': 1, 'sobra': 2}
    return {'itens': sorted(itens, key=lambda i: ordem[i['nivel']]), 'entradas': len(entradas), 'citadas': None if citadas is None else len(usadas-{None})}


def resumo(r):
    n = Counter(i['nivel'] for i in r['itens'])
    partes = [trn('{n} error', '{n} errors', n['erro']) if n['erro'] else '', trn('{n} warning', '{n} warnings', n['aviso']) if n['aviso'] else '',
              trn('{n} entry never cited', '{n} entries never cited', sum(i['rotulo'] == tr('Never cited') for i in r['itens'])) if n['sobra'] else '']
    return trn('{n} entry in the file', '{n} entries in the file', r['entradas'])+': '+(', '.join(filter(None, partes)) or tr('nothing to correct'))+'.'


def relatorio(r, titulo=''):
    """The same list in Markdown, to tick off while correcting."""
    from .report import _md                            # it uses the same modules
    linhas = [f"# {tr('Review of the .bib file')}{': '+_md(titulo) if titulo else ''}", '', _md(resumo(r)), '']
    for nivel, nome in (('erro', tr('To correct')), ('aviso', tr('To complete or look at')), ('sobra', tr('Left over'))):
        grupo = [i for i in r['itens'] if i['nivel'] == nivel]
        if grupo:
            linhas += [f'## {nome}', '']+[f"- [ ] **{_md(i['rotulo'])}** · `{i['chave']}`"+(f" · {_md(Path(i['caminho']).name)}, {tr('line {n}').format(n=i['linha'])}" if i['linha'] else '')
                                          + (f" · {_md(i['nome'])}" if i['nome'] != i['chave'] else '')+f": {_md(i['explica'])}" for i in grupo]+['']
    return '\n'.join(linhas).rstrip()+'\n'
