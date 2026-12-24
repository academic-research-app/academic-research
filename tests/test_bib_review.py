"""What the review of the .bib file says, and what it leaves alone."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from academic_research import bib_review as B
from academic_research import dialogs as D
from tests.support import CasoJanela

BOM = '@book{bom, author = {Silva, Ana}, title = {Um livro}, publisher = {Editora}, address = {Recife}, year = {2020}}\n'


class Revisao(unittest.TestCase):
    def revisar(self, texto, citadas=None, obras=()):
        with tempfile.TemporaryDirectory() as d:
            bib = Path(d)/'r.bib'
            bib.write_text(texto, encoding='utf-8')
            self.r = B.revisar([bib], citadas, obras)
        return [(i['rotulo'], i['chave']) for i in self.r['itens']]

    def explica(self, texto, **mais):
        self.revisar(texto, **mais)
        return ' '.join(i['explica'] for i in self.r['itens'])

    def test_entrada_completa_nao_tem_aviso(self):
        self.assertEqual(self.revisar(BOM), [])
        self.assertEqual(B.resumo(self.r), '1 entry in the file: nothing to correct.')

    def test_o_que_falta_em_cada_tipo(self):
        self.assertEqual(self.explica('@book{a, author = {Silva, Ana}, title = {Um}}'), 'Missing: publisher, place, year.')
        self.assertEqual(self.explica('@article{a, author = {Silva, Ana}, title = {Um}, year = 2020}'), 'Missing: journal.')
        self.assertEqual(self.explica('@book{a, title = {Revista de 1864}, author = {Silva, Ana}, publisher = {E}, address = {R}}'),
                         'Missing: year. The title has 1864, which may not be the year of the edition.')
        for certo in ('@online{a, title = {Um}, url = {https://example.org}, urldate = {2026-01-01}}', '@book{a, author = {Silva, Ana}, title = {Um}, publisher = {E}, url = {https://example.org}, year = 1999}',
                      '@thesis{a, author = {Silva, Ana}, title = {Um}, institution = {U}, date = {2020-05}}', '@inbook{a, title = {Um}, crossref = {bom}}', '@novotipo{a, title = {Um}}'):
            self.assertEqual(self.revisar(certo), [], certo)

    def test_diz_o_que_o_acervo_sabe(self):
        obra = {'id': 1, 'chave': 'AAA', 'titulo': 'Um livro', 'autor': 'Ana Silva', 'ano': '2020', 'editora': 'Editora', 'local': 'Recife', 'arquivo': 'x.pdf'}
        self.assertIn('In your library: place = Recife.', self.explica(BOM.replace(' address = {Recife},', ''), obras=[obra]))

    def test_erros_de_escrita(self):
        for campo, parte in (('author = {Silva, Ana; Souza, Rui}', 'separated by'), ('year = {20l9}', 'not a number'), ('isbn = {978-85-359-0277-5}', 'wrong digit'), ('doi = {https://doi.org/10.1/x}', 'only the number'),
                             ('note = {A & B}', 'backslash')):
            texto = BOM.replace('year = {2020}', campo) if campo.startswith('year') else BOM.replace('author = {Silva, Ana}', campo) if campo.startswith('author') else BOM[:-2]+', '+campo+'}\n'
            self.assertIn(parte, self.explica(texto), campo)
        for campo in ('author = {{Silva, Souza; Dias}}', 'year = {[s.~d.]}', 'year = {[1999?]}', 'date = {1999/2001}', 'isbn = {978-85-359-0277-8}', 'note = {A \\& B}', 'url = {https://example.org/?a&b}'):
            self.assertEqual(self.revisar(BOM.replace('author = {Silva, Ana}', campo) if campo.startswith('author') else BOM.replace('year = {2020}', campo) if campo[:4] in ('year', 'date') else BOM[:-2]+', '+campo+'}'), [], campo)

    def test_repetidas(self):
        self.assertEqual(self.revisar(BOM+BOM), [('Repeated key', 'bom')])
        self.assertEqual(self.revisar(BOM+BOM.replace('{bom', '{outro')), [('Repeated work', 'outro')])
        self.assertEqual(self.revisar(BOM+BOM.replace('{bom', '{outro').replace('2020', '1999')), [])       # another edition

    def test_o_que_o_texto_cita(self):
        self.assertEqual(self.revisar(BOM.replace('{bom', '{silva2020'), {'silva2002', 'silva2020'}), [('Not in .bib', 'silva2002')])
        self.assertIn('Did you mean silva2020?', self.r['itens'][0]['explica'])
        self.assertEqual(self.revisar(BOM, set()), [('Never cited', 'bom')])
        self.assertEqual(self.revisar(BOM, {'*'}), [])
        self.assertEqual(self.revisar(BOM[:-2]+', ids = {velho, antigo}}', {'antigo'}), [])
        self.assertEqual(self.revisar('@book{a, title = {Um}}', set()), [('Never cited', 'a')])              # what is not printed does not have to be complete

    def test_linha_e_comentario(self):
        self.revisar('% @book{x, title = {Nada}}\n\n'+BOM.replace('{bom', '{a').replace(' year = {2020}', '')+BOM)
        self.assertEqual([(i['chave'], i['linha']) for i in self.r['itens']], [('a', 3)])

    def test_relatorio(self):
        self.revisar('@book{a_b, title = {Um}, author = {Silva, Ana}}', {'a_b'})
        self.assertIn('## To complete or look at\n\n- [ ] **Incomplete** · `a_b` · r.bib, line 1 · Silva, Um: Missing: publisher, place, year.', B.relatorio(self.r))


class NaJanela(CasoJanela):
    def test_abre_no_editor_e_refaz_na_volta(self):
        self.bib.write_text(BOM+'@book{falta, author = {Souza, Rui}, title = {Dois}}\n', encoding='utf-8')
        (self.pasta/'livro.tex').write_text('Um\\cite{bom} e dois\\cite{falta}.', encoding='utf-8')
        self.w.reler_manuscrito()
        self.esperar()
        d = D.DialogoRevisaoBib(self.w)
        self.addCleanup(d.deleteLater)
        self.assertEqual((d.resumo.text(), d.lista.topLevelItemCount()), ('2 entries in the file: 1 warning.', 1))
        self.assertIn('falta · referencias.bib, line 2', d.detalhe.text())
        with patch('academic_research.dialogs.V.abrir') as abrir:
            d.editar()
        abrir.assert_called_once_with(str(self.bib), 2)
        antes = self.bib.read_text(encoding='utf-8')
        self.bib.write_text(BOM+'@book{falta, author = {Souza, Rui}, title = {Dois}, publisher = {E}, address = {R}, year = 2001}\n', encoding='utf-8')
        d.preencher()
        self.assertEqual((d.lista.topLevelItemCount(), d.bt_principal.isEnabled(), d.bt_salvar.isEnabled()), (0, False, False))
        self.assertNotEqual(antes, self.bib.read_text(encoding='utf-8'))

    def test_sem_bib_nao_abre(self):
        self.bib.unlink()
        with patch.object(D.DialogoRevisaoBib, 'exec') as abriu:
            self.w.revisar_bib()
        abriu.assert_not_called()
