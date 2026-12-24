"""Comparison of the quotations with the PDFs, and additions to the .bib file (always on copies)."""
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from academic_research import bibtex as B
from academic_research import checking as L
from academic_research import export as E
from academic_research import core as N
from academic_research import manuscript as M
from tests.support import BIB_TESTE, banco_teste, inserir


class ConferirLivro(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.pasta = Path(self.tmp.name)
        self.banco = banco_teste(self.pasta)
        self.bib = self.pasta/'referencias.bib'
        self.bib.write_text(BIB_TESTE+'\n@book{sempdf, author = {Outro, Autor}, title = {Obra sem documento}, year = {1950}}\n', encoding='utf-8')
        for i, t in enumerate(('Introdução curta desta obra. O projeto muda, mas a frequência continua a sua', 'longa viagem pelo mundo acadêmico. '
                               'Nada se perde na natureza.', 'O homem livre pensa pouco na norma.'), 1):
            inserir(self.banco, t, pagina=i)
        with N.conectar(self.banco) as c:
            c.execute('UPDATE paginas SET impressa=pdf_pag+10')

    def conferir(self, tex):
        (self.pasta/'livro.tex').write_text(tex, encoding='utf-8')
        return [(i['rotulo'], i.get('achada_em')) for i in L.conferir_livro(self.banco, self.pasta, self.bib)]

    def test_situacoes(self):
        self.assertEqual(self.conferir(
            "``O homem livre pensa pouco na norma.''\\footcite[p.~13]{silva2020}\n\n"
            "``O homem livre pensa pouco na norma.''\\footcite[p.~99]{silva2020}\n\n"
            "``O homem sábio pensa pouco na norma.''\\footcite[p.~13]{silva2020}\n\n"
            "``Frase que ninguém jamais escreveu nesta obra inteira.''\\footcite[p.~13]{silva2020}\n\n"
            "``Uma frase qualquer de outro livro.''\\footcite[p.~13]{sempdf}\n\n"
            "``Uma frase com a chave errada.''\\footcite[p.~13]{desconhecida}\n\n"
            "``A free man thinks'' (Tradução nossa).\\footcite[p.~13]{silva2020}\n"),
            [('Matches', '13'), ('Different page', '13'), ('Text differs', '13'), ('Not found', None), ('No PDF', None), ('Not in .bib', None), ('Translated', None)])

    def test_chave_errada_e_nome_alternativo(self):
        self.conferir("``O homem livre pensa pouco''\\footcite[p.~13]{silva2002}\n\nO homem pensa livre na norma, como se vê.\\footcite[p.~13]{silva2002}\n")
        lido = M.ler(self.pasta)
        for citacoes in (lido['citacoes'], lido['parafrases']):
            r, = L.conferir_citacoes(citacoes, self.banco, E.ler_registros(self.bib)).values()
            self.assertEqual((r['nivel'], r['rotulo']), ('atencao', 'Not in .bib'))
            self.assertIn('Did you mean silva2020?', r['explica'])
        self.bib.write_text(BIB_TESTE.replace('{silva2020,', '{silva2020, ids = {silvaantigo, outro},'), encoding='utf-8')
        self.assertEqual(self.conferir("``O homem livre pensa pouco''\\footcite[p.~13]{outro}"), [('Matches', '13')])
        self.bib.write_text('', encoding='utf-8')                       # without entries there is nothing to say about the keys
        self.assertEqual(self.conferir("``O homem livre pensa pouco''\\footcite[p.~13]{outro}"), [('No PDF', None)])

    def test_trecho_que_atravessa_paginas_e_cortes(self):
        self.assertEqual(self.conferir("``a frequência continua a sua longa viagem pelo mundo acadêmico''\\footcite[p.~11--12]{silva2020}"), [('Matches', '11-12')])
        self.assertEqual(self.conferir("``O projeto muda [...] longa viagem pelo mundo''\\footcite[p.~11]{silva2020}"), [('Matches', '11-12')])

    def test_original_na_nota_e_o_que_se_compara(self):
        inserir(self.banco, 'A free man thinks of nothing less than of death.', pagina=4)
        self.assertEqual(self.conferir("``Um homem livre'' (Tradução nossa).\\footcite[Texto original: A free man thinks of nothing less than of death.]{silva2020}")[0][0], 'Matches')

    def test_outra_edicao_ainda_localiza_e_avisa(self):
        self.bib.write_text(BIB_TESTE.replace('2020}', '1999}').replace('silva2020', 'silva1999'), encoding='utf-8')
        self.assertEqual(self.conferir("``O homem livre pensa pouco na norma.''\\footcite[p.~13]{silva1999}"), [('Other edition', '13')])

    def test_para_no_meio_e_repetida_so_se_confere_uma_vez(self):
        (self.pasta/'livro.tex').write_text("``O homem livre pensa pouco''\\footcite[p.~13]{silva2020}\n\n``O homem livre pensa pouco''\\footcite[p.~13]{silva2020}\n\n"
                                            "``Nada se perde na natureza''\\footcite[p.~12]{silva2020}\n", encoding='utf-8')
        citacoes = M.Manuscrito(self.pasta).citacoes()
        registros, feitas = E.ler_registros(self.bib), []
        todas = L.conferir_citacoes(citacoes, self.banco, registros, feitas.append)
        self.assertEqual((feitas, [r['rotulo'] for r in todas.values()]), ([1, 2, 3], ['Matches', 'Matches']))
        feitas.clear()
        self.assertEqual(len(L.conferir_citacoes(citacoes, self.banco, registros, feitas.append, lambda: len(feitas) == 2)), 1)

    def test_obra_registrada_em_outro_bib_do_manuscrito(self):
        outro = self.pasta/'outro.bib'
        outro.write_text(BIB_TESTE, encoding='utf-8')
        self.bib.write_text('@book{x, title={X}}', encoding='utf-8')
        with patch.object(E, 'BIB', self.bib), patch.object(E, 'OUTROS', ()), patch.object(E, 'PASTA', self.pasta):
            E.usar(self.pasta, self.bib, [self.bib, outro])
            self.assertEqual(([b.name for b in E.OUTROS], [k for k, _ in E.ler_registros()]), (['outro.bib'], ['x', 'silva2020']))
            (self.pasta/'livro.tex').write_text("``O homem livre pensa pouco na norma.''\\footcite[p.~13]{silva2020}", encoding='utf-8')
            self.assertEqual([i['rotulo'] for i in L.conferir_livro(self.banco)], ['Matches'])
            with self.assertRaisesRegex(ValueError, 'already exists'):  # the key is in the other .bib file
                E.adicionar_ao_bib([BIB_TESTE], copias=self.pasta/'copias')
        self.assertEqual(self.bib.read_text(), '@book{x, title={X}}')

    def test_diferencas_ignoram_pontuacao(self):
        self.assertIn('No different words', L.diferencas_html('O homem, livre pensa', 'o homem livre pensa.'))
        self.assertIn('sábio</span>', L.diferencas_html('o homem sábio', 'o homem livre'))


class GravarNoBib(unittest.TestCase):
    NOVA = '@book{novo2024,\n  author = {Novo, Autor},\n  title = {Obra {N}ova},\n}'

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.bib, self.copias = Path(self.tmp.name)/'referencias.bib', Path(self.tmp.name)/'copias'
        self.bib.write_text(BIB_TESTE, encoding='utf-8')

    def gravar(self, *textos):
        return E.adicionar_ao_bib(textos, self.bib, self.copias)

    def test_acrescenta_no_fim_guarda_copia_e_desfaz(self):
        r = self.gravar(self.NOVA)
        self.assertEqual(self.bib.read_text(), BIB_TESTE+'\n'+self.NOVA+'\n')
        self.assertEqual((r['chaves'], r['copia'].read_text()), (['novo2024'], BIB_TESTE))
        E.desfazer_adicao(r, self.bib)
        self.assertEqual(self.bib.read_text(), BIB_TESTE)
        self.assertEqual([p.name for p in self.bib.parent.iterdir() if p.is_file()], ['referencias.bib'])

    def test_recusas_nao_mudam_nada(self):
        for ruim in (self.NOVA[:-1], self.NOVA.replace('{N}', '{N'), self.NOVA.replace('novo2024', 'SILVA2020'), 'texto solto', ''):
            with self.assertRaises(ValueError, msg=ruim):
                self.gravar(ruim)
            self.assertEqual(self.bib.read_text(), BIB_TESTE)
        with self.assertRaises(ValueError):
            self.gravar(self.NOVA, self.NOVA)
        aberto = BIB_TESTE+'@book{aberta,\n title = {Sem fim'
        self.bib.write_text(aberto)
        with self.assertRaises(ValueError):
            self.gravar(self.NOVA)
        self.assertEqual(self.bib.read_text(), aberto)

    def test_nao_desfaz_por_cima_de_edicao_sua(self):
        r = self.gravar(self.NOVA)
        editado = self.bib.read_text().replace('Obra', 'Minha obra')
        self.bib.write_text(editado)
        with self.assertRaises(ValueError):
            E.desfazer_adicao(r, self.bib)
        self.assertEqual(self.bib.read_text(), editado)

    def test_mantem_windows_sem_quebra_final_permissao_e_atalho(self):
        original = BIB_TESTE.rstrip().replace('\n', '\r\n').encode()
        self.bib.write_bytes(original)
        self.bib.chmod(0o640)
        atalho = self.bib.with_name('atalho.bib')
        atalho.symlink_to(self.bib)
        E.adicionar_ao_bib([self.NOVA], atalho, self.copias)
        novo = self.bib.read_bytes()
        self.assertTrue(novo.startswith(original+b'\r\n'))
        self.assertNotIn(b'\n', novo.replace(b'\r\n', b''))
        self.assertTrue(atalho.is_symlink())
        self.assertEqual(self.bib.stat().st_mode & 0o777, 0o640)

    def test_outra_tiragem_da_mesma_edicao_e_a_mesma_obra(self):
        campos = {'title': 'O Que é a Estatística', 'author': 'Ana Garcia', 'publisher': 'Atlas', 'edition': '3', 'year': '2010', 'translator': 'Clara Lima Rocha'}
        obra = {'titulo': 'O que é a Estatística', 'autor': 'Garcia, Ana', 'editora': 'Atlas', 'edicao': '3', 'ano': '2022', 'tradutor': 'Rocha, Clara Lima'}
        self.assertTrue(E.comparar(obra, campos))
        for troca in ({'edicao': '4'}, {'edicao': ''}, {'editora': 'Editora B'}, {'tradutor': 'Prado, Davi'}, {'tradutor': ''}):
            self.assertEqual(E.comparar({**obra, **troca}, campos), 0, troca)

    def test_instituicao_com_virgulas_fica_protegida(self):
        texto = B.entrada('x', {'autor': 'Department of Psychiatry, University, Orlando, USA; Ruffalo, Mark; Plinio; Grupo Alfa', 'titulo': 'T'})
        self.assertIn('author = {{Department of Psychiatry, University, Orlando, USA} and Ruffalo, Mark and Plinio and {Grupo Alfa}},', texto)

    def test_endereco_com_espaco_e_sublinhado(self):
        m = E.metadados_bib({'titulo': 'A & B', 'url': 'https://x.org/a_b c.pdf', 'doi': '10.1/a_b'})
        self.assertEqual((m['url'], m['doi'], m['titulo']), ('https://x.org/a_b%20c.pdf', '10.1/a_b', 'A \\& B'))


class EntradasDoBib(unittest.TestCase):
    def test_nome_curto(self):
        for campos, nome in (({'author': 'Garcia, Ana and Outro, X', 'title': 'The {L}earning brain'}, 'Garcia, The Learning brain'),
                             ({'author': 'Ana van Garcia', 'title': 'Sleep'}, 'Garcia, Sleep'),
                             ({'editor': '{World Health Organization}', 'title': 'ICD'}, 'World Health Organization, ICD'), ({'title': 'Only a title'}, 'Only a title'), ({}, 'key')):
            self.assertEqual(E.nome_curto('key', campos), nome)

    def test_arquivo_grande_se_le_em_tempo_proporcional(self):
        entrada = '@article{autor%d,\n  author = {Nome, A.},\n  title = {Um {T}ítulo},\n  year = 2020,\n  abstract = {'+'palavra '*60+'},\n}\n\n'
        def tempo(n):
            texto = ''.join(entrada % i for i in range(n))
            inicio = time.perf_counter()
            self.assertEqual(len(E.entradas(texto)), n)
            return time.perf_counter()-inicio
        self.assertLess(tempo(2400), 20*max(tempo(400), .01))       # six times larger; it used to take 36 times longer


class NucleoNovo(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.banco = banco_teste(self.tmp.name)
        self.sinonimos = Path(self.tmp.name)/'s.txt'
        self.sinonimos.write_text('treinamento, ensino, exercício\n', encoding='utf-8')
        troca = patch('academic_research.words.SINONIMOS', self.sinonimos)
        troca.start()
        self.addCleanup(troca.stop)

    def achar(self, texto, **k):
        return [p['pdf_pag'] for p in sorted(N.buscar(texto, banco=self.banco, **k)['passagens'], key=lambda p: p['pdf_pag'])]

    def test_hifen_e_espaco_sao_o_mesmo_na_frase(self):
        inserir(self.banco, 'O custo-benefício existe.', pagina=1)
        inserir(self.banco, 'O custo benefício existe.', pagina=2)
        self.assertEqual(self.achar('"custo benefício"'), [1, 2])
        self.assertEqual(self.achar('“custo-benefício”'), [1, 2])

    def test_duas_palavras_do_mesmo_grupo_exigem_as_duas(self):
        inserir(self.banco, 'Só treinamento aqui.', pagina=1)
        inserir(self.banco, 'Treinamento e ensino aqui.', pagina=2)
        self.assertEqual(self.achar('treinamento ensino'), [2])

    def test_trecho_traz_frases_inteiras(self):
        inserir(self.banco, 'Primeira frase da página. O treinamento melhora a nota. Última frase, sem relação.', pagina=1)
        self.assertIn('O treinamento melhora a nota.', N.buscar('treinamento', banco=self.banco)['passagens'][0]['trecho'])

    def test_numero_de_nota_colado_ao_ponto_encerra_a_frase(self):
        inserir(self.banco, 'Texto anterior.7 O treinamento melhora a nota.22 Outra coisa que segue sem fim', pagina=1)
        self.assertEqual(N.buscar('treinamento', banco=self.banco)['passagens'][0]['trecho'], 'O treinamento melhora a nota.22')

    def test_citacao_procurada_so_em_algumas_obras(self):
        inserir(self.banco, 'O treinamento melhora a nota final.', obra=1)
        inserir(self.banco, 'O treinamento melhora a nota inicial.', obra=2)
        achar = lambda **k: [(p['obra']['id'], p['exata']) for p in N.conferir('treinamento melhora a nota final', self.banco, **k)]
        self.assertEqual((achar(), achar(obras={2}), achar(obras={1}), achar(obras=())), ([(1, True), (2, False)], [(2, False)], [(1, True)], []))

    def test_autor_sem_acento_e_em_qualquer_ordem(self):
        inserir(self.banco, 'O treinamento educa.', pagina=1)
        with N.conectar(self.banco) as c:
            c.execute("UPDATE obras SET autor='Ávila, Joana de' WHERE id=1")
        self.assertEqual(self.achar('treinamento', filtros={'autor': 'joana avila'}), [1])

    def test_cesta_antiga_e_migrada_sem_perda(self):
        banco = Path(self.tmp.name)/'antigo.sqlite'
        N.iniciar(banco)
        with N.conectar(banco) as c:
            c.execute('DROP TABLE cesta')
            c.execute("CREATE TABLE cesta(id INTEGER PRIMARY KEY, obra_id INTEGER, pdf_pag INTEGER, impressa TEXT, trecho TEXT, "
                      "anotacao TEXT DEFAULT '', obra TEXT, UNIQUE(obra_id,pdf_pag))")
            c.execute("""INSERT INTO cesta VALUES(7,1,3,'13','trecho','nota','{"id": 1, "titulo": "X"}')""")
        N.iniciar(banco)
        N.iniciar(banco)
        p, = N.cesta(banco)
        self.assertEqual((p['id'], p['trecho'], p['anotacao'], p['impressa']), (7, 'trecho', 'nota', '13'))


if __name__ == '__main__':
    unittest.main()
