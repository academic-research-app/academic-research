"""Continuous reader and selection, with real mouse and keyboard events."""
import time
import unittest

from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtTest import QTest

from academic_research import core as N
from tests.support import CasoJanela, criar_pdf


class Leitor(CasoJanela):
    def setUp(self):
        super().setUp()
        self.buscar()
        self.leitor = self.w.leitor

    def test_arrasto_exato_nos_dois_sentidos(self):
        a, b = self.ponto(1, 'frequência', 3), self.ponto(1, 'além', 2)
        self.arrastar(a, b)
        self.assertEqual(self.w.texto_selecionado(), 'quência permanece al')
        self.arrastar(b, a)
        self.assertEqual(self.w.texto_selecionado(), 'quência permanece al')
        self.assertTrue(self.w.painel.selecao.isVisible())
        QTest.mouseClick(self.leitor.viewport(), Qt.LeftButton, pos=QPoint(4, 4))
        self.assertFalse(self.leitor.tem_selecao())
        self.assertFalse(self.w.painel.selecao.isVisible())

    def test_selecao_atravessa_paginas_e_cita_o_intervalo(self):
        self.leitor.definir_zoom('pagina')
        self.esperar()
        self.leitor.verticalScrollBar().setValue(self.leitor.topos[1]//2)
        self.esperar()
        self.arrastar(self.ponto(1, 'Fim', 0), self.ponto(2, 'página', 6))
        self.assertEqual(self.leitor.paginas_selecionadas(), (1, 2))
        self.w.copiar_texto_leitor('curta')
        self.assertEqual(self.colado(), '"Fim da primeira página e uma segunda página"\\footcite[p.~41--42]{silva2020}')

    def test_enquanto_abre_outro_livro_nao_vale_a_pagina_do_anterior(self):
        outro = self.pasta/'outro.pdf'
        criar_pdf(outro, [[(100, 'Só uma folha.')]])
        self.leitor.ir_para(2)
        obra = {**self.leitor.obra, 'id': 2, 'arquivo': str(outro)}
        self.w.abrir_no_leitor(obra, 1)
        self.assertEqual((self.leitor.pagina, self.leitor.total_paginas), (1, 0))
        self.w.corrigir_daqui(1, 30)                       # still opening: ignored
        self.assertIsNone(self.w.passagem_do_leitor())
        self.assertEqual(N.faixas_da_obra(2, self.banco), [])
        self.esperar()
        self.assertEqual((self.leitor.pagina, self.leitor.total_paginas), (1, 1))
        self.w.abrir_no_leitor({**obra, 'id': 1, 'arquivo': str(self.pasta/'livro.pdf')}, 99)     # page beyond the end
        self.esperar()
        self.assertEqual(self.leitor.pagina, 2)

    def test_duplo_triplo_e_shift(self):
        v = self.leitor.viewport()
        p = self.ponto(1, 'permanece')
        QTest.mouseDClick(v, Qt.LeftButton, pos=p)
        self.assertEqual(self.w.texto_selecionado(), 'permanece')
        QTest.mousePress(v, Qt.LeftButton, pos=p)
        QTest.mouseRelease(v, Qt.LeftButton, pos=p)
        self.assertEqual(self.w.texto_selecionado(), 'A frequência permanece além da norma.')
        self.leitor.limpar_selecao()
        self.leitor.ancora = self.leitor.foco = (1, self.leitor.texto_da_pagina(1).texto.index('Outra'))
        QTest.mouseClick(v, Qt.LeftButton, Qt.ShiftModifier, self.ponto(1, 'para', 4))
        self.assertEqual(self.w.texto_selecionado(), 'Outra linha para')

    def test_teclado_copia_os_quatro_formatos_e_seleciona_tudo(self):
        QTest.mouseDClick(self.leitor.viewport(), Qt.LeftButton, pos=self.ponto(1, 'além'))
        self.leitor.setFocus()
        for mods, esperado in ((Qt.ControlModifier, 'além'),
                               (Qt.ControlModifier | Qt.AltModifier, '\\begin{quote}\nalém\\footcite[p.~41]{silva2020}\n\\end{quote}'),
                               (Qt.ControlModifier | Qt.AltModifier | Qt.ShiftModifier, 'além')):
            QTest.keyClick(self.leitor, Qt.Key_C, mods)
            self.assertEqual(self.colado(), esperado)
        self.w.copiar_o_que_estiver()
        self.assertEqual(self.colado(), '"além"\\footcite[p.~41]{silva2020}')
        QTest.keyClick(self.leitor, Qt.Key_A, Qt.ControlModifier)
        self.assertIn('Outra linha', self.w.texto_selecionado())
        QTest.keyClick(self.leitor, Qt.Key_Escape)
        self.assertFalse(self.leitor.tem_selecao())

    def test_rolagem_continua_muda_a_pagina_e_o_numero_impresso(self):
        self.assertEqual((self.leitor.pagina, self.w.painel.campo_impressa.text()), (1, '41'))
        barra = self.leitor.verticalScrollBar()
        roda = QWheelEvent(QPointF(50, 50), QPointF(50, 50), QPoint(), QPoint(0, -120), Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)
        antes = barra.value()
        self.app.sendEvent(self.leitor.viewport(), roda)
        self.assertGreater(barra.value(), antes)
        barra.setValue(barra.maximum())
        self.esperar()
        self.assertEqual((self.leitor.pagina, self.w.painel.campo_pdf.text(), self.w.painel.campo_impressa.text()), (2, '2', '42'))
        self.assertFalse(self.w.painel.bt_depois.isEnabled())

    def test_ir_por_numero_do_pdf_e_impresso(self):
        p = self.w.painel
        p.campo_pdf.setText('2')
        p.campo_pdf.returnPressed.emit()
        self.assertEqual(self.leitor.pagina, 2)
        p.campo_impressa.setText('41')
        p.campo_impressa.returnPressed.emit()
        self.assertEqual(self.leitor.pagina, 1)
        p.campo_impressa.setText('999')
        p.campo_impressa.returnPressed.emit()
        self.assertEqual((self.leitor.pagina, p.campo_impressa.text()), (1, '41'))
        self.assertIn('999', self.w.recado.texto.text())

    def test_zoom_mantem_lugar_e_selecao(self):
        self.leitor.ir_para(2)
        self.arrastar(self.ponto(2, 'segunda', 0), self.ponto(2, 'página', 6))
        texto = self.w.texto_selecionado()
        for z in ('pagina', 1.5, 'texto', 'largura'):
            self.leitor.definir_zoom(z)
            self.esperar()
            self.assertEqual(self.leitor.pagina, 2, z)
            self.assertEqual(self.w.texto_selecionado(), texto)
        largura = self.leitor.largura_pagina()
        self.leitor.mudar_zoom(1)
        self.assertGreater(self.leitor.largura_pagina(), largura)
        self.w.resize(1000, 620)
        self.esperar()
        self.assertEqual((self.leitor.pagina, self.w.texto_selecionado()), (2, texto))

    def test_rolagem_automatica_ao_arrastar_para_fora(self):
        self.leitor.definir_zoom(2.)
        self.esperar()
        self.leitor.verticalScrollBar().setValue(0)
        self.app.processEvents()
        v = self.leitor.viewport()
        QTest.mousePress(v, Qt.LeftButton, pos=QPoint(80, 80))
        QTest.mouseMove(v, QPoint(200, v.height()+40))
        fim = time.monotonic()+2
        while not self.leitor.verticalScrollBar().value() and time.monotonic() < fim:
            self.app.processEvents()
            time.sleep(.01)
        QTest.mouseRelease(v, Qt.LeftButton, pos=QPoint(200, v.height()-5))
        self.assertGreater(self.leitor.verticalScrollBar().value(), 0)

    def test_cores_da_busca_e_da_selecao(self):
        def cor(palavra):
            self.esperar()
            r = self.leitor.caixa_na_tela(self.leitor.retangulo_pagina(1), next(
                w.caixa for w in self.leitor.texto_da_pagina(1).palavras if w.texto.startswith(palavra)))
            c = self.leitor.viewport().grab().toImage().pixelColor(int(r.left())+1, int(r.top())+1)
            return c.red(), c.green(), c.blue()
        self.assertLess(cor('frequência')[2], 140)            # yellow
        self.leitor.selecionar((1, 0), (1, 20))
        r, g, b = cor('frequência')
        self.assertGreater(b, r)                               # blue on top, without mixing
        self.leitor.limpar_selecao()
        self.assertLess(cor('frequência')[2], 140)

    def test_pdf_trocado_no_mesmo_caminho_e_relido(self):
        obra = self.leitor.obra
        time.sleep(.02)
        criar_pdf(self.pdf, (((100, 'Conteúdo inteiramente novo.'),),))
        self.leitor.abrir(obra, 1)
        self.esperar()
        self.assertEqual(self.leitor.total_paginas, 1)
        self.assertIn('novo', self.leitor.texto_da_pagina(1).texto)

    def test_pdf_que_sumiu_avisa_e_nao_trava(self):
        self.pdf.unlink()
        self.leitor.fechar_documento()
        self.w.abrir_no_leitor(dict(N.listar_obras(self.banco)[0]), 1)
        self.esperar()
        self.assertEqual(self.leitor.total_paginas, 0)
        self.assertTrue(self.leitor.mensagem)
        self.assertIsNone(self.w.passagem_do_leitor())
        self.w.copiar_texto_leitor('curta')
        self.assertFalse(self.w.painel.bt_corrigir.isEnabled())

    def test_menu_do_leitor(self):
        menu = self.w.criar_menu_leitor()
        acoes = {a.text(): a for a in menu.actions() if a.text()}
        self.assertFalse(acoes['Copy text only (LaTeX)'].isEnabled())
        self.leitor.selecionar((1, 0), (1, 13))
        menu = self.w.criar_menu_leitor()
        acoes = {a.text(): a for a in menu.actions() if a.text()}
        acoes['Copy text only (LaTeX)'].trigger()
        self.assertEqual(self.colado(), 'A frequência')
        acoes['Search the selected text in the library'].trigger()
        self.esperar()
        self.assertEqual(self.w.consulta.text(), '"A frequência"')
        self.assertEqual(self.w.resultado['total'], 2)


if __name__ == '__main__':
    unittest.main()
