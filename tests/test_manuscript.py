"""Reading of the manuscript: files, chapters, title, .bib files and the choice of what is checked."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from academic_research import export as E
from academic_research import manuscript as M

CITACAO = "``trecho {n} citado''\\footcite[p.~{n}]{{obra{n}}}\n"


class Pasta(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.pasta = Path(tmp.name).resolve()/'meu-livro'
        self.pasta.mkdir()

    def escrever(self, **arquivos):
        for nome, texto in arquivos.items():
            self.arquivo(nome.replace('__', '/')+'.tex', texto)

    def arquivo(self, nome, texto):
        p = self.pasta/nome
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(texto, encoding='utf-8')
        return p

    def ler(self):
        return M.Manuscrito(self.pasta)

    def nomes(self):
        m = self.ler()
        return [m.rotulo(a) for a in m.arquivos]

    def lugares(self):
        """(key, chapter) of each quotation, in the order in which the reader finds them."""
        return [(c['chave'], c['capitulo']) for c in self.ler().citacoes()]


class Ordem(Pasta):
    def test_segue_a_ordem_do_documento_e_poe_no_fim_o_que_ele_nao_inclui(self):
        self.escrever(main='\\documentclass{book}\\input{cap/zeta}\n\\include{alfa}\n\\input beta\n\\subimport{cap/}{gama}',
                      alfa='a', beta='b', cap__zeta='\\input{dentro}', cap__dentro='z', cap__gama='g', solto='s', cap__outro='o')
        self.assertEqual(self.nomes(), ['main.tex', 'zeta.tex', 'dentro.tex', 'alfa.tex', 'beta.tex', 'gama.tex', 'solto.tex', 'outro.tex'])

    def test_capitulo_atravessa_os_arquivos_incluidos(self):
        self.escrever(main='\\documentclass{book}\n'+CITACAO.format(n=1)+'\\chapter{Um}\n\\input{a}\n'+CITACAO.format(n=3)+'\\chapter{Dois}\n\\input{b}',
                      a=CITACAO.format(n=2), b=CITACAO.format(n=4)+'\\chapter*{Fim}\n'+CITACAO.format(n=5))
        # Quotation 1 comes before any chapter: it gets the name of the file.
        self.assertEqual(dict(self.lugares()), {'obra1': 'main.tex', 'obra2': 'Um', 'obra3': 'Um', 'obra4': 'Dois', 'obra5': 'Fim'})
        self.assertEqual([(c['titulo'], c['tipo']) for c in self.ler().capitulos],
                         [('main.tex', 'arquivo'), ('Um', 'numerado'), ('Dois', 'numerado'), ('Fim', 'estrela')])

    def test_da_pasta_pessoal_so_os_arquivos_que_estao_nela(self):
        self.escrever(main='\\documentclass{book}\\input{tese/um}', tese__um='u', outra__dois='d')
        with patch('pathlib.Path.home', return_value=self.pasta):
            self.assertEqual(self.nomes(), ['main.tex', 'um.tex'])

    def test_inclusao_em_circulo_termina(self):
        self.escrever(main='\\documentclass{book}\\input{a}', a='\\input{b}', b='\\input{a}\\input{main}')
        self.assertEqual(self.nomes(), ['main.tex', 'a.tex', 'b.tex'])

    def test_copia_gerada_nao_conta_duas_vezes(self):
        self.escrever(main='\\documentclass{book}\\input{tmp/diagramado}', capitulos__um='\\chapter{Um}\n'+CITACAO.format(n=1),
                      tmp__diagramado='\\chapter{Um}\n'+CITACAO.format(n=1), backups__um='\\chapter{Um}\n'+CITACAO.format(n=1))
        self.arquivo('.git/x.tex', CITACAO.format(n=1))
        self.assertEqual(self.lugares(), [('obra1', 'Um')])

    def test_documento_a_parte_fica_fora_e_subfile_fica_dentro(self):
        self.escrever(main='\\documentclass{book}\\subfile{cap/um}', cap__um='\\documentclass[../main]{subfiles}\n\\chapter{Um}\n'+CITACAO.format(n=1),
                      slides__fala='\\documentclass{beamer}\n'+CITACAO.format(n=2), slides__parte=CITACAO.format(n=3))
        self.assertEqual(self.lugares(), [('obra1', 'Um')])

    def test_pasta_mae_aponta_os_documentos_mais_rasos(self):
        self.escrever(livro__main='\\documentclass{book}', livro__extra__folha='\\documentclass{article}', tese__tese='\\documentclass{report}')
        self.assertEqual([p.name for p in self.ler().pastas()], ['livro', 'tese'])

    def test_sem_documento_principal_vale_tudo_o_que_ha(self):
        self.escrever(b='\\chapter{B}\n'+CITACAO.format(n=2), a='\\chapter{A}\n'+CITACAO.format(n=1))
        self.assertEqual((self.lugares(), self.ler().pastas()), ([('obra1', 'A'), ('obra2', 'B')], []))


class Capitulos(Pasta):
    def test_artigo_usa_secoes_e_texto_sem_titulos_usa_arquivos(self):
        self.escrever(artigo='\\documentclass{article}\n\\section[Curto]{Um \\emph{título}}\n'+CITACAO.format(n=1)+'\\subsection{Dentro}\n'+CITACAO.format(n=2))
        self.assertEqual((self.ler().nivel, self.lugares()), ('section', [('obra1', 'Um título'), ('obra2', 'Um título')]))
        self.escrever(artigo=CITACAO.format(n=1))
        self.assertEqual((self.ler().nivel, self.lugares()), (None, [('obra1', 'artigo.tex')]))

    def test_titulo_repetido_se_distingue_e_definicao_nao_e_capitulo(self):
        self.escrever(main='\\newcommand{\\capitulo}[1]{\\chapter{#1}}\n\\chapter{Introdução}\n'+CITACAO.format(n=1)+'%\\chapter{Velho}\n\\chapter{Introdução}\n'+CITACAO.format(n=2))
        self.assertEqual(self.lugares(), [('obra1', 'Introdução'), ('obra2', 'Introdução · 2')])

    def test_recorte_por_capitulo_e_obra(self):
        self.escrever(main='\\chapter{A}\n'+CITACAO.format(n=1)+CITACAO.format(n=2)+'\\chapter{B}\n'+CITACAO.format(n=1))
        c = self.ler().citacoes()
        self.assertEqual([len(M.recortar(c, *r)) for r in ((), ('A',), ('', 'obra1'), ('B', 'obra1'), ('B', 'obra2'))], [3, 2, 2, 1, 0])

    def test_identidade_ignora_a_linha_e_percebe_o_texto(self):
        a, b, c = (M.citacoes_do_tex(t)[0] | {'traduzida': False} for t in
                   (CITACAO.format(n=1), 'Parágrafo novo.\n\n'+CITACAO.format(n=1), CITACAO.format(n=1).replace('trecho', 'pedaço')))
        self.assertEqual((M.identidade(a) == M.identidade(b), a['linha'], b['linha'], M.identidade(a) == M.identidade(c)), (True, 1, 3, False))


class TituloEBib(Pasta):
    def test_titulo_do_tex_inclusive_por_comando(self):
        for tex, nome in (('\\title{Minha \\emph{tese}\\thanks{Agradeço}}', 'Minha tese'), ('\\title[Curto]{Longo~e largo}', 'Longo e largo'),
                          ('\\newcommand{\\TituloLivro}{Sono \\& memória}\n\\hypersetup{pdftitle={\\TituloLivro}}', 'Sono & memória'),
                          ('\\title{\\texorpdfstring{$\\alpha$}{Alfa} e ômega}', 'Alfa e ômega'), ('sem título', 'meu-livro')):
            self.escrever(main='\\documentclass{book}\n'+tex)
            self.assertEqual(self.ler().nome(), nome)

    def test_titulo_em_outro_arquivo_e_dois_documentos(self):
        self.escrever(main='\\documentclass{book}\\input{dados}', dados='\\title{O livro}')
        self.assertEqual(self.ler().nome(), 'O livro')
        self.escrever(kindle='\\documentclass{book}\\input{dados}')
        self.assertEqual(self.ler().nome(), 'O livro')
        self.escrever(capa='\\documentclass{article}\\title{Só a capa}')
        self.assertEqual(self.ler().nome(), 'meu-livro')

    def bibs(self):
        return [str(b.relative_to(self.pasta)) for b in self.ler().bibs()]

    def test_todos_os_bib_indicados_inclusive_no_estilo_do_livro(self):
        for nome in ('referencias.bib', 'pesquisa/sono.bib', 'pesquisa/metodos.bib', 'esquecido.bib'):
            self.arquivo(nome, '')
        self.arquivo('misc/bibliografia.sty', '\\addbibresource{referencias.bib}\n\\addbibresource[label=x]{pesquisa/sono.bib}\n%\\addbibresource{esquecido.bib}')
        self.escrever(main='\\documentclass{book}\\usepackage{graphicx,misc/bibliografia}\n\\addbibresource{pesquisa/metodos.bib}\n\\addbibresource{sumiu.bib}')
        self.assertEqual(self.bibs(), ['pesquisa/metodos.bib', 'referencias.bib', 'pesquisa/sono.bib'])

    def test_bibtex_antigo_e_nenhum_indicado(self):
        for nome in ('um.bib', 'dois.bib', 'main.bib'):
            self.arquivo(nome, '')
        self.escrever(main='\\documentclass{book}\\bibliography{um,dois,\\jobname}')
        self.assertEqual(self.bibs(), ['um.bib', 'dois.bib', 'main.bib'])
        self.escrever(main='\\documentclass{book}')
        self.assertEqual(self.bibs(), [])


class Texto(Pasta):
    def citacoes(self, tex):
        return [(c['texto'], c['chave'], c['paginas'] and c['paginas'][0]) for c in M.citacoes_do_tex(tex)]

    def test_formas_de_citar(self):
        self.assertEqual(self.citacoes(
            "Diz: ``texto um aqui.''\\footcite[p.~15]{a}\n\n"
            "``texto dois aqui'' (Tradução nossa).\\footcite[§~139. Texto original: \\emph{Text} two here.]{b}\n\n"
            '"texto três aqui"\\footcite[22]{c}, e "outro"\\index{x}\\footcite[cap.~I, p. 44]{d}\n\n'
            "\\enquote{texto \\emph{quatro} aqui}.\\footcite[p.~80--81]{e}\n\n"
            "\\begin{quote}\n\ttexto cinco aqui.\\footcite{f}\n\\end{quote}\n"
            "\\begin{quote}\ntexto seis aqui.\n\\end{quote}\n\\footcite[p.9]{g}\n"
            "Isto é só paráfrase.\\footcite[p.~3]{h}\n% ``comentário velho aqui''\\footcite{i}\n"),
            [('texto um aqui.', 'a', '15'), ('texto dois aqui', 'b', None), ('texto três aqui', 'c', '22'), ('outro', 'd', '44'),
             ('texto quatro aqui', 'e', '80'), ('texto cinco aqui.', 'f', None), ('texto seis aqui.', 'g', '9')])
        self.assertEqual(M.citacoes_do_tex("``dois'' (Tradução nossa).\\footcite[p.~1. Texto original: \\emph{Text} two.]{b}")[0]['original'], 'Text two.')

    def test_citacao_curta_nao_engole_a_anterior(self):
        self.assertEqual(self.citacoes("Ele disse ``primeira coisa'' e explicou.\\footcite[p.~3]{a}"), [])

    def test_limpar_tex(self):
        self.assertEqual(M.limpar_tex("``A \\& B''~\\ldots{} fim---já\\index{Garcia!vida}.\\footcite[p.~2]{x}"), '“A & B” … fim—já.')

    def test_chaves_citadas_ignora_comentario(self):
        with tempfile.TemporaryDirectory() as t:
            (Path(t)/'a.tex').write_text('\\footcite[p.~1]{um}\n%\\footcite{dois}\n\\parencite{tres,quatro} \\footcite[Ver {[...]} b]{cinco}')
            self.assertEqual(E.chaves_citadas(t), {'um', 'tres', 'quatro', 'cinco'})

    def test_arquivo_em_latin1_e_comentarios(self):
        (self.pasta/'velho.tex').write_bytes("``não há solução''\\footcite{a} % ``fora''\\footcite{b}\nx \\\\% ``fora também''\\footcite{c}\n50\\% ``dentro sim''\\footcite{d}".encode('latin-1'))
        self.assertEqual([(c['texto'], c['chave'], c['linha']) for c in self.ler().citacoes()], [('não há solução', 'a', 1), ('dentro sim', 'd', 3)])

    def test_quebra_de_verso_nao_engole_a_palavra_seguinte(self):
        self.assertEqual(M.limpar_tex('Um verso\\\\outro verso\\\\[2pt]fim'), 'Um verso outro verso fim')

    def test_notas_contam_as_parafrases_e_chaves_todos_os_comandos(self):
        self.escrever(main='Paráfrase.\\footcite{a} Outra.\\parencite[p.~2]{b,c}\n\\nocite{d}\n%\\cite{e}')
        m = self.ler()
        self.assertEqual((m.notas(), m.citacoes(), m.chaves()), (2, [], {'a', 'b', 'c', 'd'}))


if __name__ == '__main__':
    unittest.main()
