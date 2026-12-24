"""PDFs that do not come from Zotero: folders, with everything inside them, and files added one by one.

A work keeps its key while the file has the same path or the same content, so that moving, renaming or annotating a PDF
does not lose the basket, the corrected page numbers and the completed data. The PDFs are only read, never changed.
"""
import hashlib
import os
from pathlib import Path

from . import core as N
from . import settings as S


def configurados():
    """(folders, files) chosen by the user, as paths."""
    return tuple([Path(l).expanduser() for l in S.values[nome].splitlines() if l.strip()] for nome in ('folders', 'files'))


def guardar(pastas, arquivos):
    S.save(folders='\n'.join(S.short(p) for p in pastas), files='\n'.join(S.short(a) for a in arquivos))


def e_pdf(caminho):
    return caminho.suffix.lower() == '.pdf' and not caminho.name.startswith('.')


def pdfs_da_pasta(pasta):
    """PDFs of the folder and its subfolders, in order. Raises OSError if it cannot be read. Hidden folders are ignored."""
    def falhou(erro):
        if Path(erro.filename) == pasta:                # a subfolder without permission is only skipped
            raise erro
    achados = []
    for atual, pastas, arquivos in os.walk(pasta, onerror=falhou):
        pastas[:] = sorted(p for p in pastas if not p.startswith('.'))
        achados += [c for c in (Path(atual)/a for a in sorted(arquivos)) if e_pdf(c) and c.is_file()]
    return achados


def juntar(novos, pastas, arquivos):
    """(folders, files) with the new ones. What is already inside a chosen folder is not repeated."""
    pastas, arquivos = list(pastas), list(arquivos)
    for p in (Path(os.path.abspath(Path(n).expanduser())) for n in novos):
        if p.is_dir() and not any(p.is_relative_to(q) for q in pastas):
            pastas = [q for q in pastas if not q.is_relative_to(p)]+[p]
        elif p.is_file() and e_pdf(p) and p not in arquivos:
            arquivos.append(p)
    return pastas, [a for a in arquivos if not any(a.is_relative_to(q) for q in pastas)]


def listar():
    """({path: names of the folders it is in}, places that cannot be read now).

    A folder that disappeared, such as one on a removable drive, is not the same as an empty library: its works are kept."""
    pastas, arquivos = configurados()
    achados, ausentes, vistos = {}, [], set()

    def juntar(caminho, nomes):
        real = os.path.realpath(caminho)
        if real not in vistos:
            vistos.add(real)
            achados[caminho] = nomes
    for pasta in pastas:
        try:
            pdfs = pdfs_da_pasta(pasta)
        except OSError:
            pdfs = []
        if not pdfs:
            ausentes.append(pasta)
        for pdf in pdfs:
            juntar(pdf, (pasta.name, *pdf.relative_to(pasta).parts[:-1]))
    for arquivo in arquivos:
        if arquivo.is_file():
            juntar(arquivo, ())
        else:
            ausentes.append(arquivo)
    return achados, ausentes


def assinatura():
    """Short summary of the chosen places and of their files. It changes when a PDF comes, goes or is replaced."""
    pastas, arquivos = configurados()
    if not pastas and not arquivos:
        return ''
    achados, ausentes = listar()
    resumo = hashlib.sha256('\n'.join(map(str, [*pastas, *arquivos, '', *ausentes])).encode('utf-8', 'surrogateescape'))
    for caminho in achados:
        try:
            st = caminho.stat()
        except OSError:
            continue
        resumo.update(f'\n{caminho}\t{st.st_size}\t{st.st_mtime_ns}'.encode('utf-8', 'surrogateescape'))
    return resumo.hexdigest()


def impressao(caminho):
    """Fingerprint of the content."""
    with open(caminho, 'rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def chave_de(digital):
    return N.DE_PASTA+digital[:16]


def dar_chaves(caminhos, obras, do_zotero=(), excluidas=()):
    """[(key, path)] of the works to keep in the library, without repetition.

    `obras`: the works that already came from folders. `do_zotero`: files that Zotero already brings; the same PDF does not come in twice."""
    reais = {os.path.realpath(a) for a in do_zotero}
    tamanhos = {}
    for a in do_zotero:
        try:
            tamanhos.setdefault(os.stat(a).st_size, []).append(a)
        except OSError:
            continue
    por_caminho = {o['arquivo']: o['chave'] for o in obras}
    saida, usadas, digitais = {}, set(), {}

    def digital(caminho):
        if caminho not in digitais:
            digitais[caminho] = impressao(caminho)
        return digitais[caminho]
    caminhos = [c for c in caminhos if os.path.realpath(c) not in reais]
    for c in caminhos:                                  # first the files that stayed where they were
        if str(c) in por_caminho:
            saida[c] = por_caminho[str(c)]
            usadas.add(saida[c])
    for c in caminhos:
        try:
            iguais = tamanhos.get(c.stat().st_size, ())
            if any(digital(c) == digital(Path(z)) for z in iguais):
                saida.pop(c, None)
                continue
            if c in saida:
                continue
            chave = chave_de(digital(c))
        except OSError:
            saida[c] = None                             # the reading reports the problem
            continue
        if chave in usadas:                             # the owner of the key may have become another document
            dona = next(d for d, k in saida.items() if k == chave)
            if digital(dona) == digital(c):
                continue
            chave = chave_de(hashlib.sha256(f'{chave}\n{c}'.encode('utf-8', 'surrogateescape')).hexdigest())
        if chave not in excluidas:
            usadas.add(chave)
            saida[c] = chave
    return [(saida[c], c) for c in caminhos if c in saida]
