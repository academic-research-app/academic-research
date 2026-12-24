"""Compares the quotations of the manuscript (.tex) with the text of the PDFs. Read only: nothing is changed."""
import difflib
import html
import json
import math
import re
from bisect import bisect_right
from collections import Counter

from . import colors as K
from . import export as E
from . import core as N
from . import words as P
from .i18n import tr
from .manuscript import Manuscrito, identidade

CORTE = re.compile(r'\[[^\]]*\]|…|\.\.\.')


# ---------- searching inside a work ----------
class TextoObra:
    """All the words of a work in sequence, to find passages that cross pages."""
    def __init__(self, obra, c, entre=(0, 10**9)):
        """entre: only these pages, when it is already known where to look."""
        self.obra, self.c, self.palavras, self.paginas, self.inicios = obra, c, [], [], []
        # The words come clean from the index; the text as printed is read only for the pages of the passage found.
        for r in c.execute('SELECT p.id,p.pdf_pag,n.texto FROM paginas p JOIN paginas_norm n ON n.rowid=p.id '
                           'WHERE p.obra_id=? AND p.pdf_pag BETWEEN ? AND ? ORDER BY p.pdf_pag', (obra['id'], *entre)):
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
        return dict(item, nivel='sem', sem_pdf=True, rotulo=tr('No PDF'), explica=tr('This work is not in your library with a PDF, or it was not recognized.'))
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
              tr(' The edition of this PDF is not known; in another edition the page numbers change.') if s['incerta'] else '')
    if not igual:
        return dict(item, nivel='atencao', rotulo=tr('Text differs'), explica=tr('It is on {where}, with differences. See below.').format(where=onde)+edicao)
    if cit['paginas'] and impressa and not certa:
        return dict(item, nivel='atencao', rotulo=tr('Different page'), explica=tr('The text matches, but it is on {where}; the citation says p. {n}.').format(where=onde, n=cit['pagina'])+edicao)
    if cit['paginas'] and not impressa:
        return dict(item, nivel='certo', rotulo=tr('Text matches'), explica=tr('The text matches. It is on {where}; check the page in the citation.').format(where=onde)+edicao)
    if not s['existe']:
        return dict(item, nivel='atencao', rotulo=tr('Other edition'), explica=tr('The text matches. It is on {where}.').format(where=onde)+edicao)
    return dict(item, nivel='certo', rotulo=tr('Matches'), explica=(tr('Text and page match: {where}.') if certa else tr('The text matches. It is on {where}.')).format(where=onde))


# ---------- paraphrases ----------
class PalavrasObra:
    """The stems of each page of a work, and how rare each one is in it."""
    def __init__(self, obra, c):
        self.obra, self.c = obra, c
        self.paginas = {r[0]: set(r[1].split()) for r in c.execute(
            'SELECT p.pdf_pag,f.stems FROM paginas p JOIN paginas_fts f ON f.rowid=p.id WHERE p.obra_id=?', (obra['id'],))}
        self.em_quantas = Counter(r for radicais in self.paginas.values() for r in radicais)

    def peso(self, radical):
        return math.log(1+len(self.paginas)/self.em_quantas[radical]) if self.em_quantas[radical] else 0

    def notas(self, alvo):
        """{page: score}: rare words in common are worth more; a long page does not win only for being long."""
        pesos = {r: self.peso(r) for r in alvo}
        return {p: sum(pesos[r] for r in alvo & radicais)/(1+.15*math.log(1+len(radicais))) for p, radicais in self.paginas.items()}

    def recorte(self, pagina, alvo, tamanho=75):
        """The piece of the page with most of the words in common."""
        texto = (self.c.execute('SELECT texto FROM paginas WHERE obra_id=? AND pdf_pag=?', (self.obra['id'], pagina)).fetchone() or [''])[0]
        palavras = [(m.start(), m.end(), P.radical(m[0], self.obra.get('idioma'))) for m in P.RE_PALAVRA.finditer(texto)]
        if not palavras:
            return ''
        notas = [sum(self.peso(r) for r in {r for _, _, r in palavras[i:i+tamanho]} & alvo) for i in range(0, max(1, len(palavras)-tamanho+1), 4)]
        i = 4*max(range(len(notas)), key=notas.__getitem__)
        trecho = texto[palavras[i][0]:palavras[min(i+tamanho, len(palavras))-1][1]]
        return re.sub(r'\s+', ' ', re.sub(r'(\w)-\s*\n\s*(\w)', r'\1\2', trecho))


def radicais_da_frase(texto, idioma=None):
    paradas = P.paradas({idioma, P.detectar_idioma([texto])})
    return {P.radical(w, idioma) for w in P.RE_PALAVRA.findall(texto) if len(w) > 2 and w.lower() not in paradas}


def _avaliar(cit, obras, contagem, banco):
    """Shows the cited page beside the sentence, and where else the work uses the same words. It never says that a paraphrase is wrong."""
    item = {'comparado': cit['texto']}
    obras = [contagem(o) for o in obras]
    obras = [o for o in obras if o.paginas]
    if not obras:
        return dict(item, nivel='sem', sem_pdf=True, rotulo=tr('No PDF'), explica=tr('This work is not in your library with a PDF, or it was not recognized.'))
    # With more than one copy, the one where the cited page exists and has more words in common.
    opcoes = []
    for o in obras:
        alvo, impressa = radicais_da_frase(cit['texto'], o.obra.get('idioma')), N.numeracao(o.obra, banco)
        numeros = {p: impressa(p) for p in o.paginas}
        citadas = [p for p, n in numeros.items() if n.isdigit() and cit['paginas'] and int(cit['paginas'][0]) <= int(n) <= int(cit['paginas'][1])]
        notas = o.notas(alvo)
        opcoes.append((bool(citadas), max((notas[p] for p in citadas), default=0), max(notas.values()), len(opcoes), o, alvo, numeros, citadas, notas))
    *_, o, alvo, numeros, citadas, notas = max(opcoes, key=lambda x: x[:4])
    passagem = lambda p: {'obra': o.obra, 'pdf_pag': p, 'impressa': numeros[p], 'trecho': o.recorte(p, alvo)}
    ordem = sorted((p for p in notas if notas[p] > 0), key=lambda p: (-notas[p], p))
    melhor = max(citadas, key=lambda p: notas[p]) if citadas else None
    item['radicais'], item['idioma'] = sorted(alvo), o.obra.get('idioma')
    item['outras'] = [passagem(p) for p in [p for p in ordem if p not in citadas][:4]]
    if melhor:
        item['passagem'] = passagem(melhor)
    if melhor and o.obra.get('idioma') and P.detectar_idioma([cit['texto']]) != o.obra['idioma']:
        item['outras'] = []                        # names and numbers in common do not tell which page it is
        return dict(item, nivel='sem', rotulo=tr('Other language'), explica=tr('The document is in another language, so few words can be compared. Read the cited page.'))
    if melhor and not ordem:
        return dict(item, nivel='sem', rotulo=tr('No words in common'), explica=tr('Nothing to compare: the work does not use the words of your sentence. Read the cited page.'))
    if not melhor:
        return dict(item, nivel='atencao', rotulo=tr('Page not located') if cit['paginas'] else tr('No page'), explica=_sem_pagina(cit))
    if ordem and (melhor in ordem[:3] or notas[melhor] >= .7*notas[ordem[0]]):
        return dict(item, nivel='perto', rotulo=tr('Page fits'), explica=tr('The cited page is one of those with most words in common with your sentence. Read it and decide.'))
    return dict(item, nivel='atencao', rotulo=tr('Look again'), explica=tr('Other pages have more words in common with your sentence than the cited one. This is only a clue: '
                                                                         'a good paraphrase changes the words.'))


def _sem_pagina(cit):
    if not cit['paginas']:
        return tr('The citation does not have a page number. These are the pages with most words in common with your sentence.')
    return tr('Page {n} was not located in this PDF: its numbering may be unknown, or it may be another edition. These are the pages with most words in '
              'common with your sentence.').format(n=cit['pagina'])


def marca_parafrase(cit):
    """What was approved: if the sentence or the page changes, it must be read again."""
    return json.dumps([cit['chave'], cit['pagina'], N.normalizar(cit['texto'])], ensure_ascii=False)


def _sem_entrada(chave, existentes):
    """A typing mistake in the key: LaTeX would print it in bold, or a question mark, in place of the reference."""
    parecida = difflib.get_close_matches(chave, existentes, 1, .75)
    return {'nivel': 'atencao', 'rotulo': tr('Not in .bib'), 'explica': tr('The key {key} is not in your .bib file.').format(key=chave)+(
        tr(' Did you mean {key}?').format(key=parecida[0]) if parecida else '')}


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
    principal = {k: k for k, _ in registros}
    for k, campos in registros:                         # biblatex accepts other names for the same entry
        principal.update({outro: k for outro in re.split(r'[\s,]+', campos.get('ids') or '') if outro and outro not in principal})
    with N.conectar(banco) as c:
        for chave, grupo in grupos.items():
            lidas, contadas = {}, {}                    # only the works of this key are kept in memory
            obras = por_chave.get(principal.get(chave, chave), [])
            desconhecida = _sem_entrada(chave, principal) if registros and not obras and chave not in principal else None

            def textos(o):
                if o['id'] not in lidas:
                    lidas[o['id']] = TextoObra(o, c)
                return lidas[o['id']]

            def contagem(o):
                if o['id'] not in contadas:
                    contadas[o['id']] = PalavrasObra(o, c)
                return contadas[o['id']]
            for cit in grupo:
                if parar():
                    return saida
                if desconhecida:
                    saida[identidade(cit)] = {'comparado': cit['original'] or cit['texto'], **desconhecida}
                elif identidade(cit) not in saida:
                    # A paraphrase whose note brings the original text can be compared word by word.
                    saida[identidade(cit)] = (_avaliar(cit, obras, contagem, banco) if cit.get('parafrase') and not cit['original'] else
                                              _julgar(cit, obras, textos, banco, registros))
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


PARAFRASE_NOVA = {'nivel': 'novo', 'rotulo': tr('To check'), 'explica': tr('This paraphrase has not been compared with the page yet.')}
APROVADA = {'nivel': 'certo', 'rotulo': tr('Read by you')}


def grifar_comuns(texto, radicais, idioma=None):
    """The text in HTML with the words that also appear on the other side."""
    saida, fim = [], 0
    for m in P.RE_PALAVRA.finditer(texto):
        if len(m[0]) > 2 and P.radical(m[0], idioma) in radicais:
            saida += [html.escape(texto[fim:m.start()]), f'<span style="background-color:{K.MARCA}">{html.escape(m[0])}</span>']
            fim = m.end()
    return ''.join(saida)+html.escape(texto[fim:])


def parafrase_html(item):
    """Your sentence, the cited page and the other pages, which can be clicked."""
    cor = {'certo': K.CERTO, 'atencao': K.AVISO, 'perto': K.DESTAQUE}.get(item['nivel'], K.SUAVE)
    radicais, idioma, p, outras = set(item.get('radicais', ())), item.get('idioma'), item.get('passagem'), item.get('outras', ())
    da_pagina = lambda x: tr('p. {n}').format(n=x['impressa']) if x['impressa'] else tr('page {n} of the PDF').format(n=x['pdf_pag'])
    la = {P.radical(w, idioma) for x in ([p] if p else outras) for w in P.RE_PALAVRA.findall(x['trecho'])}
    saida = f'<p style="color:{cor}"><b>{html.escape(item["rotulo"])}.</b> {html.escape(item.get("explica", ""))}</p>'
    saida += f'<p><b>{tr("Your sentence")}:</b> {grifar_comuns(item["texto"], radicais & la, idioma)}</p>'
    if p:
        saida += f'<p><b><a href="citada" style="color:{K.DESTAQUE}">{html.escape(da_pagina(p))}</a>:</b> … {grifar_comuns(p["trecho"], radicais, idioma)} …</p>'
    if outras:
        saida += f'<p><b>{tr("Other pages with these words")}:</b></p>' if p else ''
        for n, x in enumerate(outras[:4 if not p else 3]):
            saida += (f'<p style="margin-left:12px"><a href="outra:{n}" style="color:{K.DESTAQUE}"><b>{html.escape(da_pagina(x))}</b></a> … '
                      f'{grifar_comuns(" ".join(x["trecho"].split()[:45]), radicais, idioma)} …</p>')
    return saida+_origem_html(item)


def _origem_html(item):
    onde = [item['chave'], *([item['capitulo']] if item['capitulo'] != item['arquivo'] else [])]
    linha = f"{item['arquivo']}, {tr('line {n}').format(n=item['linha'])}"
    return (f'<p style="color:{K.SUAVE}">{html.escape(" · ".join(onde))} · '
            f'<a href="editor" style="color:{K.DESTAQUE}">{html.escape(linha)}</a></p>')


def detalhe_html(item):
    if item.get('parafrase') and not item.get('achado'):
        return parafrase_html(item)
    cor = {'certo': K.CERTO, 'atencao': K.AVISO}.get(item['nivel'], K.SUAVE)
    saida = (f'<p style="color:{cor}"><b>{html.escape(item["rotulo"])}.</b> {html.escape(item["explica"])}</p>')
    if item.get('sem_aspas') and N.normalizar(item['texto']) == N.normalizar(item['achado']):
        saida += f'<p><b>{tr("In your text")}:</b> {html.escape(item["texto"])}</p>'
    elif item.get('achado') and item['rotulo'] != tr('Matches'):
        original = item['comparado'] != item['texto']
        saida += _par_html(CORTE.sub('[…]', item['comparado']), item['achado'], tr('Original text in your citation') if original else tr('In your text'), tr('In the PDF'))
    else:
        saida += f'<p>{html.escape(item["texto"])}</p>'
    return saida+_origem_html(item)
