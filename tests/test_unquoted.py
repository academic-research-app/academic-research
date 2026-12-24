"""Passages with the words of a PDF and no quotation marks."""
import tempfile
import unittest
from pathlib import Path

from academic_research import core as N
from academic_research import manuscript as M
from academic_research import unquoted as Q
from tests.support import CasoJanela, banco_teste, inserir

FONTE = 'O método experimental observa os fatos antes de qualquer teoria e só depois propõe uma lei geral que os explique.'
COPIA = 'o método experimental observa os fatos antes de qualquer teoria'


class Prosa(unittest.TestCase):
    def palavras(self, tex):
        return [' '.join(w for w, _, _ in p) for p in Q.prosa(tex)]

    def test_o_que_ja_esta_marcado_nao_e_do_autor(self):
        antes, depois = 'um dois três quatro cinco seis sete oito nove', 'dez onze doze treze quatorze quinze dezesseis dezessete'
        for citado in ("``palavras do outro autor''", '"palavras do outro autor"', '“palavras do outro autor”', '«palavras do outro autor»', '\\enquote{palavras do \\emph{outro} autor}',
                       '\\begin{quote}palavras do outro autor\\end{quote}', '\\epigraph{palavras do outro}{autor}', '\\begin{displayquote}palavras do\n\noutro autor\\end{displayquote}'):
            texto = self.palavras(f'{antes} {citado} {depois}')
            self.assertEqual(len(texto), 2, citado)
            self.assertNotIn('outro', ' '.join(texto), citado)

    def test_comandos_e_notas_nao_quebram_a_frase(self):
        for tex in ('um dois\\footcite[p.~3]{abc} três \\emph{quatro} cinco seis\\index{palavra solta} sete oito', 'um dois três\\footnote{Uma nota \\emph{com} várias palavras.} quatro cinco seis sete oito',
                    'um dois três quatro % comentário\ncinco seis\n sete oito'):
            m = M.apagar_comentarios(tex) if '%' in tex else tex
            self.assertEqual(self.palavras(m), ['um dois tres quatro cinco seis sete oito'], tex)

    def test_paragrafos_nao_se_juntam(self):
        self.assertEqual(self.palavras('um dois três quatro cinco\n\nseis sete oito nove dez'), [])

    def test_aspas_de_um_paragrafo_sem_par_nao_escondem_o_resto(self):
        self.assertEqual(len(self.palavras('Aqui sobra uma " solta.\n\num dois três quatro cinco seis sete oito')), 1)

    def test_o_lugar_e_o_do_arquivo(self):
        tex = '\\documentclass{book}\\title{Nada}\n\\begin{document}\nEle diz que '+COPIA+'.\n\\end{document}'
        p, = Q.prosa(tex)
        self.assertEqual(tex[p[3][1]:p[-1][2]], COPIA)


class Procura(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.pasta = Path(tmp.name)/'livro'
        self.pasta.mkdir()
        self.banco = banco_teste(tmp.name)
        inserir(self.banco, 'Outra coisa qualquer para encher a página do livro.', pagina=1)
        inserir(self.banco, FONTE, pagina=2)

    def procurar(self, tex, **mais):
        (self.pasta/'livro.tex').write_text(tex, encoding='utf-8')
        return Q.procurar(self.pasta, self.banco, **{'registros': [], **mais})

    def test_acha_o_trecho_e_diz_de_onde_vem(self):
        r = self.procurar('\\chapter{Um}\nTexto meu.\n\nEntão '+COPIA+', como se sabe.\n')
        i, = r['itens']
        self.assertEqual((i['texto'], i['iguais'], i['linha'], i['capitulo'], i['nivel'], i['passagem']['pdf_pag'], i['rotulo']), (COPIA, 10, 4, 'Um', 'atencao', 2, 'Not cited'))
        self.assertIn('does not cite any work', i['explica'])

    def test_com_aspas_nao_e_problema(self):
        self.assertEqual(self.procurar('Então "'+COPIA+'", como se sabe.')['itens'], [])

    def test_poucas_palavras_trocadas_nao_dividem_o_trecho(self):
        i, = self.procurar(FONTE.replace('qualquer teoria', 'nenhuma hipótese'))['itens']
        self.assertEqual(i['iguais'], 18)
        self.assertTrue(i['texto'].endswith('que os explique'))

    def test_frase_que_passa_de_uma_pagina_para_outra(self):
        inserir(self.banco, 'Assim terminava aquela longa conversa sobre ciência', pagina=3)
        inserir(self.banco, 'moderna, música antiga e outras curiosidades.', pagina=4)
        self.assertEqual(len(self.procurar('Era longa conversa sobre ciência moderna, música antiga e outras, creio.')['itens']), 1)

    def test_palavras_de_todo_livro_nao_contam(self):
        inserir(self.banco, 'E que não é o que se diz de quem não os tem, e assim por diante.', pagina=3)
        self.assertEqual(self.procurar('Sei que não é o que se diz de quem não a viu.')['itens'], [])

    def test_o_proprio_manuscrito_no_acervo_fica_de_fora(self):
        tex = ' '.join(f'palavra{i}' for i in range(400))
        inserir(self.banco, tex.replace('palavra', 'palavra '), pagina=5)
        r = self.procurar(tex.replace('palavra', 'palavra '))
        self.assertEqual((r['itens'], len(r['proprias'])), ([], 1))

    def test_parar_e_texto_vazio(self):
        self.assertIsNone(self.procurar(COPIA, parar=lambda: True))
        self.assertEqual(self.procurar('Pouco texto.')['itens'], [])


class NaJanela(CasoJanela):
    TEX = 'Eu digo que a frequência permanece além da norma outra linha para selecionar aqui\\footcite[p.~41]{silva2020}.\n'

    def setUp(self):
        super().setUp()
        self.tex = self.pasta/'livro.tex'
        self.tex.write_text(self.TEX, encoding='utf-8')
        self.w.reler_manuscrito()
        self.w.mostrar_aba(3)
        self.esperar()

    def test_procura_aceita_e_refaz_depois_da_correcao(self):
        w = self.w
        w.bt_sem_aspas.click()
        self.assertEqual((w.bt_livro.text(), w.quadro_livro.topLevelItemCount(), w.bt_livro.isEnabled()), ('Search', 0, True))
        self.assertIn('eight or more words', w.estado_livro.text())
        w.bt_livro.click()
        self.esperar()
        i, = w.no_quadro
        self.assertEqual((i['rotulo'], i['chave'], i['pagina'], w.bt_sem_aspas.text(), w.bt_livro.text()), ('No quotes', 'silva2020', '41', 'No quotes (1)', 'Search again'))
        w.quadro_livro.setCurrentItem(w.quadro_livro.topLevelItem(0))
        self.esperar()
        self.assertEqual((w.leitor.obra['id'], w.leitor.pagina), (1, 1))
        self.assertIn('these words are not yours', w.detalhe_livro.toPlainText())
        w.copiar_achado('curta')
        self.assertIn('\\footcite[p.~41]{silva2020}', self.colado())
        w.bt_aprovar.click()
        self.assertEqual((w.no_quadro[0]['rotulo'], w.bt_relatorio.isHidden()), ('Accepted', True))
        self.assertIn('1 accepted by you', w.estado_livro.text())
        w.quadro_livro.setCurrentItem(w.quadro_livro.topLevelItem(0))
        w.bt_aprovar.click()
        self.assertEqual(w.no_quadro[0]['rotulo'], 'No quotes')
        self.tex.write_text('Eu digo que ``a frequência permanece além da norma outra linha para selecionar aqui\'\'\\footcite[p.~41]{silva2020}.\n', encoding='utf-8')
        w.reler_manuscrito()
        self.esperar()
        self.assertEqual((w.no_quadro, w.bt_sem_aspas.text()), ([], 'No quotes'))
        self.assertIn('No passage with the words', w.estado_livro.text())

    def test_as_outras_listas_continuam_iguais(self):
        w = self.w
        w.bt_sem_aspas.click()
        w.bt_livro.click()
        self.esperar()
        w.bt_parafrases.click()
        self.assertEqual([i['rotulo'] for i in w.no_quadro], ['To check'])
        self.assertIn('paraphrase', w.bt_livro.text())
