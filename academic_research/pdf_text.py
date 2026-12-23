"""Text of the page with the box of each letter: selection, search highlight and location of passages."""
import difflib
import re
import statistics
from dataclasses import dataclass

from . import words as P
from . import tex as T

RETIRADA = '\ue000'          # private use position: never appears in a text
ROMANO = r'(?=[ivxlcdm]+$)m{0,4}(?:cm|cd|d?c{0,3})(?:xc|xl|l?x{0,3})(?:ix|iv|v?i{0,3})'


@dataclass(frozen=True)
class Palavra:
    texto: str
    caixa: tuple          # x0, y0, x1, y1 as a fraction of the page
    inicio: int
    fim: int
    linha: int
    bloco: int
    bordas: tuple = ()    # (left, right) of each letter; empty = splits the box evenly

    def limites(self, i):
        if len(self.bordas) == len(self.texto):
            return self.bordas[i]
        passo = (self.caixa[2]-self.caixa[0])/max(1, len(self.texto))
        return self.caixa[0]+i*passo, self.caixa[0]+(i+1)*passo


@dataclass(frozen=True)
class TextoPagina:
    texto: str = ''
    palavras: tuple = ()
    chamadas: frozenset = frozenset()      # positions of the superscript note numbers

    def linhas(self):
        grupos = {}
        for p in self.palavras:
            grupos.setdefault(p.linha, []).append(p)
        return list(grupos.values())

    def linhas_de_margem(self, zona=.12):
        """Text, without numbers, of the top and bottom lines (candidates for running header)."""
        saida = set()
        for ps in self.linhas():
            if max(p.caixa[3] for p in ps) < zona or min(p.caixa[1] for p in ps) > 1-zona:
                saida.add(sem_numeros(self.texto[ps[0].inicio:ps[-1].fim]))
        saida.discard('')
        return saida

    def bruto_selecionado(self, inicio, fim, cabecalhos=(), repetidas=()):
        """Text between two positions, without page number, running header or note marks."""
        inicio, fim = sorted((max(0, inicio), min(len(self.texto), fim)))
        texto = self._sem_chamadas(inicio, fim)
        conhecidos = {' '.join(s.casefold().split()) for s in cabecalhos if s}
        for ps in reversed(self.linhas()):
            a, b = ps[0].inicio, ps[-1].fim
            if not (inicio <= a and b <= fim):
                continue
            topo, pe = min(p.caixa[1] for p in ps), max(p.caixa[3] for p in ps)
            linha = ' '.join(self.texto[a:b].casefold().split())
            numero = re.fullmatch(r'\d{1,5}', linha) or re.fullmatch(ROMANO, linha)
            # Only whole lines in the margins; numbers in the body are content.
            if ((pe < .07 or topo > .93) and (numero or linha in conhecidos)
                    or (pe < .12 or topo > .88) and sem_numeros(linha) in repetidas):
                texto = texto[:a-inicio] + texto[b-inicio:]
        texto = re.sub(rf'\s*[(\[]{RETIRADA}+[)\]]', '', texto)          # “(52)” as a whole, not only the number
        return texto.replace(RETIRADA, '')

    def _sem_chamadas(self, inicio, fim):
        """Replaces each note mark with a sign of the same size, so that the positions stay valid."""
        if not any(inicio <= i < fim for i in self.chamadas):
            return self.texto[inicio:fim]
        return ''.join(RETIRADA if i in self.chamadas else self.texto[i] for i in range(inicio, fim))

    def selecionado(self, inicio, fim, vocabulario=(), cabecalhos=()):
        return T.texto_simples(self.bruto_selecionado(inicio, fim, cabecalhos), vocabulario)


def sem_numeros(linha):
    return ' '.join(re.sub(r'[\d|•·–—-]+', ' ', P.sem_acento(linha).casefold()).split())


def montar_texto(texto, medidas):
    """Groups the letters from Poppler into words, lines and blocks, in the reading order it returns."""
    n = len(medidas)//4
    if not texto or n < len(texto):
        return TextoPagina()
    partes, palavras, posicao, chamadas = [], [], 0, set()
    linha_id = bloco_id = 0
    anterior = None                       # (top, bottom, left) of the previous line
    indice = 0
    for bruta in texto.split('\n'):
        limpas, i = [], 0
        for m in re.finditer(r'\S+', bruta):
            a, b = indice+m.start(), indice+m.end()
            caixas = [medidas[4*k:4*k+4] for k in range(a, b)]
            xs = [min(c[0], c[2]) for c in caixas]
            xd = [max(c[0], c[2]) for c in caixas]
            caixa = (min(xs), min(min(c[1], c[3]) for c in caixas), max(xd), max(max(c[1], c[3]) for c in caixas))
            limpas.append((m[0], caixa, tuple(zip(xs, xd)), [(min(c[1], c[3]), max(c[1], c[3])) for c in caixas]))
        indice += len(bruta)+1
        if not limpas:
            continue
        topo, base = min(l[1][1] for l in limpas), max(l[1][3] for l in limpas)
        if anterior:
            altura = max(.004, min(base-topo, anterior[1]-anterior[0]))
            # Going up (new column) or skipping more than one blank line separates blocks.
            novo_bloco = base < anterior[0]+.5*altura or topo-anterior[1] > 1.2*altura
            bloco_id += novo_bloco
            separador = '\n\n' if novo_bloco else '\n'
            partes.append(separador)
            posicao += len(separador)
        anterior = (topo, base)
        sobrescritos = _sobrescritos(limpas)
        for k, (t, caixa, bordas, _) in enumerate(limpas):
            if k:
                partes.append(' ')
                posicao += 1
            palavras.append(Palavra(t, caixa, posicao, posicao+len(t), linha_id, bloco_id, bordas))
            partes.append(t)
            chamadas.update(posicao+i for i in sobrescritos[k])
            posicao += len(t)
        linha_id += 1
    return TextoPagina(''.join(partes), tuple(palavras), frozenset(chamadas))


def _sobrescritos(linha):
    """For each word of the line, the letters that are a note mark: smaller digits above the baseline."""
    letras = [l for _, _, _, ls in linha for l in ls]
    altura = statistics.median(b-a for a, b in letras)
    base = statistics.median(b for _, b in letras)
    saida = []
    for texto, _, _, ls in linha:
        pequenos = [i for i, (c, (a, b)) in enumerate(zip(texto, ls)) if b-a < .8*altura and b < base-.2*altura]
        if not any(texto[i].isdigit() for i in pequenos) or any(not (texto[i].isdigit() or texto[i] in ',;-–*') for i in pequenos):
            saida.append([])
            continue
        antes = texto[:pequenos[0]]
        # m², cm³ and 10² are content, not notes.
        saida.append([] if antes[-1:].isdigit() or antes.isalpha() and len(antes) <= 2 else pequenos)
    return saida


def _fichas(pagina, idioma=None):
    """Stems of the page and, for each one, the words (boxes) it came from."""
    fichas, origens = [], []
    ps = pagina.palavras
    i = 0
    while i < len(ps):
        texto, indices = ps[i].texto.replace('\u00ad', '-') if ps[i].texto.endswith('\u00ad') else ps[i].texto, (i,)
        # A word broken between lines takes two boxes, but is a single token.
        if texto.endswith('-') and len(texto) > 1 and i+1 < len(ps) and ps[i+1].linha != ps[i].linha:
            texto = texto[:-1] + ps[i+1].texto
            indices = (i, i+1)
        rs = P.radicais(texto, idioma)
        fichas.extend(rs)
        origens.extend([indices]*len(rs))
        i += len(indices)
    return fichas, origens


def palavras_marcadas(pagina, alvos, idioma=None):
    """Indexes of the words that form complete sequences of the searched stems."""
    alternativas = {((a,) if isinstance(a, str) else tuple(a)) for a in alvos if a}
    if not alternativas or not pagina.palavras:
        return []
    fichas, origens = _fichas(pagina, idioma)
    marcadas = set()
    for a in alternativas:
        for i in P._posicoes(fichas, [a]):
            for indices in origens[i:i+len(a)]:
                marcadas.update(indices)
    return sorted(marcadas)


def palavras_do_trecho(pagina, radicais, minimo=4, idioma=None):
    """Where a stored passage is on the page, even when cut between pages or with small differences."""
    radicais = [r for r in radicais if r]
    if not radicais or not pagina.palavras:
        return []
    fichas, origens = _fichas(pagina, idioma)
    comparador = difflib.SequenceMatcher(None, fichas, radicais, autojunk=False)
    maior = comparador.find_longest_match()
    if maior.size < min(minimo, len(radicais)):
        return []
    marcadas = set()
    # From the best match, accepts only neighbours in the same region: avoids marking loose words.
    a0, a1 = maior.a-maior.b-12, maior.a+(len(radicais)-maior.b)+12
    for bloco in comparador.get_matching_blocks():
        if bloco.size >= min(3, len(radicais)) and a0 <= bloco.a and bloco.a+bloco.size <= a1:
            for indices in origens[bloco.a:bloco.a+bloco.size]:
                marcadas.update(indices)
    for indices in origens[maior.a:maior.a+maior.size]:
        marcadas.update(indices)
    return sorted(marcadas)
