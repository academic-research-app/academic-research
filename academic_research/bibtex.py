"""Builds the biblatex entry and the citation command from what is known about the work."""
import re

from . import words as P
from . import settings as S


def _norm(s):
    s = P.sem_acento(s or "").lower()
    return re.sub(r"[^a-z0-9 ]+", " ", s).strip()


def gera_chave(autor, ano, titulo, usadas):
    sob = _norm((autor or "anon").split(";")[0].split(",")[0]).split(" ")[-1] or "anon"
    palavra = next((w for w in _norm(titulo).split() if len(w) > 3 and w not in ("with", "from", "para", "the")), "work")
    base = f"{sob}{ano or ''}{palavra}"
    usadas_min = {u.casefold() for u in usadas}      # biber does not reliably tell apart keys that differ only in case
    k, i = base, 2
    while k.casefold() in usadas_min:
        k = f"{base}{i}"
        i += 1
    usadas.add(k)
    return k


def _nome(n):
    n = n.strip()
    if n.count(",") > 1 or " and " in n:   # institution with an address: without braces, biber drops the whole entry
        return "{" + n + "}"
    if "," in n:
        return n
    return "{" + n + "}" if " " in n else n  # single or institutional name: protected with braces


def entrada(chave, m):
    """m: dict with tipo, autor ('Surname, Name; ...'), tradutor, titulo, ano, editora, local, edicao,
    doi, periodico, volume, numero, paginas, url, isbn, subtitulo, organizador, contribuidor, serie, nota."""
    t = m.get("tipo", "book")
    tipo = {"journalArticle": "article", "book": "book", "bookSection": "incollection",
            "thesis": "thesis", "report": "report", "conferencePaper": "inproceedings"}.get(t, "misc")
    campos = []

    def add(k, v):
        if v:
            campos.append(f"  {k} = {{{v}}},")
    if m.get("autor"):
        add("author", " and ".join(_nome(a) for a in m["autor"].split(";")))
    nota, papel = m.get("nota"), (S.contributor()[1] or [""])[0]
    if m.get("organizador"):
        add("editor", " and ".join(_nome(a) for a in m["organizador"].split(";")))
        if m.get("contribuidor") and papel:      # the editor field holds only one role
            nota = "; ".join(filter(None, [f"{papel} {m['contribuidor']}", nota]))
    elif m.get("contribuidor") and papel:
        add("editor", " and ".join(_nome(a) for a in m["contribuidor"].split(";")))
        add("editortype", papel)
    add("title", m.get("titulo"))
    add("subtitle", m.get("subtitulo"))
    if tipo == "article":
        add("journaltitle", m.get("periodico"))
        add("volume", m.get("volume"))
        add("number", m.get("numero"))
        add("pages", re.sub(r"[-–—]+", "--", m.get("paginas") or ""))
    else:
        if tipo == "incollection":
            add("booktitle", m.get("livro"))
            add("pages", re.sub(r"[-–—]+", "--", m.get("paginas") or ""))
        if tipo in ("thesis", "report"):
            add("type", m.get("tipo_tese") or ("phdthesis" if tipo == "thesis" else "techreport"))
            add("institution", m.get("editora"))
        else:
            add("publisher", m.get("editora"))
        add("location", m.get("local"))
        add("edition", m.get("edicao"))
        add("series", m.get("serie"))
        add("volume", m.get("volume"))
    add("translator", " and ".join(_nome(a) for a in m["tradutor"].split(";")) if m.get("tradutor") else "")
    add("date", m.get("ano"))
    add("doi", m.get("doi"))
    add("isbn", m.get("isbn"))
    add("note", nota)
    if not m.get("doi"):
        add("url", m.get("url"))
    return f"@{tipo}{{{chave},\n" + "\n".join(campos) + "\n}"


def citacao(chave, pag, modelo=None):
    """The citation command chosen in the preferences, e.g. \\autocite[PAGE]{KEY}."""
    return (modelo or S.get('citation')).replace('PAGE', str(pag or '?')).replace('KEY', chave)
