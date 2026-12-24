"""Text of the scanned PDFs: Tesseract, on this computer, reads the image of each page. The PDF is not changed.

What was read is kept in the database, with the place of each word, so the search, the highlights and the selection work as in any other work."""
import csv
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from . import core as N
from . import pdf_text as PDF
from . import words as P
from .i18n import tr, trn

CODIGOS = {'portuguese': 'por', 'english': 'eng', 'spanish': 'spa', 'french': 'fra', 'german': 'deu', 'italian': 'ita'}
ALTURA = 3400                      # limit, in pixels, of the longest side of the image
POUCO = 20                         # a page with fewer letters than this has no text of its own
FALHAS = ValueError, OSError, KeyError, subprocess.SubprocessError
COMANDO = 'sudo apt install tesseract-ocr tesseract-ocr-por'


def instalados():
    """The languages of the Tesseract of this computer that the application knows, or an empty tuple."""
    if not shutil.which('tesseract'):
        return ()
    try:
        p = subprocess.run(['tesseract', '--list-langs'], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return ()
    achados = set((p.stdout+p.stderr).split())
    return tuple(c for c in CODIGOS.values() if c in achados)


def ler_linhas(tsv):
    """[[block, [[x0, y0, x1, y1, word], …]], …] from the table of Tesseract, with the boxes as fractions of the page."""
    linhas, largura, altura, atual = [], 1, 1, None
    for r in csv.DictReader(io.StringIO(tsv), delimiter='\t', quoting=csv.QUOTE_NONE):
        x, y, w, h = (int(r[k]) for k in ('left', 'top', 'width', 'height'))
        if r['level'] == '1':
            largura, altura = max(1, w), max(1, h)
        palavra = (r['text'] or '').strip()
        # Stains and drawings become loose signs with little certainty.
        if r['level'] != '5' or not palavra or float(r['conf']) < (30 if any(map(str.isalnum, palavra)) else 60):
            continue
        onde = r['block_num'], r['par_num'], r['line_num']
        if onde != atual:
            linhas.append([f"{r['block_num']}.{r['par_num']}", []])
            atual = onde
        linhas[-1][1].append([round(x/largura, 4), round(y/altura, 4), round((x+w)/largura, 4), round((y+h)/altura, 4), palavra])
    return linhas


def montar(linhas):
    """The recognized page in the same form as the others."""
    partes, palavras, posicao, bloco = [], [], 0, 0
    for n, (nome, conteudo) in enumerate(linhas):
        if n:
            novo = nome != linhas[n-1][0]
            bloco += novo
            partes.append('\n\n' if novo else '\n')
            posicao += len(partes[-1])
        for k, (x0, y0, x1, y1, texto) in enumerate(conteudo):
            if k:
                partes.append(' ')
                posicao += 1
            palavras.append(PDF.Palavra(texto, (x0, y0, x1, y1), posicao, posicao+len(texto), n, bloco))
            partes.append(texto)
            posicao += len(texto)
    return PDF.TextoPagina(''.join(partes), tuple(palavras))


def pagina(obra, numero, banco=N.BANCO):
    """The recognized page, or None."""
    with N.conectar(banco) as c:
        r = c.execute('SELECT linhas FROM reconhecidas WHERE chave=? AND pdf_pag=? AND tamanho=COALESCE(?,tamanho)', (obra['chave'], numero, obra.get('tamanho'))).fetchone()
    return montar(json.loads(r[0])) if r else None


def textos(c, chave, tamanho):
    """{page: text} of what has already been recognized in this file. If the PDF was replaced, nothing is used."""
    return {r[0]: montar(json.loads(r[1])).texto for r in c.execute('SELECT pdf_pag,linhas FROM reconhecidas WHERE chave=? AND tamanho=?', (chave, tamanho))}


def obras(banco=N.BANCO):
    """Works whose text, or part of it, was recognized from the images."""
    with N.conectar(banco) as c:
        return {r[0] for r in c.execute('SELECT id FROM obras o WHERE EXISTS (SELECT 1 FROM reconhecidas r WHERE r.chave=o.chave AND r.tamanho=o.tamanho)')}


def pendentes(banco=N.BANCO):
    """Works that are only images, and those whose reading stopped halfway."""
    with N.conectar(banco) as c:
        return {r[0] for r in c.execute('''SELECT id FROM obras o WHERE n_paginas>0 AND (id NOT IN (SELECT DISTINCT obra_id FROM paginas)
            OR EXISTS (SELECT 1 FROM reconhecidas r WHERE r.chave=o.chave AND r.tamanho=o.tamanho))
            AND n_paginas>(SELECT COUNT(*) FROM (SELECT pdf_pag FROM paginas WHERE obra_id=o.id AND length(texto)>=?
            UNION SELECT pdf_pag FROM reconhecidas r WHERE r.chave=o.chave AND r.tamanho=o.tamanho))''', (POUCO,))}


def _rodar(comando):
    # One thread for each page, and lower priority: the computer stays free for other things.
    return subprocess.run(['nice', '-n', '10', *comando], capture_output=True, timeout=180, env={**os.environ, 'OMP_THREAD_LIMIT': '1'})


def _altura(arquivo, numero):
    """Pixels of the longest side at 300 dpi. More than that only takes longer; some scans declare enormous pages."""
    p = subprocess.run(['pdfinfo', '-f', str(numero), '-l', str(numero), str(arquivo)], capture_output=True, text=True, errors='replace', timeout=60)
    m = re.search(r'size:\s+([\d.]+) x ([\d.]+) pts', p.stdout)
    return min(ALTURA, max(1500, round(max(float(m[1]), float(m[2]))*300/72))) if m else ALTURA


def ler_pagina(arquivo, numero, idiomas):
    with tempfile.TemporaryDirectory(prefix='academic-research-') as pasta:
        imagem = Path(pasta)/'p'
        p = _rodar(['pdftoppm', '-f', str(numero), '-l', str(numero), '-scale-to', str(_altura(arquivo, numero)), '-gray', '-singlefile', str(arquivo), str(imagem)])
        if p.returncode or not imagem.with_suffix('.pgm').exists():
            raise ValueError(tr('This page of the PDF is damaged.'))
        p = _rodar(['tesseract', str(imagem.with_suffix('.pgm')), '-', '-l', '+'.join(idiomas), 'tsv'])
        if p.returncode:
            raise ValueError(p.stderr.decode('utf-8', 'replace').strip()[-180:])
        return ler_linhas(p.stdout.decode('utf-8', 'replace'))


def escolher_idiomas(arquivo, total, disponiveis):
    """The language of the work, from two pages in the middle; the others only make the reading slower and worse."""
    if len(disponiveis) < 2:
        return disponiveis
    amostra = [montar(ler_pagina(arquivo, n, disponiveis)).texto for n in sorted({max(1, total//3), max(1, total//2)})]
    codigo = CODIGOS.get(P.detectar_idioma(amostra))
    return (codigo,) if codigo in disponiveis and sum(map(len, amostra)) > 300 else disponiveis


def _juntas():
    """Pages read at the same time: half of the processor stays free."""
    return max(1, (os.cpu_count() or 2)//2)


def minutos(paginas):
    """An estimate, from about 3 seconds for each page."""
    return max(1, round(paginas*3/_juntas()/60))


def faltam(obra, banco=N.BANCO, de_novo=False):
    """The pages of the work without text and not read yet or, with `de_novo`, all those that are only images."""
    with N.conectar(banco) as c:
        prontas = {r[0] for r in c.execute('SELECT pdf_pag FROM paginas WHERE obra_id=? AND length(texto)>=?', (obra['id'], POUCO))}
        lidas = {r[0] for r in c.execute('SELECT pdf_pag FROM reconhecidas WHERE chave=? AND tamanho=?', (obra['chave'], obra.get('tamanho')))}
    prontas = prontas-lidas if de_novo else prontas | lidas
    return [n for n in range(1, (obra.get('n_paginas') or 0)+1) if n not in prontas]


def _guardar(obra, numero, linhas, banco, trocar=True):
    with N.conectar(banco) as c:
        c.execute(f'INSERT OR {"REPLACE" if trocar else "IGNORE"} INTO reconhecidas VALUES(?,?,?,?)', (obra['chave'], numero, obra['tamanho'], json.dumps(linhas, ensure_ascii=False)))


def _tentar_de_novo(obra, falhas, idiomas, banco, cancelado):
    """Reads once more the pages that failed. Returns how many could not be read.

    A damaged page is saved as empty, so it is not asked for again. But if a page that was read before now fails too, the problem is
    another one (full disk, PDF out of its place): nothing is saved, and these pages wait for the next time."""
    if not falhas or cancelado():
        return len(falhas)
    with N.conectar(banco) as c:
        boa = c.execute("SELECT pdf_pag FROM reconhecidas WHERE chave=? AND tamanho=? AND linhas<>'[]' LIMIT 1", (obra['chave'], obra['tamanho'])).fetchone()
    try:
        tudo_bem = bool(boa and ler_pagina(obra['arquivo'], boa[0], idiomas))
    except FALHAS:
        tudo_bem = False
    if not tudo_bem:
        return len(falhas)
    ruins = 0
    for n in falhas:
        if cancelado():
            return ruins
        try:
            _guardar(obra, n, ler_pagina(obra['arquivo'], n, idiomas), banco)
        except FALHAS:
            ruins += 1
            _guardar(obra, n, [], banco, trocar=False)     # an earlier reading of this page is better than nothing
    return ruins


def _pacote_que_falta(obra, disponiveis, banco):
    """The Debian package of the language of the work, if Tesseract does not have it yet."""
    with N.conectar(banco) as c:
        r = c.execute('SELECT idioma FROM obras WHERE id=?', (obra['id'],)).fetchone()
    codigo = CODIGOS.get(r[0]) if r else None
    return f'tesseract-ocr-{codigo}' if codigo and codigo not in disponiveis else ''


def reconhecer(lista, progresso=lambda n, t: None, banco=N.BANCO, cancelado=lambda: False, de_novo=False):
    """Reads the images of these works. Each page is saved when it is ready: stopping loses nothing, and the next time continues from there.

    `de_novo` also reads the pages already recognized, for when the language of the work is installed later."""
    from . import indexer as A                             # it uses this module
    disponiveis = instalados()
    if not disponiveis:
        raise ValueError(tr('Tesseract, the program that reads the images, was not found.'))
    trabalho, inicio = [(o, faltam(o, banco, de_novo)) for o in lista], time.monotonic()
    total, feitas, prontas, erros = max(1, sum(len(ps) for _, ps in trabalho)), 0, 0, []
    for obra, paginas in trabalho:
        if cancelado():
            break
        nome, falhas = obra['titulo'] or obra['chave'], []
        progresso(int(100*feitas/total), tr('Preparing: {title}').format(title=nome))
        try:
            idiomas = escolher_idiomas(obra['arquivo'], obra['n_paginas'] or 1, disponiveis) if paginas else ()
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            erros.append(f'{nome}: {exc}')
            feitas += len(paginas)
            continue
        with ThreadPoolExecutor(_juntas()) as equipe:
            pedidos = {equipe.submit(lambda n=n: None if cancelado() else ler_pagina(obra['arquivo'], n, idiomas)): n for n in paginas}
            for pronto in as_completed(pedidos):
                feitas += 1
                try:
                    linhas = pronto.result()
                except FALHAS:
                    falhas.append(pedidos[pronto])
                    continue
                if linhas is None:                         # it was asked to stop
                    continue
                _guardar(obra, pedidos[pronto], linhas, banco)
                texto = tr('Page {n} of {total}').format(n=feitas, total=total)
                if feitas >= 8:                            # measured: it depends on the computer and on what else it is doing
                    texto += ' · '+trn('{n} minute left', '{n} minutes left', max(1, round((total-feitas)*(time.monotonic()-inicio)/feitas/60)))
                progresso(int(100*feitas/total), texto)
        falhas = _tentar_de_novo(obra, sorted(falhas), idiomas, banco, cancelado)
        if falhas:
            erros.append(trn('{title}: {n} page could not be read.', '{title}: {n} pages could not be read.', falhas, title=nome))
        A.reler(obra['id'], banco)
        pacote = _pacote_que_falta(obra, disponiveis, banco)
        if pacote:
            erros.append(tr('{title}: for a better reading, install the language of this work (sudo apt install {package}) and recognize it again.').format(title=nome, package=pacote))
        prontas += not cancelado()
    return {'obras': prontas, 'erros': erros, 'cancelada': cancelado()}
