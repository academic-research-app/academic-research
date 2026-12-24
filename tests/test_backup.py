"""Copies of the highlights and the basket: making, bringing back, and starting again after an accident."""
import json
import unittest
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFileDialog

from academic_research import backup as K
from academic_research import core as N
from academic_research import highlights as H
from academic_research import main_menu as U
from academic_research import words as P
from tests.support import CasoJanela, banco_teste, inserir


class Copias(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.pasta = Path(self.tmp.name)
        for alvo, valor in (('academic_research.zotero.EXCLUIDAS', self.pasta/'fora.txt'), ('academic_research.words.SINONIMOS', self.pasta/'sinonimos.txt')):
            troca = patch(alvo, valor)
            troca.start()
            self.addCleanup(troca.stop)
        self.banco = banco_teste(self.pasta)
        inserir(self.banco, 'A frequência permanece além da norma.')
        self.obra = N.listar_obras(self.banco)[0]

    def encher(self):
        for trecho in ('A frequência permanece', 'além da norma'):
            N.adicionar({'obra': self.obra, 'pdf_pag': 1, 'impressa': '41', 'trecho': trecho, 'anotacao': 'nota de '+trecho}, self.banco)
        g = H.guardar({'obra': self.obra, 'trecho': 'além da norma'}, {1: [[.1, .2, .3, .22]]}, '#5fb236', self.banco)
        H.editar(g, 'anotacao', 'rever', self.banco)
        N.salvar_faixas(1, [(1, 2, 40), (3, 5, 60)], self.banco)
        N.guardar_ficha(self.obra, {'editora': 'Editora Um'}, self.banco)
        N.aprovar_parafrase('["silva2020","41","x"]', banco=self.banco)

    def mudar_tudo(self, banco):
        return [(i['trecho'], i['anotacao'], i['impressa'], i['obra']['titulo']) for i in N.cesta(banco)], [
            (g['trecho'], g['anotacao'], g['cor'], g['caixas'], g['obra']['titulo'], g['impressa']) for g in H.listar(banco)]

    def test_so_copia_quando_ha_novidade_e_nunca_uma_biblioteca_vazia(self):
        self.assertIsNone(K.guardar(self.banco))
        self.encher()
        self.assertTrue(K.guardar(self.banco))
        self.assertIsNone(K.guardar(self.banco))
        N.editar_cesta(1, 'anotacao', 'outra', self.banco)
        self.assertTrue(K.guardar(self.banco))
        self.assertEqual(len(K.copias(self.banco)), 2)
        with N.conectar(self.banco) as c:
            c.executescript('DELETE FROM cesta; DELETE FROM grifos; DELETE FROM faixas; DELETE FROM lidas; UPDATE obras SET ficha=NULL;')
        self.assertIsNone(K.guardar(self.banco))
        self.assertEqual(len(K.copias(self.banco)), 2)

    def test_volta_para_a_mesma_biblioteca_sem_repetir_nem_apagar(self):
        self.encher()
        antes, copia = self.mudar_tudo(self.banco), K.abrir(K.guardar(self.banco))
        self.assertFalse(any(K.restaurar(copia, self.banco).values()))
        self.assertEqual(self.mudar_tudo(self.banco), antes)
        N.remover_cesta([1], self.banco)
        N.editar_cesta(2, 'anotacao', 'escrita depois', self.banco)
        N.salvar_faixas(1, [(1, 5, 7)], self.banco)
        N.guardar_ficha(self.obra | {'ficha': None}, {'editora': 'Editora Dois', 'local': 'Recife'}, self.banco)
        r = K.restaurar(copia, self.banco)
        self.assertEqual((r['cesta'], r['grifos'], r['paginas'], r['fichas']), (1, 0, 0, 0))
        self.assertEqual({i['trecho']: i['anotacao'] for i in N.cesta(self.banco)}, {'além da norma': 'escrita depois', 'A frequência permanece': 'nota de A frequência permanece'})
        self.assertEqual(N.faixas_da_obra(1, self.banco), [(1, 5, 7)])                 # what was corrected later is worth more
        self.assertEqual(N.listar_obras(self.banco)[0]['editora'], 'Editora Dois')

    def test_biblioteca_nova_recebe_tudo_antes_de_ler_os_pdfs(self):
        self.encher()
        P.salvar_sinonimos('sono, dormir')
        antes, copia = self.mudar_tudo(self.banco), K.abrir(K.guardar(self.banco))
        P.SINONIMOS.unlink()
        novo = self.pasta/'outra'/'library.sqlite3'
        N.iniciar(novo)
        # Another work arrived first and took the number the old one had.
        with N.conectar(novo) as c:
            c.execute("INSERT INTO obras(id,chave,titulo) VALUES(1,'ZZZ','Chegou antes')")
        r = K.restaurar(copia, novo)
        self.assertEqual(r, {'grifos': 1, 'cesta': 2, 'paginas': 1, 'fichas': 1, 'lidas': 1, 'temas': 0})
        cesta, grifos = self.mudar_tudo(novo)
        self.assertEqual((cesta, [g[:5] for g in grifos]), (antes[0], [g[:5] for g in antes[1]]))
        self.assertNotIn(1, [i['obra']['id'] for i in N.cesta(novo)])
        with N.conectar(novo) as c:                    # the work finds its number, and with it everything else, when it is read
            volta = c.execute("SELECT * FROM retiradas WHERE chave='AAA'").fetchone()
        self.assertEqual(json.loads(volta['ficha']), {'editora': 'Editora Um'})
        self.assertEqual(N.faixas_da_obra(volta['id'], novo), [(1, 2, 40), (3, 5, 60)])
        self.assertEqual({i['obra']['id'] for i in N.cesta(novo)}, {volta['id']})

    def test_temas_voltam_e_uma_copia_antiga_continua_boa(self):
        self.encher()
        ident = H.listar(self.banco)[0]['grifo']
        H.definir_temas(ident, ['método'], self.banco)
        with N.conectar(self.banco) as c:
            c.execute("INSERT INTO temas_zotero VALUES('Z9','[\"ética\"]')")
        copia = K.abrir(K.guardar(self.banco))
        self.assertEqual((copia['highlights'][0]['themes'], copia['zotero_themes']), (['método'], {'Z9': ['ética']}))
        H.definir_temas(ident, [], self.banco)
        K.restaurar(copia, self.banco)                 # the highlight is still there, but had lost its theme
        self.assertEqual(H.listar(self.banco)[0]['temas'], ['método'])
        H.definir_temas(ident, ['outro'], self.banco)
        K.restaurar(copia, self.banco)
        self.assertEqual(H.listar(self.banco)[0]['temas'], ['outro'])
        del copia['zotero_themes'], copia['highlights'][0]['themes']                                     # as version 1.4 wrote it
        antiga = K.abrir(K.gravar(self.pasta/'antiga.json', copia))
        novo = self.pasta/'outra'/'library.sqlite3'
        N.iniciar(novo)
        self.assertEqual((K.restaurar(antiga, novo)['grifos'], H.listar(novo)[0]['temas']), (1, []))

    def test_listas_de_texto_voltam_so_para_uma_biblioteca_vazia(self):
        self.encher()
        P.salvar_sinonimos('sono, dormir')
        copia = K.abrir(K.guardar(self.banco))
        P.salvar_sinonimos('outra, coisa')
        K.restaurar(copia, self.banco)
        self.assertEqual(P.SINONIMOS.read_text(encoding='utf-8'), 'outra, coisa\n')
        novo = self.pasta/'outra'/'library.sqlite3'
        N.iniciar(novo)
        K.restaurar(copia, novo)
        self.assertEqual(P.SINONIMOS.read_text(encoding='utf-8'), 'sono, dormir\n')

    def test_banco_danificado_e_separado_e_o_trabalho_volta(self):
        self.encher()
        antes = self.mudar_tudo(self.banco)
        K.guardar(self.banco)
        self.assertFalse(K.danificado(self.banco))
        (self.pasta/'backups/2099-01-01_00-00-00.json').write_text('{"format": 1', encoding='utf-8')          # the newest copy is broken: uses the one before
        incompleta = json.loads(K.copias(self.banco)[1].read_text(encoding='utf-8'))
        del incompleta['highlights'][0]['caixas']
        (self.pasta/'backups/2098-01-01_00-00-00.json').write_text(json.dumps(incompleta), encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'not a copy'):
            K.abrir(self.pasta/'backups/2098-01-01_00-00-00.json')
        self.banco.write_bytes(b'nada disso e um banco'*400)
        self.assertTrue(K.danificado(self.banco))
        r = K.recomecar(self.banco)
        self.assertEqual((r['cesta'], r['grifos']), (2, 1))
        self.assertEqual(self.mudar_tudo(self.banco)[0], antes[0])
        self.assertEqual(len(list(self.pasta.glob('teste-damaged-*.sqlite'))), 1)
        self.assertFalse(K.danificado(self.banco))

    def test_dano_no_meio_do_arquivo_e_achado_depois_do_primeiro_erro(self):
        for i in range(400):
            inserir(self.banco, f'página de teste número {i} '*30, pagina=i+2)
        with N.conectar(self.banco) as c:
            c.executemany('INSERT INTO reconhecidas VALUES(?,?,?,?)', [('BBB', n, 9, '[]') for n in range(1, 40)])
        with N.conectar(self.banco) as c:
            c.execute('PRAGMA wal_checkpoint(TRUNCATE)')
        dados = bytearray(self.banco.read_bytes())
        meio = len(dados)//2//4096*4096
        dados[meio:meio+8*4096] = b'\xff'*(8*4096)
        self.banco.write_bytes(dados)
        self.assertFalse(K.danificado(self.banco))                 # examining everything at each opening would be slow
        K.marcar_dano(self.banco)
        self.assertTrue(K.danificado(self.banco))
        K.recomecar(self.banco)
        self.assertFalse(K.danificado(self.banco))
        with N.conectar(self.banco) as c:                          # what was read from the scanned PDFs is saved from the damaged file
            self.assertEqual(c.execute('SELECT count(*) FROM reconhecidas').fetchone()[0], 39)

    def test_copias_antigas_ficam_uma_por_mes(self):
        p = K.pasta(self.banco)
        p.mkdir()
        nomes = [f'2025-{mes:02}-{dia:02}_10-00-00.json' for mes in range(1, 13) for dia in (5, 20)]+[f'2026-01-{dia:02}_10-00-00.json' for dia in range(1, 21)]
        for n in (*nomes, 'minhas anotações.json'):
            (p/n).touch()
        K.limpar(self.banco)
        ficam = [a.name for a in K.copias(self.banco)]
        self.assertEqual(ficam[:20], sorted(nomes[-20:], reverse=True))
        self.assertEqual(ficam[20:], [f'2025-{mes:02}-20_10-00-00.json' for mes in range(12, 0, -1)])
        self.assertTrue((p/'minhas anotações.json').exists())

    def test_arquivo_errado_ou_de_versao_mais_nova(self):
        a = self.pasta/'x.json'
        for texto in ('', '[]', '{"format": 1}', '{"title": "outro programa"}', '{"format": "x"}'):
            a.write_text(texto, encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'not a copy'):
                K.abrir(a)
        a.write_text('{"format": 99}', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'newer version'):
            K.abrir(a)


class NaJanela(CasoJanela):
    def test_fechar_guarda_e_a_janela_traz_de_volta(self):
        self.buscar()
        self.w.adicionar()
        self.w.close()
        copia, = K.copias(self.banco)
        self.assertEqual(K.quantos(K.abrir(copia))['cesta'], 1)
        w = self.w = self.abrir()
        N.remover_cesta([1], self.banco)
        w.carregar_cesta()
        d = U.DialogoCopias(w)
        self.assertIn('1 passage in the basket', d.lista.item(0).text())
        self.assertIn('Today', d.lista.item(0).text())
        self.assertFalse(d.bt_principal.isEnabled())
        d.lista.setCurrentRow(0)
        d.bt_principal.click()
        self.assertEqual(w.lista_cesta.count(), 1)
        self.assertIn('Brought back: 1 passage in the basket', w.recado.texto.text())

    def test_salvar_em_outro_lugar_e_usar_o_arquivo(self):
        self.buscar()
        self.w.adicionar()
        d = U.DialogoCopias(self.w)
        with patch.object(QFileDialog, 'getSaveFileName', return_value=(str(self.pasta/'copia'), '')):
            d.salvar()
        N.remover_cesta([1], self.banco)
        with patch.object(QFileDialog, 'getOpenFileName', return_value=(str(self.pasta/'copia.json'), '')):
            d.de_arquivo()
        self.assertEqual(len(N.cesta(self.banco)), 1)

    def test_biblioteca_perdida_oferece_a_volta_na_primeira_tela(self):
        self.buscar()
        self.w.adicionar()
        self.w.close()
        self.banco.unlink()
        w = self.w = self.abrir()
        botoes = [w.exemplos.itemAt(i).widget() for i in range(w.exemplos.count())]
        next(b for b in botoes if b.text() == 'Bring back my highlights and basket').click()
        self.assertEqual(w.lista_cesta.count(), 1)

    def test_erro_de_banco_danificado_explica_o_que_fazer(self):
        self.w.erro('database disk image is malformed')
        self.assertIn('open it again', self.avisos.pop())
        self.assertTrue(self.banco.with_name('check-library').exists())
        self.assertFalse(K.danificado(self.banco))                 # examined, and it was fine
        self.assertFalse(self.banco.with_name('check-library').exists())

    def test_menu_mostra_o_estado_e_abre_o_sobre(self):
        menu = self.w.bt_menu.menu()
        menu.aboutToShow.emit()
        self.assertTrue(self.w.bt_menu.coluna.isChecked())
        self.w.alternar_lateral()
        menu.aboutToShow.emit()
        self.assertFalse(self.w.bt_menu.coluna.isChecked())
        self.w.atualizando = True
        menu.aboutToShow.emit()
        self.assertFalse(self.w.bt_menu.atualiza.isEnabled())
        self.w.atualizando = False
        d = U.DialogoSobre(self.w)
        d.bt_principal.click()
        self.assertRegex(self.colado(), r'^Academic Research \d+\.\d+\.\d+\n')
        self.assertNotIn(str(Path.home()), self.colado())
        with patch.object(U, 'abrir_endereco') as abrir:
            next(a for a in menu.actions() if a.text() == 'Report a problem').trigger()
        abrir.assert_called_once()

    def test_data_da_copia(self):
        self.assertEqual(U.quando({'saved': datetime.now().isoformat(' ', 'seconds')})[:5], 'Today')
        self.assertIn('2020', U.quando({'saved': '2020-02-03 10:20:30'}))
        self.assertEqual(U.quando({}), 'unknown date')
        self.assertEqual(self.w.bt_menu.menu().actions()[0].isEnabled(), True)
        self.assertEqual(Qt.WidgetShortcut, self.w.bt_menu.menu().actions()[3].shortcutContext())
