"""Passages of the manuscript with the same words as a PDF of the library, but without quotation marks. Read only: nothing is changed.

It is the opposite of checking.py, which starts from what is in quotation marks. Every sequence of eight words of the author's own text is
looked for in all the pages. A translation, or a passage with the words changed, is not found."""
import json
import re
from collections import Counter

from . import core as N
from . import export as E
from . import words as P
from .checking import TextoObra
from .i18n import tr
from .manuscript import BLOCO, CHAVES, CORTE_PARAFRASE, Manuscrito, _ARG, _OPCAO, limpar_tex

SEGUIDAS = 8                                           # words in a row that start a passage
LACUNA = 4                                             # up to this many changed words do not split it in two
PROPRIA = .3, 200                                      # a PDF with this much of the text is the manuscript itself, or an earlier version

_LONGE = r'(?:(?!\n\s*\n)[^{}])*?'
# What is not running text of the author. A \emph{…} loses only the command.
FORA_DO_TEXTO = re.compile('|'.join((
    CHAVES.pattern.replace('([^{}]+)', '[^{}]+'),
    r'\\(?:index|label|(?:auto|page|name|eq|[cC])?ref|footnote(?:text|mark)?|thanks|todo|includegraphics|url|bibliography\w*|addbibresource|input|include|subfile'
    r'|usepackage|documentclass|hypersetup|pagestyle|thispagestyle|[vh]space\*?|setlength|setcounter|addtocounter|title|author|date)'+_OPCAO+r'(?:'+_ARG.replace('((', '(?:(')+r')?',
    r'\\href\s*\{[^{}]*\}', r'\\\[.*?\\\]', r'\\\(.*?\\\)', r'(?<!\\)\$\$?[^$]*\$\$?')), re.S)
_ENTRE = r'\\begin\{(BLOCO|epigraph\w*|verse|comment|verbatim|lstlisting|equation\*?|align\*?)\}.*?\\end\{\1\}'.replace('BLOCO', BLOCO)
CITADO = re.compile('|'.join((
    _ENTRE, r'\\epigraph\s*'+_ARG+r'\s*'+_ARG, r'\\(?:enquote|textquote|blockquote)\*?'+_OPCAO+_ARG, r'“[^“”]*”', r'„[^“”]*[“”]', r'«[^«»]*»',
    r"``(?:(?!``).){0,6000}?''", r'(?<!\\)"(?:(?!\n\s*\n)[^"])*"')), re.S)
COMANDO = re.compile(r'\\[a-zA-Z]+\*?(?:\[[^\[\]{}]*\])?')


def prosa(tex):
    """[[(word, start, end)]]: the author's own words, in pieces that nothing interrupts. Quotations, notes and commands are left out."""
    comeco = tex.find(r'\begin{document}')
    if comeco >= 0:
        tex = ' '*comeco+tex[comeco:]
    branco, corte = lambda m: ' '*len(m[0]), lambda m: '\n'*len(m[0])
    tex = COMANDO.sub(branco, CORTE_PARAFRASE.sub(corte, CITADO.sub(corte, FORA_DO_TEXTO.sub(branco, tex))))
    pedacos = [[]]
    fim = 0
    for palavra, a, b in N.palavras_originais_normalizadas(tex):
        if re.search(r'\n[ \t]*\n', tex[fim:a]):
            pedacos.append([])
        pedacos[-1].append((palavra, a, b))
        fim = b
    return [p for p in pedacos if len(p) >= SEGUIDAS]


def _varrer(alvos, c, andamento, parar):
    """{work: {sequence of words: pages where it is}}, or None if it was stopped."""
    total = c.execute('SELECT count(*) FROM paginas').fetchone()[0]
    achadas, anterior, cauda = {}, None, []
    for n, (obra, pagina, texto) in enumerate(c.execute('SELECT p.obra_id,p.pdf_pag,n.texto FROM paginas p JOIN paginas_norm n ON n.rowid=p.id ORDER BY p.id')):
        if not n % 500:
            if parar():
                return None
            andamento(n, total)
        palavras = texto.split()
        if obra == anterior:                           # a sentence may go on to the next page
            palavras = cauda+palavras
        anterior, cauda = obra, palavras[1-SEGUIDAS:]
        for s in alvos.intersection(zip(*(palavras[i:] for i in range(SEGUIDAS)))):
            achadas.setdefault(obra, {}).setdefault(s, []).append(pagina)
    return achadas


def _trechos(pedaco, sequencias):
    """[(first word, end, equal words, page)] of one piece of the text in one work."""
    saida = []
    for i in range(len(pedaco)-SEGUIDAS+1):
        paginas = sequencias.get(tuple(w for w, _, _ in pedaco[i:i+SEGUIDAS]))
        if not paginas:
            continue
        ultimo = saida[-1] if saida else None
        perto = [p for p in paginas if ultimo and any(0 <= p-q <= 1 for q in ultimo[3])]
        if ultimo and perto and i <= ultimo[1]+LACUNA:
            ultimo[2] += min(SEGUIDAS, i+SEGUIDAS-ultimo[1])
            ultimo[1], ultimo[3] = i+SEGUIDAS, perto
            ultimo[4] += perto[:1]
        else:
            saida.append([i, i+SEGUIDAS, SEGUIDAS, paginas, paginas[:1]])
    return [(a, b, iguais, Counter(todas).most_common(1)[0][0]) for a, b, iguais, _, todas in saida]


def _paragrafo(tex, ini, fim):
    corte = re.compile(r'\n\s*\n')
    antes = [m.end() for m in corte.finditer(tex, 0, ini)]
    depois = corte.search(tex, fim)
    return tex[antes[-1] if antes else 0:depois.start() if depois else len(tex)]


ACEITO = {'nivel': 'certo', 'rotulo': tr('Accepted'), 'aprovada': True}


def marca(item):
    """What the author accepted: if the sentence changes, it is shown again."""
    return json.dumps(['unquoted', N.normalizar(item['texto'])], ensure_ascii=False)


def procurar(pasta, banco=N.BANCO, registros=None, andamento=lambda feitas, total: None, parar=lambda: False):
    """{'itens': passages in reading order, 'proprias': works left out for being the manuscript itself}, or None if it was stopped."""
    N.preparar_conferencia(banco)
    registros = E.ler_registros() if registros is None else registros
    m = Manuscrito(pasta)
    pedacos = [(a, p) for a in m.arquivos for p in prosa(m.textos[a])]
    alvos = {tuple(w for w, _, _ in p[i:i+SEGUIDAS]) for _, p in pedacos for i in range(len(p)-SEGUIDAS+1)}
    with N.conectar(banco) as c:
        achadas = _varrer(alvos, c, andamento, parar) if alvos else {}
        if achadas is None:
            return None
        obras = {o['id']: o for o in N.listar_obras(banco) if o['id'] in achadas}
        proprias = [i for i, s in achadas.items() if len(s) >= max(PROPRIA[1], PROPRIA[0]*len(alvos))]
        achadas = {i: s for i, s in achadas.items() if i in obras and i not in proprias}
        chaves, valor = {}, {}
        for i in achadas:
            s = E.situacao(obras[i], registros)
            chaves[i], valor[i] = ([s['chave']], 1.6) if s['existe'] else (s['parecidas'], 1.5)      # the edition in the .bib file comes first
        paradas = P.paradas(P.PARADAS)
        itens = []
        for arquivo, pedaco in pedacos:
            tex, candidatos = m.textos[arquivo], []
            for obra, sequencias in achadas.items():
                for a, b, iguais, pagina in _trechos(pedaco, sequencias):
                    # “one of the most important of the” is in every book.
                    if iguais < 1.5*SEGUIDAS and len({w for w, _, _ in pedaco[a:b] if len(w) > 3 and w not in paradas}) < 3:
                        continue
                    paragrafo = _paragrafo(tex, pedaco[a][1], pedaco[b-1][2])
                    citadas = [k.strip() for nomes in CHAVES.findall(paragrafo) for k in nomes.split(',') if k.strip()]
                    candidatos.append((iguais*(valor[obra] if set(citadas) & set(chaves[obra]) else 1), iguais, a, b, obra, pagina, citadas))
            tomadas = set()
            for _, iguais, a, b, obra, pagina, citadas in sorted(candidatos, key=lambda x: (-x[0], x[2], x[4])):
                # The same words in several works count once: in the one the paragraph cites, or in the one that has more of them.
                if len(tomadas & set(range(a, b))) < .5*(b-a):
                    tomadas |= set(range(a, b))
                    itens.append(_item(m, arquivo, pedaco[a:b], iguais, obras[obra], pagina, chaves[obra], citadas, c, banco))
    lugar = {a: n for n, a in enumerate(m.arquivos)}
    itens.sort(key=lambda i: (lugar[i['de']], i['pos']))
    for i in itens:
        del i['de']
    return {'itens': itens, 'proprias': [obras[i]['titulo'] for i in proprias if i in obras]}


def _item(m, arquivo, palavras, iguais, obra, pagina, chaves, citadas, c, banco):
    """The passage in the same form as a checked quotation, to go into the same list and the same report."""
    tex, ini, fim = m.textos[arquivo], palavras[0][1], palavras[-1][2]
    texto = limpar_tex(tex[ini:fim])
    paginas = TextoObra(obra, c, (pagina-1, pagina+2))
    achado = paginas.achar(' '.join(w for w, _, _ in palavras))
    trecho, onde = paginas.recorte(*achado[1:]) if achado else ('', [pagina])
    impressa = N.numeracao(obra, banco)
    numeros = [impressa(p) for p in onde]
    numero = '-'.join(dict.fromkeys((numeros[0], numeros[-1]))) if all(numeros) else ''
    lugar = tr('p. {n} of your PDF').format(n=numero) if numero else tr('page {n} of the PDF file (printed number not detected)').format(n=onde[0])
    explica = tr('{n} words are the same as in “{work}”, {where}.').format(n=iguais, work=obra.get('titulo') or tr('Untitled'), where=lugar)
    cita = bool(set(citadas) & set(chaves))
    if cita:
        explica += tr(' The paragraph cites this work, but nothing tells the reader that these words are not yours. Use quotation marks or rewrite.')
    elif citadas:
        explica += tr(' The paragraph cites another work ({keys}). See where the words come from.').format(keys=', '.join(dict.fromkeys(citadas)))
    else:
        explica += tr(' The paragraph does not cite any work.')
    return {'texto': texto, 'original': '', 'chave': chaves[0] if chaves else obra.get('titulo') or '?', 'paginas': None, 'local': '', 'traduzida': False,
            'pagina': numero, 'pos': ini, 'linha': tex.count('\n', 0, ini)+1, 'caminho': str(arquivo), 'arquivo': m.rotulo(arquivo), 'de': arquivo,
            'capitulo': m.capitulo_em(arquivo, ini), 'sem_aspas': True, 'iguais': iguais, 'nivel': 'atencao',
            'rotulo': tr('No quotes') if cita else tr('Not cited'), 'explica': explica, 'comparado': texto, 'achado': trecho, 'achada_em': numero,
            'passagem': {'obra': obra, 'pdf_pag': onde[0], 'impressa': numero, 'trecho': trecho}}
