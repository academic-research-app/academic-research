"""Word search in the works of the library.

Everything is rules and word counting: stem of the word (snowball, in the language of each work),
synonym dictionary (synonyms.txt) and distance between the words on the page.
"""
import os
import re
import tempfile
import threading
import unicodedata
from pathlib import Path

import snowballstemmer

from . import settings as S
from .i18n import LANGUAGE

SINONIMOS = S.DATA/'synonyms.txt'
ZOTERO_STORAGE = S.zotero_folder()/'storage'


def criar_sinonimos():
    """First run: starts from the example dictionary in the interface language."""
    if not SINONIMOS.exists():
        exemplo = S.HERE/f'synonyms/{LANGUAGE}.txt'
        SINONIMOS.parent.mkdir(parents=True, exist_ok=True)
        SINONIMOS.write_text((exemplo if exemplo.exists() else S.HERE/'synonyms/en.txt').read_text(encoding='utf-8'), encoding='utf-8')


def salvar_sinonimos(texto, caminho=None):
    """Backup of the previous version and atomic replacement in the same folder."""
    caminho = Path(caminho) if caminho is not None else SINONIMOS
    def atomico(destino, dados):
        fd, nome = tempfile.mkstemp(prefix=destino.name+'.', dir=destino.parent)
        temporario = Path(nome)
        try:
            with os.fdopen(fd, 'wb') as f:
                f.write(dados)
                f.flush()
                os.fsync(f.fileno())
            temporario.replace(destino)
        finally:
            temporario.unlink(missing_ok=True)
    if caminho.exists():
        atomico(caminho.with_suffix(caminho.suffix+'.bak'), caminho.read_bytes())
    atomico(caminho, (texto.rstrip()+'\n').encode('utf-8'))


_local = threading.local()

# Linking words, ignored in a search. They also tell the language of a document.
PARADAS = {
    'english': """a an the of to in on for by with without from as at and or that this these those is are was were be been being it its
        their his her he she they we you i not no but if than then which who whom what when where how can could may might must should
        would will has have had do does did so such into about between among over under after before during more most less also""",
    'portuguese': """a o as os um uma uns umas de da do das dos em na no nas nos por para com sem sob sobre e ou que se ao aos à às
        pelo pela pelos pelas como mais menos muito seu sua seus suas ele ela eles elas após apos depois antes durante entre ate até
        ser estar ter haver foi são sao é era""",
    'spanish': """el la los las un una unos unas de del al en y o que se por para con sin sobre como más menos muy su sus es son fue
        era ser lo le les no ni pero si entre hasta desde durante después antes también este esta estos estas""",
    'french': """le la les un une des du de et ou que qui se par pour avec sans sur dans en au aux ce cette ces son sa ses leur leurs il
        elle ils elles est sont était être plus moins très ne pas mais si entre après avant pendant""",
    'german': """der die das den dem des ein eine einer eines einem einen und oder dass zu im in von mit ohne für auf an bei nach vor aus
        ist sind war waren sein nicht auch als wie sich es sie er wir ihr durch über unter zwischen während""",
    'italian': """il lo la i gli le un uno una di del della dei delle a al alla in nel nella e o che si per con senza su come più meno
        molto suo sua suoi sue è sono era essere non ma se tra fra dopo prima durante anche questo questa""",
}
PARADAS = {idioma: frozenset(lista.split()) for idioma, lista in PARADAS.items()}
IDIOMA_PADRAO = 'english'

# Words too common to be suggested as synonyms.
LIGACOES = frozenset("""ainda algum alguma alguns algumas aquela aquele aquelas aqueles aquilo assim através cada coisa coisas contudo dentro
    desde dessa desse desta deste disse dizer embora enquanto entanto então estava fazer foram havia isso lugar maior melhor mesma mesmo
    mesmas mesmos muita muitas muitos nada nenhum nessa nesse nesta neste nossa nosso nossas nossos nunca onde outra outro outras outros
    pergunta pode podem poder pois porque portanto porém primeira primeiro quais quando quanto quase quem segundo sempre sendo senão seria
    sobretudo sejam talvez tanto tempo tinha toda todas todavia todo todos tudo vezes visto você vocês
    across again against almost although always among another because became become below best both cannot case cases certain different each
    either enough even every example first further given great however including instead itself just large last later least like likely made
    make making many much near nearly need needs never number often once only other others otherwise part perhaps possible rather second
    seem seems several shown similar since some still taken there therefore thing things through thus together toward towards until used
    using various very well whereas whether while whose within years respectively""".split())


def paradas(idiomas=(None,)):
    return frozenset().union(*(PARADAS.get(i or IDIOMA_PADRAO, ()) for i in idiomas))


def detectar_idioma(textos):
    """The language whose linking words appear most in the document."""
    palavras = [w.lower() for t in textos for w in RE_PALAVRA.findall(t[:3000])]
    votos = {idioma: sum(w in lista for w in palavras) for idioma, lista in PARADAS.items()}
    melhor = max(votos, key=votos.get)
    return melhor if votos[melhor] >= 5 else IDIOMA_PADRAO


def _stemmer(idioma=None):
    if not hasattr(_local, 's'):
        _local.s = {}
    idioma = idioma or IDIOMA_PADRAO
    if idioma not in _local.s:
        _local.s[idioma] = snowballstemmer.stemmer(idioma)
    return _local.s[idioma]


RE_PALAVRA = re.compile(r"[^\W\d_]+(?:-[^\W\d_]+)*|\d+", re.UNICODE)


def sem_acento(s: str) -> str:
    if s.isascii():
        return s
    s = unicodedata.normalize("NFKD", s)
    return "".join(c for c in s if not unicodedata.combining(c))


def radical(palavra: str, idioma=None) -> str:
    return sem_acento(_stemmer(idioma).stemWord(palavra.lower()))


def radicais(texto: str, idioma=None) -> list[str]:
    return [radical(m.group(0), idioma) for m in RE_PALAVRA.finditer(texto)]


def prepara_texto_pagina(t: str) -> str:
    t = t.replace("­", "")
    t = re.sub(r"-\n(?=[a-zß-ÿ])", "", t)  # joins a word broken at the end of the line
    t = re.sub(r"[ \t]*\n[ \t]*", " ", t)
    return re.sub(r"\s{2,}", " ", t).strip()


# ---------- query ----------
def _expr_fts(alts) -> str:
    partes = []
    for a in alts:
        if len(a) == 1:
            partes.append(f'"{a[0]}"')
        else:
            partes.append('"' + " ".join(a) + '"')
    return "(" + " OR ".join(partes) + ")"


def _posicoes(tokens: list[str], alts, cheio=None) -> list[int]:
    """Positions where each alternative starts. `cheio` is the page as text (' a b c '), if it already exists."""
    if cheio is None:
        cheio = " " + " ".join(tokens) + " "
    pos = set()
    for a in alts:
        a = tuple(a)
        # The running-text test discards almost everything before going through the list.
        if not a or " " + " ".join(a) + " " not in cheio:
            continue
        n, i = len(a), -1
        while True:
            try:
                i = tokens.index(a[0], i + 1)
            except ValueError:
                break
            if n == 1 or tuple(tokens[i:i + n]) == a:
                pos.add(i)
    return sorted(pos)


def separar(alts):
    """The alternatives of a concept, prepared for many pages: single stems, and expressions with their running text."""
    return {a[0] for a in alts if len(a) == 1}, [(tuple(a), ' '+' '.join(a)+' ') for a in alts if len(a) > 1]


def onde_aparecem(tokens, cheio, soltas, compostas):
    """The same as _posicoes, going through the page only once for all the single stems."""
    pos = [i for i, t in enumerate(tokens) if t in soltas]
    presentes = [a for a, frase in compostas if frase in cheio]
    return sorted({*pos, *_posicoes(tokens, presentes, cheio)}) if presentes else pos


def melhor_janela(tokens, pos_por_conceito, largura):
    """Smallest window of tokens with at least one occurrence of each concept.
    Returns (start, end, extent) or None."""
    if any(not p for p in pos_por_conceito):
        return None
    eventos = sorted((p, c) for c, ps in enumerate(pos_por_conceito) for p in ps)
    n = len(pos_por_conceito)
    cont = [0] * n
    cobertos = 0
    melhor = None
    esq = 0
    for dir_ in range(len(eventos)):
        c = eventos[dir_][1]
        cont[c] += 1
        if cont[c] == 1:
            cobertos += 1
        while cobertos == n:
            ext = eventos[dir_][0] - eventos[esq][0]
            if melhor is None or ext < melhor[2]:
                melhor = (eventos[esq][0], eventos[dir_][0], ext)
            ce = eventos[esq][1]
            cont[ce] -= 1
            if cont[ce] == 0:
                cobertos -= 1
            esq += 1
    return melhor


def palavras_com_posicao(texto: str):
    return [(m.group(0), m.start(), m.end()) for m in RE_PALAVRA.finditer(texto)]


ABREVIATURAS = set("""sr sra srs dr dra drs prof profa st sto sta s d fr pe vol v cap caps p pp pag pág págs
art arts ed eds cf ex etc vs op cit loc fig obs nº no n i ii iii iv vi vii viii ix x jr a c ac dc ap
mr mrs ms al eg ie figs eq eqs sec ch ref refs inc ltd dept univ approx""".split())
# The second form accepts the note number stuck to the full stop: “needs.22 Another sentence”.
_FIM_FRASE = re.compile(r"[.!?…]+[\"'”’»)\]]*(?=\s|$)|(?<=[^\W\d_])[.!?]+[\"'”’»)\]]*\d{1,3}(?=\s|$)")


def _fins_de_frase(texto, a, b):
    """Positions right after the punctuation that ends a sentence between a and b."""
    for m in _FIM_FRASE.finditer(texto, a, b):
        if texto[m.start()] == "." and m[0][:2] != "..":
            anterior = re.search(r"(\w+)$", texto[max(0, m.start()-25):m.start()])
            if anterior and (anterior[1].lower() in ABREVIATURAS or anterior[1].isdigit()
                             or len(anterior[1]) == 1):
                continue
        depois = texto[m.end():m.end()+6].lstrip(" \"'“‘«(—–-")
        if depois and depois[0].islower():
            continue
        yield m.end()


def trecho(texto, palavras, ini_tok, fim_tok, contexto=22, maximo=55):
    """Cuts whole sentences around the tokens ini..fim; without punctuation nearby, cuts by words."""
    if not palavras:
        return texto[:500], 0, min(500, len(texto))
    a = max(0, ini_tok - maximo)
    c0 = max((i for i in _fins_de_frase(texto, palavras[a][1], palavras[ini_tok][1])), default=None)
    prefixo = ""
    if c0 is None:
        a = max(0, ini_tok - contexto) if a > 0 else 0
        c0, prefixo = palavras[a][1], "… " if a > 0 else ""
    while c0 < palavras[ini_tok][1] and texto[c0].isspace():
        c0 += 1
    b = min(len(palavras) - 1, fim_tok + maximo)
    c1 = next(_fins_de_frase(texto, palavras[fim_tok][2], min(len(texto), palavras[b][2] + 6)), None)
    sufixo = ""
    if c1 is None:
        b = min(len(palavras) - 1, fim_tok + contexto) if b < len(palavras) - 1 else b
        c1, sufixo = palavras[b][2], " …" if b < len(palavras) - 1 else ""
    return prefixo + texto[c0:c1] + sufixo, c0 - len(prefixo), c1


def destaca(texto_trecho, offset, palavras, tokens, alvos):
    r"""Marks with \x00…\x01 the words of the excerpt that match the search."""
    marcas = set()
    for a in alvos:
        for i in _posicoes(tokens, [a]):
            marcas.update(range(i, i + len(a)))
    saida, ult = [], 0
    for i in sorted(marcas):
        _, s, e = palavras[i]
        s2, e2 = s - offset, e - offset
        if s2 < ult or e2 > len(texto_trecho):
            continue
        saida.append(texto_trecho[ult:s2])
        saida.append("\x00" + texto_trecho[s2:e2] + "\x01")
        ult = e2
    saida.append(texto_trecho[ult:])
    return "".join(saida)


def referencia(obra: dict, pag) -> str:
    """Plain-text reference: author, title, edition and page."""
    aut = obra.get("autor") or ""
    partes = [aut.upper() if aut else ""]
    partes = [p for p in partes if p]
    t = f"{obra['titulo']}"
    if obra.get("edicao"):
        t += f". {obra['edicao']}"
    pub = ", ".join(x for x in [obra.get("local"), obra.get("editora"), str(obra.get("ano") or "")] if x)
    ref = (", ".join(partes) + ". " if partes else "") + t + (f". {pub}" if pub else "") + (f". p. {pag}." if pag else ".")
    return ref
