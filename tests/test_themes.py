"""Themes of the highlights, and the sign on what is already in the manuscript."""
import json
import sqlite3
import unittest
from contextlib import closing
from unittest.mock import patch

from academic_research import core as N
from academic_research import export as E
from academic_research import highlights as H
from academic_research.highlights_panel import SEM_TEMA
from tests.support import CasoJanela

LUGAR = {'pageIndex': 0, 'rects': [[60, 700, 200, 715]]}


class Nucleo(unittest.TestCase):
    def test_temas_digitados(self):
        self.assertEqual(H.temas_digitados(' Ética , #estudo  dirigido;ética,,', ['Estudo dirigido']), ['Ética', 'Estudo dirigido'])
        self.assertEqual(H.temas_digitados(' , '), [])

    def test_ja_esta_no_texto(self):
        t = H.NoTexto(N.normalizar('Ele diz: a memória de trabalho guarda poucas coisas durante a leitura de um texto.'))
        self.assertTrue(t.tem('A memória de trabalho\nguarda poucas coisas durante outra tarefa'))
        self.assertTrue(t.tem('a leitura de um texto'))
        for nao in ('de um texto', 'uma frase que não está em lugar nenhum do texto', ''):
            self.assertFalse(t.tem(nao), nao)
        self.assertFalse(H.NoTexto('').tem('qualquer frase com mais de sete palavras seguidas'))


class NoPainel(CasoJanela):
    def setUp(self):
        super().setUp()
        self.g = self.w.grifos
        self.w.mostrar_aba(1)

    def grifo(self, trecho, pagina=1, cor='#ffd400'):
        obra = next(o for o in N.listar_obras(self.banco) if o['id'] == 1)
        ident = H.guardar({'obra': obra, 'pdf_pag': pagina, 'impressa': str(40+pagina), 'trecho': trecho}, {pagina: [[.1, .1, .5, .12]]}, cor, self.banco)
        self.g.carregar(ident)
        return ident

    def trechos(self):
        return [p['trecho'] for p in self.g.lista.passagens()]

    def escolher(self, ident):
        self.g.aplicar(ident)

    def test_escrever_filtrar_e_procurar(self):
        a, b = self.grifo('A frequência permanece'), self.grifo('e uma segunda página', 2)
        self.assertFalse(self.g.tema.isEnabled())
        self.g.temas.setText('método, Ética')
        self.g.temas.editingFinished.emit()
        self.assertEqual([self.g.tema.itemText(i) for i in range(self.g.tema.count())], ['All themes', 'Ética (1)', 'método (1)', 'Without a theme (1)'])
        self.escolher(a)
        self.g.temas.setText('ética')                  # leaving the highlight also saves, with the spelling already in use
        self.escolher(b)
        self.assertEqual({p['grifo']: p['temas'] for p in H.listar(self.banco)}, {a: ['Ética'], b: ['método', 'Ética']})
        self.g.tema.setCurrentIndex(self.g.tema.findData('método'))
        self.assertEqual(self.trechos(), ['e uma segunda página'])
        self.g.tema.setCurrentIndex(0)
        self.g.campo.setText('etica')
        self.g.aplicar()
        self.assertEqual(len(self.trechos()), 2)
        self.g.campo.clear()
        self.g.alternar_tema('Ética', False)
        self.g.tema.setCurrentIndex(self.g.tema.findData('método'))
        self.grifo('Outra linha')                       # without passing through “highlight”, the filter stays
        self.assertEqual(self.trechos(), ['e uma segunda página'])
        self.g.limpar_filtros()
        self.g.aplicar()
        self.assertEqual(len(self.trechos()), 3)

    def test_o_mesmo_tema_para_a_lista_e_desfazer(self):
        a, b = self.grifo('A frequência permanece'), self.grifo('A frequência volta aqui', 2)
        self.escolher(a)
        self.g.temas.setText('som')
        self.g.gravar_temas()
        with patch('academic_research.highlights_panel.QInputDialog.getItem', return_value=('Som, ritmo', True)):
            self.g.tema_da_lista()
        temas = lambda: {p['grifo']: p['temas'] for p in H.listar(self.banco)}
        self.assertEqual(temas(), {a: ['som', 'ritmo'], b: ['som', 'ritmo']})
        self.w.recado.acao.click()
        self.assertEqual(temas(), {a: ['som'], b: []})
        with patch('academic_research.highlights_panel.QInputDialog.getItem', return_value=('nada', False)):
            self.g.tema_da_lista()
        self.assertEqual(temas(), {a: ['som'], b: []})

    def test_do_zotero_o_tema_fica_aqui_e_sobrevive(self):
        def trazer(*chaves, etiqueta='Kant'):
            with closing(sqlite3.connect(':memory:')) as z, N.conectar(self.banco) as c:
                z.executescript("""CREATE TABLE items(itemID INTEGER PRIMARY KEY, key TEXT, dateAdded TEXT); CREATE TABLE deletedItems(itemID INT);
                CREATE TABLE tags(tagID INTEGER PRIMARY KEY, name TEXT); CREATE TABLE itemTags(itemID INT, tagID INT);
                CREATE TABLE itemAnnotations(itemID INTEGER PRIMARY KEY, parentItemID INT, type INT, text TEXT, comment TEXT, color TEXT, sortIndex TEXT, position TEXT);
                INSERT INTO items VALUES(10,'PDFA','');""")
                z.execute('INSERT INTO tags VALUES(1,?)', (etiqueta,))
                for i, k in enumerate(chaves, 100):
                    z.execute("INSERT INTO items VALUES(?,?,'2026-01-02')", (i, k))
                    z.execute('INSERT INTO itemTags VALUES(?,1)', (i,))
                    z.execute("INSERT INTO itemAnnotations VALUES(?,10,1,'A frequência','','#ffff00','1',?)", (i, json.dumps(LUGAR)))
                H.trazer_do_zotero(z, c, {'AAA': 'PDFA'})
            self.g.carregar()
        trazer('Z1')
        self.g.lista.setCurrentRow(0)
        self.esperar()
        self.assertTrue(self.g.temas.isEnabled() and self.g.nota.isReadOnly())
        self.assertIn('Kant', self.g.temas.toolTip())
        self.assertGreater(self.g.tema.findData('Kant'), 0)
        self.g.temas.setText('razão')
        self.g.gravar_temas()
        trazer()
        self.assertEqual(self.g.todos, [])
        trazer('Z1', etiqueta='Hegel')
        p, = self.g.todos
        self.assertEqual((p['temas'], p['etiquetas']), (['razão'], ['Hegel']))

    def test_sinal_do_que_ja_esta_no_texto(self):
        self.grifo('A frequência permanece além da norma')
        self.grifo('e uma segunda página de teste', 2)
        self.w.guardar(self.g.todos[0])
        self.assertTrue(self.g.so_novos.isHidden())
        (self.pasta/'livro.tex').write_text("Diz: ``a frequência permanece além da norma''\\cite{silva2020}.", encoding='utf-8')
        self.w.reler_manuscrito()
        self.esperar()
        self.assertEqual({p['trecho']: p['usado'] for p in self.g.todos}, {'A frequência permanece além da norma': True, 'e uma segunda página de teste': False})
        self.assertEqual([p['usado'] for p in self.w.lista_cesta.passagens()], [True])
        self.g.so_novos.setChecked(True)
        self.assertEqual(self.trechos(), ['e uma segunda página de teste'])
        self.w.grab()

    def test_na_exportacao(self):
        self.grifo('A frequência permanece')
        self.g.temas.setText('som')
        self.g.gravar_temas()
        self.assertIn('Themes: som', E.gerar(H.listar(self.banco), banco=self.banco)['md'])
