"""PDFs without Zotero: folders and files chosen by the user. Works and people are invented."""
import shutil
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import QMimeData, QPointF, Qt, QUrl
from PySide6.QtGui import QDropEvent
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from academic_research import core as N
from academic_research import folders as G
from academic_research import indexer as A
from academic_research import settings as S
from tests.support import CasoJanela, criar_pdf
from tests.test_interface import ComDialogo

ZOTERO_VAZIO = '''CREATE TABLE items(itemID INTEGER, key TEXT, itemTypeID INTEGER);
    CREATE TABLE itemAttachments(itemID INTEGER, parentItemID INTEGER, contentType TEXT, path TEXT);
    CREATE TABLE deletedItems(itemID INTEGER);
    CREATE TABLE itemTypes(itemTypeID INTEGER, typeName TEXT);
    CREATE TABLE itemData(itemID INTEGER, fieldID INTEGER, valueID INTEGER);
    CREATE TABLE fields(fieldID INTEGER, fieldName TEXT);
    CREATE TABLE itemDataValues(valueID INTEGER, value TEXT);
    CREATE TABLE itemCreators(itemID INTEGER, creatorID INTEGER, creatorTypeID INTEGER, orderIndex INTEGER);
    CREATE TABLE creators(creatorID INTEGER, lastName TEXT, firstName TEXT);
    CREATE TABLE creatorTypes(creatorTypeID INTEGER, creatorType TEXT);
    CREATE TABLE collections(collectionID INTEGER, collectionName TEXT);
    CREATE TABLE collectionItems(collectionID INTEGER, itemID INTEGER);
    INSERT INTO itemTypes VALUES(1,'book'),(2,'attachment');
    INSERT INTO fields VALUES(1,'title');
'''


def pagina(texto):
    return (((100, texto),),)


class Pastas(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.raiz = Path(tmp.name)
        self.artigos = self.raiz/'Artigos'
        (self.artigos/'Sono').mkdir(parents=True)
        (self.artigos/'.oculta').mkdir()
        self.banco = self.raiz/'acervo.sqlite'
        self.zotero = self.raiz/'zotero.sqlite'
        criar_pdf(self.artigos/'Ana Lima - Marés do estuário.pdf', pagina('Medidas de maré no estuário.'))
        criar_pdf(self.artigos/'Sono'/'O sono das aves.PDF', pagina('Andorinhas dormem em voo.'))
        criar_pdf(self.artigos/'.oculta'/'Rascunho.pdf', pagina('Nunca deve aparecer.'))
        (self.artigos/'notas.txt').write_text('não é PDF')
        for troca in (patch.dict(S.values, use_zotero='', folders=str(self.artigos), files=''), patch.object(S, 'FILE', self.raiz/'settings.json'),
                      patch.object(A, 'ZOTERO', self.zotero), patch.object(A.O, 'EXCLUIDAS', self.raiz/'excluidas.txt')):
            troca.start()
            self.addCleanup(troca.stop)

    def rodar(self):
        r = A.atualizar(banco=self.banco)
        self.assertEqual(r['erros'], [])
        return r

    def obras(self):
        return {Path(o['arquivo']).name: o for o in N.listar_obras(self.banco)}

    def test_le_pasta_e_subpastas_sem_zotero_e_sem_mexer_nos_arquivos(self):
        antes = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in self.artigos.rglob('*') if p.is_file()}
        self.assertTrue(A.pastas_mudaram(self.banco) if self.banco.exists() else True)
        self.assertEqual(self.rodar()['novas'], 2)
        obras = self.obras()
        mares = obras['Ana Lima - Marés do estuário.pdf']
        self.assertEqual((mares['titulo'], mares['autor'], mares['bibkey']), ('Marés do estuário', 'Lima, Ana', 'limamares'))
        self.assertEqual(obras['O sono das aves.PDF']['titulo'], 'O sono das aves')
        self.assertEqual(N.buscar('andorinhas', banco=self.banco)['total'], 1)
        with N.conectar(self.banco) as c:
            self.assertEqual({tuple(r) for r in c.execute('SELECT o.titulo,c.nome FROM colecoes c JOIN obras o ON o.id=c.obra_id')},
                             {('Marés do estuário', 'Artigos'), ('O sono das aves', 'Artigos'), ('O sono das aves', 'Sono')})
        self.assertFalse(A.pastas_mudaram(self.banco))
        self.assertEqual(self.rodar(), {'novas': 0, 'mantidas': 2, 'erros': [], 'ausentes': []})
        self.assertEqual({p: (p.read_bytes(), p.stat().st_mtime_ns) for p in self.artigos.rglob('*') if p.is_file()}, antes)

    def test_arquivo_novo_mudado_e_apagado(self):
        self.rodar()
        criar_pdf(self.artigos/'Rios.pdf', pagina('Rios e cheias.'))
        self.assertTrue(A.pastas_mudaram(self.banco))
        self.assertEqual(self.rodar()['novas'], 1)
        oid = self.obras()['Rios.pdf']['id']
        criar_pdf(self.artigos/'Rios.pdf', pagina('Agora fala de geleiras, com mais palavras.'))
        self.rodar()
        self.assertEqual((N.buscar('geleiras', banco=self.banco)['total'], N.buscar('cheias', banco=self.banco)['total'], self.obras()['Rios.pdf']['id']), (1, 0, oid))
        (self.artigos/'Rios.pdf').unlink()
        self.assertTrue(A.pastas_mudaram(self.banco))
        self.rodar()
        self.assertEqual(len(self.obras()), 2)

    def test_mover_ou_renomear_conserva_cesta_numeracao_e_dados(self):
        self.rodar()
        obra = self.obras()['O sono das aves.PDF']
        N.adicionar(N.buscar('andorinhas', banco=self.banco)['passagens'][0], self.banco)
        N.salvar_faixas(obra['id'], [(1, 1, 40)], self.banco)
        N.guardar_ficha(obra, {'autor': 'Melo, Bia', 'titulo': 'O sono', 'subtitulo': 'aves em voo'}, self.banco)
        (self.artigos/'Sono'/'O sono das aves.PDF').rename(self.artigos/'melo2020.pdf')
        self.assertEqual(self.rodar()['novas'], 0)
        nova = self.obras()['melo2020.pdf']
        self.assertEqual((nova['id'], nova['chave'], nova['autor'], nova['titulo']), (obra['id'], obra['chave'], 'Melo, Bia', 'O sono: aves em voo'))
        # Taking the folder away and bringing it back does not lose them either.
        with patch.dict(S.values, folders='', use_zotero='no'):
            self.rodar()
            self.assertEqual(self.obras(), {})
            self.assertEqual(len(N.cesta(self.banco)), 1)
        criar_pdf(self.artigos/'Rios.pdf', pagina('Rios e cheias.'))
        self.rodar()
        self.assertEqual({k: self.obras()['melo2020.pdf'][k] for k in ('id', 'autor', 'titulo')}, {k: nova[k] for k in ('id', 'autor', 'titulo')})
        self.assertEqual(N.buscar('andorinhas', banco=self.banco)['passagens'][0]['impressa'], '41')

    def test_copias_do_mesmo_pdf_entram_uma_vez(self):
        shutil.copy(self.artigos/'Sono'/'O sono das aves.PDF', self.artigos/'copia.pdf')
        solto = self.raiz/'solto.pdf'
        shutil.copy(self.artigos/'Sono'/'O sono das aves.PDF', solto)
        with patch.dict(S.values, files=str(solto)):
            self.assertEqual(self.rodar()['novas'], 2)
            self.assertEqual(self.rodar()['novas'], 0)

    def test_outro_documento_no_lugar_do_antigo_nao_esconde_o_que_foi_movido(self):
        self.rodar()
        aves = self.artigos/'Sono'/'O sono das aves.PDF'
        aves.rename(self.artigos/'aves antigas.pdf')
        criar_pdf(aves, pagina('Texto inteiramente diferente sobre morcegos.'))
        self.rodar()
        self.assertEqual(len(self.obras()), 3)
        self.assertEqual((N.buscar('andorinhas', banco=self.banco)['total'], N.buscar('morcegos', banco=self.banco)['total']), (1, 1))

    def test_pasta_fora_do_ar_nao_apaga_o_acervo(self):
        self.rodar()
        fora = self.raiz/'desligado'
        self.artigos.rename(fora)
        r = self.rodar()
        self.assertEqual((len(self.obras()), len(r['ausentes'])), (2, 1))
        self.assertEqual(N.buscar('andorinhas', banco=self.banco)['total'], 1)
        self.artigos.mkdir()                             # the mount point of a disk that is off: the folder exists, but is empty
        self.rodar()
        self.assertEqual(len(self.obras()), 2)
        self.artigos.rmdir()
        fora.rename(self.artigos)
        self.assertEqual(self.rodar()['novas'], 0)

    def test_pdf_estragado_e_avisado_sem_parar_os_outros(self):
        (self.artigos/'ruim.pdf').write_bytes(b'nada')
        r = A.atualizar(banco=self.banco)
        self.assertEqual((r['novas'], len(r['erros'])), (2, 1))
        self.assertIn('ruim.pdf', r['erros'][0])

    def test_deixar_fora_e_trazer_de_volta(self):
        self.rodar()
        obra = self.obras()['O sono das aves.PDF']
        A.retirar_da_pesquisa(obra, self.banco)
        self.rodar()
        self.assertNotIn('O sono das aves.PDF', self.obras())
        A.O.readmitir(A.O.chaves_excluidas())
        self.rodar()
        self.assertEqual(self.obras()['O sono das aves.PDF']['id'], obra['id'])

    def test_juntar_nao_repete_o_que_ja_esta_dentro(self):
        solto = self.raiz/'solto.pdf'
        criar_pdf(solto, pagina('x'))
        sono = self.artigos/'Sono'
        self.assertEqual(G.juntar([sono, solto, sono/'O sono das aves.PDF', self.artigos/'notas.txt'], [], []), ([sono], [solto]))
        self.assertEqual(G.juntar([self.artigos], [sono], [solto, self.artigos/'a.pdf']), ([self.artigos], [solto]))
        self.assertEqual(G.juntar([sono], [self.artigos], []), ([self.artigos], []))

    def test_com_zotero_o_mesmo_pdf_nao_entra_duas_vezes(self):
        guardado = self.raiz/'storage.pdf'
        shutil.copy(self.artigos/'Sono'/'O sono das aves.PDF', guardado)
        with closing(sqlite3.connect(self.zotero)) as c, c:
            c.executescript(ZOTERO_VAZIO)
            c.execute("INSERT INTO items VALUES(1,'ZOT1',1),(2,'ANEXO',2)")
            c.execute("INSERT INTO itemAttachments VALUES(2,1,'application/pdf',?)", (str(guardado),))
            c.execute("INSERT INTO itemDataValues VALUES(1,'O sono das aves (Zotero)')")
            c.execute('INSERT INTO itemData VALUES(1,1,1)')
        self.assertFalse(A.usa_zotero(self.raiz/'novo.sqlite') if N.iniciar(self.raiz/'novo.sqlite') else False)
        self.rodar()                                     # folders were chosen and Zotero was not: it is left alone
        self.assertEqual(len(self.obras()), 2)
        self.assertEqual(A.conferir_fontes(self.banco), {'zotero': '', 'pastas': False, 'ausentes': []})
        with patch.dict(S.values, use_zotero='yes'):
            self.assertEqual(A.conferir_fontes(self.banco)['zotero'], 'nunca')
            self.rodar()
            self.assertEqual(sorted(o['titulo'] for o in N.listar_obras(self.banco)), ['Marés do estuário', 'O sono das aves (Zotero)'])
            self.assertEqual(A.conferir_fontes(self.banco)['zotero'], 'igual')
            self.zotero.rename(self.raiz/'fora.sqlite')  # Zotero out of reach: its works stay, and are still not repeated
            self.rodar()
            self.assertEqual((len(self.obras()), A.conferir_fontes(self.banco)['zotero']), (2, 'ausente'))
            (self.raiz/'fora.sqlite').rename(self.zotero)
        with patch.dict(S.values, use_zotero='no'):
            self.rodar()
            self.assertEqual(sorted(o['titulo'] for o in N.listar_obras(self.banco)), ['Marés do estuário', 'O sono das aves'])

    def test_sem_zotero_e_sem_pastas_explica(self):
        with patch.dict(S.values, folders=''), self.assertRaisesRegex(ValueError, 'Zotero database not found'):
            A.atualizar(banco=self.banco)


class Janela(ComDialogo):
    def setUp(self):
        super().setUp()
        self.nova = self.pasta/'Leituras'
        self.nova.mkdir()
        criar_pdf(self.nova/'Marés.pdf', pagina('Medidas de maré no estuário.'))
        for troca in (patch.dict(S.values, use_zotero='', folders='', files=''), patch.object(S, 'FILE', self.pasta/'settings.json')):
            troca.start()
            self.addCleanup(troca.stop)
        with N.conectar(self.banco) as c:                # the works of the test window did come from Zotero
            c.execute("INSERT INTO estado VALUES('zotero','antiga')")

    def soltar(self, *caminhos):
        dados = QMimeData()
        dados.setUrls([QUrl.fromLocalFile(str(c)) for c in caminhos])
        self.w.dropEvent(QDropEvent(QPointF(50, 50), Qt.CopyAction, dados, Qt.LeftButton, Qt.NoModifier))
        self.esperar()

    def titulos(self):
        return sorted(o['titulo'] for o in self.w.obras)

    def test_escolher_pasta_e_tirar_da_lista(self):
        def escolher(d):
            self.assertTrue(d.zotero.isChecked())        # already in use
            with patch.object(QFileDialog, 'getExistingDirectory', return_value=str(self.nova)):
                d.escolher_pasta()
                d.escolher_pasta()
            self.assertEqual(d.lista.count(), 1)
            d.bt_principal.click()
        self.dialogo(self.w.escolher_fontes, escolher)
        self.esperar()
        self.assertEqual(self.titulos(), ['A frequência', 'Marés', 'Outra obra'])         # the works of Zotero, now out of reach, stay
        self.assertIn('Leituras', [self.w.colecao.itemText(i) for i in range(self.w.colecao.count())])
        self.buscar('estuário')
        self.assertEqual(self.w.lista.count(), 1)

        def tirar(d):
            d.lista.item(0).setSelected(True)
            d.bt_tirar.click()
            with patch.object(QMessageBox, 'question', return_value=QMessageBox.Yes) as pergunta:
                d.bt_principal.click()
            self.assertIn('1 work will leave', pergunta.call_args.args[2])
        self.dialogo(self.w.escolher_fontes, tirar)
        self.esperar()
        self.assertEqual(self.titulos(), ['A frequência', 'Outra obra'])

    def test_arrastar_pdf_e_pasta_para_a_janela(self):
        solto = self.pasta/'Rios.pdf'
        criar_pdf(solto, pagina('Nascentes e cheias.'))
        self.soltar(solto, self.nova, self.pasta/'referencias.bib')
        self.assertEqual(self.titulos(), ['A frequência', 'Marés', 'Outra obra', 'Rios'])
        self.soltar(solto)
        self.assertIn('already in your library', self.w.recado.texto.text())
        with patch.object(QMessageBox, 'question', return_value=QMessageBox.Yes):
            self.w.retirar_obra(next(o for o in self.w.obras if o['titulo'] == 'Rios'))
        self.soltar(solto)                               # dragging it again brings it back
        self.assertIn('Rios', self.titulos())
        self.assertEqual(A.O.obras_excluidas(), {})

    def test_mudanca_na_pasta_e_avisada(self):
        self.soltar(self.nova)
        self.assertEqual(self.w.abas.tabText(4), 'Library')
        criar_pdf(self.nova/'Rios.pdf', pagina('Rios e cheias.'))
        self.w.assinatura_conferida = None
        self.w.verificar_fontes()
        self.esperar()
        self.assertEqual(self.w.abas.tabText(4), 'Library •')
        self.assertIn('folders have changed', self.w.estado_zotero.text())

    def test_corrigir_os_dados_sem_gravar_no_bib(self):
        self.soltar(self.nova)
        obra = next(o for o in self.w.obras if o['titulo'] == 'Marés')
        antes = self.bib.read_text()

        def completar(d):
            f = d.fichas[0]
            self.assertFalse(f.editor.isVisible() or f.chave.isVisible())
            self.assertEqual(f.origens['titulo'].text(), 'file name')
            f.campos['titulo'].setText('Marés do sul')
            f.campos['autor'].setText('Ana Lima')
            f.campos['ano'].setText('2021')
            d.bt_principal.click()
        self.dialogo(lambda: self.w.completar_obra(obra), completar)
        self.assertEqual(self.bib.read_text(), antes)
        nova = next(o for o in N.listar_obras(self.banco) if o['id'] == obra['id'])
        self.assertEqual((nova['titulo'], nova['autor'], nova['ano'], nova['bibkey']), ('Marés do sul', 'Lima, Ana', '2021', 'lima2021mares'))
        self.assertIn('Marés do sul', self.titulos())
        self.w.atualizar()
        self.esperar()
        self.assertIn('Marés do sul', self.titulos())


class PrimeiraVez(CasoJanela):
    def test_boas_vindas_oferecem_pastas(self):
        with N.conectar(self.banco) as c:
            for obra in (1, 2):
                A.apagar_obra(c, obra)
        self.w.carregar_acervo()
        botoes = [self.w.exemplos.itemAt(i).widget().text() for i in range(self.w.exemplos.count())]
        self.assertEqual(botoes, ['Choose folders or PDFs…', 'Load my Zotero library', 'Preferences'])       # no Zotero on this computer


if __name__ == '__main__':
    unittest.main()
