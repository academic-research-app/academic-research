"""Reads the Zotero metadata; used only on the local copy."""
import re
from pathlib import Path
from . import words as P
from . import settings as S

CAMPOS = {"title": "titulo", "date": "data", "publisher": "editora", "place": "local", "edition": "edicao", "DOI": "doi",
          "publicationTitle": "periodico", "bookTitle": "livro", "volume": "volume", "issue": "numero", "pages": "paginas", "url": "url", "ISBN": "isbn"}


def metadados(z, chave):
    r = z.execute("SELECT itemID FROM items WHERE key=?", (chave,)).fetchone()
    if not r:
        return None
    iid = r[0]
    m = {"chave": chave, "tipo": z.execute("SELECT t.typeName FROM items i JOIN itemTypes t USING(itemTypeID) WHERE i.itemID=?", (iid,)).fetchone()[0]}
    for nome, v in z.execute("SELECT f.fieldName, v.value FROM itemData d JOIN fields f USING(fieldID) "
                             "JOIN itemDataValues v USING(valueID) WHERE d.itemID=?", (iid,)):
        if nome in CAMPOS:
            m[CAMPOS[nome]] = v
    autores = []
    for ln, fn in z.execute("SELECT c.lastName, c.firstName FROM itemCreators ic JOIN creators c USING(creatorID) "
                            "JOIN creatorTypes t USING(creatorTypeID) WHERE ic.itemID=? AND t.creatorType='author' "
                            "ORDER BY ic.orderIndex", (iid,)):
        autores.append(f"{ln}, {fn}" if fn else ln)
    m["autor"] = "; ".join(autores)
    trad = []
    for ln, fn in z.execute("SELECT c.lastName, c.firstName FROM itemCreators ic JOIN creators c USING(creatorID) "
                            "JOIN creatorTypes t USING(creatorTypeID) WHERE ic.itemID=? AND t.creatorType='translator' "
                            "ORDER BY ic.orderIndex", (iid,)):
        trad.append(f"{ln}, {fn}" if fn else ln)
    m["tradutor"] = "; ".join(trad)
    ano = re.search(r"(1[5-9]\d\d|20\d\d)", m.get("data", "") or "")
    m["ano"] = ano.group(1) if ano else ""
    pdf = z.execute("SELECT i.key, a.path FROM itemAttachments a JOIN items i ON i.itemID=a.itemID "
                    "WHERE a.parentItemID=? AND a.contentType='application/pdf'", (iid,)).fetchall()
    m["pdf"] = None
    for k, path in pdf:
        if not path:
            continue
        # Stored in Zotero, or a linked file with an absolute path.
        caminho = P.ZOTERO_STORAGE / k / path[len("storage:"):] if path.startswith("storage:") else Path(path)
        if caminho.is_absolute() and caminho.exists():
            m["pdf"], m["anexo"] = str(caminho), k
            break
    return m


EXCLUIDAS = S.DATA / "excluded.txt"


def obras_excluidas():
    """{key: title} of the works left out of the search even though their PDF is still there."""
    if not EXCLUIDAS.exists():
        return {}
    saida = {}
    for linha in EXCLUIDAS.read_text(encoding="utf-8").splitlines():
        chave, _, titulo = linha.partition("#")
        if chave.strip():
            saida[chave.strip()] = titulo.strip()
    return saida


def chaves_excluidas():
    return set(obras_excluidas())


def excluir(chave, titulo):
    if chave not in obras_excluidas():
        atual = EXCLUIDAS.read_text(encoding="utf-8") if EXCLUIDAS.exists() else "# Works left out of the search (key  # title)\n"
        EXCLUIDAS.parent.mkdir(parents=True, exist_ok=True)
        EXCLUIDAS.write_text(atual.rstrip("\n") + f"\n{chave}  # {' '.join(titulo.split())}\n", encoding="utf-8")


def readmitir(chaves):
    linhas = EXCLUIDAS.read_text(encoding="utf-8").splitlines() if EXCLUIDAS.exists() else []
    EXCLUIDAS.write_text("\n".join(l for l in linhas if l.partition("#")[0].strip() not in chaves) + "\n", encoding="utf-8")


def todos_com_pdf(z):
    excluidas = chaves_excluidas()
    return [k for k in _todos_com_pdf(z) if k not in excluidas]


def _todos_com_pdf(z):
    return [r[0] for r in z.execute(
        "SELECT DISTINCT p.key FROM itemAttachments a JOIN items p ON p.itemID=a.parentItemID "
        "JOIN items i ON i.itemID=a.itemID WHERE a.contentType='application/pdf' "
        "AND i.itemID NOT IN (SELECT itemID FROM deletedItems) AND p.itemID NOT IN (SELECT itemID FROM deletedItems) "
        "ORDER BY p.key")]

