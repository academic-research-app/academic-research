"""Bibliography: reading, comparing and adding to the .bib file, and exporting the basket."""
import os
import re
import shutil
import tempfile
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from . import bibtex as B
from . import core as N
from . import tex as T
from . import settings as S
from .i18n import tr
from .manuscript import Manuscrito, limpar_tex


# ---------- manuscript in use ----------
def ha_manuscrito():
    """False until a .bib file or a manuscript folder is chosen."""
    return bool(S.values['bib'] or S.values['manuscript'])


def das_preferencias():
    """(folder, .bib file) saved in the settings. Without a folder, the one of the .bib file is used."""
    pasta, bib = S.manuscript_folder() or S.bib_file().parent, S.bib_file()
    return Path(os.path.abspath(pasta)), Path(os.path.abspath(bib))


# The folder of the .tex files, the .bib file that receives new works, and the others the TeX also uses (only read).
PASTA, BIB = das_preferencias()
OUTROS = ()


def usar(pasta, bib, outros=()):
    """Switches the manuscript that is checked and whose keys the citations use."""
    global PASTA, BIB, OUTROS
    PASTA, BIB = Path(pasta), Path(bib)
    OUTROS = tuple(Path(b) for b in outros if Path(b).resolve() != BIB.resolve())


def bibs():
    return [BIB, *OUTROS]


# ---------- reading the .bib file ----------
ENTRADA = re.compile(r'@(\w+)\s*\{\s*([^,\s]+)\s*,')
ESPACO = re.compile(r'[\s,]*(?:%[^\n]*\n[\s,]*)*')
CAMPO = re.compile(r'(\w+)\s*=\s*')


def entradas(texto):
    """Reads fields with nested braces and entries of one or several lines."""
    texto = '\n'.join(l for l in texto.splitlines() if not l.lstrip().startswith('%'))
    resultado = []
    i = 0
    while i < len(texto):
        m = ENTRADA.search(texto, i)
        if not m:
            break
        i = m.end()
        campos = {}
        while i < len(texto):
            i = ESPACO.match(texto, i).end()
            if i >= len(texto) or texto[i] == '}':
                i += 1
                break
            f = CAMPO.match(texto, i)
            if not f:
                i += 1
                continue
            i = f.end()
            if i >= len(texto):
                break
            inicio = texto[i]
            if inicio in '{"':
                fim = '}' if inicio == '{' else '"'
                i += 1
                start, nivel = i, 1
                while i < len(texto):
                    if texto[i] == '\\':
                        i += 2
                        continue
                    if inicio == '{' and texto[i] == '{':
                        nivel += 1
                    if texto[i] == fim:
                        nivel -= 1
                        if nivel == 0:
                            break
                    i += 1
                valor = texto[start:i]
                i += 1
            else:
                start = i
                while i < len(texto) and texto[i] not in ',}\n':
                    i += 1
                valor = texto[start:i].strip()
            campos[f[1].lower()] = valor
        if m[1].lower() not in ('comment', 'preamble', 'string'):
            resultado.append((m[2], campos))
    return resultado


@lru_cache(maxsize=4000)
def norm(s):
    s = re.sub(r'\\[a-zA-Z]+\s*|[{}]', '', str(s or ''))
    return N.normalizar(s)


@lru_cache(maxsize=4000)
def _titulos(titulo, subtitulo=''):
    """(main title, full title). The subtitle may come separately or after a colon."""
    titulo, subtitulo = str(titulo or ''), str(subtitulo or '')
    completo = norm(titulo+' '+subtitulo)
    principal = norm(titulo if subtitulo else re.split(r':|\s[–—-]\s', titulo, maxsplit=1)[0])
    return principal, completo


@lru_cache(maxsize=4000)
def _nomes(autores, separador):
    """Each author as a set of words: 'García, Ana' and 'Ana Garcia' become equal."""
    conjuntos = (frozenset(w for w in norm(a).split() if len(w) > 1 and w not in ('de', 'da', 'do', 'dos', 'das', 'and', 'others'))
                 for a in re.split(separador, str(autores or '')))
    return tuple(c for c in conjuntos if c)


def _mesmo_autor(obra, campos):
    nossos = _nomes(obra.get('autor'), ';')
    deles = _nomes(campos.get('author') or campos.get('editor'), r'\s+and\s+')
    if not nossos or not deles:
        return not nossos and not deles
    # A name may come with the surname only, or with extra middle names.
    return any(a <= b or b <= a for a in nossos[:1] for b in deles)


def _digitos(s):
    m = re.search(r'\d+', str(s or ''))
    return m[0] if m else norm(s)


def _isbns(s):
    return {re.sub(r'[^0-9X]', '', x.upper())[-10:-1] for x in re.findall(r'[\dXx-]{10,17}', str(s or ''))} - {''}


def comparar(obra, campos):
    """Similarity score with a .bib entry: 0 = another work; the higher, the more certain."""
    doi, outro_doi = (norm(x.get('doi')) for x in (obra, campos))
    if doi and doi == outro_doi:
        return 100
    principal, completo = _titulos(obra.get('titulo'))
    outro_principal, outro_completo = _titulos(campos.get('title'), campos.get('subtitle'))
    if not principal or not outro_principal or not _mesmo_autor(obra, campos):
        return 0
    if completo == outro_completo:
        nota = 10
    elif principal == outro_principal and (completo == principal or outro_completo == outro_principal):
        nota = 8                                       # only one of the sides recorded the subtitle
    elif principal == outro_principal and (completo.startswith(outro_completo) or outro_completo.startswith(completo)):
        nota = 7
    else:
        return 0
    tradutores, outros = _nomes(obra.get('tradutor'), ';'), _nomes(campos.get('translator'), r'\s+and\s+')
    if tradutores and outros and not any(a <= b or b <= a for a in tradutores for b in outros):
        return 0
    if _isbns(obra.get('isbn')) & _isbns(campos.get('isbn')):
        return 90
    ano, ano_bib = str(obra.get('ano') or '')[:4], (campos.get('date') or campos.get('year') or '')[:4]
    edicao, outra = _digitos(obra.get('edicao')), _digitos(campos.get('edition'))
    # The edition matters: the cited page is valid only for that one. A new printing changes the year, not the pages:
    # it is accepted when edition, publisher and translator are the same.
    tiragem = bool(edicao and edicao == outra and norm(obra.get('editora')) and tradutores and outros
                   and norm(obra.get('editora')) == norm(campos.get('publisher')))
    if (edicao and outra and edicao != outra) or (ano and ano_bib and ano != ano_bib and not tiragem):
        return 0
    return nota + 3*bool(ano and ano == ano_bib) + 2*bool(edicao and edicao == outra)


def existente(obra, registros):
    ligada = N.ficha_da(obra).get('chave_bib')
    if ligada and any(chave == ligada for chave, _ in registros):
        return ligada                                  # saved from here: the link is certain
    notas = [(comparar(obra, campos), chave) for chave, campos in registros]
    melhor = max((n for n, _ in notas), default=0)
    iguais = [chave for n, chave in notas if n == melhor]
    if not melhor:
        # PDF without a known author or year: the link made by hand between the work and the key is used.
        sem_dados = not obra.get('autor') and not obra.get('ano')
        return obra.get('bibkey') if sem_dados and obra.get('bibkey') in dict(registros) else None
    # The key already known to the database breaks the tie between two equally good entries.
    return obra.get('bibkey') if obra.get('bibkey') in iguais else iguais[0]


def edicao_incerta(obra, campos):
    """The .bib file gives a year or edition that Zotero and the PDF do not confirm: the PDF may be another printing."""
    if comparar(obra, campos) >= 90:
        return False
    return bool((campos.get('date') or campos.get('year')) and not obra.get('ano')
                or campos.get('edition') and not obra.get('edicao'))


def situacao(obra, registros):
    """Summary for the screen: {chave, existe, incerta, parecidas}."""
    chave = existente(obra, registros)
    return {'chave': chave, 'existe': bool(chave),
            'incerta': bool(chave) and edicao_incerta(obra, dict(registros)[chave]),
            'parecidas': [] if chave else parecidas(obra, registros)}


def parecidas(obra, registros):
    """Same work in another edition, year or translation: not the same citation, but worth a warning."""
    sem_edicao = {k: obra.get(k) for k in ('titulo', 'autor', 'doi')}
    return [chave for chave, campos in registros
            if comparar(sem_edicao, {k: v for k, v in campos.items() if k not in ('translator',)})
            and not comparar(obra, campos)]


def escapar(valor):
    return T.escapar(valor)


def metadados_bib(obra):
    obra = {**obra, **N.ficha_da(obra)}
    # Address and DOI are literal fields in biblatex: escaping "_" or "%" would break the link.
    m = {k: escapar(v) if isinstance(v, str) and k not in ('url', 'doi', 'ficha') else v for k, v in obra.items()}
    if m.get('url'):
        m['url'] = m['url'].strip().replace(' ', '%20')
    m['tipo'] = obra.get('tipo') or 'book'             # controlled word, not escaped
    return m


def localizador(pagina):
    """Page ready for LaTeX: 80-81 becomes 80--81; empty becomes ?."""
    pagina = escapar(str(pagina or '').strip())
    return re.sub(r'(?<=\w)\s*[-–—]+\s*(?=\w)', '--', pagina) or '?'


def ler_registros(bib=None):
    """Entries of the given .bib file or, without one, of all those of the manuscript in use."""
    return [e for b in (bibs() if bib is None else [Path(bib)]) if b.exists() for e in entradas(b.read_text(encoding='utf-8'))]


def nome_curto(chave, campos):
    """“Garcia, The learning brain”: first author and title, to fit in a list."""
    autor = re.split(r'\s+and\s+', campos.get('author') or campos.get('editor') or '')[0].strip()
    if not autor.startswith('{'):                      # {World Health Organization} is a single name
        autor = autor.split(',')[0] if ',' in autor else autor.split(' ')[-1]
    return ', '.join(filter(None, (limpar_tex(autor), limpar_tex(campos.get('title') or '')))) or chave


def resolver_chave(obra, registros, usadas):
    """(key, already in the .bib file?). Reserves the new key in `usadas`."""
    chave = existente(obra, registros)
    if chave:
        return chave, True
    desejada = N.ficha_da(obra).get('chave_bib') or obra.get('bibkey')
    if desejada and desejada not in usadas and re.fullmatch(r'[A-Za-z0-9_:.+-]+', desejada):
        usadas.add(desejada)
        return desejada, False
    return B.gera_chave(obra.get('autor'), obra.get('ano'), obra.get('titulo', ''), usadas), False


def copiar_passagem(item, bib=None):
    """Resolves the current key for every direct action of the search."""
    registros = ler_registros(bib)
    obra = item['obra']
    chave, existe = resolver_chave(obra, registros, {k for k, _ in registros})
    pagina = localizador(item.get('impressa'))
    return {'chave': chave, 'existe': existe, 'bib': B.entrada(chave, metadados_bib(obra)),
            'tex': B.citacao(chave, pagina), 'parecidas': [] if existe else parecidas(obra, registros),
            'referencia': N.P.referencia(obra, str(item.get('impressa') or '').strip() or '?')}


def gerar(itens, bib=None, banco=None, cabecalho=tr('Basket'), **opcoes):
    registros = ler_registros(bib)
    usadas = {k for k, _ in registros}
    mapeadas, novas, notas, md = {}, [], [], ['# '+cabecalho, '']
    trechos = []
    for item in itens:
        obra = item['obra']
        identidade = obra.get('chave') or str(obra['id'])
        if identidade not in mapeadas:
            chave, existe = resolver_chave(obra, registros, usadas)
            if not existe:
                novas.append(B.entrada(chave, metadados_bib(obra)))
            mapeadas[identidade] = chave
        chave = mapeadas[identidade]
        pagina = str(item.get('impressa') or '').strip()
        nota = B.citacao(chave, localizador(pagina))
        notas.append(nota)
        vocabulario = N.vocabulario_copia(item['trecho'], obra['id'], banco) if banco is not None else ()
        trechos.append(T.citar(item['trecho'], nota, vocabulario=vocabulario, **opcoes))
        md.extend([f"## {obra.get('titulo', '')}", '', N.P.referencia(obra, pagina or '?'),
                   tr('PDF: page {n} · Key: {key}').format(n=item['pdf_pag'], key=chave), '', '> ' + item['trecho'].replace('\n', '\n> '), ''])
        temas = [*item.get('temas', ()), *item.get('etiquetas', ())]
        if temas:
            md.extend([tr('Themes')+': '+', '.join(temas), ''])
        if item.get('anotacao'):
            md.extend([tr('Note')+': ' + item['anotacao'], ''])
        md.extend(['`' + nota + '`', ''])
    return {'bib': '\n\n'.join(novas), 'tex': '\n'.join(notas), 'md': '\n'.join(md),
            'trechos_tex': '\n\n'.join(t for t in trechos if t)}


def chaves_citadas(pasta=None):
    r"""Keys used in \footcite, \cite etc. in the .tex files of the manuscript (read only)."""
    return Manuscrito(pasta or PASTA).chaves()


# ---------- saving to the .bib file ----------
COPIAS = S.DATA/'bib-backups'


def preparar_adicao(obras, bib=None):
    """What would be added: list of dicts {obra, chave, texto, existe, parecidas}."""
    registros = ler_registros(bib)
    usadas, vistos, saida = {k for k, _ in registros}, set(), []
    for obra in obras:
        identidade = obra.get('chave') or str(obra.get('id'))
        if identidade in vistos:
            continue
        vistos.add(identidade)
        chave, existe = resolver_chave(obra, registros, usadas)
        saida.append({'obra': obra, 'chave': chave, 'existe': existe,
                      'texto': '' if existe else B.entrada(chave, metadados_bib(obra)),
                      'parecidas': [] if existe else parecidas(obra, registros)})
    return saida


def adicionar_ao_bib(textos, bib=None, copias=None):
    """Adds entries to the end of the .bib file. Backs it up before and checks it after; nothing existing changes."""
    outras = [] if bib else [k for b in OUTROS for k, _ in ler_registros(b)]
    bib = Path(bib or BIB).resolve()                   # follows symbolic links instead of replacing them
    copias = Path(copias or COPIAS)
    if not bib.exists():
        raise ValueError(tr('File not found: {path}').format(path=bib))
    antes = bib.read_bytes()
    try:
        texto_antes = antes.decode('utf-8')
    except UnicodeDecodeError:
        raise ValueError(tr('Your .bib file is not in UTF-8; to be safe, nothing was saved.')) from None
    registros = entradas(texto_antes)
    novas = entradas('\n\n'.join(textos))
    if len(novas) != len(textos) or not novas:
        raise ValueError(tr('One of the entries is incomplete (braces { } or commas). Nothing was saved.'))
    for t in textos:
        # Counts the braces that are not escaped: an extra one would swallow the next entries.
        limpo = re.sub(r'\\[{}]', '', t)
        if limpo.count('{') != limpo.count('}'):
            raise ValueError(tr('One of the entries has unbalanced braces { }. Nothing was saved.'))
    conhecidas = {k.casefold() for k in [*outras, *(k for k, _ in registros)]}
    for chave, _ in novas:
        if chave.casefold() in conhecidas:
            raise ValueError(tr('The key {key} already exists in your .bib file. Nothing was saved.').format(key=chave))
        conhecidas.add(chave.casefold())
    fim = '\r\n' if '\r\n' in texto_antes else '\n'
    acrescimo = ''.join(fim+t.strip().replace('\r\n', '\n').replace('\n', fim)+fim for t in textos)
    if texto_antes and not texto_antes.endswith('\n'):
        acrescimo = fim+acrescimo
    depois = antes+acrescimo.encode('utf-8')
    if [k for k, _ in entradas(depois.decode('utf-8'))] != [k for k, _ in registros+novas]:
        raise ValueError(tr('Your .bib file seems to have an unfinished entry at the end. Nothing was saved.'))
    copias.mkdir(parents=True, exist_ok=True)
    copia = copias/f'{bib.stem}-{datetime.now():%Y%m%d-%H%M%S-%f}.bib'
    copia.write_bytes(antes)
    fd, nome = tempfile.mkstemp(prefix=bib.name+'.', dir=bib.parent)
    tmp = Path(nome)
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(depois)
            f.flush()
            os.fsync(f.fileno())
        shutil.copymode(bib, tmp)
        if bib.read_bytes() != antes:
            raise ValueError(tr('Another program has just changed your .bib file. Nothing was saved; try again.'))
        tmp.replace(bib)
    finally:
        tmp.unlink(missing_ok=True)
    return {'chaves': [k for k, _ in novas], 'copia': copia, 'gravado': depois, 'bib': bib}


def desfazer_adicao(resultado, bib=None):
    """Goes back to the backup, only if nobody touched the file after it was saved."""
    bib = Path(bib or resultado['bib']).resolve()      # the one that was changed, even if the manuscript is now another
    if bib.read_bytes() != resultado['gravado']:
        raise ValueError(tr('Your .bib file has changed since then; to avoid losing anything, it will not be undone.'))
    tmp = bib.with_name(bib.name+'.undo')
    shutil.copyfile(resultado['copia'], tmp)
    shutil.copymode(bib, tmp)
    tmp.replace(bib)
