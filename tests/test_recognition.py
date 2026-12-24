"""Text of scanned PDFs: reading the table of Tesseract, search, selection, stopping and continuing."""
import json
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPdfWriter
from PySide6.QtWidgets import QApplication, QMessageBox

from academic_research import core as N
from academic_research import indexer as A
from academic_research import recognition as R
from tests.support import CasoJanela, criar_pdf

CABECALHO = 'level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n'


def tabela(linhas, largura=1000, altura=2000):
    """linhas: [(block, line, x, y, word, certainty)]"""
    t = CABECALHO+f'1\t1\t0\t0\t0\t0\t0\t0\t{largura}\t{altura}\t-1\t\n'
    for bloco, linha, x, y, palavra, certeza in linhas:
        t += f'5\t1\t{bloco}\t1\t{linha}\t1\t{x}\t{y}\t100\t40\t{certeza}\t{palavra}\n'
    return t


class Tabela(unittest.TestCase):
    def test_palavras_linhas_e_blocos(self):
        t = R.montar(R.ler_linhas(tabela([(1, 1, 100, 200, 'A', 96), (1, 1, 220, 200, 'frequ-', 95.5), (1, 2, 100, 260, 'ência "volta', 90), (2, 1, 100, 600, 'Outro', 90)])))
        self.assertEqual(t.texto, 'A frequ-\nência "volta\n\nOutro')
        self.assertEqual(t.palavras[1].caixa, (.22, .1, .32, .12))
        for p in t.palavras:
            self.assertEqual(t.texto[p.inicio:p.fim], p.texto)
        self.assertEqual([p.linha for p in t.palavras], [0, 0, 1, 2])
        self.assertEqual([p.bloco for p in t.palavras], [0, 0, 0, 1])

    def test_manchas_e_pagina_em_branco(self):
        self.assertEqual(R.ler_linhas(tabela([(1, 1, 5, 5, '|', 40), (1, 1, 50, 5, '~~', 20), (1, 2, 5, 90, 'x', 12), (1, 3, 5, 95, ' ', 95)])), [])
        self.assertEqual(R.montar([]).texto, '')

    def test_programa_ausente(self):
        with patch.object(R.shutil, 'which', return_value=None):
            self.assertEqual(R.instalados(), ())
            with self.assertRaisesRegex(ValueError, 'not found'):
                R.reconhecer([])

    def test_idioma_da_obra(self):
        portugues = 'o que não se pode dizer da vida é que ela seja uma coisa sem sentido para os que a vivem com os outros '*4
        with patch.object(R, 'ler_pagina', return_value=[['1', [[0, 0, 1, 1, p] for p in portugues.split()]]]) as ler:
            self.assertEqual(R.escolher_idiomas('x', 90, ('por', 'eng')), ('por',))
            self.assertEqual(R.escolher_idiomas('x', 90, ('eng', 'fra')), ('eng', 'fra'))          # Portuguese is not installed: tries all
            self.assertEqual(ler.call_args.args[1], 45)
            ler.reset_mock()
            self.assertEqual(R.escolher_idiomas('x', 90, ('eng',)), ('eng',))
            ler.assert_not_called()


@unittest.skipUnless({'eng'} <= set(R.instalados()), 'Tesseract is not installed')
class DeVerdade(unittest.TestCase):
    def test_le_a_imagem_de_uma_pagina(self):
        QApplication.instance() or QApplication([])
        with TemporaryDirectory() as pasta:
            imagem = QImage(1240, 1754, QImage.Format_RGB32)
            imagem.fill(QColor('white'))
            p = QPainter(imagem)
            p.setFont(QFont('DejaVu Serif', 30))
            p.drawText(150, 300, 'Memory improves during sleep')
            p.end()
            pdf = QPdfWriter(str(Path(pasta)/'imagem.pdf'))
            p = QPainter(pdf)
            p.drawImage(QRectF(0, 0, pdf.width(), pdf.height()), imagem)
            p.end()
            t = R.montar(R.ler_pagina(Path(pasta)/'imagem.pdf', 1, ('eng',)))
            self.assertEqual(t.texto, 'Memory improves during sleep')
            self.assertLess(t.palavras[0].caixa[1], .25)
            self.assertLess(t.palavras[0].caixa[2], t.palavras[-1].caixa[0])


class NaJanela(CasoJanela):
    TEXTOS = {1: 'A frequência digitalizada permanece na imagem.', 2: 'Outra página com a frequência antiga.', 3: ''}

    def setUp(self):
        super().setUp()
        self.w.close()
        self.imagem = self.pasta/'digitalizado.pdf'
        criar_pdf(self.imagem, ((), (), ()))
        with N.conectar(self.banco) as c:
            c.execute('UPDATE obras SET arquivo=?,n_paginas=3,tamanho=? WHERE id=2', (str(self.imagem), self.imagem.stat().st_size))
        self.w = self.abrir()
        self.esperar()
        for alvo, valor in (('instalados', lambda: ('por',)), ('ler_pagina', self.ler)):
            troca = patch.object(R, alvo, side_effect=valor)
            setattr(self, alvo, troca.start())
            self.addCleanup(troca.stop)
        troca = patch.object(QMessageBox, 'question', return_value=QMessageBox.Ok)
        self.pergunta = troca.start()
        self.addCleanup(troca.stop)

    def ler(self, arquivo, numero, idiomas):
        return [['1.1', [[.1+.1*i, .1, .18+.1*i, .12, p] for i, p in enumerate(self.TEXTOS[numero].split())]]] if self.TEXTOS[numero] else []

    def obra(self):
        return next(o for o in N.listar_obras(self.banco) if o['id'] == 2)

    def test_da_imagem_para_a_busca_a_marcacao_e_a_selecao(self):
        self.assertFalse(self.w.bt_reconhecer.isHidden())
        self.assertIn('1 scanned PDF', self.w.bt_reconhecer.text())
        self.w.bt_reconhecer.click()
        self.assertIn('3 pages', self.pergunta.call_args.args[2])
        self.assertEqual(self.w.bt_reconhecer.text(), 'Stop the recognition')
        self.assertFalse(self.w.bt_atualiza.isEnabled())
        self.w.atualizar()
        self.assertFalse(self.w.atualizando)
        self.esperar()
        self.assertIn('recognized in 1 work', self.w.recado.texto.text())
        self.assertTrue(self.w.bt_reconhecer.isHidden())
        self.assertEqual(N.obras_so_imagem(self.banco), set())
        r = N.buscar('digitalizada', banco=self.banco)
        self.assertEqual([(p['obra']['id'], p['pdf_pag']) for p in r['passagens']], [(2, 1)])
        self.w.pesquisar('digitalizada')
        self.esperar()
        leitor = self.w.leitor
        self.assertEqual([leitor.texto_da_pagina(1).palavras[i].texto for i in leitor._indices_busca(1)], ['digitalizada'])
        leitor.selecionar((1, 2), (1, 25))
        self.assertEqual(self.w.texto_selecionado(), 'frequência digitalizada')
        with patch.object(self.w, 'situacao', return_value={'existe': True, 'incerta': False}):
            aviso, *_ = self.w.aviso_da_nota({'chave': 'x', 'existe': True}, {'obra': self.obra(), 'impressa': '3'}, 'Copied')
        self.assertIn('came from an image', aviso)

    def test_parar_e_continuar_de_onde_estava(self):
        parar, lidas = [], []
        def ler(arquivo, numero, idiomas):
            lidas.append(numero)
            parar.append(1)
            return self.ler(arquivo, numero, idiomas)
        with patch.object(R, '_juntas', return_value=1), patch.object(R, 'ler_pagina', side_effect=ler):
            r = R.reconhecer([self.obra()], banco=self.banco, cancelado=lambda: bool(parar))
            self.assertTrue(r['cancelada'])
            self.assertEqual(lidas, [1])
            self.assertEqual(N.buscar('digitalizada', banco=self.banco)['total'], 1)            # what was read is already useful
            self.assertEqual(R.pendentes(self.banco), {2})
            self.assertEqual(R.faltam(self.obra(), self.banco), [2, 3])
            r = R.reconhecer([self.obra()], banco=self.banco)
        self.assertEqual((r['obras'], lidas), (1, [1, 2, 3]))
        self.assertEqual(R.pendentes(self.banco), set())

    def test_botao_para_no_meio(self):
        def devagar(*a):
            time.sleep(.1)
            return self.ler(*a)
        with patch.object(R, '_juntas', return_value=1), patch.object(R, 'ler_pagina', side_effect=devagar):
            self.w.bt_reconhecer.click()
            self.w.bt_reconhecer.click()
            self.esperar()
        self.assertIn('Stopped', self.w.recado.texto.text())
        self.assertFalse(self.w.reconhecendo)
        self.assertTrue(self.w.bt_reconhecer.isEnabled())
        self.assertEqual(R.pendentes(self.banco), {2})

    def test_pagina_que_falha_nao_impede_as_outras(self):
        def ler(arquivo, numero, idiomas):
            if numero == 1:
                raise ValueError('damaged')
            return self.ler(arquivo, numero, idiomas)
        with patch.object(R, 'ler_pagina', side_effect=ler):
            r = R.reconhecer([self.obra()], banco=self.banco)
        self.assertIn('1 page could not be read', r['erros'][0])
        self.assertEqual(N.buscar('antiga', banco=self.banco)['total'], 1)
        self.assertEqual(R.pendentes(self.banco), set())                  # there is no use in asking for it forever

    def test_disco_cheio_nao_deixa_paginas_em_branco_para_sempre(self):
        cheio = []
        def ler(arquivo, numero, idiomas):
            if cheio or numero > 1:
                cheio.append(1)
                raise ValueError('no space left')
            return self.ler(arquivo, numero, idiomas)
        with patch.object(R, '_juntas', return_value=1), patch.object(R, 'ler_pagina', side_effect=ler):
            r = R.reconhecer([self.obra()], banco=self.banco)
        self.assertIn('2 pages could not be read', r['erros'][0])
        self.assertEqual(R.faltam(self.obra(), self.banco), [2, 3])
        self.assertEqual(R.reconhecer([self.obra()], banco=self.banco)['erros'], [])               # with space again, continues
        self.assertEqual(N.buscar('antiga', banco=self.banco)['total'], 1)

    def test_falha_passageira_e_lida_na_segunda_vez(self):
        vistas = []
        def ler(arquivo, numero, idiomas):
            vistas.append(numero)
            if numero == 2 and vistas.count(2) == 1:
                raise OSError('busy')
            return self.ler(arquivo, numero, idiomas)
        with patch.object(R, '_juntas', return_value=1), patch.object(R, 'ler_pagina', side_effect=ler):
            self.assertEqual(R.reconhecer([self.obra()], banco=self.banco)['erros'], [])
        self.assertEqual(N.buscar('antiga', banco=self.banco)['total'], 1)

    def test_avisa_do_idioma_que_falta_e_le_de_novo(self):
        with patch.object(R.P, 'detectar_idioma', return_value='french'):
            r = R.reconhecer([self.obra()], banco=self.banco)
        self.assertIn('tesseract-ocr-fra', r['erros'][0])
        self.assertEqual((R.faltam(self.obra(), self.banco), R.faltam(self.obra(), self.banco, True)), ([], [1, 2, 3]))
        def melhor(arquivo, numero, idiomas):
            if numero == 2:
                raise ValueError('now it fails')
            return self.ler(arquivo, 1, idiomas)
        with patch.object(R, 'ler_pagina', side_effect=melhor), patch.object(R.P, 'detectar_idioma', return_value='portuguese'):
            R.reconhecer([self.obra()], banco=self.banco, de_novo=True)
        self.assertEqual([p['pdf_pag'] for p in N.buscar('digitalizada', banco=self.banco)['passagens']], [1, 3])
        self.assertEqual(N.buscar('antiga', banco=self.banco)['total'], 1)                         # the page that failed keeps its earlier reading

    def test_ler_o_acervo_de_novo_mantem_e_trocar_o_pdf_descarta(self):
        R.reconhecer([self.obra()], banco=self.banco)
        tamanho = self.imagem.stat().st_size
        with N.conectar(self.banco) as c:
            _, _, linhas, _ = A.extrair(self.imagem, R.textos(c, 'BBB', tamanho))
            self.assertEqual([l[0] for l in linhas], [1, 2])
            self.assertEqual(R.textos(c, 'BBB', tamanho+1), {})
        self.assertIsNone(R.pagina({**self.obra(), 'tamanho': tamanho+1}, 1, self.banco))
        self.assertIn('digitalizada', R.pagina({'chave': 'BBB'}, 1, self.banco).texto)           # the works stored in the basket may not have the size

    def test_texto_do_proprio_pdf_vale_mais(self):
        with N.conectar(self.banco) as c:
            c.execute('UPDATE obras SET tamanho=? WHERE id=1', (self.pdf.stat().st_size,))
            c.execute("INSERT INTO reconhecidas VALUES('AAA',1,?,?)", (self.pdf.stat().st_size, json.dumps([['1', [[0, 0, 1, 1, 'errado']]]])))
            _, _, linhas, _ = A.extrair(self.pdf, R.textos(c, 'AAA', self.pdf.stat().st_size))
        self.assertIn('permanece', linhas[0][2])
        self.w.abrir_no_leitor(next(o for o in N.listar_obras(self.banco) if o['id'] == 1))
        self.esperar()
        self.assertIn('permanece', self.w.leitor.texto_da_pagina(1).texto)

    def test_sem_o_programa_ensina_a_instalar(self):
        self.instalados.side_effect = lambda: ()
        with patch.object(QMessageBox, 'information') as aviso:
            self.w.bt_reconhecer.click()
        self.assertIn('sudo apt install tesseract-ocr', aviso.call_args.args[2])
        self.assertEqual(self.colado(), R.COMANDO)
        self.assertFalse(self.w.reconhecendo)

    def test_aviso_de_mudanca_nas_fontes_volta_depois(self):
        self.w.mostrar_fontes('changed', True)
        with patch.object(self.w, 'verificar_fontes') as conferir:
            self.w.bt_reconhecer.click()
            self.esperar()
            conferir.assert_called_once()
        self.w.reconhecendo = True
        with patch.object(self.w, 'executar') as executar:
            self.w.assinatura_conferida = None
            self.w.verificar_fontes()
            executar.assert_not_called()
        self.w.reconhecendo = False
