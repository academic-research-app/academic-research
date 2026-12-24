"""Paraphrases beside the cited page, and the printed page numbers that the document does not show on every page."""
import unittest
from pathlib import Path

from PySide6.QtCore import QUrl

from academic_research import checking as L
from academic_research import core as N
from academic_research import manuscript as M
from academic_research import page_numbers as Q
from academic_research.app import ACERVO, CONFERIR
from tests.support import BIB_TESTE, CasoJanela, inserir

TEX = r'''\documentclass{book}\begin{document}
\chapter{Um}
Outra frase qualquer do parágrafo. Segundo a autora, a frequência permanece acima daquilo que a norma prevê.\footcite[p.~41]{silva2020}
Depois ela volta ao assunto, numa segunda página de teste, para falar da frequência.\footcite[p.~41]{silva2020}

``A frequência permanece além da norma.''\footcite[p.~41]{silva2020}

Uma afirmação que cita a obra inteira sobre a frequência.\footcite{silva2020}

Outra que aponta uma página fora do documento sobre a norma.\footcite[p.~900]{silva2020}
\end{document}'''


class NoTex(unittest.TestCase):
    def frases(self, tex):
        return [c['texto'] for c in M.citacoes_do_tex(tex, True)]

    def test_frase_que_a_nota_sustenta(self):
        self.assertEqual(self.frases(r'Primeira frase longa. Segunda frase aqui. Terceira frase aqui.\footcite[p.~3]{a}'), ['Segunda frase aqui. Terceira frase aqui.'])
        self.assertEqual(self.frases('Do parágrafo anterior.\n\nSó esta frase conta aqui.\\footcite[3]{a}'), ['Só esta frase conta aqui.'])
        # The previous note supports what came before it; two notes together support the same sentence.
        self.assertEqual(self.frases(r'Uma ideia com as minhas palavras.\footcite[1]{a} Outra ideia também com as minhas palavras.\footcite[2]{b}'),
                         ['Uma ideia com as minhas palavras.', 'Outra ideia também com as minhas palavras.'])
        self.assertEqual(self.frases(r'Uma ideia com as minhas palavras.\footcite[1]{a}\footcite[2]{b}'), ['Uma ideia com as minhas palavras.']*2)
        self.assertEqual(self.frases(r'\section{Título comprido de uma seção} Curta.\footcite[1]{a}'), [])

    def test_aspas_ficam_nas_citacoes_diretas_e_original_na_nota_separa(self):
        self.assertEqual(self.frases(r'Ela diz: ``um trecho literal bem claro da obra''.\footcite[1]{a}'), [])
        c, = M.citacoes_do_tex(r'Uma ideia traduzida com as minhas palavras.\footcite[p.~7. Texto original: \enquote{the very words of the work here}]{a}', True)
        self.assertEqual((c['paginas'], c['original'].strip('“”')[:14]), (('7', '7'), 'the very words'))


class NaJanela(CasoJanela):
    def setUp(self):
        super().setUp()
        (self.pasta/'livro.tex').write_text(TEX, encoding='utf-8')
        self.w.reler_manuscrito()
        self.w.mostrar_aba(CONFERIR)
        self.esperar()

    def linhas(self):
        q = self.w.quadro_livro
        return [q.topLevelItem(i).text(0) for i in range(q.topLevelItemCount())]

    def test_compara_abre_e_so_o_autor_aprova(self):
        w = self.w
        self.assertEqual((w.bt_diretas.text(), w.bt_parafrases.text()), ('Direct quotations (1)', 'Paraphrases (4)'))
        w.bt_parafrases.click()
        self.assertEqual((self.linhas(), w.bt_livro.text()), (['To check']*4, 'Compare 4 paraphrases'))
        w.bt_livro.click()
        self.esperar()
        self.assertEqual(sorted(self.linhas()), ['No page', 'Page fits', 'Page fits', 'Page not located'])
        n = next(i for i, x in enumerate(w.no_quadro) if x['texto'].startswith('Outra frase'))
        w.quadro_livro.setCurrentItem(w.quadro_livro.topLevelItem(n))
        self.esperar()
        html = w.detalhe_livro.toHtml()
        self.assertIn('background-color', html)
        self.assertIn('p. 41', w.detalhe_livro.toPlainText())
        self.assertEqual((w.leitor.obra['id'], w.leitor.pagina), (1, 1))
        w.detalhe_livro.anchorClicked.emit(QUrl('outra:0'))
        self.esperar()
        self.assertEqual(w.leitor.pagina, 2)
        w.bt_aprovar.click()
        self.assertEqual(self.linhas().count('Read by you'), 1)
        self.assertIn('1 read by you', w.estado_livro.text())
        w = self.abrir()                                             # kept, until the sentence changes
        w.reler_manuscrito()
        self.esperar(w)
        w.mudar_tipo('parafrases')
        self.assertEqual(sorted(i['rotulo'] for i in w.no_quadro), ['Read by you', 'To check', 'To check', 'To check'])
        (self.pasta/'livro.tex').write_text(TEX.replace('acima daquilo', 'além daquilo'), encoding='utf-8')
        w.reler_manuscrito()
        self.esperar(w)
        self.assertNotIn('Read by you', [i['rotulo'] for i in w.no_quadro])

    def test_nunca_diz_que_esta_errado(self):
        itens = M.ler(self.pasta)['parafrases']
        r = L.conferir_citacoes(itens, self.banco)
        self.assertLessEqual({x['rotulo'] for x in r.values()}, {'Page fits', 'Look again', 'Page not located', 'No page', 'No PDF', 'Other language'})
        fora = next(x for x in r.values() if x['rotulo'] == 'Page not located')
        self.assertTrue(fora['outras'])
        self.assertNotIn('passagem', fora)


class PeloSumario(unittest.TestCase):
    NOMES = ['A origem das coisas', 'O caminho do meio', 'Uma resposta difícil', 'O fim da jornada', 'Notas finais do autor']

    def livro(self, desloca=6, titulos=None):
        paginas = [10, 30, 50, 70, 90]
        t = {p: f'Texto corrido da página {p}, sem número nenhum.' for p in range(1, 101)}
        t[3] = 'Sumário '+' '.join(f'{i} – {n} ........ {p}' for i, (n, p) in enumerate(zip(self.NOMES, paginas), 1))
        for n, p in zip(titulos or self.NOMES, paginas):
            t[p+desloca] = n.upper()+'\n'+t[p+desloca]
        return t

    def test_acha_a_diferenca(self):
        self.assertEqual(Q.pelo_sumario(self.livro(), 100), 6)
        self.assertEqual(Q.pelo_sumario(self.livro(0), 100), 0)

    def test_na_duvida_nao_numera(self):
        self.assertIsNone(Q.pelo_sumario(self.livro(titulos=['Outro', 'Título', 'Que', 'Não', 'Existe']), 100))
        torto = self.livro()
        torto[36], torto[40] = torto[40], torto[36]                  # one chapter away from its place is not enough to deny…
        self.assertIsNone(Q.pelo_sumario({**torto, 56: 'x', 57: self.NOMES[2]}, 100))       # …two are
        self.assertIsNone(Q.pelo_sumario({1: 'texto 1 2 3', 2: 'outro'}, 2))

    def test_contagem_no_rodape(self):
        self.assertEqual(Q.pelo_rodape({p: f'Texto da página\n{p}/24' for p in range(1, 25)}, 24), 0)
        self.assertIsNone(Q.pelo_rodape({p: f'Texto da página\n{p}' for p in range(1, 25)}, 24))


class SemNumero(CasoJanela):
    def setUp(self):
        super().setUp()
        inserir(self.banco, 'Texto da outra obra.', obra=2)
        with N.conectar(self.banco) as c:
            c.execute('UPDATE obras SET confianca_pag=0')
        self.w.carregar_acervo()

    def test_uma_por_uma_no_acervo(self):
        w = self.w
        w.mostrar_aba(ACERVO)
        self.assertEqual(w.bt_sem_numero.text(), 'Without page numbers (2)')
        self.assertFalse(w.bt_numerar.isVisible())
        w.bt_sem_numero.click()
        w.bt_numerar.click()
        self.esperar()
        p = w.painel
        self.assertTrue(p.janela_correcao.isVisible())
        self.assertEqual((w.leitor.obra['id'], p.pagina_correcao), (1, 2))
        p.numero_impresso.setValue(12)
        p.bt_tudo.click()
        self.assertEqual([N.impressa_da_pagina(w.leitor.obra, i, self.banco) for i in (1, 2)], ['11', '12'])
        self.assertEqual((w.recado.acao.text(), w.resumo_acervo.text()), ('Next work (1 left)', '1 of 2 works'))
        w.recado.acao.click()
        self.esperar()
        self.assertEqual(w.leitor.obra['id'], 2)
        p.bt_pdf.click()
        self.assertEqual(N.impressa_da_pagina(w.leitor.obra, 2, self.banco), '2')
        self.assertFalse(w.bt_sem_numero.isVisible() or w.recado.acao.isVisible())
        self.assertEqual(w.acervo.topLevelItemCount(), 2)
        self.assertEqual(w.resumo_acervo.text(), '2 works')

    def test_paginas_antes_da_primeira_ficam_sem_numero(self):
        obra = self.w.obras[0]
        N.numerar_tudo(obra['id'], 2, 1, self.banco)
        self.assertEqual([N.impressa_da_pagina(obra, i, self.banco) for i in (1, 2)], ['', '1'])
        with self.assertRaises(ValueError):
            N.numerar_tudo(obra['id'], 9, 1, self.banco)

    def test_citacao_sem_pagina_pergunta_e_refaz(self):
        w = self.w
        self.buscar()
        w.adicionar_o_que_estiver()
        w.bt_copiar.click()
        self.assertIn('p.~?]', self.colado())
        self.assertEqual(w.recado.acao.text(), 'Say the number…')
        w.recado.acao.click()
        self.esperar()
        self.assertTrue(w.painel.janela_correcao.isVisible())
        w.painel.numero_impresso.setValue(41)
        w.painel.bt_tudo.click()
        self.assertEqual(w.recado.acao.text(), 'Copy the citation again')
        w.recado.acao.click()
        self.assertIn('p.~41]', self.colado())
        self.assertEqual(N.cesta(self.banco)[0]['impressa'], '41')   # the passage that was already in the basket too


if __name__ == '__main__':
    unittest.main()
