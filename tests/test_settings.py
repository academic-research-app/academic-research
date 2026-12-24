"""Preferences, interface language, citation styles and libraries in more than one language."""
import ast
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from academic_research import bibtex as B
from academic_research import core as N
from academic_research import export as E
from academic_research import i18n
from academic_research import indexer as A
from academic_research import checking as L
from academic_research import manuscript as M
from academic_research import settings as S
from academic_research import tex as T
from academic_research import words as P
from academic_research import dialogs as D
from tests.support import CasoJanela

SOURCE = Path(S.HERE)


def interface_texts():
    """Every text passed to tr() or trn(), and the errors that the PDF process sends in English."""
    texts = set()
    for file in SOURCE.glob('*.py'):
        for n in ast.walk(ast.parse(file.read_text(encoding='utf-8'))):
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in ('tr', 'trn'):
                texts.update(a.value for a in n.args[:1 if n.func.id == 'tr' else 2]
                             if isinstance(a, ast.Constant) and isinstance(a.value, str))
    return texts


class Translation(unittest.TestCase):
    def test_every_text_has_a_translation_with_the_same_fields(self):
        catalog = i18n.catalog('pt_BR')
        self.assertEqual(sorted(interface_texts()-set(catalog)), [])
        for english, translated in catalog.items():
            self.assertTrue(translated.strip(), english)
            self.assertEqual(sorted(re.findall(r'\{\w*\}', english)), sorted(re.findall(r'\{\w*\}', translated)), english)

    def test_language_choice(self):
        for environment, preference, expected in (
                ({'LANG': 'pt_BR.UTF-8'}, '', 'pt_BR'), ({'LANG': 'pt_PT.UTF-8'}, '', 'pt_BR'), ({'LANG': 'fr_FR.UTF-8'}, '', 'en'),
                ({'LANG': 'C.UTF-8'}, '', 'en'), ({}, '', 'en'), ({'LANG': 'pt_BR.UTF-8'}, 'en', 'en'),
                ({'LC_ALL': 'en_US.UTF-8', 'LANG': 'pt_BR.UTF-8'}, '', 'en'), ({'ACADEMIC_RESEARCH_LANG': 'pt_BR'}, 'en', 'pt_BR')):
            self.assertEqual(i18n.choose(environment, preference), expected, (environment, preference))

    def test_numbers_and_plurals(self):
        self.assertEqual(i18n.trn('{n} page', '{n} pages', 1), '1 page')
        self.assertEqual(i18n.trn('{n} page', '{n} pages', 1234), '1,234 pages')
        with patch.object(i18n, 'LANGUAGE', 'pt_BR'), patch.object(i18n, '_catalog', i18n.catalog('pt_BR')):
            self.assertEqual(i18n.trn('{n} page', '{n} pages', 1234), '1.234 páginas')


class CitationStyles(unittest.TestCase):
    def test_command_and_quotation_marks(self):
        text = 'the “sleep” effect'
        for command, marks, expected in (
                (r'\autocite[PAGE]{KEY}', 'tex', r"``the `sleep' effect'' \autocite[41]{lee2020}"),
                (r'\footcite[p.~PAGE]{KEY}', 'tex', r"``the `sleep' effect''\footcite[p.~41]{lee2020}"),
                (r'\citep[p.~PAGE]{KEY}', 'enquote', r'\enquote{the \enquote{sleep} effect} \citep[p.~41]{lee2020}'),
                (r'\textcite[PAGE]{KEY}', 'retas', r'"the \enquote{sleep} effect" \textcite[41]{lee2020}')):
            self.assertEqual(T.citar(text, B.citacao('lee2020', '41', command), aspas=marks), expected)

    def test_block_and_loose_quotation_mark(self):
        note = B.citacao('lee2020', '41--42', S.DEFAULTS['citation'])
        self.assertEqual(T.citar('a “long” text', note, bloco=True, aspas='tex'),
                         "\\begin{quote}\na ``long'' text \\autocite[41--42]{lee2020}\n\\end{quote}")
        self.assertEqual(T.converter('an “open mark', aspas='tex'), 'an ``open mark')

    def test_manuscript_reads_every_style(self):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, 'chapters').mkdir()
            Path(folder, 'build').mkdir()
            Path(folder, 'build/old.tex').write_text(r"``Copy that must be ignored here'' \cite[1]{old}")
            Path(folder, 'chapters/one.tex').write_text(
                "``A first quotation in the text'' \\autocite[41]{a}\n\n\\enquote{Another quotation goes here} \\citep[p.~12]{b}\n\n"
                "\\begin{displayquote}\nA block with a few words. \\parencite[7]{c}\n\\end{displayquote}\n\n"
                "``Quotation in another language'' \\footcite[9]{d} (our translation)\n")
            files = M.Manuscrito(folder).arquivos
            self.assertEqual([f.name for f in files], ['one.tex'])
            found = {c['chave']: c['paginas'][0] for c in M.citacoes_do_tex(files[0].read_text())}
            self.assertEqual(found, {'a': '41', 'b': '12', 'c': '7', 'd': '9'})
            bank = Path(folder)/'library.sqlite3'
            N.iniciar(bank)
            checked = L.conferir_livro(bank, folder, Path(folder)/'none.bib')
            self.assertEqual({c['chave'] for c in checked}, {'a', 'b', 'c', 'd'})
            self.assertEqual([bool(M.TRADUZIDA.search(s)) for s in ('(our translation)', '(tradução nossa)', '(translated by the authors)', 'plain')],
                             [True, True, True, False])
            self.assertEqual(E.chaves_citadas(folder), {'a', 'b', 'c', 'd'})


class Folders(unittest.TestCase):
    def test_zotero_folder_set_in_zotero(self):
        with tempfile.TemporaryDirectory() as home:
            home = Path(home)
            self.assertEqual(S.detected_zotero_folder(home), home/'Zotero')
            other = home/'My "library"'
            other.mkdir()
            (other/'zotero.sqlite').touch()
            profile = home/'.zotero/zotero/abc.default'
            profile.mkdir(parents=True)
            (profile/'prefs.js').write_text(f'user_pref("extensions.zotero.dataDir", {json.dumps(str(other))});\n'
                                            'user_pref("extensions.zotero.useDataDir", true);\n')
            self.assertEqual(S.detected_zotero_folder(home), other)

    def test_damaged_settings_do_not_stop_the_application(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(S, 'FILE', Path(folder)/'settings.json'):
            for text in ('{', '[]', '{"bib": 3, "unknown": "x"}'):
                S.FILE.write_text(text)
                self.assertEqual(S.load(), S.DEFAULTS)


class SeveralLanguages(unittest.TestCase):
    def test_language_of_a_document(self):
        for language, text in {
                'english': 'The results of the survey show that most of the participants were satisfied with the program and its effects.',
                'portuguese': 'Os resultados da pesquisa mostram que a maioria dos participantes não estava satisfeita com o programa e seus efeitos.',
                'spanish': 'Los resultados de la encuesta muestran que la mayoría de los participantes estaba satisfecha con el programa y sus efectos.',
                'french': "Les résultats de l'enquête montrent que la plupart des participants étaient satisfaits du programme et de ses effets.",
                'german': 'Die Ergebnisse der Umfrage zeigen, dass die meisten Teilnehmer mit dem Programm und seinen Wirkungen zufrieden waren.',
                'italian': "I risultati dell'indagine mostrano che la maggior parte dei partecipanti era soddisfatta del programma e dei suoi effetti."}.items():
            self.assertEqual(P.detectar_idioma([text]), language)

    def test_one_query_finds_inflections_in_each_language(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(P, 'SINONIMOS', Path(folder)/'synonyms.txt'):
            bank = Path(folder)/'library.sqlite3'
            N.iniciar(bank)
            with N.conectar(bank) as c:
                for i, (language, text) in enumerate((('english', 'The teachers were studying new methods.'),
                                                      ('portuguese', 'Os professores estudavam novos métodos.')), 1):
                    c.execute('INSERT INTO obras(id,chave,titulo,idioma) VALUES(?,?,?,?)', (i, f'K{i}', f'Work {i}', language))
                    c.execute('INSERT INTO paginas(id,obra_id,pdf_pag,impressa,texto) VALUES(?,?,?,?,?)', (i, i, 1, 1, text))
                    c.execute('INSERT INTO paginas_fts(rowid,stems) VALUES(?,?)', (i, ' '.join(P.radicais(text, language))))
            find = lambda query: sorted(p['obra']['id'] for p in N.buscar(query, banco=bank)['passagens'])
            self.assertEqual(find('teacher study'), [1])
            self.assertEqual(find('professor estudar'), [2])
            self.assertEqual(find('the teachers'), [1])


class FirstRun(CasoJanela):
    def test_welcome_until_there_is_a_library(self):
        with N.conectar(self.banco) as c:
            c.execute('DELETE FROM obras')
        self.w.carregar_acervo()
        self.assertEqual(self.w.titulo_inicio.text(), 'Welcome')
        with patch.object(A, 'ZOTERO', self.pasta/'none.sqlite'):
            self.w.atualizar()
            self.esperar()
        self.assertIn('Preferences', self.avisos.pop())


class PreferencesDialog(CasoJanela):
    def setUp(self):
        super().setUp()
        saved = dict(S.values)
        self.addCleanup(S.values.update, saved)
        for target, name in ((E, 'BIB'), (E, 'PASTA'), (E, 'OUTROS'), (A, 'ZOTERO'), (P, 'ZOTERO_STORAGE')):
            self.addCleanup(setattr, target, name, getattr(target, name))

    def test_saves_and_applies_the_choices(self):
        dialog = D.DialogoPreferencias(self.w)
        dialog.bib.setText(str(self.pasta/'new.bib'))
        dialog.manuscrito.setText(str(self.pasta))
        dialog.citacao.setCurrentText(r'\citep[p.~PAGE]{KEY}')
        dialog.aspas.setCurrentIndex(dialog.aspas.findData('enquote'))
        self.assertEqual(dialog.exemplo.text(), r'\enquote{Sleep improves memory.} \citep[p.~41]{garcia2021}')
        dialog.salvar()
        self.assertTrue((self.pasta/'new.bib').exists())
        self.assertEqual((E.BIB, E.PASTA), (self.pasta/'new.bib', self.pasta))
        self.assertEqual(S.load()['citation'], r'\citep[p.~PAGE]{KEY}')

    def test_refuses_wrong_choices(self):
        dialog = D.DialogoPreferencias(self.w)
        for field, text in ((dialog.bib, '/nowhere/x.bib'), (dialog.manuscrito, '/nowhere'), (dialog.zotero, str(self.pasta/'none'))):
            field.setText(text)
            self.assertRaises(ValueError, dialog.salvar)
            field.clear()
        dialog.citacao.setCurrentText('see KEY')
        self.assertRaises(ValueError, dialog.salvar)


if __name__ == '__main__':
    unittest.main()
