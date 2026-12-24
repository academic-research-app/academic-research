"""Compares the quotations of the manuscript (.tex) with the text of the PDFs. Read only: nothing is changed."""
import difflib
import html
import re
from bisect import bisect_right
from collections import Counter

from . import colors as K
from . import export as E
from . import core as N
from .i18n import tr
from .manuscript import Manuscrito, identidade

CORTE = re.compile(r'\[[^\]]*\]|…|\.\.\.')


# ---------- searching inside a work ----------
class TextoObra:
    """All the words of a work in sequence, to find passages that cross pages."""
    def __init__(self, obra, c):
        self.obra, self.c, self.palavras, self.paginas, self.inicios = obra, c, [], [], []
        # The words come clean from the index; the text as printed is read only for the pages of the passage found.
        for r in c.execute('SELECT p.id,p.pdf_pag,n.texto FROM paginas p JOIN paginas_norm n ON n.rowid=p.id '
                           'WHERE p.obra_id=? ORDER BY p.pdf_pag', (obra['id'],)):
            self.paginas.append((r[0], r[1]))
            self.inicios.append(len(self.palavras))
            self.palavras += r[2].split()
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
        """The passage as printed, and the PDF pages where it is."""
        partes, paginas = [], []
        for i in range(bisect_right(self.inicios, ini)-1, bisect_right(self.inicios, fim-1)):
            ident, pdf = self.paginas[i]
            texto = self.c.execute('SELECT texto FROM paginas WHERE id=?', (ident,)).fetchone()[0]
            palavras = N.palavras_originais_normalizadas(texto)[max(0, ini-self.inicios[i]):fim-self.inicios[i]]
            if palavras:
                partes.append(texto[palavras[0][1]:palavras[-1][2]])
                paginas.append(pdf)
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
    item = {'comparado': cit['original'] or cit['texto']}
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
        return dict(item, nivel='atencao', rotulo=tr('Different page'), explica=tr('The text matches, but it is on {where}; the citation says p. {n}.').format(where=onde, n=cit['pagina'])+edicao)
    if cit['paginas'] and not impressa:
        return dict(item, nivel='certo', rotulo=tr('Text matches'), explica=tr('The text matches. It is on {where}; check the page in the citation.').format(where=onde)+edicao)
    if not s['existe']:
        return dict(item, nivel='atencao', rotulo=tr('Other edition'), explica=tr('The text matches. It is on {where}.').format(where=onde)+edicao)
    return dict(item, nivel='certo', rotulo=tr('Matches'), explica=(tr('Text and page match: {where}.') if certa else tr('The text matches. It is on {where}.')).format(where=onde))


def conferir_citacoes(citacoes, banco=N.BANCO, registros=None, andamento=lambda feitas: None, parar=lambda: False):
    """{identity of the quotation: result}. If `parar` says yes halfway, returns what is ready."""
    N.preparar_conferencia(banco)
    registros = E.ler_registros() if registros is None else registros
    por_chave, grupos, saida, feitas = {}, {}, {}, 0
    for o in N.listar_obras(banco):
        s = E.situacao(o, registros)
        for chave in [s['chave']] if s['existe'] else s['parecidas']:      # another edition still helps to locate
            por_chave.setdefault(chave, []).append(o)
    for cit in citacoes:
        grupos.setdefault(cit['chave'], []).append(cit)
    with N.conectar(banco) as c:
        for chave, grupo in grupos.items():
            lidas = {}                                  # only the works of this key are kept in memory

            def textos(o):
                if o['id'] not in lidas:
                    lidas[o['id']] = TextoObra(o, c)
                return lidas[o['id']]
            for cit in grupo:
                if parar():
                    return saida
                if identidade(cit) not in saida:
                    saida[identidade(cit)] = _julgar(cit, por_chave.get(chave, []), textos, banco, registros)
                feitas += 1
                andamento(feitas)
    return saida


def conferir_livro(banco=N.BANCO, pasta=None, bib=None):
    """Checks every direct quotation of a manuscript, in reading order."""
    citacoes = Manuscrito(pasta or E.PASTA).citacoes()
    prontas = conferir_citacoes(citacoes, banco, E.ler_registros(bib))
    return [{**cit, **prontas[identidade(cit)]} for cit in citacoes]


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


A_CONFERIR = {'nivel': 'novo', 'rotulo': tr('To check'), 'explica': tr('This quotation has not been compared with the PDF yet.')}


def detalhe_html(item):
    cor = {'certo': K.CERTO, 'atencao': K.AVISO}.get(item['nivel'], K.SUAVE)
    saida = (f'<p style="color:{cor}"><b>{html.escape(item["rotulo"])}.</b> {html.escape(item["explica"])}</p>')
    if item.get('achado') and item['rotulo'] != tr('Matches'):
        original = item['comparado'] != item['texto']
        saida += _par_html(CORTE.sub('[…]', item['comparado']), item['achado'], tr('Original text in your citation') if original else tr('In your text'), tr('In the PDF'))
    else:
        saida += f'<p>{html.escape(item["texto"])}</p>'
    onde = [item['chave'], *([item['capitulo']] if item['capitulo'] != item['arquivo'] else []), f"{item['arquivo']}, {tr('line {n}').format(n=item['linha'])}"]
    return saida+f'<p style="color:{K.SUAVE}">{html.escape(" · ".join(onde))}</p>'
