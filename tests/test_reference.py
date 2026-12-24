"""Reference data read from the PDF, and the dialog that completes them. Works and people are invented."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtWidgets import QApplication

from academic_research import core as N
from academic_research import export as E
from academic_research import front_matter as F
from academic_research import reference as K
from academic_research import settings as S
from tests.support import BIB_TESTE, banco_teste, criar_pdf
from tests.test_interface import ComDialogo

FICHA = '''Dados Internacionais de Catalogação na Publicação (CIP)

L85p   Lopes, Marina, 1946-
          Depois do rio: ensaio sobre as margens / Marina Lopes;
       Tradução de João Carlos Prado. — 3. ed. — Rio de Janeiro: Casa Azul,
       2011.
          320 p.; 21 cm. (Coleção Margens, v. 4)
          1. Rios. I. Título.
                                                       CDD 551.48'''
AMERICANA = '''First published 2019 by Harbour Press
All rights reserved.
Library of Congress Cataloging-in-Publication Data
Names: Whitfield, Laura, 1970- author. | Okoro, Ben, editor.
Title: Quiet tides : a history of estuaries / Laura Whitfield.
Description: Second edition. | New York : Harbour Press, 2019. | Includes index.
Identifiers: LCCN 2018000000 | ISBN 9780306406157 (hardcover)
Subjects: LCSH: Estuaries.'''


def valores(paginas):
    return {k: v for k, (v, _) in F.ler_livro(paginas).items()}


class LeituraDoPdf(unittest.TestCase):
    def test_ficha_catalografica(self):
        r = F.ler_livro({4: FICHA})
        self.assertEqual({k: v for k, (v, _) in r.items()}, {
            'titulo': 'Depois do rio', 'autor': 'Lopes, Marina', 'subtitulo': 'ensaio sobre as margens', 'tradutor': 'Prado, João Carlos', 'edicao': '3',
            'local': 'Rio de Janeiro', 'editora': 'Casa Azul', 'ano': '2011', 'serie': 'Coleção Margens', 'volume': '4'})
        self.assertEqual({p for _, p in r.values()}, {4})

    def test_registro_da_library_of_congress(self):
        self.assertEqual(valores({4: AMERICANA}), {
            'titulo': 'Quiet tides', 'subtitulo': 'a history of estuaries', 'autor': 'Whitfield, Laura', 'organizador': 'Okoro, Ben', 'edicao': '2',
            'local': 'New York', 'editora': 'Harbour Press', 'ano': '2019', 'isbn': '9780306406157'})

    def test_folha_de_rosto_em_ingles_e_portugues(self):
        self.assertEqual(valores({2: 'QUIET TIDES\nTranslated from the Dutch by Laura Whitfield\nEdited by Ben Okoro and Ana Lima\nSecond edition\nHarbour Press\nLondon'}),
                         {'tradutor': 'Whitfield, Laura', 'organizador': 'Okoro, Ben; Lima, Ana', 'edicao': '2', 'editora': 'Harbour Press', 'local': 'London'})
        self.assertEqual(valores({2: 'DEPOIS DO RIO\nTRADUÇÃO DE\nJOÃO CARLOS PRADO\nOrganização: Bia Melo\n4ª edição\nEDITORA DAS ÁGUAS\nRECIFE – PE'}),
                         {'tradutor': 'Prado, João Carlos', 'organizador': 'Melo, Bia', 'edicao': '4', 'editora': 'Editora das Águas', 'local': 'Recife'})

    def test_na_duvida_fica_vazio(self):
        casos = ({2: 'Tradução de: Après le fleuve'},                                  # original title, not translator
                 {3: 'Translated from the French'},
                 {7: '\n'.join(['Uma linha comprida de leitura que ocupa a largura toda da página do livro aberto']*30+['Itens 27 e 28. 13ª edição da obra.'])},
                 {4: 'CDD 133.9\n19.ed.'},                                             # edition of the classification table
                 {5: 'ISBN 00-0000-000-0'}, {})
        for paginas in casos:
            self.assertEqual(valores(paginas), {}, paginas)

    def test_copyright_antigo_nao_e_ano_da_edicao(self):
        self.assertNotIn('ano', valores({4: '76ª edição\nCopyright 1944 by\nEDITORA DAS ÁGUAS'}))
        self.assertEqual(valores({4: '1ª edição\nCopyright 2004 by\nEDITORA DAS ÁGUAS'})['ano'], '2004')
        self.assertEqual(valores({4: 'Copyright © 1994, 2011 by Laura Whitfield\nAll rights reserved\nISBN 9780306406157'})['ano'], '2011')

    def test_catalogo_da_editora_nao_vale_como_creditos(self):
        catalogo = '\n'.join(f'Livro {i} — 2ª edição\nISBN 978-85-359-0277-{i}\nEditora das Águas\nCopyright 2001' for i in range(9))
        self.assertEqual(valores({9: catalogo}), {})

    def test_nomes(self):
        for entrada, saida in (('Evandro Nogueira Prado', 'Prado, Evandro Nogueira'), ('Ana Lima Filho', 'Lima Filho, Ana'), ('Víctor Sala y Farré', 'Sala y Farré, Víctor'),
                               ('Prado, Evandro', 'Prado, Evandro'), ('World Health Organization of Rivers', 'World Health Organization of Rivers'), ('Tadeu', 'Tadeu'),
                               ('Ana Lima; Bia Melo', 'Lima, Ana; Melo, Bia'), ('Ludwig van der Berg', 'van der Berg, Ludwig')):
            self.assertEqual(K.nomes_digitados(entrada), saida)
        self.assertEqual(K.nomes_digitados('Rio Claro', ['Rio Claro']), 'Rio Claro')
        self.assertEqual(F.nomes_das_propriedades('Lima, Ana; Melo, Bia'), ['Lima, Ana', 'Melo, Bia'])
        self.assertEqual(F.nomes_das_propriedades('Win7 x32'), [])

    def test_autores_do_artigo(self):
        titulo = 'Sleep and tides in coastal birds'
        folha = 'Research article\n'+titulo+'\n{}\n1 University of the Coast'
        for linha in ('Ana Lima1,2*, Bia Melo2 and Laura Whitfield1', 'Ana Lima 1†, Bia Melo 2†, Laura Whitfield 1*', 'Ana Lima a,*, Bia Melo b, Laura Whitfield a',
                      'Ana Lima, PhD, Bia Melo, MD, Laura Whitfield, PhD', 'Ana Lima1, Bia Melo2,\nLaura Whitfield3', 'Ana Lima · Bia Melo · Laura Whitfield', 'Ana Lima ID1*, Bia Melo2, Laura Whitfield ID'):
            self.assertEqual(F._autores_sob_o_titulo(folha.format(linha), titulo), ['Lima, Ana', 'Melo, Bia', 'Whitfield, Laura'], linha)
        for linha in ('Ana Lima1, Bia Melo2,', 'University of the Coast', 'Ana Lima Bia Melo Laura Whitfield'):       # half a list would be a wrong reference
            self.assertEqual(F._autores_sob_o_titulo(folha.format(linha), titulo), [], linha)

    def test_doi_e_ano_do_artigo(self):
        texto = 'Tides 12 (3)\nhttps://doi.org/10.1234/tides.2021.05\nPublished online: 14 May 2021\nThe first study was published in 1974.\nAbstract'
        self.assertEqual({k: v for k, (v, _) in F.ler_artigo({1: texto}).items()}, {'doi': '10.1234/tides.2021.05', 'ano': '2021'})
        self.assertEqual(F.ler_artigo({1: 'See doi:10.1234/a and doi:10.1234/b.\nIt was published in 1974 by others.'}), {})

    def test_nome_do_arquivo(self):
        for nome, esperado in (('Lima et al. - 2020 - Tides and birds.pdf', ('Tides and birds', '2020', '')), ('Ana Lima - Depois do rio.pdf', ('Depois do rio', '', 'Lima, Ana')),
                               ('12-depois-do-rio.pdf', ('Depois do rio', '', '')), ('Tides_and_birds.pdf', ('Tides and birds', '', '')),
                               ('s41598-020-1234.pdf', ('s41598-020-1234', '', ''))):
            self.assertEqual(F.do_nome(nome), esperado)

    def test_pdf_estragado_nao_atrapalha(self):
        with tempfile.NamedTemporaryFile(suffix='.pdf') as f:
            f.write(b'nada')
            f.flush()
            self.assertEqual(F.ler_pdf({'titulo': 'X', 'arquivo': f.name}), {})
        self.assertEqual(F.ler_pdf({'titulo': 'X', 'arquivo': '/nao/existe.pdf'}), {})


class SoPeloArquivo(unittest.TestCase):
    """What is known about a PDF that does not come from Zotero."""
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def identificar(self, nome, paginas, total=None):
        with tempfile.TemporaryDirectory() as pasta:
            criar_pdf(Path(pasta)/nome, paginas)
            return {k: v for k, (v, _) in F.identificar(Path(pasta)/nome, total or len(paginas)).items()}

    def test_livro(self):
        rosto = ((100, 'Marina Lopes'), (180, 'DEPOIS DO RIO'), (260, 'Tradução de João Carlos Prado'), (300, 'Editora das Águas'))
        r = self.identificar('Depois do rio.pdf', (rosto, ((100, 'ISBN 978-0-306-40615-7'), (140, 'All rights reserved'))), 200)
        self.assertEqual(r, {'tipo': 'book', 'titulo': 'DEPOIS DO RIO', 'tradutor': 'Prado, João Carlos', 'editora': 'Editora das Águas', 'isbn': '9780306406157'})

    def test_artigo(self):
        folha = ((60, 'Sleep and tides in coastal birds'), (100, 'Ana Lima, Bia Melo and Laura Whitfield'), (140, 'doi:10.1234/tides.2021.05'), (180, 'Published: 14 May 2021'),
                 (220, 'Abstract'), (260, 'Birds sleep near the water.'))
        r = self.identificar('s41598-020-1234.pdf', (folha,))
        self.assertEqual({k: r[k] for k in ('tipo', 'autor', 'doi', 'ano')},
                         {'tipo': 'journalArticle', 'autor': 'Lima, Ana; Melo, Bia; Whitfield, Laura', 'doi': '10.1234/tides.2021.05', 'ano': '2021'})

    def test_sem_pistas_fica_o_nome_do_arquivo(self):
        r = self.identificar('Anotações de campo.pdf', (((100, 'Choveu de manhã.'), (140, 'Depois, sol.')),))
        self.assertEqual(r, {'tipo': 'document', 'titulo': 'Anotações de campo'})


class Sugestoes(unittest.TestCase):
    def test_zotero_vem_antes_do_pdf(self):
        obra = {'chave': 'AAA', 'titulo': 'Depois do rio: ensaio', 'autor': 'Outra, Pessoa', 'tipo': 'book'}
        d = K.sugerir(obra, F.ler_livro({4: FICHA}))
        self.assertEqual((d['titulo'], d['subtitulo'], d['autor']), (('Depois do rio', 'zotero'), ('ensaio', 'zotero'), ('Outra, Pessoa', 'zotero')))
        self.assertEqual((d['editora'], d['doi']), (('Casa Azul', 4), ('', '')))

    def test_sem_zotero_vale_o_pdf_e_o_que_foi_digitado(self):
        obra = {'chave': 'pdf-1', 'titulo': 'Depois do rio: ensaio sobre as margens', 'autor': 'Lopes, Marina', 'ficha': json.dumps({'autor': 'Lopes, M.'})}
        lido = F.ler_livro({4: FICHA})
        d = K.sugerir(obra, lido)
        self.assertEqual((d['titulo'], d['subtitulo'], d['autor']), (('Depois do rio', 4), ('ensaio sobre as margens', 4), ('Lopes, M.', 'voce')))
        self.assertEqual(K.sugerir(obra, {})['titulo'], ('Depois do rio', ''))              # the PDF is out of reach: what was read before

    def test_entrada_com_serie_e_organizador(self):
        texto = K.montar({'titulo': 'Vozes', 'autor': 'Faria, Luís', 'serie': 'Águas', 'volume': '2', 'organizador': 'Melo, Bia', 'nota': '50% revisto'}, 'book', 'vozes')
        for parte in ('author = {Faria, Luís}', 'editor = {Melo, Bia}', 'series = {Águas}', 'volume = {2}', r'note = {50\% revisto}'):
            self.assertIn(parte, texto)
        self.assertEqual(len(E.entradas(texto)), 1)

    def test_copia_de_outro_volume_so_o_que_falta(self):
        registros = E.entradas('@book{rios1862, author={Pedro Antunes}, title={Revista dos rios}, subtitle={1862}, translator={Evandro Prado}, '
                               'publisher={Casa}, address={Brasília}, edition={4}, year={2019}}\n@book{outra, author={Bia Melo}, title={Revista dos rios}, address={Recife}}')
        dados = {'titulo': 'Revista dos rios', 'autor': 'Antunes, Pedro', 'editora': 'Águas'}
        self.assertEqual(K.irma(dados, registros), ('rios1862', {'tradutor': 'Prado, Evandro', 'local': 'Brasília'}))
        self.assertIsNone(K.irma({'titulo': 'Outro'}, registros))

    def test_conferencia(self):
        erros, faltam, avisos = K.conferir({'titulo': 'Revista — 1864', 'edicao': '4ª ed.'}, 'book', 'x y', set())
        self.assertTrue(erros and '1864' in avisos[0] and 'only the number' in avisos[1])
        self.assertEqual(faltam, ['author', 'publisher', 'city', 'year'])
        self.assertEqual(K.conferir({'titulo': 'T', 'organizador': 'O', 'editora': 'E', 'local': 'L', 'ano': '2020'}, 'book', 'ok', {'outra'}), ([], [], []))
        self.assertIn('already exists', K.conferir({'titulo': 'T'}, 'book', 'Ok', {'ok'})[0][0])


class Guardar(unittest.TestCase):
    def test_vale_na_tela_na_cesta_e_na_ligacao_com_o_bib(self):
        with tempfile.TemporaryDirectory() as pasta:
            banco = banco_teste(pasta)
            obra = N.listar_obras(banco)[0]
            N.adicionar({'obra': obra, 'pdf_pag': 1, 'impressa': '1', 'trecho': 'x'}, banco)
            N.guardar_ficha(obra, {'titulo': 'Título novo', 'editora': 'Casa Azul', 'chave_bib': 'minha'}, banco)
            N.guardar_ficha(obra, {'local': 'Recife'}, banco)
            nova = next(o for o in N.listar_obras(banco) if o['chave'] == obra['chave'])
            self.assertEqual((nova['titulo'], nova['editora'], nova['local']), (obra['titulo'], 'Casa Azul', 'Recife'))       # in the list, the title is the one of Zotero
            self.assertEqual(N.cesta(banco)[0]['obra']['editora'], 'Casa Azul')
            self.assertEqual(E.metadados_bib(nova)['titulo'], 'Título novo')
            self.assertEqual(E.existente(nova, [('outra', {}), ('minha', {'title': 'Nada a ver'})]), 'minha')
            self.assertIsNone(E.existente(nova, [('outra', {'title': 'Nada a ver'})]))


class JanelaDaFicha(ComDialogo):
    PAGINAS = (((100, 'A frequência permanece além da norma.'),),
               ((100, 'Tradução de João Carlos Prado'), (140, '3ª edição'), (180, 'EDITORA DAS ÁGUAS')))

    def test_le_o_pdf_completa_grava_e_lembra(self):
        obra = next(o for o in self.w.obras if o['id'] == 2)

        def agir(d):
            f = d.fichas[0]
            self.assertEqual([f.campos[c].text() for c in ('tradutor', 'edicao', 'editora')], ['Prado, João Carlos', '3', 'Editora das Águas'])
            self.assertEqual((f.origens['tradutor'].text(), f.origens['autor'].text()), ('PDF, p. 2', 'Zotero'))
            self.assertEqual(d.folha.pagina, 2)
            self.assertIn('city', f.aviso.text())
            f.campos['local'].setText('Recife')
            f.campos['organizador'].setText('Bia Melo')
            self.assertNotIn('city', f.aviso.text())
            f.chave.setText('silva2020')
            with patch('academic_research.record.Dialogo.accept') as aceitar:
                d.janela.proteger(d.gravar)
                self.assertFalse(aceitar.called)
            self.assertIn('already exists', self.avisos.pop())
            f.chave.setText('outraobra')
            d.bt_principal.click()
        self.assertTrue(self.dialogo(lambda: self.w.adicionar_obras_ao_bib([obra]), agir))
        chave, campos = E.entradas(self.bib.read_text())[-1]
        self.assertEqual((chave, campos['translator'], campos['location'], campos['publisher']), ('outraobra', 'Prado, João Carlos', 'Recife', 'Editora das Águas'))
        guardada = next(o for o in N.listar_obras(self.banco) if o['id'] == 2)
        self.assertEqual((guardada['local'], self.w.situacao(obra)['chave']), ('Recife', 'outraobra'))
        self.w.recado.acao.click()                       # undone in the .bib file, but what was typed is kept
        self.assertEqual(self.bib.read_text(), BIB_TESTE)
        self.assertEqual(K.sugerir(guardada)['local'], ('Recife', 'voce'))
        self.assertEqual(E.preparar_adicao([guardada])[0]['chave'], 'outraobra')

    def test_texto_editado_a_mao_vale_e_da_para_voltar(self):
        obra = next(o for o in self.w.obras if o['id'] == 2)

        def agir(d):
            f = d.fichas[0]
            f.editor.setPlainText('@book{x1, title={Feito à mão}}')
            self.assertTrue(f.a_mao and not f.campos['titulo'].isEnabled())
            f.voltar_aos_campos()
            self.assertIn('Outra obra', f.editor.toPlainText())
            f.editor.setPlainText('@book{x1, title={Feito à mão}}')
            d.bt_principal.click()
        self.assertTrue(self.dialogo(lambda: self.w.adicionar_obras_ao_bib([obra]), agir))
        self.assertIn('Feito à mão', self.bib.read_text())
        self.assertEqual(json.loads(next(o for o in N.listar_obras(self.banco) if o['id'] == 2)['ficha']), {'chave_bib': 'x1'})

    def test_tipo_artigo_troca_os_campos_e_completa_o_ultimo_nome(self):
        obra = next(o for o in self.w.obras if o['id'] == 2)

        def agir(d):
            f = d.fichas[0]
            f.tipo.setCurrentIndex(f.tipo.findData('journalArticle'))
            self.assertIn('periodico', f.a_vista)
            self.assertNotIn('editora', f.a_vista)
            f.campos['periodico'].setText('Revista das Águas')
            self.assertTrue(f.editor.toPlainText().startswith('@article') and 'journaltitle = {Revista das Águas}' in f.editor.toPlainText())
            f.campos['autor'].setFocus()
            f.campos['autor'].setText('Souza, Bruno; sil')
            completa = f.campos['autor'].completer()
            self.assertEqual(completa.splitPath('Souza, Bruno; sil'), ['sil'])
            completa.setCompletionPrefix('sil')
            self.assertEqual(completa.pathFromIndex(completa.completionModel().index(0, 0)), 'Souza, Bruno; Silva, Ana')
            d.bt_cancelar.click()
        self.assertFalse(self.dialogo(lambda: self.w.adicionar_obras_ao_bib([obra]), agir))

    def test_varias_obras_uma_por_vez_e_chaves_diferentes(self):
        self.bib.write_text('')

        def agir(d):
            self.assertIn('1 of 2', d.contagem.inteiro)
            d.fichas[1].chave.setText(d.fichas[0].chave.text())
            with patch('academic_research.record.Dialogo.accept'):
                d.janela.proteger(d.gravar)
            self.assertIn('already exists', self.avisos.pop())
            d.fichas[1].chave.setText('segunda')
            d.bt_principal.click()
        self.assertTrue(self.dialogo(lambda: self.w.adicionar_obras_ao_bib(self.w.obras), agir))
        self.assertEqual(len(E.entradas(self.bib.read_text())), 2)



class PapelAdicional(unittest.TestCase):
    """One more role, named in Preferences: here, an illustrator."""
    def setUp(self):
        troca = patch.dict(S.values, contributor='Ilustrador', contributor_as='Ilustrado por; ilustrações de')
        troca.start()
        self.addCleanup(troca.stop)

    def test_so_aparece_se_configurado(self):
        self.assertIn('contribuidor', K.campos_do_tipo('book')[0])
        self.assertEqual(K.rotulo('contribuidor'), 'Ilustrador')
        self.assertEqual(valores({2: 'DEPOIS DO RIO\nIlustrado por\nJoão Carlos Prado\nEDITORA DAS ÁGUAS'})['contribuidor'], 'Prado, João Carlos')
        with patch.dict(S.values, contributor='', contributor_as=''):
            self.assertNotIn('contribuidor', K.campos_do_tipo('book')[0])
            self.assertNotIn('contribuidor', valores({2: 'DEPOIS DO RIO\nIlustrado por\nJoão Carlos Prado\nEDITORA DAS ÁGUAS'}))

    def test_vai_para_o_bib_e_volta(self):
        dados = {'autor': 'Lopes, Marina', 'titulo': 'Depois do rio', 'ano': '2011', 'contribuidor': 'Prado, João Carlos'}
        texto = K.montar(dados, 'book', 'lopes2011')
        self.assertRegex(texto, r'editor\s*= \{Prado, João Carlos\}')
        self.assertRegex(texto, r'editortype\s*= \{Ilustrado por\}')
        (_, campos), = E.entradas(texto)
        volta = K.do_bib(campos)
        self.assertEqual((volta['contribuidor'], volta.get('organizador', '')), ('Prado, João Carlos', ''))

    def test_com_organizador_vai_para_a_nota(self):
        texto = K.montar({'autor': 'Lopes, Marina', 'titulo': 'Depois do rio', 'ano': '2011', 'organizador': 'Melo, Bia', 'contribuidor': 'Prado, João Carlos'}, 'book', 'x')
        self.assertRegex(texto, r'editor\s*= \{Melo, Bia\}')
        self.assertIn('Ilustrado por Prado, João Carlos', texto)
        self.assertNotIn('editortype', texto)


if __name__ == '__main__':
    unittest.main()
