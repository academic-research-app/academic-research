"""Local rules of the search, storage and quotation check."""
import difflib
import json
import re
import sqlite3
from collections import Counter
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

from . import words as P
from . import tex as T
from . import settings as S
from .i18n import tr

BANCO = S.DATA/'library.sqlite3'

@contextmanager
def conectar(banco=BANCO):
    c = sqlite3.connect(banco, timeout=30)
    c.row_factory = sqlite3.Row
    c.execute('PRAGMA busy_timeout=30000')
    try:
        with c:
            yield c
    finally:
        c.close()


def iniciar(banco=BANCO):
    Path(banco).parent.mkdir(parents=True, exist_ok=True)
    P.criar_sinonimos()
    with conectar(banco) as c:
        c.execute('PRAGMA journal_mode=WAL')
        # New database (first run, or a lost data folder): starts empty and is filled by indexer.py.
        c.executescript('''
        CREATE TABLE IF NOT EXISTS obras(id INTEGER PRIMARY KEY, chave TEXT UNIQUE, autor TEXT, tradutor TEXT, titulo TEXT,
          ano TEXT, editora TEXT, local TEXT, edicao TEXT, tipo TEXT, doi TEXT, periodico TEXT, volume TEXT, numero TEXT,
          paginas TEXT, url TEXT, isbn TEXT, arquivo TEXT, tamanho INT, n_paginas INT, confianca_pag REAL, no_livro INT,
          bibkey TEXT, bibkey_existe INT, livro TEXT, idioma TEXT, ficha TEXT);
        CREATE TABLE IF NOT EXISTS paginas(id INTEGER PRIMARY KEY, obra_id INT, pdf_pag INT, impressa INT, texto TEXT);
        CREATE INDEX IF NOT EXISTS ix_pag_obra ON paginas(obra_id);
        CREATE VIRTUAL TABLE IF NOT EXISTS paginas_fts USING fts5(stems, tokenize='unicode61 remove_diacritics 2');
        ''')
        colunas = {r[1] for r in c.execute('PRAGMA table_info(obras)')}
        for coluna in ('livro', 'idioma', 'ficha'):            # ficha: the data completed by hand, in JSON
            if coluna not in colunas:
                c.execute(f'ALTER TABLE obras ADD COLUMN {coluna} TEXT')
        c.executescript('''
        CREATE VIRTUAL TABLE IF NOT EXISTS paginas_norm USING fts5(texto, tokenize='unicode61 remove_diacritics 2');
        CREATE TABLE IF NOT EXISTS cesta(id INTEGER PRIMARY KEY, obra_id INTEGER,
          pdf_pag INTEGER, impressa TEXT, trecho TEXT, anotacao TEXT DEFAULT '', obra TEXT,
          ordem INTEGER);
        CREATE TABLE IF NOT EXISTS faixas(id INTEGER PRIMARY KEY, obra_id INTEGER,
          inicio INTEGER, fim INTEGER, deslocamento INTEGER);
        CREATE TABLE IF NOT EXISTS colecoes(obra_id INTEGER, nome TEXT,
          UNIQUE(obra_id,nome));
        CREATE TABLE IF NOT EXISTS arquivos(obra_id INTEGER PRIMARY KEY, tamanho INTEGER, mtime INTEGER);
        CREATE TABLE IF NOT EXISTS estado(chave TEXT PRIMARY KEY, valor TEXT);
        CREATE TABLE IF NOT EXISTS lidas(marca TEXT PRIMARY KEY, quando TEXT);
        CREATE TABLE IF NOT EXISTS retiradas(chave TEXT PRIMARY KEY, id INTEGER, ficha TEXT);
        CREATE TABLE IF NOT EXISTS reconhecidas(chave TEXT, pdf_pag INTEGER, tamanho INTEGER, linhas TEXT, PRIMARY KEY(chave,pdf_pag));
        ''')
        from .highlights import preparar                       # it uses this module
        preparar(c)
        if 'ordem' not in {r[1] for r in c.execute('PRAGMA table_info(cesta)')}:
            # The old version accepted only one passage per page; rebuilds the table without losing anything.
            c.executescript('''
            BEGIN IMMEDIATE;
            CREATE TABLE cesta_nova(id INTEGER PRIMARY KEY, obra_id INTEGER,
              pdf_pag INTEGER, impressa TEXT, trecho TEXT, anotacao TEXT DEFAULT '', obra TEXT, ordem INTEGER);
            INSERT INTO cesta_nova SELECT id,obra_id,pdf_pag,impressa,trecho,anotacao,obra,id FROM cesta;
            DROP TABLE cesta;
            ALTER TABLE cesta_nova RENAME TO cesta;
            COMMIT;
            ''')


def proximo_id(c):
    """Number for a new work. Those present in old baskets, highlights or corrections must not be reused."""
    return c.execute('SELECT COALESCE(MAX(id),0)+1 FROM (SELECT id FROM obras UNION ALL SELECT id FROM retiradas '
                     'UNION ALL SELECT obra_id AS id FROM cesta UNION ALL SELECT obra_id AS id FROM faixas '
                     'UNION ALL SELECT obra_id AS id FROM grifos)').fetchone()[0]


def normalizar(s):
    s = re.sub(r'[-\u00ad]\s*\n\s*', '', s).replace('\u00ad', '')
    return ' '.join(P.RE_PALAVRA.findall(P.sem_acento(s).lower().replace('-', ' ')))


def vocabulario_copia(texto, obra_id, banco=BANCO):
    """Checks whole spellings only in the source work, without changing its index."""
    candidatos = {forma.casefold() for m in T.PARTIDA.finditer(texto)
                  for forma in (m[1]+m[3], m[1]+'-'+m[3])}
    if not candidatos:
        return set()
    encontradas = set()
    with conectar(banco) as c:
        for palavra in candidatos:
            variantes = sorted({palavra, palavra.capitalize(), palavra.upper()})
            # Candidates have only letters and hyphens: no SQL wildcards.
            condicao = ' OR '.join('texto LIKE ?' for _ in variantes)
            for r in c.execute('SELECT texto FROM paginas WHERE obra_id=? AND ('+condicao+')',
                               [obra_id] + ['%'+v+'%' for v in variantes]):
                encontradas.update(p.casefold() for p in P.RE_PALAVRA.findall(r[0])
                                   if p.casefold() in candidatos)
                if palavra in encontradas:
                    break
    return encontradas


def palavra_inteira(letra, resto, obra_id, banco=BANCO):
    """The work has the whole word and not the loose piece: “E studos” is “Estudos”."""
    with conectar(banco) as c:
        def ha(palavra):
            alvo = normalizar(palavra)
            return alvo and c.execute('SELECT 1 FROM paginas_norm JOIN paginas p ON p.id=paginas_norm.rowid WHERE paginas_norm MATCH ? '
                                      'AND p.obra_id=? LIMIT 1', (f'"{alvo}"', obra_id)).fetchone()
        return bool(ha(letra+resto) and not ha(resto))


def grupos_de_sinonimos(idiomas=(None,)):
    """Dictionary lines as lists of (term, stemmed forms)."""
    if not P.SINONIMOS.exists():
        return []
    grupos = []
    for linha in P.SINONIMOS.read_text(encoding='utf-8').splitlines():
        if not linha.strip().startswith('#'):
            termos = [t.strip() for t in linha.split(',') if t.strip()]
            grupos.append([(t, _formas(t, idiomas)) for t in termos if P.radicais(t)])
    return grupos


def _formas(termo, idiomas=(None,)):
    """Stems of the term in every language of the library, and of its other spelling: decision-making also counts as decision making."""
    grafias = [termo]
    if '-' in termo:
        grafias.append(termo.replace('-', ' '))
    elif ' ' in termo:
        palavras = P.RE_PALAVRA.findall(termo)
        if len(palavras) == 2:
            grafias.append('-'.join(palavras))
    return [f for f in dict.fromkeys(tuple(P.radicais(g, i)) for g in grafias for i in idiomas) if f]


def conceitos(texto, desligados=(), idiomas=(None,)):
    """Each typed word becomes a concept; each concept accepts several forms (synonyms).

    desligados: words without any synonym, or pairs (word, synonym) refused one by one."""
    texto = re.sub('[“”„«»]', '"', texto)
    resultado, grupos, anterior = [], grupos_de_sinonimos(idiomas), None
    paradas = P.paradas(idiomas)
    for m in re.finditer(r'"([^"]+)"|([^\s"]+)', texto):
        if m[1]:
            anterior = None
            frase = normalizar(m[1])
            if frase:
                resultado.append({'rotulo': '"' + m[1].strip() + '"', 'alts': _formas(m[1], idiomas), 'exata': frase,
                                  'usados': [m[1]], 'opcoes': []})
            continue
        for w in P.RE_PALAVRA.findall(m[2]):
            if w.lower() in paradas or len(w) < 2:
                anterior = None
                continue
            formas = _formas(w, idiomas)
            if any(x['alts'][0] == formas[0] and not x['exata'] for x in resultado):
                continue
            conceito = {'rotulo': w, 'exata': None, 'opcoes': [], 'usados': [w], 'alts': list(formas), 'juntas': []}
            for grupo in grupos:
                if any(set(rs) & set(formas) for _, rs in grupo):
                    conceito['opcoes'].extend(t for t, rs in grupo
                                              if not set(rs) & set(formas) and t not in conceito['opcoes'])
            # Neighbouring words may also be joined by a hyphen in the text.
            if anterior is not None and '-' not in w and '-' not in anterior['rotulo']:
                juntas = [(P.radical(anterior['rotulo']+'-'+w, i),) for i in idiomas]
                anterior['juntas'].extend(juntas)
                conceito['juntas'].extend(juntas)
            anterior = conceito
            resultado.append(conceito)
    # A synonym shared by two typed words would let a single occurrence count for both.
    soltos = [c for c in resultado if not c['exata']]
    formas_de = {id(c): {f for t in [c['rotulo'], *c['opcoes']] for f in _formas(t, idiomas)} for c in soltos}
    for c in soltos:
        alheias = set().union(*(formas_de[id(x)] for x in soltos if x is not c)) if len(soltos) > 1 else set()
        c['opcoes'] = [t for t in c['opcoes'] if not alheias.intersection(_formas(t, idiomas))]
        if c['rotulo'] not in desligados:
            for t in c['opcoes']:
                if (c['rotulo'], t) not in desligados:
                    c['usados'].append(t)
                    c['alts'].extend(_formas(t, idiomas))
        c['alts'] = list(dict.fromkeys(c['alts']+c.pop('juntas')))
    return resultado


def pagina_impressa(c, obra_id, pdf, estimada, confianca=1):
    r = c.execute('SELECT deslocamento FROM faixas WHERE obra_id=? AND inicio<=? AND fim>=? ORDER BY id DESC LIMIT 1', (obra_id, pdf, pdf)).fetchone()
    if r:
        return str(pdf + r[0])
    return str(estimada) if estimada is not None and confianca >= .4 else ''


def salvar_faixas(obra_id, faixas, banco=BANCO):
    faixas = sorted(faixas)
    anterior = 0
    for inicio, fim, deslocamento in faixas:
        if inicio < 1 or fim < inicio or inicio <= anterior or inicio + deslocamento < 1:
            raise ValueError(tr('Use positive ranges, in order and without overlap; the printed page must be positive.'))
        anterior = fim
    with conectar(banco) as c:
        c.execute('DELETE FROM faixas WHERE obra_id=?', (obra_id,))
        c.executemany('INSERT INTO faixas(obra_id,inicio,fim,deslocamento) VALUES(?,?,?,?)', [(obra_id, *f) for f in faixas])


def listar_obras(banco=BANCO):
    with conectar(banco) as c:
        return [dict(r) for r in c.execute('SELECT * FROM obras ORDER BY titulo')]


# Completed fields that are also used by the search, the filters and the Library tab.
VISIVEIS = ('autor', 'tradutor', 'ano', 'editora', 'local', 'edicao', 'isbn', 'volume', 'numero', 'periodico', 'livro', 'paginas', 'doi', 'url')
DE_PASTA = 'pdf-'                                      # start of the key of the works that do not come from Zotero


def de_pasta(obra):
    return str(obra.get('chave') or '').startswith(DE_PASTA)


def ficha_da(obra):
    """What the user completed in this work (Zotero and the PDF are not changed)."""
    ficha = obra.get('ficha')
    return json.loads(ficha) if ficha else {}


def visiveis(obra):
    """The columns that the completed data change. The title is only replaced when it does not come from Zotero."""
    ficha = ficha_da(obra)
    colunas = {k: ficha[k] for k in VISIVEIS if k in ficha}
    if de_pasta(obra):
        if ficha.get('titulo'):
            colunas['titulo'] = ': '.join(filter(None, (ficha['titulo'], ficha.get('subtitulo'))))
        if ficha.get('tipo'):
            colunas['tipo'] = ficha['tipo']
    return colunas


def guardar_ficha(obra, mudancas, banco=BANCO):
    """Keeps the completed fields and returns the columns that changed, to update the screen."""
    with conectar(banco) as c:
        r = c.execute('SELECT id,ficha FROM obras WHERE chave=?', (obra['chave'],)).fetchone()
        if not r:
            return {}
        bibkey = mudancas.pop('bibkey', None)
        ficha = json.dumps({**ficha_da(dict(r)), **mudancas}, ensure_ascii=False)
        novas = {'ficha': ficha, **visiveis({'chave': obra['chave'], 'ficha': ficha}), **({'bibkey': bibkey} if bibkey else {})}
        c.execute('UPDATE obras SET '+','.join(k+'=?' for k in novas)+' WHERE id=?', [*novas.values(), r['id']])
        for item in c.execute('SELECT id,obra FROM cesta WHERE obra_id=?', (r['id'],)).fetchall():
            c.execute('UPDATE cesta SET obra=? WHERE id=?',
                      (json.dumps({**json.loads(item['obra']), **novas}, ensure_ascii=False), item['id']))
    return novas


def obras_so_imagem(banco=BANCO):
    """Works whose PDF has no text: they open in the reader, but never appear in the search."""
    with conectar(banco) as c:
        return {r[0] for r in c.execute('SELECT id FROM obras WHERE id NOT IN (SELECT DISTINCT obra_id FROM paginas)')}


def corrigir_daqui(obra_id, pdf, impressa, banco=BANCO):
    """Replaces the numbering from here to the end, keeping the previous ranges."""
    with conectar(banco) as c:
        obra = c.execute('SELECT n_paginas FROM obras WHERE id=?', (obra_id,)).fetchone()
        if not obra or not 1 <= pdf <= obra[0] or impressa < 1:
            raise ValueError(tr('Check the PDF page and use a positive printed number.'))
        anteriores = [(r['inicio'], min(r['fim'], pdf-1), r['deslocamento'])
                      for r in c.execute('SELECT * FROM faixas WHERE obra_id=? AND inicio<?', (obra_id, pdf))]
        # Validation and writing in the same transaction; individual fixes in the basket are not affected.
        c.execute('DELETE FROM faixas WHERE obra_id=?', (obra_id,))
        c.executemany('INSERT INTO faixas(obra_id,inicio,fim,deslocamento) VALUES(?,?,?,?)',
                      [(obra_id, *f) for f in anteriores] + [(obra_id, pdf, obra[0], impressa-pdf)])


def numerar_tudo(obra_id, pdf, impressa, banco=BANCO):
    """The whole document follows the number of one page. The pages before number 1 (cover, credits) are left without a number."""
    with conectar(banco) as c:
        obra = c.execute('SELECT n_paginas FROM obras WHERE id=?', (obra_id,)).fetchone()
    if not obra or not 1 <= pdf <= (obra[0] or 0) or impressa < 1:
        raise ValueError(tr('Check the PDF page and use a positive printed number.'))
    salvar_faixas(obra_id, [(max(1, pdf-impressa+1), obra[0], impressa-pdf)], banco)


def obras_sem_numero(banco=BANCO):
    """Works with text whose printed page numbers are unknown: their citations would come out as “p. ?”."""
    with conectar(banco) as c:
        return {r[0] for r in c.execute('SELECT id FROM obras WHERE COALESCE(confianca_pag,0)<.4 AND id NOT IN (SELECT obra_id FROM faixas) '
                                        'AND id IN (SELECT DISTINCT obra_id FROM paginas)')}


def completar_cesta(obra, banco=BANCO):
    """Gives a page number to the passages of the work that went into the basket without one."""
    impressa = numeracao(obra, banco)
    with conectar(banco) as c:
        novas = [(impressa(r['pdf_pag']), r['id']) for r in c.execute("SELECT id,pdf_pag FROM cesta WHERE obra_id=? AND COALESCE(impressa,'')=''", (obra['id'],))]
        c.executemany('UPDATE cesta SET impressa=? WHERE id=?', [n for n in novas if n[0]])
    return sum(bool(n) for n, _ in novas)


def _consulta(cs, filtros, campos):
    """Builds the SQL for the candidates: stems in the stem index; exact phrases in the literal index."""
    sql = f'''SELECT {campos} FROM paginas_fts f
      JOIN paginas p ON p.id=f.rowid JOIN obras o ON o.id=p.obra_id WHERE 1'''
    args = []
    soltos = [x for x in cs if not x['exata']]
    if soltos:
        sql += ' AND paginas_fts MATCH ?'
        args.append(' AND '.join(P._expr_fts(x['alts']) for x in soltos))
    for x in cs:
        if x['exata']:
            sql += ' AND p.id IN (SELECT rowid FROM paginas_norm WHERE paginas_norm MATCH ?)'
            args.append('"'+x['exata']+'"')
    if filtros.get('obras'):
        sql += ' AND o.id IN (' + ','.join('?' for _ in filtros['obras']) + ')'
        args.extend(filtros['obras'])
    if filtros.get('autor'):
        # Compares without accents and in any order: "ana garcia" finds "García, Ana".
        for palavra in normalizar(filtros['autor']).split():
            sql += ' AND sem_acento(o.autor) LIKE ?'
            args.append('%' + palavra + '%')
    if filtros.get('ano'):
        sql += ' AND o.ano LIKE ?'
        args.append('%' + filtros['ano'] + '%')
    de, ate = filtros.get('ano_de'), filtros.get('ano_ate')
    if de or ate:
        # Unknown dates do not become year zero. Full dates use the first four digits.
        sql += " AND trim(o.ano) GLOB '[0-9][0-9][0-9][0-9]*'"
        for valor, operador in ((de, '>='), (ate, '<=')):
            if valor:
                sql += f' AND CAST(substr(trim(o.ano),1,4) AS INTEGER) {operador} ?'
                args.append(int(valor))
    if filtros.get('citadas'):
        sql += ' AND o.no_livro=1'
    if filtros.get('colecao'):
        sql += ' AND EXISTS(SELECT 1 FROM colecoes cl WHERE cl.obra_id=o.id AND cl.nome=?)'
        args.append(filtros['colecao'])
    return sql, args


def idiomas_do_acervo(banco=BANCO):
    """Languages of the indexed works: each page is stemmed in its own, so a query is stemmed in all of them."""
    with conectar(banco) as c:
        return [r[0] for r in c.execute('SELECT idioma FROM obras GROUP BY idioma ORDER BY count(*) DESC, idioma')] or [None]


@lru_cache(maxsize=50000)
def _partes(palavra):
    return tuple(normalizar(palavra).split())


def _literais(texto):
    """Normalized words; hyphenated ones count separately, but remember where they came from."""
    palavras, origens = [], []
    for i, w in enumerate(P.RE_PALAVRA.findall(texto)):
        for parte in _partes(w):
            palavras.append(parte)
            origens.append(i)
    return palavras, origens


def buscar(texto, desligados=(), filtros=None, largura=40, limite=300, banco=BANCO):
    idiomas = idiomas_do_acervo(banco)
    cs = conceitos(texto, desligados, idiomas)
    if not cs:
        return {'conceitos': [], 'passagens': [], 'livros': [], 'sugestoes': [], 'total': 0}
    filtros = filtros or {}
    de, ate = filtros.get('ano_de'), filtros.get('ano_ate')
    if de and ate and int(de) > int(ate):
        raise ValueError(tr('The first year must not be later than the last one.'))
    tem_exata = any(x['exata'] for x in cs)
    if tem_exata:
        preparar_conferencia(banco)
    # The original text is needed only to validate phrases and build the final excerpts.
    sql, args = _consulta(cs, filtros, 'p.id,p.obra_id,p.pdf_pag,f.stems' + (',p.texto' if tem_exata else ''))
    resultados, resumo, frequentes = [], {}, Counter()
    with conectar(banco) as c:
        c.create_function('sem_acento', 1, lambda s: P.sem_acento(s or '').lower(), deterministic=True)
        # A consistent snapshot even while another WAL connection is indexing.
        c.execute('BEGIN')
        obras = {o['id']: dict(o) for o in c.execute('SELECT * FROM obras')}
        procurados = [P.separar(x['alts']) for x in cs]

        def anotar(r, perto, score, inicio=None, fim=None):
            o = obras[r['obra_id']]
            livro = resumo.setdefault(o['id'], {'obra': o, 'paginas': 0, 'proximas': 0})
            livro['paginas'] += 1
            livro['proximas'] += int(perto)
            resultados.append({'id': r['id'], 'obra': o, 'pdf_pag': r['pdf_pag'], 'perto': perto, 'score': score, 'inicio': inicio, 'fim': fim})
        um_so = [f' {radical} ' for radical in procurados[0][0]] if len(cs) == 1 and not tem_exata else ()
        for r in c.execute(sql, args):
            cheio = ' ' + r['stems'] + ' '
            if um_so and not any(frase in cheio for _, frase in procurados[0][1]):
                # A single word has no distances to measure: counting is enough, and the place is found only for what will be shown.
                vezes = sum(map(cheio.replace(' ', '  ').count, um_so))
                if vezes:
                    anotar(r, True, 10000+min(200, vezes))
                continue
            tokens = r['stems'].split()
            literais, origens = _literais(r['texto']) if tem_exata else ((), ())
            pos, fins = [], {}
            for conceito, (soltas, compostas) in zip(cs, procurados):
                if conceito['exata']:
                    alvo = tuple(conceito['exata'].split())
                    ps = []
                    for i in P._posicoes(literais, [alvo]):
                        ps.append(origens[i])
                        fins[origens[i]] = max(fins.get(origens[i], 0), origens[i+len(alvo)-1])
                    ps = sorted(set(ps))
                else:
                    ps = P.onde_aparecem(tokens, cheio, soltas, compostas)
                if not ps:
                    break
                pos.append(ps)
            if len(pos) < len(cs):
                continue
            # The extent includes the end of phrases and compound alternatives.
            inicio, fim, _ = P.melhor_janela(tokens, pos, largura)
            for conceito, ps in zip(cs, pos):
                for i in ps:
                    if inicio <= i <= fim or i == inicio:
                        fim = max(fim, fins.get(i, i))
                        for alt in conceito['alts']:
                            if len(alt) > 1 and tuple(tokens[i:i+len(alt)]) == alt:
                                fim = max(fim, i+len(alt)-1)
            perto = fim - inicio <= largura
            anotar(r, perto, (10000 if perto else 0) - (fim-inicio)*3 + min(200, sum(len(x) for x in pos)), inicio, fim)
        resultados.sort(key=lambda x: -x['score'])
        total = len(resultados)
        # Ranking and counts cover everything; only what will be shown is materialized.
        resultados = resultados[:limite]
        alvos = [a for x in cs for a in x['alts']]
        for p in resultados:
            r = c.execute('SELECT p.texto,p.impressa,f.stems FROM paginas p JOIN paginas_fts f ON f.rowid=p.id WHERE p.id=?',
                          (p.pop('id'),)).fetchone()
            texto = r['texto']
            palavras = P.palavras_com_posicao(texto)
            ini, fim = p.pop('inicio'), p.pop('fim')
            # Reuses the stored stems instead of stemming the original again.
            stems = r['stems'].split()
            if ini is None:
                ini = fim = next(i for i, t in enumerate(stems) if t in procurados[0][0])
            if len(palavras) == len(stems):
                t, off, _ = P.trecho(texto, palavras, ini, min(fim, len(palavras)-1))
                marcado = P.destaca(t, off, palavras, stems, alvos)
            else:
                t, marcado = texto[:500], texto[:500]
            p.update(trecho=t, marcado=marcado,
                     impressa=pagina_impressa(c, p['obra']['id'], p['pdf_pag'], r['impressa'],
                                              p['obra'].get('confianca_pag') or 0))
        paradas = P.paradas(idiomas)
        for p in resultados[:60]:
            frequentes.update(w.lower() for w in P.RE_PALAVRA.findall(p['trecho']) if len(w) > 4 and w.lower() not in paradas and w.lower() not in P.LIGACOES)
    proibidos = {P.radical(w, i) for x in cs for w in x['usados']+x['opcoes'] for i in idiomas}
    sugestoes = [w for w, n in frequentes.most_common(50) if not {P.radical(w, i) for i in idiomas} & proibidos][:12]
    return {'conceitos': cs, 'passagens': resultados, 'livros': sorted(resumo.values(), key=lambda x: (-x['proximas'], -x['paginas'])), 'sugestoes': sugestoes, 'total': total}


def adicionar(passagem, banco=BANCO):
    """Stores the passage; returns False if the same text of the same page was already in the basket."""
    o = passagem['obra']
    trecho = passagem['trecho'].strip()
    with conectar(banco) as c:
        for r in c.execute('SELECT trecho FROM cesta WHERE obra_id=? AND pdf_pag=?', (o['id'], passagem['pdf_pag'])):
            if normalizar(r['trecho']) == normalizar(trecho):
                return False
        c.execute('INSERT INTO cesta(obra_id,pdf_pag,impressa,trecho,anotacao,obra,ordem) VALUES(?,?,?,?,?,?,'
                  '(SELECT COALESCE(MAX(ordem),0)+1 FROM cesta))',
                  (o['id'], passagem['pdf_pag'], str(passagem.get('impressa') or ''), trecho, passagem.get('anotacao') or '',
                   json.dumps(o, ensure_ascii=False)))
    return True


def cesta(banco=BANCO):
    with conectar(banco) as c:
        itens = [dict(r) for r in c.execute('SELECT * FROM cesta ORDER BY ordem,id')]
    for item in itens:
        item['obra'] = json.loads(item['obra'])
        item['impressa'] = item['impressa'] or ''
        item['anotacao'] = item['anotacao'] or ''
    return itens


def editar_cesta(ident, campo, valor, banco=BANCO):
    if campo not in ('impressa', 'anotacao', 'trecho'):
        raise ValueError(tr('Unknown field in the basket.'))
    with conectar(banco) as c:
        c.execute(f'UPDATE cesta SET {campo}=? WHERE id=?', (valor, ident))


def remover_cesta(idents, banco=BANCO):
    """Removes and returns the rows, so that it can be undone."""
    idents = list(idents)
    with conectar(banco) as c:
        marcas = ','.join('?' for _ in idents)
        linhas = [dict(r) for r in c.execute(f'SELECT * FROM cesta WHERE id IN ({marcas})', idents)]
        c.execute(f'DELETE FROM cesta WHERE id IN ({marcas})', idents)
    return linhas


def devolver_cesta(linhas, banco=BANCO):
    with conectar(banco) as c:
        for l in linhas:
            c.execute('INSERT OR IGNORE INTO cesta('+','.join(l)+') VALUES('+','.join('?' for _ in l)+')', list(l.values()))


def ordenar_cesta(idents, banco=BANCO):
    with conectar(banco) as c:
        c.executemany('UPDATE cesta SET ordem=? WHERE id=?', [(i, ident) for i, ident in enumerate(idents, 1)])


def parafrases_lidas(banco=BANCO):
    """The sentences that the author read and approved: paraphrases, and passages that may stay without quotation marks."""
    with conectar(banco) as c:
        return {r[0] for r in c.execute('SELECT marca FROM lidas')}


def aprovar_parafrase(marca, sim=True, banco=BANCO):
    with conectar(banco) as c:
        if sim:
            c.execute("INSERT OR IGNORE INTO lidas VALUES(?,datetime('now','localtime'))", (marca,))
        else:
            c.execute('DELETE FROM lidas WHERE marca=?', (marca,))


def preparar_conferencia(banco=BANCO):
    """Literal index, independent of the stems: makes accent-insensitive queries possible."""
    with conectar(banco) as c:
        # Indexing keeps this table in the same transaction as the pages; it is almost always complete.
        if c.execute('SELECT (SELECT count(*) FROM paginas)-(SELECT count(*) FROM paginas_norm_docsize)').fetchone()[0] <= 0:
            return
        linhas = c.execute('SELECT p.id,p.texto FROM paginas p WHERE NOT EXISTS (SELECT 1 FROM paginas_norm n WHERE n.rowid=p.id)')
        while lote := linhas.fetchmany(300):
            with c:
                c.executemany('INSERT OR REPLACE INTO paginas_norm(rowid,texto) VALUES(?,?)', [(r['id'], normalizar(r['texto'])) for r in lote])


def palavras_originais_normalizadas(texto):
    """Keeps the original limits even when normalization joins broken lines."""
    limpo, origens = [], []
    inicio = 0
    cortes = list(re.finditer(r'[-\u00ad]\s*\n\s*|\u00ad', texto))
    for fim, proximo in [(m.start(), m.end()) for m in cortes] + [(len(texto), len(texto))]:
        for i in range(inicio, fim):
            for letra in P.sem_acento(texto[i]).lower():
                limpo.append(' ' if letra == '-' else letra)
                origens.append(i)
        inicio = proximo
    return [(m.group(0), origens[m.start()], origens[m.end()-1]+1)
            for m in P.RE_PALAVRA.finditer(''.join(limpo))]


def trecho_parecido(a, b, minimo=.68):
    """(similarity, start, end) of the piece of b closest to a. Lists of words."""
    onde, total = {}, Counter(a)
    for i, w in enumerate(a):
        onde.setdefault(w, []).append(i)
    inicios = {max(0, j-i+d) for j, w in enumerate(b) for i in onde.get(w, ()) for d in (-2, 0, 2)}
    # The words in common give an upper bound for the similarity: only promising windows are really compared.
    comum = [w if w in total else None for w in b]
    janelas = []
    for inicio in inicios:
        for delta in (-2, 0, 2):
            fim = min(len(b), inicio+len(a)+delta)
            if fim > inicio:
                pedaco = Counter(w for w in comum[inicio:fim] if w)
                teto = 2*sum(min(n, total[w]) for w, n in pedaco.items())/(len(a)+fim-inicio)
                if teto >= minimo:
                    janelas.append((-teto, inicio, fim))
    melhor = (0, 0, 0)
    for teto, inicio, fim in sorted(janelas):
        if -teto <= melhor[0]:
            break
        s = difflib.SequenceMatcher(None, a, b[inicio:fim], autojunk=False).ratio()
        if s > melhor[0]:
            melhor = (s, inicio, fim)
    if not melhor[0]:
        return melhor
    # Adjusts the ends: the original starts and ends where the quotation would start and end in it.
    nota, inicio, fim = melhor
    casados = [m for m in difflib.SequenceMatcher(None, a, b[inicio:fim], autojunk=False).get_matching_blocks() if m.size]
    primeiro, ultimo = casados[0], casados[-1]
    return (nota, max(0, inicio+primeiro.b-primeiro.a), min(len(b), inicio+ultimo.b+len(a)-ultimo.a))


def conferir(texto, banco=BANCO, limite=15, obras=None):
    """Where the text appears, from the closest match down. `obras` limits the search to these identifiers."""
    alvo = normalizar(texto)
    if len(alvo.split()) < 3:
        raise ValueError(tr('Paste a passage with at least three words.'))
    preparar_conferencia(banco)
    palavras_alvo = alvo.split()
    inteiro = re.compile(r'(?<!\w)' + re.escape(alvo) + r'(?!\w)')
    amostra = sorted(set(palavras_alvo), key=len, reverse=True)[:8]
    correspondencias = []
    vistos = set()
    so_nestas = '' if obras is None else f" AND p.obra_id IN ({','.join(str(int(o)) for o in obras)})"
    with conectar(banco) as c:
        fichas = {o['id']: dict(o) for o in c.execute('SELECT * FROM obras')}
        def examinar(expr, aproximada=False):
            sql = '''SELECT p.*, paginas_norm.texto AS norm FROM paginas_norm JOIN paginas p ON p.id=paginas_norm.rowid
               WHERE paginas_norm MATCH ?'''+so_nestas
            if aproximada:
                sql += ' ORDER BY bm25(paginas_norm) LIMIT 600'
            for r in c.execute(sql, (expr,)):
                if r['id'] in vistos:
                    continue
                vistos.add(r['id'])
                original = r['texto']
                norm = r['norm']
                exato = inteiro.search(norm)
                escore, ini, fim = 1.0, 0, 0
                if exato:
                    ini = len(norm[:exato.start()].split())
                    fim = ini + len(palavras_alvo)
                elif aproximada:
                    escore, ini, fim = trecho_parecido(palavras_alvo, norm.split())
                    if escore < .68:
                        continue
                else:
                    # Lets this page be examined again in the approximate phase.
                    vistos.remove(r['id'])
                    continue
                palavras = palavras_originais_normalizadas(original)
                if palavras and fim <= len(palavras):
                    recorte = original[palavras[ini][1]:palavras[fim-1][2]]
                else:
                    recorte = original[:600]
                o = fichas[r['obra_id']]
                correspondencias.append({'obra': o, 'pdf_pag': r['pdf_pag'], 'impressa': pagina_impressa(c, o['id'], r['pdf_pag'], r['impressa'], o.get('confianca_pag') or 0), 'trecho': recorte, 'score': escore, 'exata': bool(exato)})
        examinar(' AND '.join('"'+r+'"' for r in amostra))
        if len(correspondencias) < limite:
            examinar(' OR '.join('"'+r+'"' for r in amostra), True)
    return sorted(correspondencias, key=lambda x: -x['score'])[:limite]


def numeracao(obra, banco=BANCO):
    """Function that gives the printed number ('' if unknown) of any page of the work."""
    with conectar(banco) as c:
        estimadas = dict(c.execute('SELECT pdf_pag,impressa FROM paginas WHERE obra_id=?', (obra['id'],)).fetchall())
        faixas = [tuple(f) for f in c.execute('SELECT inicio,fim,deslocamento FROM faixas WHERE obra_id=? ORDER BY id DESC', (obra['id'],))]
    if (obra.get('confianca_pag') or 0) < .4:
        estimadas = {}

    def numero(pdf):
        for inicio, fim, deslocamento in faixas:
            if inicio <= pdf <= fim:
                return str(pdf+deslocamento)
        return str(estimadas.get(pdf) or '')
    return numero


def impressa_da_pagina(obra, pdf, banco=BANCO):
    return numeracao(obra, banco)(pdf)


def pdf_da_impressa(obra, numero, banco=BANCO):
    """First page of the PDF with this printed number, or None."""
    impressa = numeracao(obra, banco)
    return next((pdf for pdf in range(1, (obra.get('n_paginas') or 0)+1) if impressa(pdf) == str(numero)), None)


def faixas_da_obra(obra_id, banco=BANCO):
    with conectar(banco) as c:
        return [tuple(f) for f in c.execute('SELECT inicio,fim,deslocamento FROM faixas WHERE obra_id=? ORDER BY inicio', (obra_id,))]


def ler_estado(chave, banco=BANCO):
    with conectar(banco) as c:
        r = c.execute('SELECT valor FROM estado WHERE chave=?', (chave,)).fetchone()
        return r[0] if r else None
