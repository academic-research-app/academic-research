"""Incremental indexing of the PDFs in Zotero, from a consistent, read-only copy of its database, and in the folders of the user."""
import json
from contextlib import closing
import re
import sqlite3
import shutil
import subprocess
import tempfile
from collections import Counter
from pathlib import Path

from . import folders as G
from . import front_matter as F
from . import highlights as H
from . import zotero as O
from . import words as P
from . import pdf_text as PDF
from . import page_numbers as Q
from . import recognition as R
from . import tex as T
from . import core as N
from . import export as E
from . import bibtex as B
from . import settings as S
from .i18n import tr

ZOTERO = S.zotero_folder()/'zotero.sqlite'
CAMPOS_ACERVO = {*O.CAMPOS.values(), 'autor', 'tradutor', 'ano', 'tipo'}


def assinatura(fonte=ZOTERO):
    return json.dumps([(p.name, p.stat().st_size, p.stat().st_mtime_ns) for p in (fonte, Path(str(fonte)+'-wal')) if p.exists()])


def copiar_zotero(fonte, destino):
    # Copies database and WAL; SQLite opens only the copy, never the Zotero file.
    for tentativa in range(3):
        antes = assinatura(fonte)
        shutil.copyfile(fonte, destino)
        wal = Path(str(fonte)+'-wal')
        wal_destino = Path(str(destino)+'-wal')
        if wal.exists():
            shutil.copyfile(wal, wal_destino)
        elif wal_destino.exists():
            wal_destino.unlink()
        depois = assinatura(fonte)
        if antes == depois:
            return antes
    raise ValueError(tr('Zotero is changing its database. Close Zotero and try again.'))


def usa_zotero(banco=N.BANCO):
    """Zotero is a source if the user said so; without an answer, if it was already loaded or if there is no other source."""
    if S.values['use_zotero']:
        return S.values['use_zotero'] == 'yes'
    return bool(N.ler_estado('zotero', banco)) or not any(G.configurados())


def pastas_mudaram(banco=N.BANCO):
    atual = G.assinatura()
    return (N.ler_estado('pastas', banco) or '') != atual or bool(atual) and N.ler_estado('leitura', banco) != LEITURA


def conferir_fontes(banco=N.BANCO):
    """What changed outside the application: {'zotero': '' (not a source), 'ausente', 'nunca', 'mudou' or 'igual', 'pastas': changed?, 'ausentes': [...]}."""
    r = {'zotero': '', 'pastas': pastas_mudaram(banco), 'ausentes': [S.short(a) for a in G.listar()[1]]}
    if usa_zotero(banco):
        gravada = N.ler_estado('zotero', banco)
        r['zotero'] = 'ausente' if not ZOTERO.exists() else 'nunca' if not gravada else 'mudou' if zotero_mudou(gravada, banco) else 'igual'
    return r


def zotero_mudou(gravada, banco=N.BANCO, fonte=None):
    """Confirms changes in the library; a WAL checkpoint does not change the works."""
    fonte = Path(fonte) if fonte is not None else ZOTERO
    if N.ler_estado('leitura', banco) != LEITURA:
        return True                                # the reading of PDFs has improved since the last time
    if gravada == assinatura(fonte):
        return False
    with tempfile.TemporaryDirectory(prefix='zotero-check-', dir=S.DATA) as pasta:
        destino = Path(pasta)/'copia.sqlite'
        conferida = copiar_zotero(fonte, destino)
        with closing(sqlite3.connect(destino)) as z, N.conectar(banco) as c:
            if z.execute('PRAGMA quick_check').fetchone()[0] != 'ok':
                raise ValueError(tr('The copy of the Zotero database is inconsistent.'))
            chaves = set(O.todos_com_pdf(z))
            obras = {r['chave']: dict(r) for r in c.execute('SELECT * FROM obras') if not N.de_pasta(dict(r))}
            # New highlights come in by themselves: they do not depend on reading the PDFs again.
            H.trazer_do_zotero(z, c, {k: (O.metadados(z, k) or {}).get('anexo') for k in obras})
            if chaves != obras.keys():
                return True
            for chave, obra in obras.items():
                meta = O.metadados(z, chave)
                if not meta or not meta.get('pdf'):
                    return True
                meta.update(N.visiveis(obra))                     # what was completed by hand is not news from Zotero
                # Optional fields that were removed must also trigger the notice.
                if any(str(meta.get(k) or '') != str(obra.get(k) or '') for k in CAMPOS_ACERVO if k in obra):
                    return True
                arquivo = Path(meta['pdf'])
                st = arquivo.stat()
                fp = c.execute('SELECT mtime FROM arquivos WHERE obra_id=?', (obra['id'],)).fetchone()
                if (str(arquivo) != obra['arquivo'] or st.st_size != obra['tamanho']
                        or (fp and fp[0] != st.st_mtime_ns)):
                    return True
                colecoes = {r[0] for r in z.execute(
                    'SELECT c.collectionName FROM collectionItems ci JOIN collections c USING(collectionID) '
                    'JOIN items i USING(itemID) WHERE i.key=?', (chave,))}
                locais = {r[0] for r in c.execute('SELECT nome FROM colecoes WHERE obra_id=?', (obra['id'],))}
                if colecoes != locais:
                    return True
            # Change only internal to Zotero: remembers this state to avoid copying the database again.
            c.execute('INSERT OR REPLACE INTO estado VALUES(?,?)', ('zotero', conferida))
    return False


DE_TOTAL = re.compile(r'(?:page|p[áa]gina|p[áa]g?\.?)?\s*(\d{1,4})\s*(?:/|of|de)\s*(\d{1,4})', re.I)


def _numeros_da_pagina(texto, pdf):
    """{offset: weight} of the numbers that may be the page number, at the top or bottom of the page."""
    linhas = [l.strip() for l in texto.splitlines() if l.strip()]
    pesos = {}
    for l in linhas[:3]+linhas[-3:]:
        l = re.sub(r'(?<!\S)\d(?: \d){1,3}(?!\S)', lambda m: m[0].replace(' ', ''), l)       # “1 4 5” → 145
        sozinho = re.fullmatch(r'[^\w()\[\]]*(\d{1,4})[^\w()\[\]]*', l)
        de_total = DE_TOTAL.fullmatch(l)
        if sozinho:
            achados = [(sozinho[1], 1.)]
        elif de_total and int(de_total[1]) <= int(de_total[2]):        # “3 / 19”, “Page 3 of 19”: usual in online journals
            achados = [(de_total[1], 1.)]
        elif len(l) < 90:
            # “84 – Title” is a page header and is worth more than a chapter number; “84 Title” proves less.
            achados = [(m[1], 1.1 if re.search('[|–—-]', m[2]) else .6) for m in (
                re.match(r'(\d{1,4})([\s|–—-]+)[^\W\d]', l), re.search(r'(?<=[^\W\d])(?=[\s|–—-]+(\d{1,4})$)([\s|–—-]+)', l)) if m]
        else:
            achados = []
        for n, peso in achados:
            if 0 < int(n) <= 5000:
                pesos[pdf-int(n)] = max(peso, pesos.get(pdf-int(n), 0))
    return pesos


def numero_impresso(brutos, troca=3.5):
    """Printed number of each PDF page, and the confidence in the whole.

    Chooses the sequence that best explains the entire work. Changing sequence is expensive: only a long stretch
    justifies it. So note marks “(3)”, “(4)”, “(5)” on consecutive pages are not taken for numbering."""
    candidatos = [_numeros_da_pagina(t, i) for i, t in enumerate(brutos, 1)]
    votos = Counter()
    for pesos in candidatos:
        votos.update(pesos)
    estados = [d for d, v in votos.most_common(80) if v >= 1.8]
    if not estados:
        return {i: None for i in range(1, len(brutos)+1)}, 0.
    pontos = {d: 0. for d in estados}
    volta = []
    for pesos in candidatos:
        melhor = max(pontos, key=pontos.get)
        origem = {d: d if pontos[d] >= pontos[melhor]-troca else melhor for d in estados}
        pontos = {d: (pontos[d] if origem[d] == d else pontos[melhor]-troca)+pesos.get(d, 0) for d in estados}
        volta.append(origem)
    d = max(pontos, key=pontos.get)
    caminho = []
    for origem in reversed(volta):
        caminho.append(d)
        d = origem[d]
    caminho.reverse()
    provas = [i for i, d in enumerate(caminho, 1) if d in candidatos[i-1]]
    # Before the first number seen nothing is claimed, except a short step back in the same sequence.
    inicio = provas[0]-6 if provas else len(brutos)+1
    paginas = {i: i-d if i-d > 0 and i >= inicio else None for i, d in enumerate(caminho, 1)}
    return paginas, len(provas)/max(1, len(brutos))


LEITURA = '1'          # changes when the reading of PDFs improves: the library is read again once


def sem_cabecalhos(brutos, paginas):
    """Removes the running header and the page number, which are not the author's text.

    Otherwise the title at the top of every page would get into quotations and count as the subject of the page."""
    bordas = []                                    # per page: {line index: text without numbers}
    for t in brutos:
        cheias = [i for i, l in enumerate(t.split('\n')) if l.strip()]
        linhas = t.split('\n')
        bordas.append({i: PDF.sem_numeros(linhas[i]) for i in dict.fromkeys(cheias[:3]+cheias[-3:]) if len(linhas[i].strip()) < 100})
    onde = {}
    for p, b in enumerate(bordas):
        for chave in set(b.values()):
            if len(re.sub(r'\W', '', chave)) >= 3:
                onde.setdefault(chave, []).append(p)
    saida = []
    for p, t in enumerate(brutos):
        fora = set()
        for i, chave in bordas[p].items():
            linha = t.split('\n')[i].strip()
            lugares = onde.get(chave, [])
            # A running header repeats on nearby pages; its first appearance may be the title itself.
            if len(lugares) >= 4 and p != lugares[0] and sum(abs(q-p) <= 4 for q in lugares) >= 3:
                fora.add(i)
            elif re.sub(r'\W', '', linha) == str(paginas.get(p+1)) or DE_TOTAL.fullmatch(linha):
                fora.add(i)
        saida.append('\n'.join(l for i, l in enumerate(t.split('\n')) if i not in fora) if fora else t)
    return saida


def juntar_letras_soltas(textos):
    pedacos = Counter(resto for t in textos for _, resto in T.LETRA_SOLTA.findall(t))
    if not pedacos:
        return textos
    vezes = Counter(w.lower() for t in textos for w in P.RE_PALAVRA.findall(t))

    def uma_palavra(letra, resto):
        inteira, sozinho = vezes[(letra+resto).lower()], vezes[resto]-pedacos[resto]
        return inteira >= 2 and sozinho <= inteira/20
    return [T.juntar_letra_solta(t, uma_palavra) for t in textos]


def _hifens_perdidos(texto, vocabulario):
    """Words broken at the end of a line whose other half is not on the next one: a sign of mixed columns."""
    linhas = [l.strip() for l in texto.split('\n') if l.strip()]
    pares = ((re.search(r'([^\W\d_]{2,})-$', a), re.match(r'[^\W\d_]+', b)) for a, b in zip(linhas, linhas[1:]))
    return sum(1 for a, b in pares if a and not (b and (a[1]+b[0]).lower() in vocabulario))


def _ler_pdf(arquivo, *opcoes):
    p = subprocess.run(['pdftotext', '-enc', 'UTF-8', *opcoes, str(arquivo), '-'], capture_output=True, timeout=180)
    if p.returncode:
        raise ValueError(tr('This PDF could not be read (protected, invalid or unavailable).'))
    paginas = p.stdout.decode('utf-8', 'replace').split('\f')
    return paginas[:-1] if not paginas[-1].strip() else paginas


def textos_das_paginas(arquivo):
    """Text of each page. In the few two-column articles whose columns come out mixed, uses the order stored in the PDF."""
    brutos = _ler_pdf(arquivo)
    vocabulario = {w.lower() for t in brutos for w in re.findall(r'[^\W\d_]{3,}', t)}
    perdidos = [_hifens_perdidos(t, vocabulario) for t in brutos]
    if max(perdidos, default=0) >= 4:
        outros = _ler_pdf(arquivo, '-raw')
        if len(outros) == len(brutos):
            brutos = [o if n-_hifens_perdidos(o, vocabulario) >= 3 else b for b, o, n in zip(brutos, outros, perdidos)]
    return brutos


def extrair(arquivo, reconhecidas=None):
    """`reconhecidas`: {page: text} read from the images, used only where the PDF itself has no text."""
    brutos = textos_das_paginas(arquivo)
    for n, texto in (reconhecidas or {}).items():
        if n <= len(brutos) and len(brutos[n-1].strip()) < R.POUCO:
            brutos[n-1] = texto
    paginas, conf = numero_impresso(brutos)
    textos = juntar_letras_soltas([P.prepara_texto_pagina(b) for b in sem_cabecalhos(brutos, paginas)])
    idioma = P.detectar_idioma(textos)
    linhas = []
    for i, texto in enumerate(textos, 1):
        if texto:
            linhas.append((i, paginas[i], texto, ' '.join(P.radicais(texto, idioma))))
    return len(brutos), conf, linhas, idioma


def gravar_paginas(c, oid, linhas):
    c.execute('DELETE FROM paginas_norm WHERE rowid IN (SELECT id FROM paginas WHERE obra_id=?)', (oid,))
    c.execute('DELETE FROM paginas_fts WHERE rowid IN (SELECT id FROM paginas WHERE obra_id=?)', (oid,))
    c.execute('DELETE FROM paginas WHERE obra_id=?', (oid,))
    for pdf, imp, texto, stems in linhas:
        cur = c.execute('INSERT INTO paginas(obra_id,pdf_pag,impressa,texto) VALUES(?,?,?,?)', (oid,pdf,imp,texto))
        c.execute('INSERT INTO paginas_fts(rowid,stems) VALUES(?,?)', (cur.lastrowid, stems))
        c.execute('INSERT INTO paginas_norm(rowid,texto) VALUES(?,?)', (cur.lastrowid, N.normalizar(texto)))


def reler(oid, banco=N.BANCO):
    """Takes to the search what was recognized in a scanned work."""
    with N.conectar(banco) as c:
        obra = c.execute('SELECT * FROM obras WHERE id=?', (oid,)).fetchone()
        lidas = R.textos(c, obra['chave'], obra['tamanho']) if obra else None
        if not lidas:
            return
        np, conf, linhas, idioma = extrair(obra['arquivo'], lidas)
        with c:
            c.execute('UPDATE obras SET n_paginas=?,confianca_pag=?,idioma=? WHERE id=?', (np, conf, idioma, oid))
            gravar_paginas(c, oid, linhas)
            if conf < .4:
                Q.completar(c, oid)


def apagar_obra(c, oid):
    """Removes the work from the index. Basket, corrected numbering and completed data are kept, in case it comes back."""
    c.execute('INSERT OR REPLACE INTO retiradas SELECT chave,id,ficha FROM obras WHERE id=?', (oid,))
    c.execute('DELETE FROM paginas_norm WHERE rowid IN (SELECT id FROM paginas WHERE obra_id=?)', (oid,))
    c.execute('DELETE FROM paginas_fts WHERE rowid IN (SELECT id FROM paginas WHERE obra_id=?)', (oid,))
    for tabela in ('paginas', 'colecoes', 'arquivos'):
        c.execute(f'DELETE FROM {tabela} WHERE obra_id=?', (oid,))
    c.execute('DELETE FROM obras WHERE id=?', (oid,))


def retirar_da_pesquisa(obra, banco=N.BANCO):
    """Records the work in excluded.txt and removes it from the index. Zotero and the PDF are not touched."""
    chave = obra['chave']
    if N.de_pasta(obra) and Path(obra['arquivo']).is_file():
        chave = G.chave_de(G.impressao(obra['arquivo']))          # the file may have changed since it received its key
    O.excluir(chave, ', '.join(x for x in (obra.get('autor'), obra.get('titulo')) if x))
    with N.conectar(banco) as c:
        apagar_obra(c, obra['id'])


def atualizar(progresso=lambda n,t: None, banco=N.BANCO, zotero=None, cancelado=lambda: False):
    """Reads what is new in Zotero and in the folders. Works whose PDF did not change are only checked."""
    fonte = Path(zotero or ZOTERO)
    N.iniciar(banco)
    com_zotero = zotero is not None or usa_zotero(banco)
    com_pastas = any(G.configurados()) or any(map(N.de_pasta, N.listar_obras(banco)))       # or the last folder has just been removed
    if com_zotero and not fonte.exists() and (zotero is not None or not com_pastas):
        raise ValueError(tr('Zotero database not found at {path}. Choose the Zotero folder in Preferences.').format(path=fonte))
    S.DATA.mkdir(parents=True, exist_ok=True)
    if not com_zotero or not fonte.exists():
        return _atualizar(progresso, banco, None, com_zotero, cancelado)
    with tempfile.TemporaryDirectory(prefix='zotero-', dir=S.DATA) as pasta:
        destino = Path(pasta)/'copia.sqlite'
        progresso(0, tr('Preparing a local copy of the Zotero database'))
        assinatura_inicial = copiar_zotero(fonte, destino)
        with closing(sqlite3.connect(destino)) as z:
            if z.execute('PRAGMA quick_check').fetchone()[0] != 'ok':
                raise ValueError(tr('The copy of the Zotero database is inconsistent. Close Zotero and try again.'))
            r = _atualizar(progresso, banco, z, True, cancelado)
    if zotero is None and not r.get('cancelada'):
        with N.conectar(banco) as c:
            c.execute('INSERT OR REPLACE INTO estado VALUES(?,?)', ('zotero', assinatura_inicial))
    return r


def _completar_numeros(c, progresso):
    """Looks for the numbering of the works that do not show it on the pages. Each work is examined only once after being read."""
    vistas = c.execute("SELECT valor FROM estado WHERE chave='sem_numero'").fetchone()
    leitura, vistas = json.loads(vistas[0]) if vistas else (LEITURA, [])
    vistas = {tuple(v) for v in vistas} if leitura == LEITURA else set()
    faltam, restam = [tuple(r) for r in c.execute('SELECT o.id,a.mtime FROM obras o JOIN arquivos a ON a.obra_id=o.id WHERE COALESCE(o.confianca_pag,0)<.4')], []
    for n, (oid, mtime) in enumerate(faltam):
        if (oid, mtime) not in vistas:
            progresso(99, tr('Looking for page numbers: {n} of {total}').format(n=n+1, total=len(faltam)))
            with c:
                if Q.completar(c, oid):
                    continue
        restam.append((oid, mtime))
    with c:
        c.execute("INSERT OR REPLACE INTO estado VALUES('sem_numero',?)", (json.dumps((LEITURA, restam)),))


def _colecoes_do_zotero(z, chave):
    return [r[0] for r in z.execute('SELECT c.collectionName FROM collectionItems ci JOIN collections c USING(collectionID) '
                                    'JOIN items i USING(itemID) WHERE i.key=?', (chave,))]


def _atualizar(progresso, banco, z, com_zotero, cancelado):
    """`z` is the copy of the Zotero database, or None. If Zotero is a source but was not found now, its works stay."""
    erros, novas, mantidas = [], 0, 0
    progresso(0, tr('Looking for PDFs'))
    assinatura_pastas = G.assinatura()
    with N.conectar(banco) as c:
        do_zotero, itens, sem_pdf = {}, [], []
        for chave in O.todos_com_pdf(z) if z else ():
            m = O.metadados(z, chave)
            if m and m.get('pdf'):
                do_zotero[chave] = m
            else:
                sem_pdf.append(chave)
        existentes = [dict(r) for r in c.execute('SELECT chave,arquivo FROM obras')]
        ocupados = [m['pdf'] for m in do_zotero.values()]
        if com_zotero and not z:
            ocupados = [o['arquivo'] for o in existentes if not N.de_pasta(o) and o['arquivo'] and Path(o['arquivo']).exists()]
        arquivos, ausentes = G.listar()
        das_pastas = G.dar_chaves(list(arquivos), [o for o in existentes if N.de_pasta(o)], ocupados, O.chaves_excluidas())
        itens = [(chave, Path(m['pdf'])) for chave, m in do_zotero.items()]+das_pastas
        erros += [chave + tr(': PDF not found in local storage.') for chave in sem_pdf]
        registros = E.entradas(E.BIB.read_text(encoding='utf-8')) if E.BIB.exists() else []
        usadas = {k for k,_ in registros} | {r[0] for r in c.execute('SELECT bibkey FROM obras') if r[0]}
        colunas = {r[1] for r in c.execute('PRAGMA table_info(obras)')}
        lida = c.execute("SELECT valor FROM estado WHERE chave='leitura'").fetchone()
        if not lida or lida[0] != LEITURA:
            with c:                        # marks everything as pending; if it stops halfway, it continues later
                c.execute('INSERT OR REPLACE INTO arquivos SELECT id,tamanho,-1 FROM obras')
                c.execute("INSERT OR REPLACE INTO estado VALUES('leitura',?)", (LEITURA,))
        for indice, (chave, arquivo) in enumerate(itens):
            if cancelado():                # each work is saved as a whole; it is safe to stop here
                return {'novas': novas, 'mantidas': mantidas, 'erros': erros, 'cancelada': True}
            progresso(int(100*indice/max(1,len(itens))), tr('Checking work {n} of {total}').format(n=indice+1, total=len(itens)))
            try:
                da_pasta = chave not in do_zotero
                st = arquivo.stat()
                velho = c.execute('SELECT * FROM obras WHERE chave=?', (chave,)).fetchone()
                fp = c.execute('SELECT * FROM arquivos WHERE obra_id=?', (velho['id'],)).fetchone() if velho else None
                mudou = not velho or (velho['arquivo'] != str(arquivo) and not da_pasta) or velho['tamanho'] != st.st_size or (fp and fp['mtime'] != st.st_mtime_ns)
                if mudou:
                    np, conf, linhas, idioma = extrair(arquivo, R.textos(c, chave, st.st_size))
                if not da_pasta:
                    m = do_zotero[chave]
                    dados = {k: v for k, v in m.items() if k in colunas}
                    dados.update({k: m.get(k) for k in CAMPOS_ACERVO if k in colunas})
                elif mudou:
                    m = {k: v for k, (v, _) in F.identificar(arquivo, np).items()}
                    dados = {'chave': chave, **{k: m.get(k) for k in CAMPOS_ACERVO if k in colunas}}
                    dados['titulo'] = ': '.join(filter(None, (m['titulo'], m.get('subtitulo'))))
                else:
                    dados = {k: velho[k] for k in ('chave', *CAMPOS_ACERVO) if k in colunas}
                antiga = None if velho else c.execute('SELECT * FROM retiradas WHERE chave=?', (chave,)).fetchone()
                ficha = (velho or antiga or {'ficha': None})['ficha']
                if ficha:
                    dados.update(N.visiveis({'chave': chave, 'ficha': ficha}), ficha=ficha)
                dados.update(arquivo=str(arquivo), tamanho=st.st_size, no_livro=0)
                bk = E.existente(dados, registros)
                dados['bibkey_existe'] = int(bool(bk))
                dados['bibkey'] = bk or (velho['bibkey'] if velho else B.gera_chave(
                    dados.get('autor') or m.get('organizador'), dados.get('ano'), m.get('titulo', ''), usadas))
                if mudou:
                    dados.update(n_paginas=np, confianca_pag=conf, idioma=idioma)
                with c:
                    if velho:
                        oid = velho['id']
                        c.execute('UPDATE obras SET '+','.join(k+'=?' for k in dados)+' WHERE id=?', [*dados.values(), oid])
                    else:
                        dados['id'] = antiga['id'] if antiga else N.proximo_id(c)       # a work that comes back finds its basket and page numbers
                        c.execute('DELETE FROM retiradas WHERE chave=?', (chave,))
                        cur = c.execute('INSERT INTO obras('+','.join(dados)+') VALUES('+','.join('?' for _ in dados)+')', list(dados.values()))
                        oid = cur.lastrowid
                    if mudou:
                        gravar_paginas(c, oid, linhas)
                        novas += 1
                    else:
                        mantidas += 1
                    c.execute('INSERT OR REPLACE INTO arquivos VALUES(?,?,?)', (oid,st.st_size,st.st_mtime_ns))
                    c.execute('DELETE FROM colecoes WHERE obra_id=?', (oid,))
                    for nome in arquivos[arquivo] if da_pasta else _colecoes_do_zotero(z, chave):
                        c.execute('INSERT OR IGNORE INTO colecoes VALUES(?,?)', (oid,nome))
            except Exception as exc:
                c.rollback()
                erros.append((chave if chave in do_zotero else S.short(arquivo)) + ': ' + str(exc)[:180])
        # Removes from the search what is no longer in any source; keeps the copy stored in the basket.
        ficam = {chave for chave, _ in itens} | set(sem_pdf)
        for r in c.execute('SELECT id,chave,arquivo FROM obras').fetchall():
            if r['chave'] in ficam:
                continue
            if N.de_pasta(dict(r)):
                sem_acesso = any(Path(r['arquivo']).is_relative_to(a) for a in ausentes) and not Path(r['arquivo']).exists()
            else:
                sem_acesso = com_zotero and not z
            if not sem_acesso:
                with c:
                    apagar_obra(c, r['id'])
        _completar_numeros(c, progresso)
        with c:
            if z:
                H.trazer_do_zotero(z, c, {chave: m.get('anexo') for chave, m in do_zotero.items()})
            elif not com_zotero:
                c.execute('DELETE FROM grifos WHERE zotero IS NOT NULL')
            c.execute('INSERT OR REPLACE INTO estado VALUES(?,?)', ('pastas', assinatura_pastas))
    progresso(100, tr('Update finished'))
    return {'novas': novas, 'mantidas': mantidas, 'erros': erros, 'ausentes': [S.short(a) for a in ausentes]}
