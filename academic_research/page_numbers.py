"""Printed page numbers of the documents that do not show them on every page: found through the table of contents or the “3 / 24” of the footer."""
import re
from collections import Counter

from . import core as N

NUMERO = re.compile(r'(?<![\w,.])(\d{1,3})(?![\w]|[.,]\d|\.[ªa])')
CAPITULO = re.compile(r'^(?:cap(?:itulo)?|chapter|part[e]?|[ivxlc]+|\d+)\s+')


def _itens_do_sumario(texto):
    """[(title, page)] of a page of contents, where each title is followed by its number."""
    itens, inicio = [], 0
    for m in NUMERO.finditer(texto):
        nome = re.sub(r'[.·•_…]{2,}', ' ', texto[inicio:m.start()]).strip(' .·•_…–—-»\n')
        if re.search(r'[^\W\d_]{3}', nome):
            itens.append((nome, int(m[1])))
            inicio = m.end()
        elif not re.match(r'\s*[-–—.)]\s*[^\W\d]', texto[m.end():m.end()+6]):       # “3 - Title” is the number of the chapter
            inicio = m.end()
    paginas = [n for _, n in itens]
    subindo = sum(a <= b for a, b in zip(paginas, paginas[1:]))
    return itens if len(itens) >= 4 and subindo >= .8*(len(itens)-1) and paginas[-1]-paginas[0] >= 15 else []


def pelo_sumario(textos, total):
    """Difference between the PDF page and the printed one, or None. textos: {PDF page: text}.

    Each title of the contents is looked for at the top of the pages. Only a large majority that agrees is accepted."""
    itens, sumario = [], set()
    for p, t in textos.items():
        if p <= 25 or p > total-12:
            da_pagina = _itens_do_sumario(t)
            itens += da_pagina
            if da_pagina:
                sumario.add(p)
    if not itens:
        return None
    comecos = {p: f' {N.normalizar(t[:400])} ' for p, t in textos.items() if p not in sumario}
    votos, usados = Counter(), 0
    for nome, numero in dict.fromkeys(itens):
        titulo = ' '.join(CAPITULO.sub('', ' '.join(N.normalizar(nome).split()[:9])).split()[:6])
        onde = {p-numero for p, t in comecos.items() if f' {titulo} ' in t} if len(titulo) >= 6 else set()
        if onde and len(onde) <= 6:                    # a title found everywhere is a running header
            usados += 1
            votos.update(onde)
    if not votos:
        return None
    (diferenca, a_favor), = votos.most_common(1)
    return diferenca if a_favor >= 4 and a_favor >= .7*usados else None


def pelo_rodape(textos, total):
    """0 if most pages end or begin with “3 / 24”, where 24 is the number of pages of the file."""
    if total < 3:
        return None
    certos = sum(bool(re.search(rf'(?<!\d){p}\s*(?:/|of|de)\s*{total}\s*$', t) or re.match(rf'\D{{0,60}}(?<!\d){p}\s*(?:/|of|de)\s*{total}(?!\d)', t)) for p, t in textos.items())
    return 0 if certos >= max(3, .6*len(textos)) else None


def completar(c, obra_id):
    """Numbers the pages already read of a work. Returns True if it found the numbering."""
    total = c.execute('SELECT n_paginas FROM obras WHERE id=?', (obra_id,)).fetchone()[0] or 0
    # The contents are at the beginning or at the end; from the other pages only the first and last words are needed.
    textos = {r[0]: r[1] for r in c.execute('SELECT pdf_pag, CASE WHEN pdf_pag<=25 OR pdf_pag>? THEN texto ELSE substr(texto,1,400)||char(10)||substr(texto,-60) END '
                                            'FROM paginas WHERE obra_id=? ORDER BY pdf_pag', (total-12, obra_id))}
    diferenca = pelo_rodape(textos, total)
    if diferenca is None:
        diferenca = pelo_sumario(textos, total)
    if diferenca is None:
        return False
    c.execute('UPDATE paginas SET impressa=CASE WHEN pdf_pag>? THEN pdf_pag-? END WHERE obra_id=?', (diferenca, diferenca, obra_id))
    c.execute('UPDATE obras SET confianca_pag=.5 WHERE id=?', (obra_id,))
    return True
