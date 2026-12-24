"""Highlights: marking, finding, changing and using them, and the ones that come from Zotero."""
import json
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest

from academic_research import core as N
from academic_research import highlights as H
from academic_research import indexer as A
from academic_research.app import CESTA, GRIFOS
from tests.support import CasoJanela, criar_pdf


class Cores(unittest.TestCase):
    def test_cor_de_outro_programa_vira_a_mais_proxima(self):
        for cor, esperada in (('#ffff00', '#ffd400'), ('#FFD400', '#ffd400'), ('#00ff00', '#5fb236'), ('#ff0000', '#ff6666'), ('#0000ff', '#a28ae5'),
                              ('#00a0ff', '#2ea8e5'), ('#808080', '#aaaaaa'), ('', '#ffd400'), (None, '#ffd400')):
            self.assertEqual(H.cor_proxima(cor), esperada, cor)

    def test_caixas_do_zotero_em_folha_recortada_e_girada(self):
        posicao = json.dumps({'pageIndex': 0, 'rects': [[110, 620, 210, 640]], 'nextPageRects': [[10, 10, 20, 30]]})
        caixas = H.caixas_do_zotero(posicao, {1: (10, 20, 400, 800, 0)})
        self.assertEqual(list(caixas), [1])                       # page 2 does not exist
        for a, b in zip(caixas[1][0], (.25, .225, .5, .25)):
            self.assertAlmostEqual(a, b)
        # Turned to the right, the bottom left corner of the sheet becomes the top left one.
        giradas = {g: H.caixas_do_zotero(json.dumps({'pageIndex': 0, 'rects': [[0, 0, 40, 80]]}), {1: (0, 0, 400, 800, g)})[1][0] for g in (90, 180, 270)}
        for giro, esperado in ((90, (0, 0, .1, .1)), (180, (.9, 0, 1, .1)), (270, (.9, .9, 1, 1))):
            for a, b in zip(giradas[giro], esperado):
                self.assertAlmostEqual(a, b)


class Grifos(CasoJanela):
    def setUp(self):
        super().setUp()
        self.buscar()
        self.g, self.l = self.w.grifos, self.w.leitor

    def marcar(self, texto, cor=None, pagina=1):
        t = self.l.texto_da_pagina(pagina).texto
        i = t.index(texto)
        self.l.selecionar((pagina, i), (pagina, i+len(texto)))
        self.g.grifar(cor)

    def cor_em(self, pagina, palavra):
        self.app.processEvents()
        ponto = self.ponto(pagina, palavra)
        p = next(x for x in self.l.texto_da_pagina(pagina).palavras if x.texto.startswith(palavra))
        r = self.l.caixa_na_tela(self.l.retangulo_pagina(pagina), p.caixa)
        return self.l.viewport().grab().toImage().pixelColor(round(r.left())+1, ponto.y()-round(r.height()/2)+1).name()

    def test_marca_pela_barra_pinta_guarda_e_cita(self):
        self.w.leitor.selecao_pronta.emit()
        self.arrastar(self.ponto(1, 'Outra', 0), self.ponto(1, 'selecionar', 10))
        barra = self.w.painel.selecao
        self.assertTrue(barra.isVisible())
        barra.paleta.pontos['#5fb236'].click()
        self.assertFalse(self.l.tem_selecao())
        p, = H.listar(self.banco)
        self.assertEqual((p['trecho'], p['pdf_pag'], p['impressa'], p['cor'], p['zotero']), ('Outra linha para selecionar', 1, '41', '#5fb236', False))
        self.assertEqual(self.l.grifo_atual, p['grifo'])
        verde = QColor(self.cor_em(1, 'linha'))
        self.assertTrue(verde.green() > verde.red()+30 and verde.green() > verde.blue()+30, verde.name())
        self.assertIn('Highlighted', self.w.recado.texto.text())
        self.w.recado.acao.click()
        self.assertEqual(self.w.abas.currentIndex(), GRIFOS)
        self.w.copiar_o_que_estiver()
        self.assertEqual(self.colado(), r'"Outra linha para selecionar"\footcite[p.~41]{silva2020}')

    def test_folha_e_sempre_opaca(self):
        """Notes embedded in the PDF left holes in the page, and the paint of the highlights made the text hollow."""
        _, _, _, dados = self.w.motor.imagem(str(self.pdf), 1, 200)
        self.assertEqual(set(dados[3::4]), {255})

    def test_atalho_repete_a_ultima_cor_e_marcar_de_novo_so_troca_a_cor(self):
        self.marcar('Outra linha', '#2ea8e5')
        self.marcar('além da norma')
        self.assertEqual([p['cor'] for p in H.listar(self.banco)], ['#2ea8e5']*2)
        self.marcar('Outra linha', '#ff6666')
        self.assertEqual({p['trecho']: p['cor'] for p in H.listar(self.banco)}, {'Outra linha': '#ff6666', 'além da norma': '#2ea8e5'})
        self.l.limpar_selecao()
        self.g.grifar()
        self.assertIn('Select some text', self.w.recado.texto.text())

    def test_atravessa_paginas_e_leva_o_intervalo(self):
        a, b = self.l.texto_da_pagina(1).texto, self.l.texto_da_pagina(2).texto
        self.l.selecionar((1, a.index('Fim')), (2, b.index('página')))
        self.g.grifar()
        p, = H.listar(self.banco)
        self.assertEqual((p['pdf_pag'], p['pdf_fim'], p['impressa'], sorted(p['caixas'])), (1, 2, '41-42', [1, 2]))
        self.assertEqual(p['trecho'], 'Fim da primeira página e uma segunda')

    def test_procura_por_texto_nota_obra_e_cor(self):
        self.marcar('Outra linha', '#ff6666')
        self.g.nota.setPlainText('usar no capítulo da ética')
        self.marcar('além da norma', '#5fb236')                      # leaving a highlight saves its note
        self.assertEqual({p['trecho']: p['anotacao'] for p in H.listar(self.banco)}, {'Outra linha': 'usar no capítulo da ética', 'além da norma': ''})
        trechos = lambda: [p['trecho'] for p in self.g.lista.passagens()]
        for busca, esperado in (('etica', ['Outra linha']), ('linhas', ['Outra linha']), ('norma além', ['além da norma']), ('silva', ['além da norma', 'Outra linha']),
                                ('ausente', [])):
            self.g.campo.setText(busca)
            self.g.aplicar()
            self.assertEqual(trechos(), esperado, busca)
        self.assertIn('No highlight found', self.g.resumo.inteiro)
        self.g.campo.clear()
        self.g.aplicar()
        self.assertEqual([c for c, p in self.g.cores.items() if not p.isHidden()], ['#ff6666', '#5fb236'])
        self.g.cores['#5fb236'].click()
        self.assertEqual(trechos(), ['além da norma'])
        self.marcar('A frequência', '#ff6666')                       # what has just been marked is always in view
        self.assertIn('A frequência', trechos())

    def test_nesta_obra_acompanha_o_documento_aberto(self):
        self.marcar('Outra linha')
        self.assertTrue(self.g.bt_todas.isChecked())
        self.g.bt_nesta.click()
        self.assertEqual(self.g.lista.count(), 1)
        self.w.abrir_no_leitor(next(o for o in self.w.obras if o['id'] == 2))
        self.esperar()
        self.assertEqual((self.g.lista.count(), self.l.grifos), (0, {}))
        self.assertIn('No highlight in this work', self.g.resumo.inteiro)
        self.g.bt_todas.click()
        self.g.lista.setCurrentRow(0)
        self.esperar()
        self.assertEqual((self.l.obra['id'], self.l.pagina, len(self.l.grifos[1])), (1, 1, 1))

    def test_clicar_na_pagina_mostra_a_barra_e_escolhe_na_lista(self):
        self.marcar('Outra linha', '#ff6666')
        self.marcar('além da norma', '#5fb236')
        self.w.mostrar_aba(GRIFOS)
        v = self.l.viewport()
        QTest.mouseClick(v, Qt.LeftButton, pos=self.ponto(1, 'Outra'))
        barra = self.w.painel.grifo
        self.assertTrue(barra.isVisible())
        self.assertEqual(self.g.lista.passagem()['trecho'], 'Outra linha')
        barra.paleta.pontos['#a28ae5'].click()
        self.assertEqual(self.g.lista.passagem()['cor'], '#a28ae5')
        QTest.mouseClick(v, Qt.LeftButton, pos=self.ponto(1, 'Outra'))
        barra.botoes['cesta'].click()
        self.assertEqual([(p['trecho'], p['impressa']) for p in N.cesta(self.banco)], [('Outra linha', '41')])
        QTest.mouseClick(v, Qt.LeftButton, pos=self.ponto(1, 'Outra'))
        barra.botoes['remover'].click()
        self.assertEqual([p['trecho'] for p in H.listar(self.banco)], ['além da norma'])
        self.w.recado.acao.click()
        self.assertEqual(len(H.listar(self.banco)), 2)
        QTest.mouseClick(v, Qt.LeftButton, pos=self.ponto(1, 'Fim')+QPoint(0, 60))
        self.assertFalse(barra.isVisible())
        self.assertIsNone(self.l.grifo_atual)

    def test_nota_e_guardada_ao_fechar_e_vai_para_a_cesta(self):
        self.marcar('Outra linha')
        self.g.nota.setPlainText('minha nota')
        self.w.close()
        w = self.abrir()
        self.assertEqual(w.grifos.todos[0]['anotacao'], 'minha nota')
        w.mostrar_aba(GRIFOS)
        w.grifos.lista.setCurrentRow(0)
        self.esperar(w)
        w.adicionar_o_que_estiver()
        self.assertEqual(N.cesta(self.banco)[0]['anotacao'], 'minha nota')
        self.assertEqual(w.abas.tabText(CESTA), 'Basket (1)')

    def test_corrigir_a_numeracao_vale_para_os_grifos(self):
        self.marcar('Outra linha')
        self.w.corrigir_daqui(1, 7)
        self.assertEqual(self.g.lista.passagem()['impressa'], '7')

    def test_obra_que_sai_deixa_os_grifos_e_o_numero_reservado(self):
        self.marcar('Outra linha')
        with N.conectar(self.banco) as c:
            A.apagar_obra(c, 1)
        p, = H.listar(self.banco)
        self.assertEqual((p['trecho'], p['obra']['titulo']), ('Outra linha', 'A frequência'))


class DoZotero(CasoJanela):
    def zotero(self, anotacoes, arquivo='fonte.sqlite'):
        fonte = self.pasta/arquivo
        fonte.unlink(missing_ok=True)
        with closing(sqlite3.connect(fonte)) as z, z:
            z.executescript('''CREATE TABLE items(itemID INTEGER PRIMARY KEY, key TEXT, dateAdded TEXT); CREATE TABLE deletedItems(itemID INT);
            CREATE TABLE itemAnnotations(itemID INTEGER PRIMARY KEY, parentItemID INT, type INT, text TEXT, comment TEXT, color TEXT, sortIndex TEXT, position TEXT);
            INSERT INTO items VALUES(10,'PDFA','');''')
            for i, (chave, tipo, texto, nota, cor, posicao) in enumerate(anotacoes, 100):
                z.execute("INSERT INTO items VALUES(?,?,'2026-01-02 10:00:00')", (i, chave))
                z.execute('INSERT INTO itemAnnotations VALUES(?,10,?,?,?,?,?,?)', (i, tipo, texto, nota, cor, str(i), json.dumps(posicao)))
        return fonte

    def trazer(self, *anotacoes):
        with closing(sqlite3.connect(self.zotero(anotacoes))) as z, N.conectar(self.banco) as c:
            return H.trazer_do_zotero(z, c, {'AAA': 'PDFA'})

    def test_entram_mudam_e_saem_com_o_zotero(self):
        lugar = {'pageIndex': 1, 'rects': [[60, 700, 200, 715]]}
        um, dois = ('Z1', 1, 'uma  segunda\npágina', 'olhar', '#ffff00', lugar), ('Z2', 5, 'A frequência', None, '#2ea8e5', lugar)
        self.assertEqual(self.trazer(um, dois, ('Z3', 2, None, 'só um bilhete', '#ffd400', lugar)), 2)
        a, b = sorted(H.listar(self.banco), key=lambda p: p['cor'], reverse=True)
        self.assertEqual((a['trecho'], a['anotacao'], a['pdf_pag'], a['impressa'], a['zotero'], b['tipo']), ('uma segunda página', 'olhar', 2, '42', True, 'sublinhado'))
        self.assertTrue(all(0 <= v <= 1 for v in a['caixas'][2][0]))
        self.assertEqual(self.trazer(um, dois), 0)
        self.assertEqual(self.trazer(('Z1', 1, 'uma segunda página', 'mudei', '#ffff00', lugar)), 2)
        self.assertEqual([p['anotacao'] for p in H.listar(self.banco)], ['mudei'])
        self.w.grifos.conferir_novos()
        self.assertEqual(len(self.w.grifos.todos), 1)

    def test_so_para_leitura(self):
        self.trazer(('Z1', 1, 'uma segunda página', 'olhar', '#ffff00', {'pageIndex': 1, 'rects': [[60, 700, 200, 715]]}))
        g = self.w.grifos
        g.carregar()
        self.w.mostrar_aba(GRIFOS)
        g.lista.setCurrentRow(0)
        self.esperar()
        self.assertTrue(g.nota.isReadOnly() and g.aviso_zotero.isVisible() and not g.bt_remover.isEnabled())
        ident = g.lista.passagem()['grifo']
        g.remover(ident)
        g.colorir('#5fb236', ident)
        H.editar(ident, 'anotacao', 'x', self.banco)
        p, = H.listar(self.banco)
        self.assertEqual((p['cor'], p['anotacao']), ('#ffff00', 'olhar'))
        g.clicou(ident)
        self.assertFalse(self.w.painel.grifo.botoes['remover'].isVisible())

    def test_zotero_antigo_sem_grifos(self):
        with closing(sqlite3.connect(':memory:')) as z:
            self.assertEqual(H.do_zotero(z), {})

    def test_folhas_do_pdf(self):
        pdf = Path(self.tmp.name)/'x.pdf'
        criar_pdf(pdf, self.PAGINAS)
        folhas = H.folhas(pdf)
        self.assertEqual(sorted(folhas), [1, 2])
        self.assertEqual(folhas[1][4], 0)


if __name__ == '__main__':
    unittest.main()
