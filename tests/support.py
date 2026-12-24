"""Fake library, PDF and window for the tests: nothing of the user's library is read or changed."""
import sqlite3
import tempfile
import time
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import QMarginsF, QPoint, Qt
from PySide6.QtGui import QFont, QPainter, QPdfWriter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from academic_research import indexer as A
from academic_research import core as N
from academic_research import words as P
from academic_research import settings as S
from academic_research.app import Janela

# The sample texts are in Portuguese: accents and hyphenation are part of what is tested.
P.IDIOMA_PADRAO = 'portuguese'
# The preferences the older tests were written for; test_settings.py covers the defaults and the other styles.
S.values.update(citation=r'\footcite[p.~PAGE]{KEY}', quotes='retas')


def banco_teste(pasta):
    banco = Path(pasta)/'teste.sqlite'
    with closing(sqlite3.connect(banco)) as c, c:
        c.executescript('''
        CREATE TABLE obras(id INTEGER PRIMARY KEY, chave TEXT UNIQUE, autor TEXT, tradutor TEXT,
        titulo TEXT, ano TEXT,editora TEXT,local TEXT,edicao TEXT,tipo TEXT,doi TEXT,periodico TEXT,
        volume TEXT,numero TEXT,paginas TEXT,url TEXT,isbn TEXT,arquivo TEXT,tamanho INTEGER,
        n_paginas INTEGER,confianca_pag REAL,no_livro INTEGER,bibkey TEXT,bibkey_existe INTEGER);
        CREATE TABLE paginas(id INTEGER PRIMARY KEY,obra_id INTEGER,pdf_pag INTEGER,impressa INTEGER,texto TEXT);
        CREATE VIRTUAL TABLE paginas_fts USING fts5(stems, tokenize='unicode61 remove_diacritics 2');
        INSERT INTO obras(id,chave,titulo,autor,ano,tipo,n_paginas,confianca_pag,no_livro,bibkey)
        VALUES(1,'AAA','A frequência','Silva, Ana','2020','book',5,1,1,'silva2020');
        INSERT INTO obras(id,chave,titulo,autor,ano,tipo,n_paginas,confianca_pag,no_livro,bibkey)
        VALUES(2,'BBB','Outra obra','Souza, Bruno','2021','book',5,1,0,'souza2021');
        ''')
    N.iniciar(banco)
    with N.conectar(banco) as c:
        c.execute("INSERT INTO estado VALUES('leitura',?)", (A.LEITURA,))
    return banco


def inserir(banco, texto, obra=1, pagina=1):
    with N.conectar(banco) as c:
        cur = c.execute('INSERT INTO paginas(obra_id,pdf_pag,impressa,texto) VALUES(?,?,?,?)',(obra,pagina,pagina,texto))
        c.execute('INSERT INTO paginas_fts(rowid,stems) VALUES(?,?)',(cur.lastrowid,' '.join(P.radicais(texto))))


BIB_TESTE = '''@book{silva2020,
  author = {Silva, Ana},
  title = {A frequência},
  year = {2020},
}
'''


class CasoJanela(unittest.TestCase):
    """A real window (without a screen), with a two-page PDF, a .bib file and a library used only by the test."""
    PAGINAS = (((100, 'A frequência permanece além da norma.'), (140, 'Outra linha para selecionar.'), (740, 'Fim da primeira página')),
               ((100, 'e uma segunda página de teste.'), (140, 'A frequência volta aqui.')))

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.pasta = Path(self.tmp.name)
        self.bib = self.pasta/'referencias.bib'
        self.bib.write_text(BIB_TESTE, encoding='utf-8')
        # The manuscript in use is this folder, as if it had been chosen in Preferences.
        troca = patch.dict(S.values, bib=str(self.bib), manuscript='')
        troca.start()
        self.addCleanup(troca.stop)
        for alvo, valor in (('academic_research.export.BIB', self.bib), ('academic_research.export.PASTA', self.pasta),
                            ('academic_research.export.OUTROS', ()), ('academic_research.export.COPIAS', self.pasta/'copias'),
                            ('academic_research.indexer.ZOTERO', self.pasta/'sem-zotero.sqlite'), ('academic_research.zotero.EXCLUIDAS', self.pasta/'excluidas.txt')):
            troca = patch(alvo, valor)
            troca.start()
            self.addCleanup(troca.stop)
        # An unexpected warning fails the test instead of staying open forever.
        self.avisos = []
        troca = patch.object(QMessageBox, 'warning', side_effect=lambda *a: self.avisos.append(a[-1]))
        troca.start()
        self.addCleanup(troca.stop)
        self.addCleanup(lambda: self.assertEqual(self.avisos, []))
        self.banco = banco_teste(self.tmp.name)
        self.pdf = self.pasta/'livro.pdf'
        criar_pdf(self.pdf, self.PAGINAS)
        with N.conectar(self.banco) as c:
            c.execute('UPDATE obras SET arquivo=?,n_paginas=?', (str(self.pdf), len(self.PAGINAS)))
        for i, linhas in enumerate(self.PAGINAS, 1):
            inserir(self.banco, ' '.join(t for _, t in linhas), pagina=i)
        with N.conectar(self.banco) as c:
            c.execute('UPDATE paginas SET impressa=pdf_pag+40')
        self.w = self.abrir()

    def abrir(self):
        w = Janela(self.banco)
        w.resize(1300, 720)
        w.show()
        self.addCleanup(self.fechar, w)
        self.app.processEvents()
        return w

    def esperar(self, w=None, prazo=15):
        w = w or self.w
        limite = time.monotonic()+prazo
        while (w.tarefas or w.leitor.ocupado() or w.espera_filtro.isActive()) and time.monotonic() < limite:
            self.app.processEvents()
            time.sleep(.004)
        self.app.processEvents()
        self.assertFalse(w.tarefas, 'uma tarefa não terminou')
        self.assertFalse(w.leitor.ocupado(), 'o leitor não terminou')

    def fechar(self, w):
        w.close()
        self.app.processEvents()

    def buscar(self, texto='frequência'):
        self.w.pesquisar(texto)
        self.esperar()

    def colado(self):
        return self.app.clipboard().text()

    def ponto(self, pagina, palavra, letra=None):
        """Place on the screen of a word (by text or index) or of the start of one of its letters."""
        l = self.w.leitor
        t = l.texto_da_pagina(pagina)
        p = t.palavras[palavra] if isinstance(palavra, int) else next(x for x in t.palavras if x.texto.startswith(palavra))
        r = l.caixa_na_tela(l.retangulo_pagina(pagina), p.caixa)
        folha = l.retangulo_pagina(pagina)
        x = r.center().x() if letra is None else folha.left()+folha.width()*(p.limites(letra)[0] if letra < len(p.texto) else p.limites(letra-1)[1])
        return QPoint(round(x), round(r.center().y()))

    def arrastar(self, inicio, fim):
        v = self.w.leitor.viewport()
        QTest.mousePress(v, Qt.LeftButton, pos=inicio)
        QTest.mouseMove(v, (inicio+fim)/2)
        QTest.mouseMove(v, fim)
        QTest.mouseRelease(v, Qt.LeftButton, pos=fim)
        self.app.processEvents()


def criar_pdf(caminho, paginas, tamanho=14):
    escritor = QPdfWriter(str(caminho))
    escritor.setResolution(72)
    escritor.setPageMargins(QMarginsF(0, 0, 0, 0))
    tinta = QPainter(escritor)
    tinta.setFont(QFont('DejaVu Sans', tamanho))
    for i, linhas in enumerate(paginas):
        if i:
            escritor.newPage()
        for y, texto in linhas:
            tinta.drawText(60, y, texto)
    tinta.end()
