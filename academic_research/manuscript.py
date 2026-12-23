"""Compares the quotations of the manuscript (.tex) with the text of the PDFs. Read only: nothing is changed."""
import difflib
import html
import os
import re
from collections import Counter
from pathlib import Path

from . import colors as K
from . import export as E
from . import core as N
from .i18n import tr

CITA = re.compile(r'\\(?:footcite|cite|parencite|autocite|textcite|smartcite|supercite|footfullcite|fullcite|citep|citet|citealp|citealt)\*?'
                  r'((?:\[(?:[^\[\]{}]|\{[^{}]*\}|\[[^\]]*\])*\]){0,2})\{([^{}]+)\}')
CORTE = re.compile(r'\[[^\]]*\]|…|\.\.\.')


# ---------- reading the TeX ----------
def sem_comentarios(tex):
    return re.sub(r'(?<!\\)%.*', '', tex)


def limpar_tex(tex):
    """Running text as the reader sees it: without notes, indexes, comments or commands."""
    t = CITA.sub('', sem_comentarios(tex))
    t = re.sub(r'\\(?:index|label|footnote|todo)\{(?:[^{}]|\{[^{}]*\})*\}', '', t)
    t = re.sub(r'\\(?:begin|end)\{[^{}]*\}', ' ', t)
    t = re.sub(r'\\(?:ldots|dots|textellipsis)(?:\{\})?', '…', t)
    t = re.sub(r'\\textquotedbl(?:\{\})?', '"', t)
    t = t.replace('``', '“').replace("''", '”').replace('---', '—').replace('--', '–').replace('~', ' ')
    for _ in range(4):                                  # \enquote{\emph{…}} and the like
        t = re.sub(r'\\enquote\{([^{}]*)\}', r'“\1”', t)
        t = re.sub(r'\\[a-zA-Z]+\*?(?:\[[^\]]*\])?\{([^{}]*)\}', r'\1', t)
    t = re.sub(r'\\([&%$#_{}])', r'\1', t)
    t = re.sub(r'\\[a-zA-Z]+\s?', '', t).replace('{', '').replace('}', '')
    return re.sub(r'\s+', ' ', t).strip()


BLOCO = r'(?:quote|quotation|displayquote)'
TRADUZIDA = re.compile(r'tradu[çc][ãa]o nossa|(?:our|my) (?:own )?translation|translat(?:ed|ion) by the authors?', re.I)
ORIGINAL = re.compile(r'(?:Texto original|Original text|Original|In the original):\s*', re.I)


def arquivos_tex(pasta, profundidade=4):
    """The .tex files of the manuscript, skipping hidden and build folders."""
    pasta, achados = Path(pasta), []
    if not pasta.is_dir():
        return []
    for raiz, pastas, nomes in os.walk(pasta):
        nivel = len(Path(raiz).relative_to(pasta).parts)
        pastas[:] = [] if nivel >= profundidade else sorted(
            p for p in pastas if not p.startswith(('.', '_')) and p.casefold() not in ('build', 'out', 'tmp', 'old', 'backup', 'archive'))
        achados += [Path(raiz)/n for n in sorted(nomes) if n.endswith('.tex')]
    return achados


def _trecho_citado(antes):
    """The text in quotation marks (or in a block) that ends where the citation was called; '' if it is a paraphrase."""
    ultimo = lambda marca: max((m.start() for m in re.finditer(rf'\\{marca}\{{{BLOCO}\}}', antes)), default=-1)
    bloco = ultimo('begin')
    if bloco >= 0 and ultimo('end') < bloco:
        return antes[bloco:]
    fim = re.search(rf'\\end\{{{BLOCO}\}}\s*$', antes)
    if fim and bloco >= 0:
        return antes[bloco:fim.start()]
    antes = antes[max(antes.rfind('\n\n'), 0):]
    anterior = None
    while anterior != antes:
        anterior = antes
        antes = re.sub(r'(?:\s|[.,;:]|\\index\{(?:[^{}]|\{[^{}]*\})*\}|\([^()]*(?:tradu|transla)[^()]*\))+$', '', antes, flags=re.I)
    if antes.endswith("''"):
        inicio = antes.rfind('``')
        return antes[inicio+2:-2] if inicio >= 0 else ''
    if antes.endswith('”'):
        inicio = antes.rfind('“')
        return antes[inicio+1:-1] if inicio >= 0 else ''
    if antes.endswith('"'):
        inicio = antes.rfind('"', 0, -1)
        return antes[inicio+1:-1] if inicio >= 0 else ''
    if antes.endswith('}'):
        fundo = 0
        for i in range(len(antes)-1, -1, -1):
            fundo += (antes[i] == '}')-(antes[i] == '{')
            if not fundo:
                return antes[i+1:-1] if antes[:i].endswith(r'\enquote') else ''
    return ''


def _pagina(nota):
    """Page number in 'p.~15', 'ch.~I, p. 44' or just '109'. Paragraph and question are not pages."""
    nota = nota.replace('~', ' ').strip()
    m = re.search(r'\bpp?\.?\s*(\d+)(?:\s*-{1,3}\s*(\d+))?', nota) or re.match(r'(\d+)(?:\s*-{1,3}\s*(\d+))?\s*$', nota)
    return (m[1], m[2] or m[1]) if m else None


def citacoes_do_tex(tex):
    """[{texto, chave, paginas, local, traducao, linha}] of the direct quotations, in the order of the manuscript."""
    tex = re.sub(r'(?<!\\)%.*', lambda m: ' '*len(m[0]), tex)      # keeps the positions
    saida = []
    for m in CITA.finditer(tex):
        citado = _trecho_citado(tex[max(0, m.start()-6000):m.start()])
        if not citado:
            continue
        opcoes = re.findall(r'\[((?:[^\[\]{}]|\{[^{}]*\}|\[[^\]]*\])*)\]', m[1])
        nota = opcoes[-1] if opcoes else ''
        local, original = (ORIGINAL.split(nota, maxsplit=1)+[''])[:2]
        citado = limpar_tex(citado)
        saida.append({'texto': citado, 'original': limpar_tex(original), 'chave': m[2].split(',')[0].strip(),
                      'paginas': _pagina(local), 'local': limpar_tex(local).strip(' .'),
                      'linha': tex.count('\n', 0, m.start())+1})
    return saida


# ---------- searching inside a work ----------
class TextoObra:
    """All the words of a work in sequence, to find passages that cross pages."""
    def __init__(self, obra, c):
        self.obra, self.palavras, self.onde, self.textos = obra, [], [], {}
        for r in c.execute('SELECT pdf_pag,texto FROM paginas WHERE obra_id=? ORDER BY pdf_pag', (obra['id'],)):
            self.textos[r[0]] = r[1]
            for palavra, a, b in N.palavras_originais_normalizadas(r[1]):
                self.palavras.append(palavra)
                self.onde.append((r[0], a, b))
        self.posicoes = {}
        for i, p in enumerate(self.palavras):
            self.posicoes.setdefault(p, []).append(i)

    def achar(self, texto):
        """(similarity, start, end) of the best window of words, or None."""
        alvo = N.normalizar(texto).split()
        if not alvo:
            return None
        votos = Counter()
        for i, p in enumerate(alvo):
            lugares = self.posicoes.get(p, ())
            if len(lugares) <= 400:                     # “of”, “that” etc. do not help to locate
                votos.update({(j-i)//6 for j in lugares} | {(j-i)//6+1 for j in lugares})
        melhor = None
        for faixa, _ in votos.most_common(8):
            a = max(0, faixa*6-14)
            janela = self.palavras[a:faixa*6+len(alvo)+34]
            blocos = [b for b in difflib.SequenceMatcher(None, alvo, janela, autojunk=False).get_matching_blocks() if b.size]
            # Loose words far from the main passage do not extend it.
            maior = max(blocos, key=lambda b: b.size, default=None)
            if not maior:
                continue
            blocos = [b for b in blocos if abs((b.b-b.a)-(maior.b-maior.a)) <= 25]
            ini, fim = blocos[0].b, blocos[-1].b+blocos[-1].size
            nota = 2*sum(b.size for b in blocos)/(len(alvo)+fim-ini)
            # Also shows what the PDF has in place of the ends that did not match.
            ini -= min(blocos[0].a, 12)
            fim += min(len(alvo)-blocos[-1].a-blocos[-1].size, 12)
            if melhor is None or nota > melhor[0]+1e-9:
                melhor = (nota, max(0, a+ini), min(len(self.palavras), a+fim))
        return melhor

    def recorte(self, ini, fim):
        partes, paginas = [], sorted({self.onde[i][0] for i in range(ini, fim)})
        for p in paginas:
            indices = [i for i in range(ini, fim) if self.onde[i][0] == p]
            partes.append(self.textos[p][self.onde[indices[0]][1]:self.onde[indices[-1]][2]])
        return re.sub(r'\s+', ' ', ' '.join(re.sub(r'(\w)-\s*\n\s*(\w)', r'\1\2', t) for t in partes)), paginas


def _segmentos(texto):
    partes = [p.strip(' ,.;:') for p in CORTE.split(texto)]
    longas = [p for p in partes if len(p.split()) >= 3]
    return longas or [p for p in partes if p]


def _na_obra(texto_obra, segmentos, banco):
    achados = [texto_obra.achar(s) for s in segmentos]
    if any(a is None for a in achados):
        return None
    recortes = [texto_obra.recorte(a[1], a[2]) for a in achados]
    peso = sum(len(s) for s in segmentos)
    paginas = [p for _, ps in recortes for p in ps]
    impressa = N.numeracao(texto_obra.obra, banco)
    return {'score': sum(a[0]*len(s) for a, s in zip(achados, segmentos))/peso,
            'trecho': ' […] '.join(r for r, _ in recortes), 'pdf_pag': paginas[0],
            'impressas': [impressa(p) for p in dict.fromkeys(paginas)]}


def _julgar(cit, obras, textos, banco, registros):
    item = {'texto': cit['texto'], 'chave': cit['chave'], 'linha': cit['linha'], 'arquivo': cit['arquivo'],
            'pagina': '–'.join(dict.fromkeys(cit['paginas'])) if cit['paginas'] else cit['local'], 'comparado': cit['original'] or cit['texto']}
    if not obras:
        return dict(item, nivel='sem', rotulo=tr('No PDF'), explica=tr('This work is not in your library with a PDF, or it was not recognized.'))
    if not cit['original'] and cit['traduzida']:
        return dict(item, nivel='sem', rotulo=tr('Translated'), explica=tr('The citation does not include the original text, so there is nothing to compare with the PDF.'))
    segmentos = _segmentos(item['comparado'])
    if sum(len(s.split()) for s in segmentos) < 3:
        return dict(item, nivel='sem', rotulo=tr('Too short'), explica=tr('Fewer than three words: it cannot be checked reliably.'))
    candidatos = []
    for o in obras:
        r = _na_obra(textos(o), segmentos, banco)
        if r:
            paginas_certas = bool(cit['paginas']) and any(str(n) in r['impressas'] for n in range(int(cit['paginas'][0]), int(cit['paginas'][1])+1))
            candidatos.append((round(r['score'], 2), paginas_certas, o, r))
    if not candidatos or max(c[0] for c in candidatos) < .6:
        return dict(item, nivel='atencao', rotulo=tr('Not found'), explica=tr('This text was not found in the PDF of the cited work. It may be another edition or translation, '
                                                                          'a PDF with poor text, or a misattributed quotation.'))
    _, certa, obra, r = max(candidatos, key=lambda c: (c[0], c[1]))
    impressa = '-'.join(dict.fromkeys(x for x in (r['impressas'][0], r['impressas'][-1]) if x))
    item['passagem'] = {'obra': obra, 'pdf_pag': r['pdf_pag'], 'impressa': impressa, 'trecho': r['trecho']}
    item['achado'], item['achada_em'] = r['trecho'], impressa
    igual = r['score'] >= .995
    onde = (tr('p. {n} of your PDF').format(n=impressa) if impressa else
            tr('page {n} of the PDF file (printed number not detected)').format(n=r['pdf_pag']))
    s = E.situacao(obra, registros)
    dados = ', '.join(x for x in (obra.get('editora'), str(obra.get('ano') or '')) if x)
    edicao = (tr(' Note: this PDF is a different edition ({details}) from the one in your .bib file.').format(details=dados) if not s['existe'] else
              tr(' Zotero does not say which edition this PDF is; in another edition the page numbers change.') if s['incerta'] else '')
    if not igual:
        return dict(item, nivel='atencao', rotulo=tr('Text differs'), explica=tr('It is on {where}, with differences. See below.').format(where=onde)+edicao)
    if cit['paginas'] and impressa and not certa:
        return dict(item, nivel='atencao', rotulo=tr('Different page'), explica=tr('The text matches, but it is on {where}; the citation says p. {n}.').format(where=onde, n=item['pagina'])+edicao)
    if cit['paginas'] and not impressa:
        return dict(item, nivel='certo', rotulo=tr('Text matches'), explica=tr('The text matches. It is on {where}; check the page in the citation.').format(where=onde)+edicao)
    if not s['existe']:
        return dict(item, nivel='atencao', rotulo=tr('Other edition'), explica=tr('The text matches. It is on {where}.').format(where=onde)+edicao)
    return dict(item, nivel='certo', rotulo=tr('Matches'), explica=(tr('Text and page match: {where}.') if certa else tr('The text matches. It is on {where}.')).format(where=onde))


def conferir_livro(banco=N.BANCO, pasta=None, bib=None):
    pasta = Path(pasta) if pasta else E.pasta_do_manuscrito()
    citacoes = []
    for arq in arquivos_tex(pasta):
        tex = arq.read_text(encoding='utf-8', errors='replace')
        linhas = tex.split('\n')
        for c in citacoes_do_tex(tex):
            c['arquivo'] = arq.name
            c['traduzida'] = bool(TRADUZIDA.search(linhas[c['linha']-1])) and not c['original']
            citacoes.append(c)
    registros = E.ler_registros(bib)
    por_chave = {}
    for o in N.listar_obras(banco):
        s = E.situacao(o, registros)
        for chave in [s['chave']] if s['existe'] else s['parecidas']:      # another edition still helps to locate
            por_chave.setdefault(chave, []).append(o)
    lidas = {}
    with N.conectar(banco) as c:
        def textos(o):
            if o['id'] not in lidas:
                lidas[o['id']] = TextoObra(o, c)
            return lidas[o['id']]
        return [_julgar(cit, por_chave.get(cit['chave'], []), textos, banco, registros) for cit in citacoes]


# ---------- presentation ----------
def _par_html(a, b, titulo_a, titulo_b):
    """Both texts with the different words highlighted. Punctuation and capitals do not count."""
    x, y = a.split(), b.split()
    chave = lambda w: re.sub(r'^\W+|\W+$', '', w.replace('’', "'")).casefold()
    m = difflib.SequenceMatcher(None, [chave(w) for w in x], [chave(w) for w in y], autojunk=False)
    marcar = lambda t, cor: f'<span style="background-color:{cor}">{html.escape(" ".join(t))}</span>'
    s, t = [], []
    iguais = True
    for tipo, i, j, k, l in m.get_opcodes():
        if tipo == 'equal' or not any(map(chave, x[i:j]+y[k:l])):
            s.append(html.escape(' '.join(x[i:j])))
            t.append(html.escape(' '.join(y[k:l])))
        else:
            iguais = False
            if j > i:
                s.append(marcar(x[i:j], '#ffd9d2'))
            if l > k:
                t.append(marcar(y[k:l], '#cfeed8'))
    if iguais:
        return f'<p style="color:{K.CERTO}">{tr("No different words.")}</p><p><b>{titulo_b}:</b> {" ".join(t)}</p>'
    return f'<p><b>{titulo_a}:</b> {" ".join(s)}</p><p><b>{titulo_b}:</b> {" ".join(t)}</p>'


def diferencas_html(colado, original):
    return _par_html(colado, re.sub(r'\s+', ' ', re.sub(r'(\w)-\s*\n\s*(\w)', r'\1\2', original)), tr('Your quotation'), tr('In the document'))


def detalhe_html(item):
    cor = {'certo': K.CERTO, 'atencao': K.AVISO}.get(item['nivel'], K.SUAVE)
    saida = (f'<p style="color:{cor}"><b>{html.escape(item["rotulo"])}.</b> {html.escape(item["explica"])}</p>')
    if item.get('achado') and item['rotulo'] != tr('Matches'):
        original = item['comparado'] != item['texto']
        saida += _par_html(CORTE.sub('[…]', item['comparado']), item['achado'], tr('Original text in your citation') if original else tr('In your text'), tr('In the PDF'))
    else:
        saida += f'<p>{html.escape(item["texto"])}</p>'
    return saida+f'<p style="color:{K.SUAVE}">{html.escape(item["chave"])} · {html.escape(item["arquivo"])}, {tr("line {n}").format(n=item["linha"])}</p>'
