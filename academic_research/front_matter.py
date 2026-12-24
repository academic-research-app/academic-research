"""Reads the reference data printed in the PDF itself: title page, copyright page, cataloging record or first page of an article.

The rule is: when in doubt, the field stays empty. Wrong data in a reference is worse than missing data.
Every value comes with its origin: the number of the PDF page, 'pdf' (properties of the file) or 'name' (file name).
"""
import html
import re
import subprocess
from pathlib import Path

from . import settings as S
from . import words as P

INICIO, FINAL = 10, 3                                  # pages read at the beginning and at the end of the PDF
UFS = 'AC|AL|AP|AM|BA|CE|DF|ES|GO|MA|MT|MS|MG|PA|PB|PR|PE|PI|RJ|RN|RS|RO|RR|SC|SP|SE|TO'
EUA = 'NY|MA|CA|IL|NJ|CT|PA|DC|MD|VA|TX|WA|MN|MI|OH|NC|IN|CO|GA|FL|TN|OR|WI|MO|LA|RI|NH|VT|ME'
CIDADES = ('New York|London|Oxford|Cambridge|Chicago|Boston|Philadelphia|Princeton|New Haven|Paris|Berlin|Leipzig|Frankfurt am Main|Frankfurt|München|'
           'Munich|Heidelberg|Stuttgart|Wien|Vienna|Zürich|Amsterdam|Leiden|Dordrecht|Madrid|Barcelona|México|Ciudad de México|Buenos Aires|Bogotá|Santiago|'
           'Lisboa|Porto|Coimbra|São Paulo|Rio de Janeiro|Belo Horizonte|Porto Alegre|Brasília|Salvador|Recife|Curitiba|Petrópolis|Campinas|'
           'Milano|Roma|Torino|Bologna|Edinburgh|Dublin|Toronto|Montréal|Sydney|Melbourne|Tokyo|New Delhi|Singapore')
MIUDAS = {'de', 'da', 'do', 'das', 'dos', 'e', 'van', 'von', 'der', 'den', 'del', 'della', 'di', 'la', 'le', 'du', 'y', 'ter', 'ten', 'af', 'av', 'al', 'el', 'bin', 'ibn'}
ARTIGOS = {'O', 'A', 'Os', 'As', 'Um', 'Uma', 'The', 'An', 'El', 'La', 'Los', 'Las', 'Un', 'Una', 'Le', 'Les', 'Der', 'Die', 'Das', 'Il', 'Lo', 'I', 'Gli',
           'OS', 'AS', 'UM', 'UMA', 'THE', 'AN', 'EL', 'LA', 'LOS', 'LAS', 'UN', 'UNA', 'LE', 'LES', 'DER', 'DIE', 'DAS', 'IL', 'LO', 'GLI'}
PARENTESCO = {'filho', 'neto', 'junior', 'jr', 'sobrinho', 'ii', 'iii'}
# Words that appear with a capital letter on title pages and are never the name of a person.
NAO_NOME = set('''editora editorial edicao edicoes livraria federacao centro sociedade grupo instituto fundacao associacao traducao tradutor tradutora
tradutores revisao capa titulo original livro livros volume serie colecao copyright indice sumario prefacio introducao capitulo parte nota notas
conteudo impresso brasil direitos reservados departamento universidade faculdade programa curso projeto pagina caixa rua avenida telefone www com http
isbn autor autora autores organizador organizadores orientador resumo dados internacionais catalogacao publicacao camara ficha
publisher publishers publishing press books university college school department institute center centre society association foundation journal
review article research original abstract introduction chapter part contents preface index edition editor editors edited translated translation translator
library congress cataloging data printed rights reserved all the and of for in on with from by to an published first second third new study studies science sciences
editor editorial edicion traduccion universidad facultad prologo editions universite traduction verlag auflage ubersetzung universitat
casa edizione edizioni traduzione universita hospital medicine open access keywords received accepted'''.split())
NAO_CIDADE = NAO_NOME-{'new'}
SELO = re.compile(r'\b(?:(?i:editora|editorial|editores|livraria|publica[çc][õo]es|edi[çc][õo]es|ediciones|[ée]ditions|edizioni|editrice|press|publishers?|'
                  r'publishing|publications|books|verlag|imprensa|presses)|Routledge|Springer(?:-Verlag)?|Elsevier|Wiley(?:-Blackwell)?|Blackwell|Penguin|SAGE|Sage|Pearson|'
                  r'McGraw-Hill|Palgrave|Macmillan|Norton|Brill|De Gruyter|Gallimard|Seuil|Flammarion|Einaudi|Feltrinelli|Suhrkamp|Anagrama|Paidós|Companhia das Letras|'
                  r'Vozes|Zahar|Martins Fontes|HarperCollins|Random House|Academic Press|MIT Press|O.Reilly)\b')
ANO = r'(1[89]\d\d|20[0-3]\d)'
ORDINAL = r'(\d{1,3})\s?(?:st|nd|rd|th|[ªºa°e]\.?|[èe]me|\.\s?[ªºa°]?)?\s*'
EDICAO = r'(?:edi[çc][ãa]o|edition|edici[óo]n|[ée]dition|edizione|auflage|aufl\.?|ed)\b'
POR_EXTENSO = {p: n for n, ps in enumerate(('first primeira primera première erste prima', 'second segunda deuxième zweite seconda', 'third terceira tercera troisième dritte terza',
               'fourth quarta cuarta quatrième vierte', 'fifth quinta cinquième fünfte', 'sixth sexta sixième sechste sesta', 'seventh sétima séptima septième siebte settima',
               'eighth oitava octava huitième achte ottava', 'ninth nona novena neuvième neunte', 'tenth décima dixième zehnte decima'), 1) for p in ps.split()}
DOI = re.compile(r'\b(10\.\d{4,9}/[^\s"<>{}|\\^]+)')


# ---------- text ----------
def _rodar(*comando):
    try:
        p = subprocess.run(comando, capture_output=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return ''
    return p.stdout.decode('utf-8', 'replace') if not p.returncode else ''


def paginas_da_frente(arquivo, total=None):
    """{page of the PDF: text with the lines in place} from the beginning and the end of the file."""
    def ler(a, b):
        return dict(enumerate(_rodar('pdftotext', '-f', str(a), '-l', str(b), '-layout', '-enc', 'UTF-8', str(arquivo), '-').split('\f'), a))
    paginas = ler(1, INICIO)
    if total and total > INICIO+FINAL:
        paginas.update(ler(total-FINAL+1, total))
    return {n: t for n, t in paginas.items() if t.strip()}


LIGADURAS = str.maketrans({'\ufb00': 'ff', '\ufb01': 'fi', '\ufb02': 'fl', '\ufb03': 'ffi', '\ufb04': 'ffl', '\u00ad': '', '\u00a0': ' '})


def _limpar(linha):
    linha = linha.translate(LIGADURAS)
    return re.sub(r'\s+', ' ', re.sub('[\u200b\u2588]', '', linha)).strip()


def _linhas(texto):
    return [l for l in map(_limpar, texto.splitlines()) if l]


def _juntar(linhas):
    """Several lines in one, without the hyphenation at the end of the line."""
    texto = ''
    for l in linhas:
        texto = texto[:-1]+l if re.search(r'[a-zà-ÿ]-$', texto) and re.match(r'[a-zà-ÿ]', l) else (texto+' '+l).strip()
    return texto


def _simples(s):
    return re.sub(r'[^a-z0-9 ]+', ' ', P.sem_acento(s or '').lower()).split()


# A page counts as the copyright page only if it shows at least two kinds of publishing data: a preface also mentions
# "copyright", and a back cover also prints the ISBN. (Criterion inspired by JabRef.)
SINAIS = [re.compile(x, re.I) for x in (
    r'\bISBN\b', r'©|copyright|all rights reserved|direitos (?:autorais )?reservados|derechos reservados|tous droits|alle rechte',
    r'catalog(?:u)?ing|cataloga[çc][ãa]o|catalogaci[óo]n|ficha catalogr|library of congress|\bCD[DU]\b|\bLCCN\b',
    r'^\W*\d{1,3}\s?(?:st|nd|rd|th|[ªºa°e.]{0,2})\s*'+EDICAO+r'|\b(?:first|this) (?:edition|published)|published (?:in|by)',
    r'\b(?:tradu[çc][ãa]o|traducci[óo]n|translated by|traduit|[üu]bersetzt|t[íi]tulo (?:do )?original|originally published|titre original)\b',
    r'\b(?:revis[ãa]o|capa|diagrama[çc][ãa]o|editora[çc][ãa]o|projeto gr[áa]fico|cover design|typeset|dise[ñn]o)\b *(?::|de\b|by\b|e\b|in\b|$)',
    r'\bCEP\b|\bCNPJ|telefone|\btel\.|\bZIP\b', r'impresso n[oa]|impreso en|printed (?:in|and)|imprim[ée] en|gedruckt|exemplares|tiragem|library binding')]


def _de_creditos(linhas):
    if sum(bool(re.search(r'\bISBN\b', l)) for l in linhas) > 6:
        return False                                    # catalog of the publisher: it is about other books
    return sum(any(rx.search(l) for l in linhas) for rx in SINAIS) >= 2


# ---------- names ----------
def _colar_versalete(texto):
    """“E VANDRO N OGUEIRA” → “EVANDRO NOGUEIRA”: small capitals extracted with a loose initial."""
    if len(re.findall(r'\b[A-ZÀ-Ý] [A-ZÀ-Ý]{2,}', texto)) < 2:
        return texto
    return re.sub(r"\b([A-ZÀ-Ý]) ([A-ZÀ-Ý'’]{2,})\b", r'\1\2', texto)


def caixa_de_nome(texto):
    """“ANA LIMA DE SOUZA” → “Ana Lima de Souza”. Text that already has lower case does not change, and neither do acronyms."""
    texto = _limpar(texto)
    if ' ' not in texto:
        return texto
    if re.search(r'[a-zà-ÿ]{2}', texto):                # “LIMA, Ana”: only the surname in capitals
        return re.sub(r'\b[A-ZÀ-Ý]{4,}\b', lambda m: m[0].capitalize(), texto)
    return ' '.join(p.lower() if p.lower() in MIUDAS and i else p if re.fullmatch(r'(?:[A-Z]\.)+|[A-Z]\.?|[IVX]+', p) else
                    re.sub(r"(^|[-'’(])([a-zà-ÿ])", lambda m: m[1]+m[2].upper(), p.lower()) for i, p in enumerate(texto.split()))


def nome_valido(texto):
    """The name of a person in direct order, clean, or '' if the text does not look like a name."""
    texto = caixa_de_nome(_colar_versalete(_limpar(texto).strip(' .,;:–—-*"“”()†‡§')))
    palavras = texto.split()
    if not 2 <= len(palavras) <= 6 or re.search(r'\d|[@/:;!?()\[\]=]', texto):
        return ''
    if not all(p.lower() in MIUDAS or re.match(r"[A-ZÀ-ÝŁŚŻČŠŽ][\w'’.-]*$", p) for p in palavras):
        return ''
    if palavras[0] in ARTIGOS or palavras[-1].lower() in MIUDAS or set(_simples(texto)) & NAO_NOME:
        return ''
    return texto if any(len(p.strip('.')) > 2 for p in palavras) or len(palavras) == 2 and max(map(len, palavras)) > 1 else ''


def inverter(nome):
    """“Ana Lima Souza” → “Souza, Ana Lima”, the form that Zotero and biblatex use."""
    if ',' in nome:
        return nome
    p = nome.split()
    if 'y' in p[1:-1]:                                  # “Víctor Sala y Farré”
        i = p.index('y')-1
        return ' '.join(p[i:])+', '+' '.join(p[:i]) if i else nome
    n = 2 if len(p) > 2 and P.sem_acento(p[-1]).lower().strip('.') in PARENTESCO else 1
    while len(p) > n+1 and p[-n-1].lower() in {'van', 'von', 'der', 'den', 'ter', 'ten'}:       # “Ludwig van der Berg”
        n += 1
    return ' '.join(p[-n:])+', '+' '.join(p[:-n]) if len(p) > n else nome


def _nomes(texto):
    """One or more names separated by commas or “and”. If one of them does not look like a name, none is valid."""
    texto = re.sub(r'(?:,?\s*\b(?:Ph\.?D|M\.?D|MSc|M\.?A)\b\.?)', '', _limpar(texto))
    partes = [nome_valido(x) for x in re.split(r'\s*;\s*|,?\s+(?:e|E|y|et|und|and|AND|&)\s+(?=[A-ZÀ-Ý]\S* \S)|\s*,\s*(?=[A-ZÀ-Ý]\S* \S)', texto) if x.strip()]
    return partes if partes and all(partes) else []


def nomes_das_propriedades(texto):
    """The author written in the properties of the file, which each program fills in its own way."""
    texto = _limpar(html.unescape(texto or ''))
    m = re.fullmatch(r"([\w'’-]+(?: [\w'’-]+)?), ([\w'’. -]+)", texto)
    if m and not re.search(r'\s(?:and|&)\s', texto) and len(m[2].split()) < 4 and (len(m[1].split()) == 1 or len(m[2].split()) == 1):
        return [caixa_de_nome(texto)] if not set(_simples(texto)) & NAO_NOME else []
    if texto.count(';') and texto.count(',') >= texto.count(';'):       # “Lima, Ana; Souza, Bia”
        return [caixa_de_nome(x) for x in map(str.strip, texto.split(';')) if x and not set(_simples(x)) & NAO_NOME]
    return [inverter(n) for n in _nomes(texto)]


# ---------- cataloging record ----------
CABECA = re.compile(r'catalog(?:u)?ing|cataloga[çc][ãa]o|catalogaci[óo]n|ficha catalogr|\bCIP\b', re.I)
FIM_FICHA = re.compile(r'\bCD[DU]\b|^\W*(?:1|I)\s?[.)]\s?[A-ZÀ-Ý]')
ENTRADA = re.compile(r"^(?:[A-Z]\s?\d{2,4}\s?[a-z]{0,2}\.?\s+)?([A-ZÀ-Ý][^\W\d_][^\d_,;:()/]{1,38}), ?([A-ZÀ-Ý][^\d_,;:()/]{0,44}?)"
                     r"(?: ?\((?P<extra>[^)]*)\))?(?:[,.]? ?\(?(?:1[4-9]|20)\d\d.*)?(?P<papel>,? ?(?:author|editor|org)\.?)?[.,\- –—]*$")
ORGANIZA = re.compile(r'\borg|\bed[s.]|\beditor|\bcoord|\bhrsg', re.I)


def _bloco_ficha(linhas):
    """(author heading, description) of the record, or None. The description goes from the title to the number of pages."""
    for i in [i for i, l in enumerate(linhas) if CABECA.search(l)][::-1]:
        autor, corpo = None, []
        for l in linhas[i+1:i+22]:
            if FIM_FICHA.search(l) and corpo:
                break
            m = ENTRADA.match(l)
            if not autor and m and (len(m[1].split()) < 3 or MIUDAS & set(m[1].lower().split())) and not set(_simples(m[1]+' '+m[2])) & NAO_NOME and not SELO.search(l) and not re.search(r'\bCRB|bibliotec|librar', l, re.I):
                autor = m
            elif autor:
                corpo.append(re.sub(r'^[A-Z]\s?\d{2,4}\s?[a-z]{0,2}\s+(?=[A-ZÀ-Ý])', '', l))
        if autor and corpo:
            return autor, _juntar(corpo)
    return None


def _imprenta(texto):
    """City, publisher and year from “New York : Norton, 2019”."""
    achado = {}
    for m in re.finditer(r"(?:^|[|—] ?|[.;)\]] ?-? ?)([A-ZÀ-Ý][\wÀ-ÿ'’ ]{2,30}?)(?:, ?[^:—|]{2,25}|[-/ ]*\(?(?:"+UFS+r")\)?)? ?: ?([^:—|]{2,70}?),? ?\[?[c©]?"+ANO+r'\b', texto):
        achado = {'editora': _limpar_editora(m[2]), 'ano': m[3]}
        if not set(_simples(m[1])) & NAO_CIDADE:
            achado['local'] = m[1].strip(' .,')
    return achado


def _titulo_da_ficha(texto):
    """(title, subtitle) from “Title: subtitle / Author”."""
    corpo, barra, _ = texto.partition(' / ') if ' / ' in texto else texto.partition('/')
    if not barra or len(corpo) > 330:
        return {}
    titulo, _, sub = corpo.partition(':')
    sub = re.split(r'\.\s*(?:\d+\.? ?[ªa]? ?ed\b|—|$)', sub)[0]
    d = {'titulo': titulo.strip(' .;,')}
    if re.match(r'\s*[^\W\d]', sub):
        d['subtitulo'] = _limpar(sub).strip(' .;,')
    return d if len(d['titulo']) > 1 and not re.match(r'(?i)[A-Z]?\d|(?:t[íi]tulo|titolo|title|titre|titel)$', d['titulo']) else {}


def _ler_registro_americano(linhas):
    """The new Library of Congress layout: “Names: … | Title: … | Description: …”."""
    texto = _juntar(linhas)
    partes = dict(re.findall(r'\b(Names|Title|Description)\s?:\s*(.+?)(?=\s(?:Names|Title|Other titles|Description|Series|Identifiers|Subjects|Classification)\s?:|$)', texto))
    if not {'Title', 'Description'} <= partes.keys():
        return {}
    d = {**_titulo_da_ficha(partes['Title']), **_imprenta(partes['Description'])}
    autores, organizadores = [], []
    for nome in partes.get('Names', '').split('|'):
        m = re.match(r"\s*([^,|]{2,40}), ([^,|(]{1,40})", nome)
        if m:
            (organizadores if re.search(r'\beditor', nome) else autores if not re.search('translator|illustrator', nome) else []).append(f'{m[1].strip()}, {m[2].strip(" .")}')
    edicao = re.search(r'(\w+) edition', partes['Description'], re.I)
    if edicao:
        d['edicao'] = str(POR_EXTENSO.get(edicao[1].lower(), '')) or (re.match(r'\d*', edicao[1])[0])
    d.update(autor='; '.join(autores), organizador='; '.join(organizadores))
    return {k: v for k, v in d.items() if v}


def _ler_ficha(linhas):
    if any(l.startswith(('Names:', 'Title:')) for l in linhas):
        d = _ler_registro_americano(linhas)
        if d:
            return d
    achado = _bloco_ficha(linhas)
    if not achado:
        return {}
    autor, texto = achado
    texto = re.sub(r'\s*(?:--+|[–—])\s*', ' — ', re.sub(r'\bISBN\b[\s:.]*[\dXx .-]*', ' ', texto))
    nome = f'{caixa_de_nome(autor[1]) if " " in autor[1] else autor[1].capitalize() if autor[1].isupper() else autor[1]}, {autor[2].strip(" .,-")}'
    d = {'organizador' if ORGANIZA.search((autor['extra'] or '')+' '+(autor['papel'] or '')) else 'autor': nome, **_titulo_da_ficha(texto)}
    tradutor = re.search(r'\b(?:tradu(?:[çc][ãa]o|zid[oa]|cci[óo]n|cid[oa]|tora?|tore?s)|translated)\b *(?:de|por|do|da|by)?:? *([^/;.\[\](—]+)', texto.partition('/')[2] or texto, re.I)
    if tradutor and _nomes(tradutor[1].strip()):
        d['tradutor'] = '; '.join(map(inverter, _nomes(tradutor[1].strip())))
    edicao = re.search(r'(?<![\d/])'+ORDINAL+EDICAO, texto, re.I)
    if edicao:
        d['edicao'] = edicao[1]
    imprenta = _imprenta(texto)
    if set(_simples(imprenta.get('local'))) & set(_simples(nome)):
        del imprenta['local']
    d.update(imprenta)
    serie = re.search(r'\(((?:s[ée]rie|cole[çc][ãa]o|colecci[óo]n|collection)[^();]{3,50}?)(?:[,;.]* ?(?:v|vol|volume|n)\.? ?(\d{1,3}))?\)', texto, re.I)
    if serie:
        d['serie'] = serie[1].strip(' ,;.')
        if serie[2]:
            d['volume'] = serie[2]
    return d


# ---------- title page and copyright page ----------
ROTULOS = (
    ('tradutor', re.compile(r"^\W*(?:translat(?:ed|ion)(?: from the \S+(?: \S+)?)? by|translators?(?=\s*:)|tradu[çc][ãa]o(?: d[eoa]\b(?!:)| por\b)?|tradutora?(?:es)?|traduzid[oa](?: d[eo] \S+)? por|"
                            r"traducci[óo]n(?: de\b(?!:))?|traducid[oa](?: del \S+)? por|traduit(?: d\S+(?: \S+)?)? par|traduction(?: de\b(?!:))?|[üu]bersetzt von|traduzione di|tradotto da)(?=\W|$)", re.I)),
    ('organizador', re.compile(r'^\W*(?:edited by|editors?(?=\s*:)|organizad[oa] por|organiza[çc][ãa]o(?: de)?|organizador(?:a|es)?|editado por|coordena[çc][ãa]o(?: de)?|'
                               r'(?:publicad[oa] )?sob a dire[çc][ãa]o(?: de)?|sous la direction de|herausgegeben von|a cura di)(?=\W|$)', re.I)),
    ('autor', re.compile(r'^\W*(?:autora?|authors?|auteurs?)(?=\s*:)', re.I)),
)


def _rotulos():
    """The labels above, plus the role added in Preferences."""
    formas = S.contributor()[1]
    if not formas:
        return ROTULOS
    formas = '|'.join(r'\s+'.join(map(re.escape, f.split())) for f in sorted(formas, key=len, reverse=True))
    return (*ROTULOS, ('contribuidor', re.compile(rf'^\W*(?:{formas})(?=\W|$)', re.I)))


def _ler_rotulos(linhas):
    """Lines that say what they are: “Translated by…”, “Tradução de…”, “Edited by…”."""
    d, rotulos = {}, _rotulos()
    for i, l in enumerate(linhas):
        for campo, rx in rotulos:
            m = rx.match(l) if campo not in d and len(l) < 110 else None
            if not m or campo == 'autor' and SELO.search(l):
                continue
            resto = l[m.end():].strip(' :.-–—')
            nomes = _nomes(resto) if resto and resto.lower() not in ('de', 'por') else _nomes(linhas[i+1]) if i+1 < len(linhas) else []
            if not nomes and not resto and i+2 < len(linhas) and linhas[i+1].lower() in ('de', 'por', 'by'):
                nomes = _nomes(linhas[i+2])
            if nomes:
                d[campo] = '; '.join(map(inverter, nomes))
        m = re.match(r'^(.{5,80}?)\s*\((?:orgs?|eds?|editors?|coords?|hrsg|dirs?)\.?\)\W*$', l, re.I)
        if m and 'organizador' not in d and _nomes(m[1]):
            d['organizador'] = '; '.join(map(inverter, _nomes(m[1])))
    return d


def _ler_edicao(linhas):
    """(edition, year). In a list of editions, the newest one is valid."""
    achadas = []
    if len(linhas) > 20 and not _de_creditos(linhas):
        return '', ''
    for i, l in enumerate(linhas):
        l = re.sub(r'^[lI][ªa](?=\s*ed)', '1ª', l)       # “Ia edição”: the 1 read as a letter
        if re.search(r'\b(?:CD[DU]|DDC|dewey)\b', ' '.join(linhas[max(0, i-1):i+2]), re.I) and re.search(r'(?:^|\D)(?:1[89]|2[0-3])\W{0,2}\s*(?:rd|st|nd|th)?\s*ed', l):
            continue                                    # “CDD 133 / 19.ed.” is the edition of the classification table
        if len(l) > 89 or re.search(r'pref|\bnot[ae]s?\b|introdu|original|\btrad|transl|p[áa]g|\.{4}|\bpp?\.|from the|da \d+', l, re.I):
            continue
        m = re.search(r'(?:^|[\s(–—/])'+ORDINAL+EDICAO, l, re.I)
        n = int(m[1]) if m else 0
        if not m:
            m = re.search(r'(?:^|\s)([^\W\d]+) (?:revised |international |expanded )?'+EDICAO+r'(?! published)', l, re.I)
            n = POR_EXTENSO.get(m[1].lower(), 0) if m else 0
        if n:
            ano = re.search(r'(?:^|\D)'+ANO+r'(?!\d)', l[m.end():])
            achadas.append((n, ano[1] if ano else ''))
    return tuple(map(str, max(achadas))) if achadas and max(achadas)[0] < 400 else ('', '')


def _ler_ano(linhas, edicao):
    """Year of this edition, from the copyright page. The copyright alone is often the one of the first edition."""
    if not _de_creditos(linhas) and len(linhas) > 20:
        return ''
    texto = '\n'.join(linhas)
    certo = re.search(r'this edition (?:first )?published(?: in)? (?:by .{3,40} )?'+ANO, texto, re.I)
    if certo:
        return certo[1]
    anos = set()
    for i, l in enumerate(linhas):
        if re.search(r'copyright|©|\(c\)|(?:first )?published (?:in )?(?:by )?', l, re.I) and len(l) < 130:
            anos.update(re.findall(r'(?<!\d)'+ANO+r'(?!\d)', l) or re.findall(r'^\W*'+ANO+r'(?!\d)', linhas[i+1] if i+1 < len(linhas) else ''))
    if len(anos) > 1 and max(anos) >= '1970':
        return max(anos)
    if len(anos) == 1 and (edicao == '1' or not edicao and max(anos) >= '1970' and 'ISBN' in texto):
        return anos.pop()
    return ''


def _limpar_editora(l):
    l = re.sub(r'^\S+\.-\s*', '', l)
    l = re.split(r'\(|,(?=\s*(?:\d|[a-z]+/|n[ºo.]|an imprint|a division|a member))|\s(?=[A-ZÀ-Ý][\wà-ÿ]+(?: [A-ZÀ-Ý][\wà-ÿ]+)? ?\((?:'+UFS+r')\b)', l)[0] if len(l.split('(')[0]) > 8 else l
    l = re.sub(r'(?i)[,\s]*\b(?:ltda|ltd|limited|inc|llc|gmbh|s\. ?a|s\. ?l)\b\.?', '', l)
    l = re.split(r'\s[–—-]\s(?=\S*\s?(?:Rua|Av|Caixa|CEP|Fone|Tel|www)|(?:'+UFS+r')\b)|\bCNPJ|\bCGC|\bRua\b|\bwww\.|https?:|\. All rights|, \d', l)[0]
    l = re.sub(r'^\W*(?:(?:first )?published(?: in '+ANO+r')? by|this edition published(?: in '+ANO+r')? by|publisher(?=\s*:)|publica[çc][ãa]o(?=\s*:)|editado por|editor[ae]?(?=\s*:)|©|\(c\)|'
               r'copyright(?:\s*(?:by|©|®|\(c\)))*)\W*(?:'+ANO+r'(?:, ?'+ANO+r')*)?\W*(?:by\b)?', '', l, flags=re.I)
    l = l.strip(' .,;:*–—-()')
    return caixa_de_nome(l.strip('"“”') if len(re.findall('["“”]', l)) % 2 or l[:1] in '"“' else l)


def _editora_boa(l):
    limpa = _limpar_editora(l)
    # A sentence that only mentions the publisher has a verb and other words in lower case; its name does not.
    miudas = [p for p in limpa.split() if p[:1].islower() and p.lower() not in MIUDAS | {'and', 'of', 'the', 'et', 'und'}]
    if not limpa or limpa.split()[-1].lower() in MIUDAS or re.search(r'[:)"“”]\s*\w|^(?:os editores|the publisher)|gr[áa]fica|supervis|coordena|^\w+, [A-Z]+,', limpa, re.I):
        return False
    return (3 <= len(limpa) <= 62 and not miudas and re.match(r'[A-ZÀ-Ý]', limpa) is not None and SELO.search(limpa) is not None
            and not re.search(r'\d{2}|@|\.com|\bnota\b|direitos|rights|vendas|departamento|department|cat[áa]logo|catalog|books? by|^books$|^press$|^publishers?$|^editora$|^editorial$', limpa, re.I))


def _ler_editora(linhas):
    """(publisher, line): the one after “Published by” or “Copyright … by”, or the line that is the name of a publisher."""
    for rx in (r'published(?: in \d{4})? by|publisher *:|editora *:', r'copyright|©'):
        for i, l in enumerate(linhas):
            if re.search(rx, l, re.I) and len(l) < 130:
                for candidata in (l, linhas[i+1] if i+1 < len(linhas) else ''):
                    if SELO.search(candidata) and _editora_boa(candidata):
                        return _limpar_editora(candidata), i
    for i, l in enumerate(linhas):
        if SELO.search(l) and _editora_boa(l):
            return _limpar_editora(l), i
    return '', -1


def _ler_local(linhas, perto):
    """City with the state, or a line that only has well-known publishing cities, from the line of the publisher on."""
    rx = re.compile(r"(?:^|[-–—,/|:.(] ?|\d\s)((?:[A-ZÀ-Ý][a-zà-ÿ]+|[A-ZÀ-Ý]{3,})(?: (?:d[aeo]s? )?(?:[A-ZÀ-Ý][a-zà-ÿ]+|[A-ZÀ-Ý]{3,})){0,3})(?: ?[-–—/(]+ ?(?:"+UFS+r')\b|, (?:'+EUA+r')\b)')
    for l in linhas[max(0, perto):perto+9]:
        so_cidades = re.fullmatch(r'(?i:('+CIDADES+r')(?:\s*(?:[,·•|/–—-]|and|&|e|y)\s*(?:'+CIDADES+r'))*)\W*(?:'+ANO+')?', l)
        if so_cidades:
            return caixa_de_nome(so_cidades[1]) if ' ' in so_cidades[1] else so_cidades[1].capitalize()
        m = rx.search(l)
        if m and not SELO.search(m[1]) and not re.search(r'\b(?:rua|av|bairro|centro|caixa|fone|street|avenue|road|suite)\b', m[1], re.I) and not set(_simples(m[1])) & NAO_CIDADE:
            return caixa_de_nome(m[1]) if ' ' in m[1] else m[1].capitalize()
    return ''


def _ler_isbn(texto):
    for m in re.finditer(r'ISBN(?:-1[03])?(?: ?\([^)]{2,25}\))?[\s:.-]*((?:[\dXx][\s.–-]?){10,17})', texto):
        d = re.sub(r'[^\dXx]', '', m[1]).upper()
        d = d[:13] if d.startswith(('978', '979')) and len(d) >= 13 else d[:10]
        if len(set(d)) < 4:                             # “ISBN 00-0000-000-0”: a template that nobody filled in
            continue
        if len(d) == 13 and d.isdigit() and sum(int(c)*(3 if i % 2 else 1) for i, c in enumerate(d)) % 10 == 0:
            return d
        if len(d) == 10 and 'X' not in d[:9] and sum((10 if c == 'X' else int(c))*(10-i) for i, c in enumerate(d)) % 11 == 0:
            return d
    return ''


def _e_texto_corrido(linhas):
    """A page of text or of contents, not a title page: almost all the lines are long or dotted."""
    if len(linhas) < 12:
        return False
    return sum(len(l) > 62 and l[-1:] not in '.:' or '....' in l for l in linhas) > .55*len(linhas)


def ler_livro(paginas):
    """{field: (value, page of the PDF)} of a book, thesis or report."""
    achados, linhas = {}, {n: _linhas(t) for n, t in paginas.items()}

    def guardar(pagina, dados):
        for campo, valor in dados.items():
            if valor:
                achados.setdefault(campo, (valor, pagina))
    # 1. The cataloging record is the safest source, wherever it is.
    for n in sorted(paginas):
        guardar(n, _ler_ficha(linhas[n]))
    # 2. The rest comes from the first pages, before the text begins.
    rosto = [n for n in sorted(paginas) if n <= INICIO and not _e_texto_corrido(linhas[n])]
    for n in rosto:
        if len(linhas[n]) < 45:
            guardar(n, _ler_rotulos(linhas[n]))
        if sum('ISBN' in l for l in linhas[n]) < 7:
            guardar(n, {'isbn': _ler_isbn('\n'.join(linhas[n]))})
        edicao, ano = _ler_edicao(linhas[n])
        if 'edicao' not in achados:
            guardar(n, {'edicao': edicao, 'ano': ano})
    for n in rosto[:7]:
        guardar(n, {'ano': _ler_ano(linhas[n], achados.get('edicao', ('',))[0])})
        if 'editora' not in achados and (len(linhas[n]) <= 20 or _de_creditos(linhas[n])):
            editora, onde = _ler_editora(linhas[n])
            if editora:
                guardar(n, {'editora': editora, 'local': _ler_local(linhas[n], onde)})
    return achados


# ---------- article ----------
def _ler_doi(texto):
    """The DOI of the first page, only if there is a single one: the others belong to the works it cites."""
    achados = {re.sub(r'[.,;:)\]]+$', '', d) if d.count('(') < d.count(')') or d[-1] in '.,;:' else d for d in DOI.findall(texto)}
    return achados.pop() if len({d.lower() for d in achados}) == 1 else ''


def ler_artigo(paginas):
    texto = paginas.get(1, '')
    achados = {}
    doi = _ler_doi(texto) or _ler_doi(paginas.get(2, '')) if texto else ''
    if doi:
        achados['doi'] = (doi, 1 if doi in texto else 2)
    # “Published” and “volume” also appear in the middle of the text, about other works: they count only in their own line.
    ano = next(filter(None, (re.search(x, texto, re.I | re.M) for x in (
        r'(?:©|\(c\)|copyright)[^\n\d]{0,40}'+ANO+r'\b', r'^\W*(?:published|publicado)(?: online| em)?\b\W[^\n]{0,25}?\b'+ANO+r'\b',
        r'(?:; ?|\| ?|, ?)published(?: online)?\W[^\n]{0,25}?\b'+ANO+r'\b', r'\bvol(?:ume)?\.? ?\d+[^\n]{0,40}?\b'+ANO+r'\b'))), None)
    if ano:
        achados['ano'] = (ano[1], 1)
    return achados


# ---------- properties of the file ----------
RUIM = re.compile(r'^(?:microsoft word|untitled|layout ?\d|slide ?\d|powerpoint|documento?\d*$|sem t[íi]tulo|full page|print|pii:|doi:|title$|t[íi]tulo$|\d+$|[\w-]+$)|'
                  r'\.(?:docx?|pdf|indd|qxd|tex|dvi|p65|rtf|odt|pmd)\b', re.I)


def propriedades(arquivo):
    """Title, authors and other data written inside the file by the publisher (XMP) or by the program that created it."""
    d, info = {}, dict(re.findall(r'^(Title|Author|Subject):\s+(.+)$', _rodar('pdfinfo', '-enc', 'UTF-8', str(arquivo)), re.M))
    xmp = _rodar('pdfinfo', '-meta', str(arquivo))[:200_000]

    def campo(nome):
        m = re.search(rf'<{nome}[^>]*>(.*?)</{nome}>|\b{nome}="([^"]+)"', xmp, re.S)
        return [x for x in (_limpar(html.unescape(re.sub(r'<[^>]+>', ' ', i))) for i in re.split(r'</rdf:li>', (m[1] or m[2]) if m else '')) if x]
    titulo = next(iter(campo('dc:title')), '') or _limpar(info.get('Title', ''))
    if titulo and not RUIM.search(titulo) and len(titulo) < 300:
        d['titulo'] = titulo
    autores = [n for a in campo('dc:creator') for n in nomes_das_propriedades(a)] or nomes_das_propriedades(info.get('Author'))
    if autores:
        d['autor'] = '; '.join(dict.fromkeys(autores))
    revista = next(iter(campo('prism:publicationName')), '')
    if revista:
        inicio, fim = (next(iter(campo('prism:'+x)), '') for x in ('startingPage', 'endingPage'))
        d.update(periodico=revista, volume=next(iter(campo('prism:volume')), ''), numero=next(iter(campo('prism:number')), ''),
                 paginas=f'{inicio}-{fim}' if inicio and fim and inicio != fim else inicio)
        data = re.search(ANO, ' '.join(campo('prism:coverDate') or campo('prism:coverDisplayDate')))
        d['ano'] = data[1] if data else ''
    doi = DOI.search(' '.join(campo('prism:doi')+campo('dc:identifier'))+' '+info.get('Subject', ''))
    if doi:
        d['doi'] = doi[1].rstrip('.,;')
    # Elsevier: “Sleep Medicine, 12 (2020) 1-10. doi:…”
    m = re.match(r'([^,\d]{4,90}),\s*(?:Vol\.? ?)?(\d+)[^(]{0,20}\('+ANO+r'\)\s*([\d-]+)?', info.get('Subject', ''))
    if m and not revista:
        d.update(periodico=m[1].strip(), volume=m[2], ano=m[3], paginas=m[4] or '')
    return {k: v for k, v in d.items() if v}


def _linhas_da_folha(arquivo, ultima):
    """[(page, [(height of the letters, top, text)])] of the first pages, in reading order."""
    xml = _rodar('pdftotext', '-f', '1', '-l', str(ultima), '-bbox-layout', '-enc', 'UTF-8', str(arquivo), '-')
    for n, pagina in enumerate(xml.split('<page ')[1:], 1):
        linhas = []
        for m in re.finditer(r'<line xMin="[\d.-]+" yMin="([\d.-]+)" xMax="[\d.-]+" yMax="[\d.-]+">(.*?)</line>', pagina, re.S):
            palavras = re.findall(r'<word xMin="[\d.-]+" yMin="([\d.-]+)" xMax="[\d.-]+" yMax="([\d.-]+)">(.*?)</word>', m[2])
            texto = _limpar(html.unescape(' '.join(p[2] for p in palavras)))
            if palavras and re.search(r'[^\W\d_]', texto):
                alturas = sorted(float(b)-float(a) for a, b, _ in palavras)
                linhas.append((alturas[len(alturas)//2], float(m[1]), texto))
        yield n, linhas


def _blocos(linhas):
    """Consecutive lines with letters of the same size: [[height, last top, [texts]]]."""
    grupos = []
    for altura, y, texto in linhas:
        anterior = grupos[-1] if grupos else None
        if anterior and abs(anterior[0]-altura) < .12*altura and 0 <= y-anterior[1] < 2.3*altura:
            anterior[1], anterior[2] = y, anterior[2]+[texto]
        else:
            grupos.append([altura, y, [texto]])
    return grupos


def titulo_maior(arquivo, artigo, nome=''):
    """(title, page): the text in the largest letters of the first pages. In a book, better still, the one that repeats the file name."""
    for n, linhas in _linhas_da_folha(arquivo, 1 if artigo else 4):
        if len(linhas) > 60 and not artigo:
            break                                       # already the text, not a title page
        for _, _, textos in sorted(_blocos(linhas), reverse=True) if nome else ():
            texto = _colar_versalete(_juntar(textos))
            if _cobre(texto, nome) and len(texto) < 2.5*len(nome)+10:
                return texto.strip(' *†'), n
        bons = []
        for altura, _, textos in _blocos(linhas):
            texto = _colar_versalete(_juntar(textos))
            # In an article, short lines in large letters are the name of the journal; in a book, the author or the publisher.
            if (4 <= len(texto) <= 260 and (not artigo or len(texto.split()) >= 4) and not re.search(r'@|https?:|^arxiv|www\.|\bdoi\b|^(?:abstract|contents|sum[áa]rio|[íi]n?d[íi]ce|pref[áa]cio|preface|copyright|introdu|cole[çc][ãa]o|collection|series|parte?\b|chapter|cap[íi]tulo|by|por|pelo|traduzido|translated)\b', texto, re.I)
                    and not (not artigo and (SELO.search(texto) or nome_valido(texto)))):
                bons.append((altura, texto))
        if bons:
            altura, titulo = max(bons, key=lambda x: x[0])
            comum = sorted(l[0] for l in linhas)[len(linhas)//2]
            if altura > 1.15*comum or len(linhas) < 8:
                return titulo.strip(' *†'), n
    return '', 0


def _autores_sob_o_titulo(texto, titulo):
    """The names printed right below the title of an article. If one of them is not clearly a name, none is valid."""
    linhas = _linhas(texto)
    ultimas = _simples(titulo)[-3:]
    for i, l in enumerate(linhas):
        juntas = _simples(' '.join(linhas[max(0, i-1):i+1]))
        if ultimas and juntas[-len(ultimas):] == ultimas:
            break
    else:
        return []
    nomes, continua = [], False
    for l in linhas[i+1:i+7]:
        l = re.sub(r'(?:,?\s*\b(?:Ph\.?D|M\.?D|MSc|M\.?A)\.?[a-z]?\b)', '', re.sub(r'\bORCID\b|\bi?ID(?=\s?[\d,*†]|\s*$)|[✉]', '', l))
        l = re.sub(r'(?<=[^\W_])\s?[\d*†‡§¶#]+(?:\s?,\s?[\d*†‡§¶#]+)*|(?<=,)\s?[\d*†‡§¶#]+', '', l)
        l = re.sub(r'(?<=[^\W\d_]{2}) [a-z*](?:, ?[a-z*])*(?=\s?,|$| and | e )', '', l)        # “Ana Lima a,b, Bia Melo c”
        l = re.sub(r'\s*[·•|]\s*|(?:\s*,)+', ',', l).strip(' ,;')+(',' if re.search(r'[,;·•|]\s*$', l) else '')
        achados = _nomes(re.sub(r',(?=\S)', ', ', re.sub(r'^(?:by|por|and|e|&)\s+', '', l.rstrip(',')))) if l else []
        if not achados or any(len([p for p in n.split() if p.lower() not in MIUDAS]) > 4 for n in achados):
            break
        nomes += achados
        continua = l.endswith((',', '&', ' and', ' e', ' y'))
    return [inverter(n) for n in nomes] if not continua else []             # half a list would be a wrong reference


def do_nome(arquivo):
    """(title, year, author) from the file name. “Author - 2020 - Title.pdf” is what Zotero writes; “Author - Title.pdf” is what people write."""
    nome = _limpar(re.sub(r'[_+]+|%20', ' ', Path(arquivo).stem))
    if ' ' not in nome and nome.count('-') > 1:         # “12-the-river-and-the-city”
        limpo = re.sub(r'^[\d ]+(?=[^\W\d])', '', nome.replace('-', ' '))
        nome = limpo[:1].upper()+limpo[1:] if len(re.findall(r'[^\W\d_]{3,}', limpo)) > 1 else nome
    m = re.fullmatch(r'(.{2,80}?) - '+ANO+r' - (.{3,})', nome)
    if m:
        return m[3], m[2], ''                           # “Garcia et al.” is not the whole list of authors
    antes, traco, depois = nome.partition(' - ')
    if traco and nome_valido(antes) and len(depois) > 3:
        return depois.strip(), '', inverter(nome_valido(antes))
    return nome, '', ''


def _confirmado(texto, folha):
    """True if most of the words are printed on the first pages."""
    palavras = {w for w in _simples(texto) if len(w) > 2}
    return bool(palavras) and len(palavras & folha) >= .7*len(palavras)


def _nome_serve(nome):
    """False for names that say nothing to people: “s41598-020-1234”, “download (3)”, “1-s2.0-S0140”."""
    palavras = [w for w in _simples(nome) if len(w) > 2 and not w.isdigit()]
    ruins = {'download', 'document', 'documento', 'fulltext', 'file', 'arquivo', 'scan', 'untitled', 'main', 'article', 'print', 'pdf', 'livro', 'book', 'preview', 'viewcontent'}
    return len(set(palavras)-ruins) > 0 and not re.fullmatch(r'(?=.*\d)[A-Z\d]+', nome) and sum(c.isdigit() for c in nome) < .3*len(nome)


def _parecidos(a, b):
    a, b = ({w for w in _simples(x) if len(w) > 2} for x in (a, b))
    return bool(a and b) and len(a & b) >= .6*min(len(a), len(b))


def _cobre(titulo, nome):
    """The title has most of the words of the file name: “RAMOS” alone does not match “Ramos - The river”."""
    titulo, nome = ({w for w in _simples(x) if len(w) > 2} for x in (titulo, nome))
    return bool(nome) and len(titulo & nome) >= .6*len(nome)


def _titulo(arquivo, dentro, nome, artigo):
    """(title, origin). The page has the accents and the capitals, but in a book its largest letters may be the author or a series:
    there, the file name, when it says something, decides."""
    candidatos = [(dentro['titulo'], 'pdf')] if dentro.get('titulo') and not (nome_valido(dentro['titulo']) and not artigo) else []
    if candidatos and artigo:
        return candidatos[0]
    maior = titulo_maior(arquivo, artigo, nome if not artigo and _nome_serve(nome) else '')
    if maior[0]:
        candidatos.append(maior)
    if not artigo and _nome_serve(nome):
        return next((c for c in candidatos if _cobre(c[0], nome) and len(c[0]) < 2.5*len(nome)+10), (nome, 'name'))
    return candidatos[0] if candidatos else (nome, 'name')


def identificar(arquivo, total=None):
    """Everything the file says about itself: {field: (value, origin)}. 'tipo' and 'titulo' are always there."""
    paginas = paginas_da_frente(arquivo, total)
    folha = set(_simples(' '.join(t for n, t in paginas.items() if n < 5)))
    dentro = propriedades(arquivo)
    # A title or an author that is not printed on the first pages is left over from another file, or the name of who made the PDF.
    if folha and 'titulo' in dentro and not _confirmado(dentro['titulo'], folha):
        del dentro['titulo']
    if folha and 'autor' in dentro and not set(_simples(dentro['autor'])) <= folha:
        del dentro['autor']
    inicio = paginas.get(1, '')+paginas.get(2, '')
    livro = ler_livro(paginas)
    resumo = re.search(r'(?:^|\s{3,})\W*(?:abstract|resumo|resumen|r[ée]sum[ée]|zusammenfassung)\b', inicio, re.I | re.M)
    tese = any(re.search(r'\b(?:thesis|dissertation|disserta[çc][ãa]o|tese|tesis|th[èe]se)\b', paginas.get(n, ''), re.I) and len(_linhas(paginas.get(n, ''))) < 40 for n in (1, 2, 3))
    artigo = bool(dentro.get('periodico')) or (total or 0) < 80 and not livro.get('isbn') and bool(resumo or _ler_doi(inicio))
    tipo = 'journalArticle' if artigo else 'thesis' if tese and (total or 0) > 40 else 'book' if livro.get('isbn') or (total or 0) > 48 else 'document'
    achados = {'tipo': (tipo, 'pdf')}
    nome, ano, autor = do_nome(arquivo)
    if artigo:
        achados.update({k: (v, 'pdf') for k, v in dentro.items() if v and k not in ('titulo', 'autor')})
        for campo, valor in ler_artigo(paginas).items():
            achados.setdefault(campo, valor)
    else:
        achados.update(livro)
    if 'titulo' not in achados:
        achados['titulo'] = _titulo(arquivo, dentro, nome, artigo)
    if 'autor' not in achados and 'organizador' not in achados:
        impressos = _autores_sob_o_titulo(paginas.get(1, ''), achados['titulo'][0]) if artigo else []
        guardados = [n for n in dentro.get('autor', '').split('; ') if n and not _parecidos(n, achados['titulo'][0])]
        if impressos:
            achados['autor'] = ('; '.join(impressos), 1)
        elif guardados and (not artigo or len(guardados) > 1):       # in an article, a single name is often the editor
            achados['autor'] = ('; '.join(guardados), 'pdf')
        elif autor and not artigo:
            achados['autor'] = (autor, 'name')
    if ano and 'ano' not in achados:
        achados['ano'] = (ano, 'name')
    if 'subtitulo' not in achados:
        titulo, dois, sub = achados['titulo'][0].partition(': ')
        if dois and titulo.strip() and sub.strip():
            achados.update(titulo=(titulo.strip(), achados['titulo'][1]), subtitulo=(sub.strip(), achados['titulo'][1]))
    return {k: v for k, v in achados.items() if v[0]}


def ler_pdf(obra):
    """What the PDF of a work already in the library adds to its reference."""
    if not obra.get('arquivo') or not Path(obra['arquivo']).exists():
        return {}
    if obra.get('tipo') == 'journalArticle' or str(obra.get('chave') or '').startswith('pdf-'):
        return {k: v for k, v in identificar(obra['arquivo'], obra.get('n_paginas')).items() if k != 'tipo'}
    return ler_livro(paginas_da_frente(obra['arquivo'], obra.get('n_paginas')))
