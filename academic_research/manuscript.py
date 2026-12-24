"""The LaTeX manuscript: files in reading order, chapters, direct quotations, title and .bib files. Read only."""
import os
import re
from bisect import bisect_right
from collections import Counter
from pathlib import Path

from . import core as N

CITA = re.compile(r'\\(?:footcite|cite|parencite|autocite|textcite|smartcite|supercite|footfullcite|fullcite|citep|citet|citealp|citealt)\*?'
                  r'((?:\[(?:[^\[\]{}]|\{[^{}]*\}|\[[^\]]*\])*\]){0,2})\{([^{}]+)\}')
CHAVES = re.compile(r'\\[a-zA-Z]*cite[a-zA-Z]*\*?(?:\[(?:[^\[\]{}]|\{[^{}]*\}|\[[^\]]*\])*\])*\{([^{}]+)\}')
# Folders of generated or old copies: their text is already in another file.
FORA = {'build', 'out', 'tmp', 'temp', 'old', 'backup', 'backups', 'archive'}
_ARG = r'\{((?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*)\}'                 # {…}, with up to two levels of braces inside
_OPCAO = r'\s*(?:\[(?:[^\[\]{}]|\{[^{}]*\})*\]\s*)?'
PASSO = re.compile(r'\\(?P<nivel>chapter|section)(?P<estrela>\*?)'+_OPCAO+_ARG.replace('(', '(?P<titulo>', 1)
                   + r'|\\(?:input|include|subfile)\s*\{(?P<arquivo>[^{}]+)\}|\\input\s+(?P<solto>[^\s{}\\]+)'
                   r'|\\(?:sub)?import\s*\{(?P<pasta>[^{}]*)\}\s*\{(?P<nele>[^{}]+)\}')
# A chapter that uses the subfiles class is part of the manuscript, not another document.
DOCUMENTO = re.compile(r'\\documentclass'+_OPCAO+r'\{(?!subfiles)')
BLOCO = r'(?:quote|quotation|displayquote)'
TRADUZIDA = re.compile(r'tradu[çc][ãa]o nossa|(?:our|my) (?:own )?translation|translat(?:ed|ion) by the authors?', re.I)
ORIGINAL = re.compile(r'(?:Texto original|Original text|Original|In the original):\s*', re.I)


# ---------- reading the TeX ----------
def apagar_comentarios(tex):
    """Replaces the comments with spaces: positions and lines stay the same."""
    return re.sub(r'(?<!\\)((?:\\\\)*)(%.*)', lambda m: m[1]+' '*len(m[2]), tex)


def ler_texto(arquivo):
    """The file without comments. Old ones, in Latin-1, are also read."""
    try:
        dados = Path(arquivo).read_bytes()
    except OSError:
        return ''
    try:
        tex = dados.decode('utf-8')
    except UnicodeDecodeError:
        tex = dados.decode('cp1252', 'replace')
    return apagar_comentarios(tex.replace('\r\n', '\n').replace('\r', '\n'))


def limpar_tex(tex):
    """Running text as the reader sees it: without notes, indexes, comments or commands."""
    t = CITA.sub('', apagar_comentarios(tex))
    t = re.sub(r'\\(?:index|label|footnote|thanks|todo)\{(?:[^{}]|\{[^{}]*\})*\}', '', t)
    t = re.sub(r'\\(?:begin|end)\{[^{}]*\}', ' ', t)
    t = re.sub(r'\\texorpdfstring\s*'+_ARG+r'\s*'+_ARG, r'\2', t)
    t = re.sub(r'\\\\\*?(?:\[[^\]]*\])?', ' ', t)
    t = re.sub(r'\\(?:ldots|dots|textellipsis)(?:\{\})?', '…', t)
    t = re.sub(r'\\textquotedbl(?:\{\})?', '"', t)
    t = t.replace('``', '“').replace("''", '”').replace('---', '—').replace('--', '–').replace('~', ' ')
    for _ in range(4):                                  # \enquote{\emph{…}} and the like
        t = re.sub(r'\\enquote\{([^{}]*)\}', r'“\1”', t)
        t = re.sub(r'\\[a-zA-Z]+\*?(?:\[[^\]]*\])?\{([^{}]*)\}', r'\1', t)
    t = re.sub(r'\\([&%$#_{}])', r'\1', t)
    t = re.sub(r'\\[a-zA-Z]+\s?', '', t).replace('{', '').replace('}', '')
    return re.sub(r'\s+', ' ', t).strip()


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


# Where the sentence of a paraphrase cannot come from: another paragraph, item, heading, block or note.
CORTE_PARAFRASE = re.compile(r'\n\s*\n|\\(?:item|par)\b|\\(?:chapter|(?:sub)*section|paragraph)\*?(?:\[[^\]]*\])?\{(?:[^{}]|\{[^{}]*\})*\}|\\(?:begin|end)\{[^{}]*\}')
FRASE = re.compile(r'(?<=[.!?…])["”’)\]]*\s+(?=["“‘(]?[^\W\d_a-zß-öø-ÿ])')


def _trecho_parafraseado(antes):
    """The last sentences before the citation, in the same paragraph and after the previous citation: what it supports."""
    antes = CORTE_PARAFRASE.split(antes)[-1]
    # The page of the previous citation supports what came before it.
    partes = [limpar_tex(p) for p in CITA.split(antes)[::3]]
    texto = partes[-1].lstrip(' .,;:')
    if len(texto.split()) < 6:                             # the note comes right after another one: both support the same sentence
        texto = ' '.join(partes).strip()
    frases = [f for f in FRASE.split(texto) if f.strip()]
    return ' '.join(frases[-2:]).strip()


def citacoes_do_tex(tex, parafrases=False):
    """[{texto, original, chave, paginas, local, pagina, pos, linha}] of the direct quotations, in the order of the file.
    With parafrases, of the citations that go with the author's own words."""
    tex = apagar_comentarios(tex)
    saida = []
    for m in CITA.finditer(tex):
        citado = _trecho_citado(tex[max(0, m.start()-6000):m.start()])
        if parafrases:
            texto = '' if citado else _trecho_parafraseado(tex[max(0, m.start()-4000):m.start()])
            nota = (re.findall(r'\[((?:[^\[\]{}]|\{[^{}]*\}|\[[^\]]*\])*)\]', m[1]) or [''])[-1]
            chaves = [k.strip() for k in m[2].split(',') if k.strip()]
            for chave in chaves if len(texto.split()) >= 4 else ():
                local, original = (ORIGINAL.split(nota, maxsplit=1)+[''])[:2]
                paginas, local = _pagina(local) if chave == chaves[-1] else None, limpar_tex(local).strip(' .')
                saida.append({'texto': texto, 'original': limpar_tex(original), 'chave': chave, 'paginas': paginas, 'local': local, 'parafrase': True,
                              'pagina': '–'.join(dict.fromkeys(paginas)) if paginas else local, 'pos': m.start(), 'linha': tex.count('\n', 0, m.start())+1})
            continue
        if not citado:
            continue
        opcoes = re.findall(r'\[((?:[^\[\]{}]|\{[^{}]*\}|\[[^\]]*\])*)\]', m[1])
        nota = opcoes[-1] if opcoes else ''
        local, original = (ORIGINAL.split(nota, maxsplit=1)+[''])[:2]
        paginas, local = _pagina(local), limpar_tex(local).strip(' .')
        saida.append({'texto': limpar_tex(citado), 'original': limpar_tex(original), 'chave': m[2].split(',')[0].strip(),
                      'paginas': paginas, 'local': local, 'pagina': '–'.join(dict.fromkeys(paginas)) if paginas else local,
                      'pos': m.start(), 'linha': tex.count('\n', 0, m.start())+1})
    return saida


def identidade(citacao):
    """What decides the result of the check. The line changes with every new paragraph; this does not."""
    return tuple(citacao[k] for k in ('chave', 'texto', 'original', 'paginas', 'local', 'traduzida'))


# ---------- files of the manuscript ----------
def _varrer(pasta, profundidade=4):
    """The .tex files of the folder and its subfolders, except the hidden ones and those with copies."""
    if Path.home().is_relative_to(pasta):               # the home folder is too broad: only the files directly in it
        profundidade = 0
    achados = []
    for raiz, pastas, nomes in os.walk(pasta):
        nivel = len(Path(raiz).relative_to(pasta).parts)
        pastas[:] = [] if nivel >= profundidade else sorted(p for p in pastas if not _ignorada(p))
        achados += [Path(raiz)/n for n in sorted(nomes) if n.endswith('.tex')]
    return achados


def _ignorada(nome):
    return nome.startswith(('.', '_')) or nome.casefold() in FORA


class Manuscrito:
    """The .tex files of a folder, read once.

    arquivos: in the reading order of the main document; at the end, those it does not include.
    nivel: 'chapter' in a book, 'section' in an article, None if there are no headings.
    capitulos: [{titulo, tipo}], without repeated titles. The type is 'numerado', 'estrela' (\\chapter*) or 'arquivo'
    (text that comes before the first heading).
    """
    def __init__(self, pasta):
        self.pasta = Path(os.path.abspath(os.path.expanduser(pasta)))
        self.textos = {a: ler_texto(a) for a in _varrer(self.pasta)}
        documentos = [a for a, tex in self.textos.items() if DOCUMENTO.search(tex)]
        na_pasta = [a for a in documentos if a.parent == self.pasta]
        self._vistos = set()
        # Without a main document in the folder itself, those of the subfolders are used.
        self.percursos = {a: list(self._percorrer(a, a)) for a in na_pasta or documentos if a not in self._vistos}
        # A subfolder with its own document, which the main one does not include, is another work: old version, slides, template.
        outros = {a.parent for a in documentos if a not in self._vistos}
        for a in list(self.textos):
            if a not in self._vistos and outros.isdisjoint(a.parents):
                self.percursos[a] = list(self._percorrer(a, a))
        passos = [p for percurso in self.percursos.values() for p in percurso]
        self.arquivos = list(dict.fromkeys(arquivo for arquivo, _, _ in passos))
        self.nivel = next((n for n in ('chapter', 'section') if any(m and m['nivel'] == n for _, _, m in passos)), None)
        self.capitulos, self._marcas, self._repetidos = [], {}, Counter()
        for percurso in self.percursos.values():
            self._marcar(percurso)

    def _percorrer(self, arquivo, raiz):
        """(file, position, heading or None) in reading order, going into the included files."""
        self._vistos.add(arquivo)
        yield arquivo, 0, None
        for m in PASSO.finditer(self.textos[arquivo]):
            if m['nivel']:
                if '#' not in m['titulo']:             # \newcommand{\mychapter}[1]{\chapter{#1}} is only a definition
                    yield arquivo, m.start(), m
                continue
            filho = self._incluido(m, arquivo, raiz)
            if filho and filho not in self._vistos:
                yield from self._percorrer(filho, raiz)
                yield arquivo, m.end(), None

    def _incluido(self, m, arquivo, raiz):
        nome = (m['arquivo'] or m['solto'] or os.path.join(m['pasta'], m['nele'])).strip().strip('"')
        for base in dict.fromkeys((raiz.parent, arquivo.parent)):
            for final in ('.tex', ''):
                alvo = Path(os.path.normpath(base/(nome+final)))
                if alvo not in self.textos and alvo.suffix == '.tex' and os.path.isfile(alvo):
                    # Files outside the folder of the manuscript also count, except generated copies (build/chapter.tex).
                    if any(p != '..' and _ignorada(p) for p in Path(os.path.relpath(alvo, base)).parts[:-1]):
                        return None
                    self.textos[alvo] = ler_texto(alvo)
                if alvo in self.textos:
                    return alvo
        return None

    def _marcar(self, percurso):
        """Records the chapter in which each piece of each file starts."""
        atual, proprios = None, {}
        for arquivo, pos, m in percurso:
            if m and m['nivel'] == self.nivel:
                atual = self._capitulo(limpar_tex(m['titulo']) or '?', 'estrela' if m['estrela'] else 'numerado')
            if atual is None and arquivo not in proprios:
                proprios[arquivo] = self._capitulo(self.rotulo(arquivo), 'arquivo')
            self._marcas.setdefault(arquivo, []).append((pos, proprios[arquivo] if atual is None else atual))

    def _capitulo(self, titulo, tipo):
        self._repetidos[titulo] += 1
        if self._repetidos[titulo] > 1:                 # two parts may each have an “Introduction”
            titulo = f'{titulo} · {self._repetidos[titulo]}'
        self.capitulos.append({'titulo': titulo, 'tipo': tipo})
        return titulo

    def capitulo_em(self, arquivo, pos):
        marcas = self._marcas[arquivo]
        return marcas[bisect_right(marcas, pos, key=lambda m: m[0])-1][1]

    def rotulo(self, arquivo):
        """The name of the file; with its folder, if there is another with the same name."""
        if sum(a.name == arquivo.name for a in self.textos) > 1:
            return Path(os.path.relpath(arquivo, self.pasta)).as_posix()
        return arquivo.name

    def citacoes(self, parafrases=False):
        """The direct quotations (or the paraphrases) in reading order, with file, line and title of the chapter."""
        saida = []
        for arquivo in self.arquivos:
            tex = self.textos[arquivo]
            linhas = tex.split('\n')
            for c in citacoes_do_tex(tex, parafrases):
                c['caminho'] = str(arquivo)
                c['arquivo'], c['capitulo'] = self.rotulo(arquivo), self.capitulo_em(arquivo, c['pos'])
                c['traduzida'] = not parafrases and bool(TRADUZIDA.search(linhas[c['linha']-1])) and not c['original']
                saida.append(c)
        return saida

    def notas(self):
        """How many times the text cites a work, including the paraphrases."""
        return sum(len(CITA.findall(self.textos[a])) for a in self.arquivos)

    def chaves(self):
        """All the keys cited, with any citation command."""
        return {k.strip() for a in self.arquivos for nomes in CHAVES.findall(self.textos[a]) for k in nomes.split(',') if k.strip()}

    def palavras(self):
        """The words of the whole text, without accents or punctuation, to find out what is already in it."""
        return N.normalizar(' '.join(limpar_tex(self.textos[a]) for a in self.arquivos))

    # ---------- title and bibliography ----------
    def _do_documento(self, raiz):
        return '\n'.join(self.textos[a] for a in dict.fromkeys(a for a, _, _ in self.percursos[raiz]))

    def documentos(self):
        return [a for a in self.percursos if DOCUMENTO.search(self.textos[a])]

    def pastas(self):
        """The folders with a main document, except those inside another one of the list."""
        todas = {a.parent for a in self.documentos()}
        return sorted((p for p in todas if todas.isdisjoint(p.parents)), key=lambda p: (len(p.parts), str(p).casefold()))

    def nome(self):
        """The title of the manuscript, as it is in the TeX; without one, or with more than one, the name of the folder."""
        nomes = {titulo for raiz in self.documentos() if (titulo := _titulo(self._do_documento(raiz)))}
        return nomes.pop() if len(nomes) == 1 else self.pasta.name

    def bibs(self):
        """The .bib files the TeX uses, in order. Empty if it does not indicate any that exists."""
        achados = []
        for raiz in self.documentos():
            tex = self._do_documento(raiz)
            # They may be indicated in a package of the manuscript itself, such as misc/bibliography.sty.
            for nomes in re.findall(r'\\(?:usepackage|RequirePackage)'+_OPCAO+r'\{([^{}]+)\}', tex):
                tex += ''.join('\n'+ler_texto(raiz.parent/f'{n.strip()}.sty') for n in nomes.split(','))
            for nomes in re.findall(r'\\(?:addbibresource|bibliography)'+_OPCAO+r'\{([^{}]+)\}', tex):
                for nome in nomes.replace(r'\jobname', raiz.stem).split(','):
                    alvo = Path(os.path.normpath(raiz.parent/os.path.expanduser(nome.strip())))
                    achados.append(alvo if alvo.suffix == '.bib' else alvo.with_name(alvo.name+'.bib'))
        return [b for b in dict.fromkeys(achados) if os.path.isfile(b)]


def ler(pasta):
    """What the window needs to know about the manuscript, read at once."""
    m = Manuscrito(pasta)
    return {'nome': m.nome(), 'nivel': m.nivel, 'capitulos': m.capitulos, 'citacoes': m.citacoes(), 'parafrases': m.citacoes(True), 'notas': m.notas(),
            'arquivos': len(m.arquivos), 'bibs': m.bibs(), 'chaves': m.chaves(), 'texto': m.palavras(),
            'versao': hash(tuple(m.textos[a] for a in m.arquivos))}


def recortar(citacoes, capitulo=None, obra=None):
    """Only the quotations of this chapter and of this work; empty means all."""
    return [c for c in citacoes if (not capitulo or c['capitulo'] == capitulo) and (not obra or c['chave'] == obra)]


def _titulo(tex):
    m = re.search(r'\\title'+_OPCAO+_ARG, tex) or re.search(r'pdftitle\s*=\s*'+_ARG, tex)
    if not m:
        return ''
    # The title may come from a command of the manuscript itself: pdftitle={\BookTitle}.
    comandos = dict(re.findall(r'\\(?:(?:re)?newcommand|providecommand|def)\s*\*?\s*\{?\\([a-zA-Z]+)\}?\s*'+_ARG, tex))
    titulo = m[1]
    for _ in range(5):
        titulo = re.sub(r'\\([a-zA-Z]+)(?:\{\})?', lambda c: comandos.get(c[1], c[0]), titulo)
    return limpar_tex(titulo)
