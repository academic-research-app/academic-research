"""Text extracted from a PDF, ready to paste into LaTeX. The input is text, never TeX code."""
import re
import unicodedata


ESPECIAIS = {'\\': r'\textbackslash{}', '&': r'\&', '%': r'\%',
             '$': r'\$', '#': r'\#', '_': r'\_', '{': r'\{', '}': r'\}',
             '~': r'\textasciitilde{}', '^': r'\textasciicircum{}'}
TIPOGRAFIA = str.maketrans({'“': '"', '”': '"', '„': '"', '«': '"', '»': '"',
                          '‘': "'", '’': "'", '‚': "'",
                          **{c: unicodedata.normalize('NFKC', c) for c in 'ﬀﬁﬂﬃﬄﬅﬆ'}})
PARTIDA = re.compile(r"([^\W\d_]+(?:-[^\W\d_]+)*)-([ \t]*\n[ \t]*)([^\W\d_]+)")
# Conservative evidence when the whole spelling does not appear in the database.
COMPOSTAS = {'além', 'aquém', 'bem', 'mal', 'ex', 'vice', 'recém', 'pós', 'pré', 'pró', 'self', 'well'}
GRAFIAS_COMPOSTAS = {'guarda-chuva', 'guarda-roupa', 'arco-íris', 'couve-flor',
                    'segunda-feira', 'terça-feira', 'quarta-feira', 'quinta-feira', 'sexta-feira'}


def escapar(texto):
    """Literal escape (also used in the bibliographic fields)."""
    return ''.join(ESPECIAIS.get(c, c) for c in str(texto or ''))


LETRA_SOLTA = re.compile(r'(?<![\w.])([A-ZÀ-Ý]) ([a-zà-ÿ]{3,})(?!\w)')


def juntar_letra_solta(texto, e_uma_palavra):
    """“E studos” → “Estudos”. The work itself decides whether it is a single word."""
    return LETRA_SOLTA.sub(lambda m: m[1]+m[2] if e_uma_palavra(m[1], m[2]) else m[0], texto)


def sem_chamadas(texto):
    """Removes note numbers stuck to the punctuation (“organic life.16 19”), when there is only text, without the page."""
    texto = re.sub(r'(?<=[a-zà-ÿ]{4})\d{1,2}(?=[\s.,;:!?”"]|$)', '', texto)          # “Smith1 and”
    return re.sub(r'(?<=[^\W\d_]{4})([.,;:!?]["”»)]?|["”»)][.,;]?)\d{1,3}(?:(?:[ ,]+\d{1,3})+(?=\s*$|\s+[A-ZÀ-Ý“"]))?(?=\s|$)', r'\1', texto)


MARCADOR = re.compile(r'(?:(?<=\s)|^)[•▪■●◦‣➢➤►]\s+')
ASPA_MARCADOR = re.compile(r'(?:(?<=\s)|^)»\s+')


def texto_simples(texto, vocabulario=()):
    """Joins lines without changing case. Two line breaks prevent joining between blocks."""
    texto = str(texto or '').replace('\r\n', '\n').replace('\r', '\n')
    texto = unicodedata.normalize('NFC', texto).translate(
        {ord(c): unicodedata.normalize('NFKC', c) for c in 'ﬀﬁﬂﬃﬄﬅﬆ'})
    # A soft hyphen at a line break is always editorial, even in compound words.
    texto = re.sub(r'\u00ad[ \t]*\n(?!\n)[ \t]*', '', texto).replace('\u00ad', '')
    conhecidas = {unicodedata.normalize('NFC', p).casefold() for p in vocabulario}
    def unir(m):
        a, b = m[1], m[3]
        composta, unida = a+'-'+b, a+b
        if composta.casefold() in conhecidas:
            return composta
        if unida.casefold() in conhecidas:
            return unida
        if (composta.casefold() in GRAFIAS_COMPOSTAS or
                a.casefold() in COMPOSTAS or '-' in a or b[0].isupper()):
            return composta
        return unida
    # A word may be split over three lines. Each step removes breaks.
    while PARTIDA.search(texto):
        texto = PARTIDA.sub(unir, texto)
    # Isolated numbers next to an explicit page change can be detected.
    texto = re.sub(r'(?m)^[ \t]*\d{1,5}[ \t]*\n?\f', '\f', texto)
    texto = re.sub(r'\f[ \t]*\n?[ \t]*\d{1,5}[ \t]*(?:\n|$)', '\f', texto)
    # A list marker is not text; a loose “»”, without the “«” that opens it, is also a marker.
    texto = MARCADOR.sub('', texto)
    if '«' not in texto:
        texto = ASPA_MARCADOR.sub('', texto)
    # Keeps NBSP for the TeX step; the rest becomes a plain space.
    return re.sub(r'[^\S\u00a0\u202f]+', ' ', texto).strip()


# How quotation marks are written: ``…'' works anywhere; the others need the csquotes package.
ESTILOS_ASPAS = ('tex', 'enquote', 'retas')


def _aspas(corpo, estilo, dentro):
    """Double quotes in the text, in the chosen style. dentro: the text itself goes inside quotation marks."""
    if estilo == 'retas' and not dentro:
        return ''.join(f'"{p}"' if i % 2 else p.replace('"', r'\textquotedbl{}') for i, p in enumerate(re.split(r'"([^"]*)"', corpo)))
    abre, fecha = {'tex': ('`', "'") if dentro else ('``', "''")}.get(estilo, (r'\enquote{', '}'))
    partes = re.split(r'"([^"]*)"', corpo)
    # An unpaired mark stays literal, so that it neither opens nor closes the quotation by mistake.
    solta = (lambda t: re.sub(r'(?<!\S)"', '``', t).replace('"', "''")) if estilo == 'tex' else (lambda t: t.replace('"', r'\textquotedbl{}'))
    return ''.join(abre+parte+fecha if i % 2 else solta(parte) for i, parte in enumerate(partes))


def _converter(texto, vocabulario=(), corte_inicio=False, corte_fim=False):
    texto = texto_simples(texto, vocabulario).translate(TIPOGRAFIA)
    # Ellipses at the ends come from the search summary ("… passage …"): they are not part of the quotation.
    texto = re.sub(r'^(?:[\s…]|\.\.\.)+|(?:[\s…]|\.\.\.)+$', '', texto)
    mapa = {**ESPECIAIS, '–': '--', '—': '---', '…': r'\ldots{}',
            '\u00a0': '~', '\u202f': '~'}
    # A single pass: commands introduced here are not escaped again.
    resultado = ''.join(mapa.get(c, c) for c in texto)
    if resultado and corte_inicio:
        resultado = r'[\ldots] ' + resultado
    if resultado and corte_fim:
        resultado += r' [\ldots]'
    return resultado


def converter(texto, vocabulario=(), aspas='retas', **cortes):
    return _aspas(_converter(texto, vocabulario, **cortes), aspas, False)


def citar(texto, nota, bloco=False, aspas='retas', **opcoes):
    """The quotation with its citation, which is already a LaTeX command; only the text is converted."""
    corpo = _converter(texto, **opcoes)
    if not corpo:
        return ''
    # Footnote marks touch the text; author-year or numeric citations need a space.
    nota = nota if re.match(r'\\(?:foot|super|smart)', nota) else ' '+nota
    if bloco:
        return '\\begin{quote}\n' + _aspas(corpo, aspas, False) + nota + '\n\\end{quote}'
    abre, fecha = {'tex': ('``', "''"), 'enquote': (r'\enquote{', '}')}.get(aspas, ('"', '"'))
    return abre + _aspas(corpo, aspas, True) + fecha + nota
