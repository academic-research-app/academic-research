"""Literal conversion, typography, conservative limits and export."""
import tempfile
import unittest
from pathlib import Path

from academic_research import tex as T
from academic_research import pdf_text as PDF
from academic_research import core as N
from academic_research import export as E
from tests.support import banco_teste, inserir


class Conversao(unittest.TestCase):
    def test_marcador_de_lista_nao_vira_aspas(self):
        self.assertEqual(T.texto_simples('as necessidades. » Validade é isso.\n• Outro item'), 'as necessidades. Validade é isso. Outro item')
        self.assertEqual(T.texto_simples('ele disse « sim » e saiu'), 'ele disse « sim » e saiu')
        self.assertEqual(T.texto_simples('o livro» fechou'), 'o livro» fechou')

    def test_todos_especiais_literal_uma_so_passagem(self):
        self.assertEqual(T.converter('\\ & % $ # _ { } ~ ^'),
                         r'\textbackslash{} \& \% \$ \# \_ \{ \} \textasciitilde{} \textasciicircum{}')
        self.assertEqual(T.converter(r'\input{arquivo}'), r'\textbackslash{}input\{arquivo\}')

    def test_aspas_apostrofos_ligaduras_e_acentos(self):
        self.assertEqual(T.converter('“assim” ‘assim’ «assim» d’água ﬁ ﬂ ﬀ ﬃ ﬄ ﬅ ﬆ ac\u0327a\u0303o'),
                         '\"assim\" \'assim\' \"assim\" d\'água fi fl ff ffi ffl st st ação')
        # NFKC is not applied to the whole text: exponents and other symbols stay intact.
        self.assertEqual(T.converter('x² ½'), 'x² ½')

    def test_travessoes_reticencias_nbsp_e_til_literal(self):
        self.assertEqual(T.converter('– — … a\u00a0b c\u202fd ~'),
                         r'-- --- \ldots{} a~b c~d \textasciitilde{}')

    def test_linhas_sem_inventar_maiusculas_e_sem_unir_blocos(self):
        self.assertEqual(T.converter(' frequ-\r\nência   continua.\nmais texto\n\nfim-\n\nOutro bloco'),
                         'frequência continua. mais texto fim- Outro bloco')
        self.assertEqual(T.converter('fre\u00adquência fre\u00ad\nquência'), 'frequência frequência')
        self.assertEqual(T.converter('com-\npreen-\nsão'), 'compreensão')

    def test_hifen_composto_com_e_sem_dicionario(self):
        self.assertEqual(T.converter('além-\nfronteira bem-\nestar'), 'além-fronteira bem-estar')
        self.assertEqual(T.converter('guarda-\nchuva frequ-\nência', {'guarda-chuva', 'frequência'}),
                         'guarda-chuva frequência')
        self.assertEqual(T.converter('trans-\nformar', {'transformar'}), 'transformar')
        self.assertEqual(T.converter('guarda-chuva já inteiro'), 'guarda-chuva já inteiro')
        self.assertEqual(T.converter('guarda-\nchuva arco-\níris'), 'guarda-chuva arco-íris')
        self.assertEqual(T.converter('anti-\nherói', {'anti-herói', 'antiherói'}), 'anti-herói')

    def test_marcadores_de_corte_opcionais(self):
        self.assertEqual(T.converter('trecho', corte_inicio=True, corte_fim=True), r'[\ldots] trecho [\ldots]')
        self.assertEqual(T.converter('Trecho completo.'), 'Trecho completo.')
        self.assertEqual(T.converter('', corte_inicio=True, corte_fim=True), '')

    def test_citacoes_curta_bloco_e_pagina_desconhecida(self):
        nota = r'\footcite[p.~?]{chave2020}'
        self.assertEqual(T.citar('A & B…', nota), '"A \\& B"'+nota)
        self.assertEqual(T.citar('A & B…', nota, bloco=True),
                         '\\begin{quote}\nA \\& B'+nota+'\n\\end{quote}')
        self.assertEqual(T.citar('', nota), '')

    def test_aspas_internas_nao_fecham_citacao_curta_ativa(self):
        nota = r'\footcite[p.~41]{obra}'
        self.assertEqual(T.citar('A “vida” continua.', nota), r'"A \enquote{vida} continua."'+nota)
        self.assertEqual(T.citar('a “vida', nota), r'"a \textquotedbl{}vida"'+nota)
        self.assertEqual(T.citar('“A & B”', nota), r'"\enquote{A \& B}"'+nota)
        self.assertEqual(T.converter('A “vida” continua.'), 'A "vida" continua.')
        self.assertEqual(T.citar('a “vida', nota, bloco=True),
                         '\\begin{quote}\na \\textquotedbl{}vida'+nota+'\n\\end{quote}')

    def test_texto_simples_nao_escapa_e_nao_converte_tipografia(self):
        self.assertEqual(T.texto_simples('“A & B”\n… — fi\u00adnal'), '“A & B” … — final')
        self.assertEqual(T.converter('42\n\fTexto.\n51\n\fContinua.'), 'Texto. Continua.')
        self.assertEqual(T.converter('Temos\n42\nexemplos.'), 'Temos 42 exemplos.')

    def test_cabecalho_e_paginacao_so_nas_margens_da_selecao(self):
        partes = [('A obra', .02), ('civil', .04), ('Texto de estudo.', .30), ('42', .50), ('xii', .96)]
        palavras, texto = [], ''
        for i, (linha, y) in enumerate(partes):
            if texto:
                texto += '\n'
            inicio = len(texto)
            texto += linha
            palavras.append(PDF.Palavra(linha, (.1, y, .8, y+.015), inicio, len(texto), i, i))
        pagina = PDF.TextoPagina(texto, tuple(palavras))
        self.assertEqual(pagina.selecionado(0, len(texto), cabecalhos=('A obra',)), 'civil Texto de estudo. 42')
        # A partial selection of the header is not discarded.
        self.assertEqual(pagina.selecionado(2, 6, cabecalhos=('A obra',)), 'obra')
        self.assertIn('A obra', pagina.selecionado(0, len(texto)))


class BancoEExportacao(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.banco = banco_teste(self.tmp.name)
        self.bib = Path(self.tmp.name)/'local.bib'
        self.bib.write_text('@book{atual,title={A frequência},author={Silva, Ana},date={2020}}')
        self.obra = N.listar_obras(self.banco)[0]

    def test_dicionario_da_obra_confere_tokens_inteiros_e_nao_subpalavras(self):
        inserir(self.banco, 'Um guarda-chuva. A frequência permanece. Antitransformar.')
        inserir(self.banco, 'Uma forma além-fronteira.', obra=2)
        texto = 'guarda-\nchuva frequ-\nência trans-\nformar além-\nfronteira'
        vocabulario = N.vocabulario_copia(texto, 1, self.banco)
        self.assertEqual(vocabulario, {'guarda-chuva', 'frequência'})
        self.assertEqual(T.converter(texto, vocabulario), 'guarda-chuva frequência transformar além-fronteira')

    def test_cesta_exporta_trechos_convertidos_e_mantem_notas_bib_md(self):
        inserir(self.banco, 'guarda-chuva')
        item = {'obra': self.obra, 'pdf_pag': 1, 'impressa': 'iv',
                'trecho': '“A & B” guarda-\nchuva …', 'anotacao': 'Nota pessoal'}
        r = E.gerar([item], self.bib, banco=self.banco)
        self.assertEqual(r['trechos_tex'], r'"\enquote{A \& B} guarda-chuva"'+r'\footcite[p.~iv]{atual}')
        self.assertEqual(r['tex'], r'\footcite[p.~iv]{atual}')
        self.assertEqual(r['bib'], '')
        self.assertIn('Nota pessoal', r['md'])
        item['impressa'] = ''
        r = E.gerar([item], self.bib, banco=self.banco, corte_inicio=True)
        self.assertIn(r'"[\ldots] \enquote{A \& B}', r['trechos_tex'])
        self.assertTrue(r['trechos_tex'].endswith(r'\footcite[p.~?]{atual}'))

class ReticenciasDasPontas(unittest.TestCase):
    def test_corte_do_resumo_da_busca_nao_vira_ldots(self):
        r = T.citar("… agora a importância da estatística … ponderando-lhes a …", r"\footcite[p.~80]{silva2019}")
        self.assertTrue(r.startswith('"agora'))
        self.assertTrue(r.endswith('a"' + r"\footcite[p.~80]{silva2019}"))
        self.assertIn(r"\ldots{}", r)  # an ellipsis in the middle of the original text stays
        self.assertNotIn(r'"\ldots', r)

    def test_pontas_sem_reticencias_com_tres_pontos(self):
        self.assertEqual(T.converter("... texto ..."), "texto")



