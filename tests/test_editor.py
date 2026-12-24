"""Opening the manuscript in the text editor, at the line of the citation."""
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

from academic_research import editor as V
from academic_research import settings as S
from tests.support import CasoJanela


class Comando(unittest.TestCase):
    def test_primeiro_editor_conhecido_e_escolha_do_usuario(self):
        with patch.dict(S.values, editor=''), patch.object(V.shutil, 'which', side_effect=lambda p: p in ('kate', 'kile') or None):
            self.assertEqual(V.escolhido(), ('Kile', 'kile --line LINE FILE'))
        with patch.dict(S.values, editor=''), patch.object(V.shutil, 'which', return_value=None):
            self.assertIsNone(V.escolhido())
        with patch.dict(S.values, editor='/opt/texstudio --line LINE FILE'):
            self.assertEqual(V.escolhido()[0], 'TeXstudio')
        with patch.dict(S.values, editor='gvim +LINE FILE'):
            self.assertEqual(V.escolhido()[0], 'gvim')

    def test_caminho_com_espacos_e_aspas_fica_inteiro(self):
        arquivo = '/tmp/minha tese/cap "1" $HOME.tex'
        self.assertEqual(V.argumentos('code --goto FILE:LINE', arquivo, 12), ['code', '--goto', arquivo+':12'])
        self.assertEqual(V.argumentos('/opt/ONLINE/ed +LINE FILE', arquivo, 3), ['/opt/ONLINE/ed', '+3', arquivo])

    def test_validar(self):
        self.assertEqual(V.validar(''), '')
        self.assertEqual(V.validar(' texstudio '), 'texstudio --line LINE FILE')
        self.assertEqual(V.validar('emacs'), 'emacs FILE')
        for errado in ('emacs +LINE', 'emacs "FILE'):
            with self.assertRaises(ValueError):
                V.validar(errado)


class NaJanela(CasoJanela):
    def test_da_citacao_para_a_linha(self):
        tex = self.pasta/'cap.tex'
        tex.write_text('Um.\n\n\nDisse que "a frequência permanece além da norma"\\footcite[p.~41]{silva2020}.\n', encoding='utf-8')
        self.w.reler_manuscrito()
        self.esperar()
        self.w.mostrar_aba(3)
        self.assertFalse(self.w.bt_editor.isEnabled())
        self.w.quadro_livro.setCurrentItem(self.w.quadro_livro.topLevelItem(0))
        self.assertTrue(self.w.bt_editor.isEnabled())
        self.assertIn('href="editor"', self.w.detalhe_livro.toHtml())
        with patch.dict(S.values, editor='texstudio --line LINE FILE'), patch.object(subprocess, 'Popen') as abrir:
            self.w.bt_editor.click()
            self.assertEqual(abrir.call_args.args[0], ['texstudio', '--line', '4', str(tex)])
        self.assertIn('Opened in TeXstudio: cap.tex, line 4', self.w.recado.texto.text())
        with patch.dict(S.values, editor='/nao/existe FILE'):
            self.w.bt_editor.click()
        self.assertIn('could not be opened', self.avisos.pop())
        Path(tex).unlink()
        self.w.bt_editor.click()
        self.assertIn('no longer in its place', self.avisos.pop())
