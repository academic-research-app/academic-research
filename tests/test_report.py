"""The report of the check: what goes in each part, and nothing broken by the signs of the text."""
import unittest
from datetime import date
from unittest.mock import patch

from PySide6.QtWidgets import QFileDialog

from academic_research import dialogs as D
from academic_research import report as Y
from tests.support import CasoJanela


def item(nivel, rotulo, chave='silva2020', **mais):
    return {'nivel': nivel, 'rotulo': rotulo, 'chave': chave, 'texto': 'Uma *frase* com sinais_', 'arquivo': 'cap_1.tex', 'linha': 7, 'pagina': '13', 'explica': 'Porque sim.', **mais}


class Texto(unittest.TestCase):
    REGISTROS = [('outra', {'author': 'Bloch, Ernst and Souza, Ana', 'title': 'O {P}rincípio', 'translator': 'Um, A and Dois, B', 'publisher': 'Editora', 'year': '2005'})]

    def test_partes(self):
        t = Y.gerar([item('certo', 'Matches'), item('atencao', 'Text differs', achado='Outra frase'), item('sem', 'No PDF', 'outra', sem_pdf=True),
                     item('sem', 'No PDF', 'outra', sem_pdf=True), item('sem', 'Translated')], self.REGISTROS, 'Meu livro', 'Direct quotations', date(2026, 1, 2))
        self.assertTrue(t.startswith('# Check of the citations: Meu livro\n\n2026-01-02 · Direct quotations · 5 citations\n\n- 1 matches\n- 1 needs attention\n'
                                     '- 2 without the PDF of the work\n- 1 could not be checked\n'))
        self.assertIn('- [ ] **Text differs** · cap\\_1.tex, line 7 · `silva2020` · p. 13\n    - Porque sim.\n    - In your text: “Uma \\*frase\\* com sinais\\_”\n    - In the document: “Outra frase”\n', t)
        self.assertIn('- [ ] Bloch, Ernst / Souza, Ana, *O Princípio*, Um, A / Dois, B, Editora, 2005 (`outra`, 2 citations)', t)
        self.assertIn('(Translated)', t)
        self.assertNotIn('(Matches)', t)

    def test_texto_igual_nao_se_repete(self):
        t = Y.gerar([item('atencao', 'Different page', achado='uma frase com sinais')], [])
        self.assertNotIn('In the document', t)

    def test_sem_dados_no_bib_e_pagina_que_nao_e_numero(self):
        t = Y.gerar([item('sem', 'No PDF', 'sumida', sem_pdf=True), item('atencao', 'No page', pagina=''), item('novo', 'To check', pagina='§ 139')], [])
        self.assertIn('- [ ] `sumida` (`sumida`, 1 citation)', t)
        self.assertIn('· § 139', t)
        self.assertIn('line 7 · `silva2020`\n', t)


class NaJanela(CasoJanela):
    def test_da_conferencia_ao_arquivo(self):
        (self.pasta/'cap.tex').write_text('Disse "a frequência permanece além da norma"\\footcite[p.~41]{silva2020}.\n\n'
                                          'E "uma obra que não está no acervo"\\footcite[p.~2]{ausente}.\n', encoding='utf-8')
        self.w.reler_manuscrito()
        self.esperar()
        self.w.mostrar_aba(3)
        self.assertTrue(self.w.bt_relatorio.isHidden())
        self.w.conferir_livro()
        self.esperar()
        self.assertFalse(self.w.bt_relatorio.isHidden())
        vistos = []
        with patch.object(D.DialogoRelatorio, 'exec', lambda d: vistos.append(d)):
            self.w.bt_relatorio.click()
        d, = vistos
        self.assertIn('1 matches', d.texto)
        self.assertIn('`ausente`', d.texto)
        self.assertIn('Direct quotations · 2 citations', d.texto)
        d.bt_copiar.click()
        self.assertEqual(self.colado(), d.texto)
        with patch.object(QFileDialog, 'getSaveFileName', return_value=(str(self.pasta/'r.md'), '')):
            d.salvar()
        self.assertEqual((self.pasta/'r.md').read_text(encoding='utf-8'), d.texto)
