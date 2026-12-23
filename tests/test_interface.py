"""Flows of the window, the way the user goes through them."""
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QMessageBox

from academic_research import dialogs as D
from academic_research import core as N
from academic_research.app import Janela, criar_atalho, identidade_aplicativo, tema_claro
from tests.support import BIB_TESTE, CasoJanela, inserir


class ComDialogo(CasoJanela):
    def dialogo(self, abrir, agir):
        """Opens a modal window, acts on it and returns what the function returned."""
        erros = []

        def olhar():
            d = self.app.activeModalWidget()
            try:
                self.assertIsNotNone(d, 'a janela não abriu')
                agir(d)
            except Exception as e:
                erros.append(e)
            finally:
                if d and d.isVisible():
                    d.done(0)
        QTimer.singleShot(60, olhar)
        r = abrir()
        if erros:
            raise erros[0]
        return r


class Pesquisar(ComDialogo):
    def test_busca_mostra_abre_marca_e_copia(self):
        self.buscar()
        self.assertEqual(self.w.lista.count(), 2)
        self.assertEqual(self.w.centro.currentIndex(), 1)
        self.assertEqual(self.w.leitor.pagina, 1)
        self.assertIn('2 pages in 1 work', self.w.contagem.text())
        self.assertIn('A frequência', self.w.painel.titulo.inteiro)
        self.w.bt_copiar.click()
        self.assertRegex(self.colado(), r'^"A frequência permanece além da norma\..*"\\footcite\[p\.~41\]\{silva2020\}$')
        self.w.andar_passagem(1)
        self.esperar()
        self.assertEqual(self.w.leitor.pagina, 2)
        self.w.andar_passagem(5)
        self.assertEqual(self.w.lista.currentRow(), 1)

    def test_nada_encontrado_orienta_e_vazio_volta_ao_inicio(self):
        self.buscar('hipopótamo frequência')
        self.assertEqual(self.w.titulo_inicio.text(), 'Nothing found')
        botoes = [self.w.exemplos.itemAt(i).widget() for i in range(self.w.exemplos.count())]
        next(b for b in botoes if b.text() == 'Only frequência').click()
        self.esperar()
        self.assertEqual(self.w.lista.count(), 2)
        self.buscar('de para que')
        self.assertIn('linking words', self.w.texto_inicio.text())
        self.buscar('')
        self.assertIn('looking for', self.w.titulo_inicio.text())

    def test_filtros_refazem_a_busca_e_aparecem_no_botao(self):
        inserir(self.banco, 'Outra frequência em outro livro.', obra=2)
        self.buscar()
        self.assertEqual(self.w.lista.count(), 3)
        self.w.autor.setText('bruno souza')
        self.esperar()
        self.assertEqual((self.w.lista.count(), self.w.bt_filtros.text()), (1, 'Filters (1)'))
        self.w.ano_de.setValue(2025)
        self.esperar()
        self.assertEqual(self.w.titulo_inicio.text(), 'Nothing found')
        self.w.limpar_filtros()
        self.esperar()
        self.assertEqual((self.w.lista.count(), self.w.bt_filtros.text()), (3, 'Filters'))
        self.w.ano_ate.setValue(1900)
        self.w.ano_de.setValue(1950)
        self.w.buscar()
        self.assertIn('first year', self.w.recado.texto.text())

    def test_so_obras_citadas_no_meu_livro(self):
        with N.conectar(self.banco) as c:
            c.execute('UPDATE obras SET no_livro=0')
        inserir(self.banco, 'Outra frequência em outro livro.', obra=2)
        (self.pasta/'main.tex').write_text('Texto.\\footcite[p.~3]{silva2020}\n%\\footcite{souza2021}', encoding='utf-8')
        self.w.obras = N.listar_obras(self.banco)
        self.w.citadas.setChecked(True)
        self.buscar()
        self.assertEqual({p['obra']['id'] for p in self.w.resultados}, {1})

    def test_livros_filtra_um_e_volta(self):
        inserir(self.banco, 'Outra frequência em outro livro.', obra=2)
        self.buscar()
        self.w.bt_livros.click()
        self.assertEqual(self.w.livros.topLevelItemCount(), 2)
        linha = next(self.w.livros.topLevelItem(i) for i in range(2) if self.w.livros.topLevelItem(i).text(0) == 'Outra obra')
        self.w.livros.itemClicked.emit(linha, 0)
        self.esperar()
        self.assertEqual((self.w.lista.count(), self.w.pilha.currentIndex()), (1, 0))
        self.assertIn('in this work', self.w.contagem.text())
        ficha = self.w.fichas.itemAt(0).widget()
        self.assertIn('Outra obra', ficha.text())
        ficha.click()
        self.assertEqual(self.w.lista.count(), 3)

    def test_ordem_das_paginas_mantem_a_passagem_aberta(self):
        self.buscar()
        self.w.lista.setCurrentRow(1)
        aberta = self.w.lista.passagem()
        self.w.ordem.setCurrentIndex(1)
        self.assertIs(self.w.lista.passagem(), aberta)
        self.assertEqual([p['pdf_pag'] for p in self.w.lista.passagens()], [1, 2])

    def test_desligar_sinonimo_refaz_a_busca(self):
        sinonimos = self.pasta/'sinonimos.txt'
        sinonimos.write_text('frequência, mente, cognição\n', encoding='utf-8')
        with patch('academic_research.words.SINONIMOS', sinonimos):
            inserir(self.banco, 'A mente humana.', obra=2)
            self.buscar()
            self.assertEqual(self.w.lista.count(), 3)
            menu = self.w.fichas.itemAt(0).widget().menu()
            caixas = {a.defaultWidget().text(): a.defaultWidget() for a in menu.actions() if hasattr(a, 'defaultWidget')}
            caixas['mente'].setChecked(False)
            menu.aboutToHide.emit()
            self.app.processEvents()
            self.esperar()
            self.assertEqual(self.w.lista.count(), 2)

    def test_resposta_antiga_nao_substitui_a_nova(self):
        libera = threading.Event()
        original = N.buscar

        def lenta(texto, *a, **k):
            if texto == 'norma':
                libera.wait(5)
            return original(texto, *a, **k)
        with patch('academic_research.core.buscar', lenta):
            self.w.pesquisar('norma')
            self.w.pesquisar('segunda')
            fim = time.monotonic()+5
            while self.w.lista.count() != 1 and time.monotonic() < fim:
                self.app.processEvents()
            libera.set()
            self.esperar()
        self.assertEqual(self.w.resultado['passagens'][0]['pdf_pag'], 2)
        self.assertEqual(self.w.lista.count(), 1)

    def test_erro_na_busca_avisa_e_libera(self):
        with patch('academic_research.core.buscar', side_effect=ValueError('banco ocupado')), patch.object(QMessageBox, 'warning') as aviso:
            self.w.pesquisar('norma')
            self.esperar()
        self.assertIn('banco ocupado', aviso.call_args.args)
        self.assertFalse(self.w.ocupado.isVisible())

    def test_historico_sugere_sem_repetir(self):
        for t in ('frequência', 'norma', 'Frequência'):
            self.buscar(t)
        self.assertEqual(self.w.config.value('historico')[:2], ['Frequência', 'norma'])


class PaginasImpressas(ComDialogo):
    def test_correcao_vale_dali_em_diante_na_lista_e_na_copia(self):
        self.buscar()
        self.w.painel.mostrar_correcao()
        self.w.painel.numero_impresso.setValue(7)
        self.w.painel.bt_daqui.click()
        self.assertEqual([p['impressa'] for p in self.w.lista.passagens()], ['7', '8'])
        self.assertEqual(self.w.painel.campo_impressa.text(), '7')
        self.w.bt_copiar.click()
        self.assertIn('p.~7]', self.colado())

    def test_trocar_de_livro_fecha_a_correcao_aberta(self):
        self.buscar()
        self.w.painel.mostrar_correcao()
        self.assertTrue(self.w.painel.janela_correcao.isVisible())
        self.w.abrir_no_leitor({**self.w.leitor.obra, 'id': 2})
        self.assertFalse(self.w.painel.janela_correcao.isVisible())

    def test_numeracao_de_um_livro_grande_e_imediata(self):
        with N.conectar(self.banco) as c:
            c.execute('UPDATE obras SET n_paginas=2000 WHERE id=1')
        self.buscar()
        inicio = time.monotonic()
        self.assertEqual(N.pdf_da_impressa(self.w.leitor.obra, 42, self.banco), 2)
        self.assertIsNone(N.pdf_da_impressa(self.w.leitor.obra, 9999, self.banco))
        self.assertLess(time.monotonic()-inicio, .3)

    def test_pagina_desconhecida_sai_com_interrogacao_e_avisa(self):
        with N.conectar(self.banco) as c:
            c.execute('UPDATE obras SET confianca_pag=0')
        self.buscar()
        self.w.bt_copiar.click()
        self.assertIn(r'\footcite[p.~?]{silva2020}', self.colado())
        self.assertIn('was not detected', self.w.recado.texto.text())

    def test_faixas_validam_e_gravam(self):
        self.buscar()

        def preencher(d):
            d.editor.setPlainText('1, 2 abc')
            with patch.object(QMessageBox, 'warning') as aviso:
                d.bt_principal.click()
            self.assertIn('1, 2 abc', aviso.call_args.args[2])
            d.editor.setPlainText('1, 2, 99')
            d.bt_principal.click()
        self.dialogo(self.w.corrigir_paginas, preencher)
        self.assertEqual(self.w.painel.campo_impressa.text(), '100')


class Cesta(ComDialogo):
    def encher(self):
        self.buscar()
        self.w.adicionar()
        self.w.andar_passagem(1)
        self.w.adicionar()
        self.esperar()

    def test_adiciona_sem_repetir_anota_e_reabre(self):
        self.encher()
        self.w.adicionar()
        self.assertIn('already in the basket', self.w.recado.texto.text())
        self.assertEqual(self.w.abas.tabText(1), 'Basket (2)')
        self.w.mostrar_aba(1)
        self.w.lista_cesta.setCurrentRow(0)
        self.w.nota_cesta.setPlainText('abrir o capítulo')
        self.w.pagina_cesta.setText('xii')
        self.w.pagina_cesta.textEdited.emit('xii')
        self.w.close()                                # closes before the pause that saves
        w = self.abrir()
        p = w.lista_cesta.passagens()[0]
        self.assertEqual((p['anotacao'], p['impressa']), ('abrir o capítulo', 'xii'))

    def test_dois_trechos_da_mesma_pagina(self):
        self.buscar()
        t = self.w.leitor.texto_da_pagina(1).texto
        for palavra in ('A frequência', 'Outra linha'):
            i = t.index(palavra)
            self.w.leitor.selecionar((1, i), (1, i+len(palavra)))
            self.w.adicionar_o_que_estiver()
        self.assertEqual([p['trecho'] for p in N.cesta(self.banco)], ['A frequência', 'Outra linha'])

    def test_ordem_remover_e_desfazer(self):
        self.encher()
        self.w.mostrar_aba(1)
        self.w.lista_cesta.setCurrentRow(1)
        ids = [p['id'] for p in N.cesta(self.banco)]
        self.w.mover_cesta(-1)
        self.assertEqual([p['id'] for p in N.cesta(self.banco)], ids[::-1])
        self.w.bt_remover.click()
        self.assertEqual(len(N.cesta(self.banco)), 1)
        self.w.recado.acao.click()
        self.assertEqual([p['id'] for p in N.cesta(self.banco)], ids[::-1])

    def test_pagina_corrigida_na_cesta_vale_no_leitor_e_na_copia(self):
        self.encher()
        self.w.mostrar_aba(1)
        self.w.lista_cesta.setCurrentRow(0)
        self.w.pagina_cesta.setText('80-81')
        self.w.gravar_detalhes_cesta()
        self.assertEqual(self.w.painel.campo_impressa.text(), '80-81')
        self.w.copiar_o_que_estiver()
        self.assertIn('[p.~80--81]', self.colado())

    def test_exportar_copia_salva_e_protege_o_livro(self):
        self.encher()
        saida = self.pasta/'fora/capitulo.tex'
        saida.parent.mkdir()

        def agir(d):
            for i, (chave, *_) in enumerate(d.ABAS):
                d.abas.setCurrentIndex(i)
                d.copiar()
                if chave != 'bib':
                    self.assertEqual(self.colado(), d.editores[chave].toPlainText())
                    self.assertTrue(self.colado())
            self.assertEqual(d.editores['bib'].toPlainText(), '')         # the work is already in the .bib file
            self.assertFalse(d.bt_bib.isVisible())
            d.abas.setCurrentIndex(0)
            with patch('academic_research.dialogs.QFileDialog.getSaveFileName', return_value=(str(saida), '')):
                d.salvar()
            with patch('academic_research.dialogs.QFileDialog.getSaveFileName', return_value=(str(self.bib), '')):
                self.assertRaises(ValueError, d.salvar)
        self.dialogo(self.w.exportar_cesta, agir)
        self.assertEqual(saida.read_text().count('\\footcite[p.~4'), 2)
        self.assertEqual(self.bib.read_text(), BIB_TESTE)
        self.assertEqual(self.w.config.value('pasta_exportacao'), str(saida.parent))

    def test_atualizacao_bloqueia_gravacoes(self):
        self.buscar()
        self.w.atualizando = True
        self.w.adicionar()
        self.w.corrigir_daqui(1, 5)
        self.assertEqual((N.cesta(self.banco), N.faixas_da_obra(1, self.banco)), ([], []))
        self.w.atualizando = False


class Bibliografia(ComDialogo):
    def test_ficha_da_obra_grava_com_confirmacao_e_desfaz(self):
        inserir(self.banco, 'Outra frequência em outro livro.', obra=2)
        obra = next(o for o in self.w.obras if o['id'] == 2)
        self.w.abrir_no_leitor(obra)
        self.esperar()
        self.assertEqual(self.w.painel.ficha_bib.text(), '+ .bib')
        self.assertFalse(self.dialogo(lambda: self.w.adicionar_obras_ao_bib([obra]), lambda d: d.bt_cancelar.click()))
        self.assertEqual(self.bib.read_text(), BIB_TESTE)
        self.assertTrue(self.dialogo(lambda: self.w.adicionar_obras_ao_bib([obra]), lambda d: d.bt_principal.click()))
        texto = self.bib.read_text()
        self.assertTrue(texto.startswith(BIB_TESTE) and 'Outra obra' in texto)
        self.assertTrue(self.w.painel.ficha_bib.text().startswith('✓'))
        self.w.recado.acao.click()
        self.assertEqual(self.bib.read_text(), BIB_TESTE)
        self.assertEqual(self.w.painel.ficha_bib.text(), '+ .bib')

    def test_entrada_estragada_na_edicao_nao_grava(self):
        obra = next(o for o in self.w.obras if o['id'] == 2)

        def agir(d):
            d.editores[0].setPlainText(d.editores[0].toPlainText().rstrip()[:-1])
            with patch.object(QMessageBox, 'warning') as aviso:
                d.bt_principal.click()
            self.assertTrue(aviso.called)
        self.assertFalse(self.dialogo(lambda: self.w.adicionar_obras_ao_bib([obra]), agir))
        self.assertEqual(self.bib.read_text(), BIB_TESTE)

    def test_mudanca_no_bib_por_outro_programa_e_percebida(self):
        obra = next(o for o in self.w.obras if o['id'] == 2)
        self.assertFalse(self.w.situacao(obra)['existe'])
        self.bib.write_text(BIB_TESTE+'\n@book{minhachave, author={Souza, Bruno}, title={Outra obra}, year={2021}}\n')
        self.assertEqual(self.w.situacao(obra)['chave'], 'minhachave')

    def test_copia_de_obra_nova_oferece_adicionar(self):
        inserir(self.banco, 'Outra frequência em outro livro.', obra=2)
        self.buscar('outro livro')
        self.w.bt_copiar.click()
        self.assertEqual(self.w.recado.acao.text(), 'Add to .bib')


class Conferir(ComDialogo):
    def test_acha_mostra_diferenca_e_copia_o_original(self):
        self.w.mostrar_aba(2)
        self.w.citacao.setPlainText("``A frequência permanece depois da norma''\\footcite[p.~2]{x}")
        self.w.bt_conferir.click()
        self.esperar()
        self.assertIn('No identical text', self.w.estado_conferencia.text())
        self.assertIn('além', self.w.diferencas.toPlainText())
        self.w.copiar_o_que_estiver()
        self.assertEqual(self.colado(), '"A frequência permanece além da norma"\\footcite[p.~41]{silva2020}')
        self.w.citacao.setPlainText('frequência permanece além da norma')
        self.w.conferir()
        self.esperar()
        self.assertIn('Identical', self.w.estado_conferencia.text())
        self.w.citacao.setPlainText('nada disso existe em livro algum daqui')
        self.w.conferir()
        self.esperar()
        self.assertEqual(self.w.achados.count(), 0)
        self.assertFalse(self.w.acoes_conferencia.isEnabled())

    def test_livro_inteiro_mostra_primeiro_o_que_precisa_de_atencao(self):
        (self.pasta/'capitulos').mkdir()
        (self.pasta/'capitulos/um.tex').write_text(
            "Diz: ``A frequência permanece além da norma.''\\footcite[p.~41]{silva2020}\n\n"
            "E ``Outra linha para escolher bem''.\\footcite[p.~41]{silva2020}\n", encoding='utf-8')
        self.w.bt_livro.click()
        self.esperar()
        self.assertEqual([self.w.quadro_livro.topLevelItem(i).text(0) for i in range(2)], ['Text differs', 'Matches'])
        self.w.quadro_livro.setCurrentItem(self.w.quadro_livro.topLevelItem(0))
        self.esperar()
        self.assertIn('um.tex, line 3', self.w.detalhe_livro.toPlainText())
        self.assertEqual(self.w.leitor.obra['id'], 1)


class AcervoEZotero(ComDialogo):
    def test_filtra_abre_e_pesquisa_nele(self):
        self.w.mostrar_aba(3)
        self.w.filtro_acervo.setText('frequencia 2020')
        visiveis = [i for i in range(2) if not self.w.acervo.topLevelItem(i).isHidden()]
        self.assertEqual(len(visiveis), 1)
        self.w.acervo.setCurrentItem(self.w.acervo.topLevelItem(visiveis[0]))
        self.w.bt_abrir.click()
        self.esperar()
        self.assertEqual((self.w.leitor.obra['id'], self.w.leitor.total_paginas), (1, 2))
        self.w.bt_nele.click()
        self.assertEqual((self.w.abas.currentIndex(), self.w.obras_escolhidas), (0, {1}))

    def test_pdf_so_imagem_e_avisado(self):
        self.assertIn('1 is image-only and is not searchable', self.w.resumo_acervo.text())     # work 2 has no pages
        self.w.filtro_acervo.setText('image only')
        self.assertEqual(self.w.resumo_acervo.text(), '1 of 2 works')
        self.w.abrir_no_leitor(next(o for o in self.w.obras if o['id'] == 2))
        self.assertIn('image', self.w.recado.texto.text())

    def test_tirar_da_pesquisa_e_trazer_de_volta(self):
        obra = next(o for o in self.w.obras if o['id'] == 2)
        inserir(self.banco, 'Outra frequência em outro livro.', obra=2)
        with patch.object(QMessageBox, 'question', return_value=QMessageBox.Yes):
            self.w.retirar_obra(obra)
        self.assertEqual([o['id'] for o in self.w.obras], [1])
        self.buscar()
        self.assertEqual(self.w.lista.count(), 2)

        def marcar(d):
            d.lista.item(0).setCheckState(Qt.Checked)
            d.accept()
        with patch.object(self.w, 'atualizar') as atualizar:
            self.dialogo(self.w.readmitir, marcar)
        self.assertTrue(atualizar.called)
        self.assertEqual(D.O.obras_excluidas(), {})

    def test_aviso_do_zotero_so_com_mudanca_confirmada(self):
        zotero = self.pasta/'zotero.sqlite'
        zotero.write_bytes(b'x')
        with N.conectar(self.banco) as c:
            c.execute("INSERT INTO estado VALUES('zotero','antiga')")
        with patch('academic_research.indexer.ZOTERO', zotero), patch('academic_research.indexer.assinatura', return_value='nova'):
            for mudou, aba in ((False, 'Library'), (True, 'Library •')):
                self.w.assinatura_conferida = None
                with patch('academic_research.indexer.zotero_mudou', return_value=mudou) as conferir:
                    self.w.verificar_zotero()
                    self.esperar()
                    self.w.verificar_zotero()             # same signature: does not check again
                    self.esperar()
                self.assertEqual((conferir.call_count, self.w.abas.tabText(3)), (1, aba))

    def test_atualizacao_unica_com_busca_ao_mesmo_tempo_e_erro(self):
        libera = threading.Event()
        chamadas = []

        def lenta(progresso, banco, cancelado):
            chamadas.append(1)
            progresso(40, 'Checking work 4 of 10')
            libera.wait(5)
            return {'novas': 1, 'mantidas': 0, 'erros': ['ABC: PDF não encontrado']}
        with patch('academic_research.indexer.atualizar', lenta):
            self.w.atualizar()
            self.w.atualizar()
            self.w.pesquisar('frequência')
            fim = time.monotonic()+5
            while self.w.lista.count() != 2 and time.monotonic() < fim:
                self.app.processEvents()
            self.assertEqual((self.w.lista.count(), len(chamadas)), (2, 1))
            self.assertEqual(self.w.abas.tabText(3), 'Library 40%')
            libera.set()
            self.esperar()
        self.assertIn('1 could not be read', self.w.recado.texto.text())
        self.assertTrue(self.w.bt_atualiza.isEnabled())
        with patch('academic_research.indexer.atualizar', side_effect=ValueError('Close Zotero')), patch.object(QMessageBox, 'warning') as aviso:
            self.w.atualizar()
            self.esperar()
        self.assertIn('Close Zotero', aviso.call_args.args)
        self.assertFalse(self.w.atualizando)

    def test_fechar_durante_atualizacao_cancela_e_fecha_no_primeiro_clique(self):
        def longa(progresso, banco, cancelado):
            fim = time.monotonic()+8
            while not cancelado() and time.monotonic() < fim:
                time.sleep(.01)
            return {'novas': 0, 'mantidas': 0, 'erros': [], 'cancelada': True}
        with patch('academic_research.indexer.atualizar', longa):
            self.w.atualizar()
            self.app.processEvents()
            inicio = time.monotonic()
            self.assertTrue(self.w.close())
            self.assertLess(time.monotonic()-inicio, 3)
        self.assertFalse(self.w.isVisible())

    def test_banco_novo_abre_vazio(self):
        w = Janela(self.pasta/'outra/novo.sqlite3')
        self.addCleanup(self.fechar, w)
        w.show()
        w.pesquisar('norma')
        self.esperar(w)
        self.assertEqual((w.acervo.topLevelItemCount(), w.titulo_inicio.text()), (0, 'Nothing found'))


class JanelaETema(ComDialogo):
    def test_geometria_zoom_e_divisor_voltam_ao_reabrir(self):
        self.w.divisor.setSizes([520, 760])
        self.w.divisor.splitterMoved.emit(520, 1)
        self.w.leitor.definir_zoom('pagina')
        tamanhos = self.w.divisor.sizes()
        self.w.close()
        w = self.abrir()
        self.assertEqual(w.leitor.modo_zoom, 'pagina')
        self.assertLess(abs(w.divisor.sizes()[0]-tamanhos[0]), 60)
        self.assertTrue(Path(w.config.fileName()).is_relative_to(self.pasta))

    def test_coluna_acompanha_a_janela_ate_o_usuario_escolher(self):
        self.w.resize(1900, 900)
        self.app.processEvents()
        self.assertAlmostEqual(self.w.divisor.sizes()[0], 560, delta=15)
        self.w.divisor.setSizes([700, 1200])
        self.w.divisor.splitterMoved.emit(700, 1)
        self.w.resize(1800, 900)
        self.app.processEvents()
        self.assertAlmostEqual(self.w.divisor.sizes()[0], 700, delta=15)

    def test_coluna_esconde_e_atalho_de_busca_a_traz_de_volta(self):
        self.w.alternar_lateral()
        self.assertFalse(self.w.abas.isVisible())
        self.w.focar_busca()
        self.assertTrue(self.w.abas.isVisible())

    def test_nada_fica_cortado_em_tela_pequena(self):
        self.w.bt_filtros.setChecked(True)
        self.buscar()
        self.w.adicionar()
        self.w.resize(1024, 640)
        for aba in range(4):
            self.w.mostrar_aba(aba)
            self.app.processEvents()
            for b in self.w.abas.currentWidget().findChildren(type(self.w.bt_buscar)):
                if b.isVisible():
                    self.assertGreaterEqual(b.width(), b.minimumSizeHint().width(), b.text())
                    canto = b.mapTo(self.w, b.rect().bottomRight())
                    self.assertTrue(self.w.rect().contains(canto), b.text())
        for w in (self.w.painel.bt_zoom, self.w.painel.campo_impressa, self.w.painel.bt_sumario):
            self.assertTrue(self.w.rect().contains(w.mapTo(self.w, w.rect().bottomRight())))
        self.assertLessEqual(self.w.minimumSizeHint().width(), 1000)

    def test_tema_claro_mesmo_em_sistema_escuro(self):
        escura = QPalette()
        escura.setColor(QPalette.Window, QColor('#111111'))
        self.app.setPalette(escura)
        tema_claro(self.app)
        self.assertGreater(self.app.palette().color(QPalette.Window).lightness(), 220)
        self.assertGreater(self.w.grab().toImage().pixelColor(5, 300).lightness(), 220)

    def test_sinonimos_acrescenta_grupo(self):
        arquivo = self.pasta/'sinonimos.txt'
        arquivo.write_text('# teste\nnorma, padrão\n', encoding='utf-8')

        def agir(d):
            d.juntar('amostra')
            d.juntar('coorte')
            d.acrescentar()
            d.bt_principal.click()
        with patch('academic_research.words.SINONIMOS', arquivo):
            self.dialogo(self.w.editar_sinonimos, agir)
        self.assertIn('amostra, coorte', arquivo.read_text())

    def test_atalho_e_identidade(self):
        a = criar_atalho(self.pasta)
        a.write_text('antigo')
        a = criar_atalho(self.pasta)
        texto = a.read_text()
        for parte in ('Name=Academic Research\n', 'StartupWMClass=academic-research\n', 'Terminal=false', '/academic-research.svg'):
            self.assertIn(parte, texto)
        identidade_aplicativo(self.app)
        self.assertEqual(Path('/proc/self/comm').read_text().strip(), 'academic-resear')
        self.assertFalse(self.app.windowIcon().isNull())


if __name__ == '__main__':
    unittest.main()
