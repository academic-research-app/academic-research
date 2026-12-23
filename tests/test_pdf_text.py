"""Text, boxes and marks of the page, and the engine that reads the PDF in a separate process."""
import os
import signal
import tempfile
import unittest
from array import array
from pathlib import Path
from unittest.mock import patch

from tests.support import criar_pdf
from PySide6.QtWidgets import QApplication
from academic_research import indexer as A
from academic_research import words as P
from academic_research import pdf_text as PDF
from academic_research import tex as T
from academic_research.pdf_engine import Motor


def medidas(linhas, larg=.01, alt=.02):
    """Synthetic page: [(x, y, text)] or, for superscript, [(x, y, text, {index: (height, rise)})]."""
    texto, m = [], array('f')
    for x, y, t, *especiais in linhas:
        esp = especiais[0] if especiais else {}
        for i, _ in enumerate(t):
            a, sobe = esp.get(i, (alt, 0))
            m.extend((x+i*larg, y+alt-sobe-a, x+(i+1)*larg, y+alt-sobe))
        m.extend((x+len(t)*larg, y, x+len(t)*larg, y))
        texto.append(t)
    return '\n'.join(texto), m


class Texto(unittest.TestCase):
    def test_colunas_blocos_e_palavra_partida(self):
        t = PDF.montar_texto(*medidas([(.1, .1, 'Uma frequ-'), (.1, .125, 'ência continua.'),
                                       (.6, .1, 'Outra coluna'), (.6, .125, 'com palavras.')]))
        self.assertEqual(t.texto, 'Uma frequ-\nência continua.\n\nOutra coluna\ncom palavras.')
        self.assertEqual(t.selecionado(0, 999), 'Uma frequência continua. Outra coluna com palavras.')
        self.assertEqual(PDF.TextoPagina('guarda-chuva  azul\ncom  espaços').selecionado(0, 99), 'guarda-chuva azul com espaços')

    def test_chamada_de_nota_sobrescrita_sai_mas_expoente_e_numero_ficam(self):
        nota = (.012, .008)
        t = PDF.montar_texto(*medidas([(.1, .3, 'Fim da vida.16 Depois', {12: nota, 13: nota}), (.1, .325, 'de 10 m2 em 1857 (52) fim', {7: nota, 18: nota, 19: nota})]))
        self.assertEqual(t.selecionado(0, 999), 'Fim da vida. Depois de 10 m2 em 1857 fim')
        self.assertEqual(t.bruto_selecionado(4, 12), 'da vida.')

    def test_numero_e_cabecalho_da_margem_nao_entram(self):
        t = PDF.montar_texto(*medidas([(.1, .03, 'O RELATÓRIO'), (.1, .3, 'Texto do autor em 1940.'), (.1, .95, '84')]))
        self.assertEqual(t.bruto_selecionado(0, 999, ('O Relatório',)).strip(), 'Texto do autor em 1940.')

    def test_texto_sem_folha_perde_so_a_chamada(self):
        self.assertEqual(T.sem_chamadas('a vida orgânica.16 19'), 'a vida orgânica.')
        self.assertEqual(T.sem_chamadas('em Smith1 e na “vida”.2 Assim'), 'em Smith e na “vida”. Assim')
        for igual in ('Mateus, 5:3. Em 1857.', 'art.5 do cap. 12', 'item 14 e p. 20'):
            self.assertEqual(T.sem_chamadas(igual), igual)


class Marcacao(unittest.TestCase):
    def pagina(self, *linhas):
        return PDF.montar_texto(*medidas([(.1, .1+.03*i, l) for i, l in enumerate(linhas)]))

    def test_expressao_marca_so_a_ocorrencia_inteira(self):
        p = self.pagina('vida a norma vida após a norma vida após outra norma')
        self.assertEqual(list(PDF.palavras_marcadas(p, {tuple(P.radicais('vida após a norma'))})), [3, 4, 5, 6])

    def test_palavra_partida_marca_as_duas_caixas(self):
        p = self.pagina('A frequ-', 'ência permanece além')
        self.assertEqual(list(PDF.palavras_marcadas(p, {(P.radical('frequência'),)})), [1, 2])
        self.assertEqual(list(PDF.palavras_marcadas(p, {(P.radical('frequ'),)})), [])

    def test_acha_trecho_mesmo_com_diferenca_e_cortado(self):
        p = self.pagina('Antes disso nada havia.', 'A frequência permanece além da norma', 'e segue adiante')
        achado = PDF.palavras_do_trecho(p, tuple(P.radicais('frequência permanece além da norma e segue outro caminho')))
        self.assertEqual(p.palavras[achado[0]].texto, 'frequência')
        self.assertIn('segue', [p.palavras[i].texto for i in achado])
        self.assertFalse(PDF.palavras_do_trecho(p, tuple(P.radicais('nada parecido com esta frase longa'))))


class LeituraDoPDF(unittest.TestCase):
    def test_colunas_misturadas_usam_a_ordem_do_pdf(self):
        esquerda = ['we now introduce sever-', 'al methods of causal infer-', 'ence that are underuti-', 'lized in the present re-', 'search on this question']
        direita = ['needs and prior litera-', 'ture as opposed to be-', 'ing constrained by partic-', 'ular designs of the labo-', 'ratory in every country']
        misturada = '\n'.join(l for par in zip(esquerda, direita) for l in par)
        certa = '\n'.join(esquerda+direita)
        primeira = 'Several inference underutilized research literature being particular laboratory.'
        with patch.object(A, '_ler_pdf', side_effect=lambda arquivo, *o: [primeira, certa if o else misturada]):
            self.assertEqual(A.textos_das_paginas('x.pdf'), [primeira, certa])
        with patch.object(A, '_ler_pdf', return_value=[primeira, certa]) as ler:
            A.textos_das_paginas('x.pdf')
            self.assertEqual(ler.call_count, 1)

    def test_numero_com_o_total_de_paginas(self):
        for modelo in ('{} / 19', 'Page {} of 19', '{} de 19'):
            brutos = [f'JOURNAL\nA running title of the article\nText of page number {"x"*i}.\nJOURNAL | January 26, 2023\n'+modelo.format(i) for i in range(1, 20)]
            paginas, confianca = A.numero_impresso(brutos)
            self.assertEqual(([paginas[1], paginas[19]], confianca), ([1, 19], 1.))
            self.assertEqual(A.sem_cabecalhos(brutos, paginas)[4], 'Text of page number xxxxx.')

    def test_nota_em_paginas_seguidas_nao_vira_numeracao(self):
        paginas = [f'O Método\ntexto da página\n- {i} -' for i in range(1, 41)]
        for i, nota in ((20, 7), (21, 8), (22, 9), (23, 10)):
            paginas[i-1] = f'O Método\ntexto\n({nota})\n{nota}\n- {i} -'
        numeros, confianca = A.numero_impresso(paginas)
        self.assertEqual([numeros[i] for i in range(18, 26)], list(range(18, 26)))
        self.assertGreater(confianca, .9)

    def test_numero_da_licao_nao_vence_o_da_folha(self):
        paginas = [f'{i} – FONTE VIVA\n{i-9 if i > 9 else ""}\ntexto corrido' for i in range(1, 60)]
        self.assertEqual(A.numero_impresso(paginas)[0][30], 30)

    def test_troca_de_numeracao_longa_e_respeitada(self):
        paginas = [f'texto\n{i}' for i in range(1, 31)]+[f'texto\n{i}' for i in range(1, 31)]
        numeros, _ = A.numero_impresso(paginas)
        self.assertEqual((numeros[25], numeros[45]), (25, 15))

    def test_numeros_espacados_e_livro_sem_numero(self):
        self.assertEqual(A.numero_impresso([f'texto\n{" ".join(str(i))}' for i in range(100, 130)])[0][5], 104)
        self.assertEqual(A.numero_impresso(['só texto']*20), ({i: None for i in range(1, 21)}, 0.))

    def test_cabecalho_corrido_sai_e_titulo_e_dialogo_ficam(self):
        paginas = ['ANÁLISE DE DADOS\nAna Silva']+[f'ANÁLISE DE DADOS\ntexto único número {"abcdefghij"[i]}\nPergunta: fala {"klmnopqrst"[i]}\n{i+2}' for i in range(10)]
        limpas = A.sem_cabecalhos(paginas, {i+1: i+1 for i in range(11)})
        self.assertIn('ANÁLISE DE DADOS', limpas[0])
        self.assertEqual(limpas[4], 'texto único número d\nPergunta: fala n')


class ComMotor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.tmp = tempfile.TemporaryDirectory()
        cls.pdf = Path(cls.tmp.name)/'á livro.pdf'
        criar_pdf(cls.pdf, (((100, 'A frequência permanece.'),), ((100, 'Segunda página.'),)))
        cls.motor = Motor(1)

    @classmethod
    def tearDownClass(cls):
        cls.motor.fechar()
        cls.tmp.cleanup()

    def test_paginas_texto_e_imagem(self):
        tamanhos = self.motor.abrir(str(self.pdf))
        self.assertEqual(len(tamanhos), 2)
        t = PDF.montar_texto(*self.motor.texto(str(self.pdf), 1))
        self.assertEqual(t.texto.strip(), 'A frequência permanece.')
        x0, y0, x1, y1 = t.palavras[1].caixa
        self.assertTrue(0 < x0 < x1 < 1 and 0 < y0 < y1 < .2)
        larg, alt, passo, dados = self.motor.imagem(str(self.pdf), 1, 300)
        self.assertEqual((larg, len(dados)), (300, passo*alt))
        self.assertEqual(self.motor.sumario(str(self.pdf)), [])

    def test_arquivo_ausente_ou_estragado_explica_e_segue_funcionando(self):
        ruim = Path(self.tmp.name)/'ruim.pdf'
        ruim.write_text('isto não é um PDF')
        for arq in (ruim, ruim.with_name('nao-existe.pdf')):
            with self.assertRaises(ValueError) as e:
                self.motor.abrir(str(arq))
            self.assertNotIn('Traceback', str(e.exception))
        self.assertEqual(len(self.motor.abrir(str(self.pdf))), 2)

    def test_recupera_quando_o_processo_cai(self):
        self.motor.abrir(str(self.pdf))
        for p in list(self.motor.vivos):
            os.kill(getattr(p, 'pid', None) or p.processo.pid, signal.SIGKILL)
        self.assertEqual(len(self.motor.abrir(str(self.pdf))), 2)

    def test_recupera_mesmo_sem_perceber_a_queda_a_tempo(self):
        self.motor.abrir(str(self.pdf))
        for p in list(self.motor.vivos):
            p.kill()
            p.wait()
            p.poll = lambda: None              # the crash only shows when writing
        self.assertEqual(len(self.motor.abrir(str(self.pdf))), 2)


class LetraSolta(unittest.TestCase):
    def test_junta_so_quando_o_livro_prova(self):
        t = ['Os E studos falam. Estudos bons e Estudos maus.', 'A hepatite B não passa. E sempre foi assim, sempre.', 'M arta. Marta veio, Marta disse. A lma.']
        self.assertEqual(A.juntar_letras_soltas(t), ['Os Estudos falam. Estudos bons e Estudos maus.', t[1], 'Marta. Marta veio, Marta disse. A lma.'])
