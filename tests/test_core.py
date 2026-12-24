import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from academic_research import core as N
from academic_research import words as P
from academic_research import export as E
from tests.support import banco_teste, inserir


class Nucleo(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.banco = banco_teste(self.tmp.name)
        self.sin = Path(self.tmp.name)/'sinonimos.txt'
        self.sin.write_text('norma, critério\nfrequência, vida interior\n',encoding='utf-8')
        self.patch = patch.object(P,'SINONIMOS',self.sin)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def buscar(self,t,**kw):
        return N.buscar(t,banco=self.banco,**kw)

    def test_radical_flexoes(self):
        self.assertEqual(P.radical('pensamentos'),P.radical('pensamento'))
        inserir(self.banco,'Os pensamentos surgiram.')
        self.assertEqual(self.buscar('pensamento')['total'],1)

    def test_sinonimo_editavel_e_desligavel(self):
        inserir(self.banco,'O critério é um fato.')
        self.assertEqual(self.buscar('norma')['total'],1)
        self.assertEqual(self.buscar('norma',desligados={'norma'})['total'],0)
        self.sin.write_text('norma, passagem\n',encoding='utf-8')
        self.assertEqual(self.buscar('norma')['total'],0)

    def test_sinonimo_composto(self):
        inserir(self.banco,'A vida interior existe.')
        self.assertEqual(self.buscar('frequência')['total'],1)

    def test_proximidade_e_ordem(self):
        inserir(self.banco,'A norma e a frequência.',pagina=1)
        inserir(self.banco,'Norma '+('palavra '*30)+'frequência.',pagina=2)
        r=self.buscar('norma frequência',largura=6)
        self.assertEqual(r['total'],2)
        self.assertTrue(r['passagens'][0]['perto'])
        self.assertFalse(r['passagens'][1]['perto'])
        self.assertEqual(r['livros'][0]['proximas'],1)

    def test_frase_exata_nao_aceita_flexao_nem_intervalo(self):
        inserir(self.banco,'O pensamento livre floresce.',pagina=1)
        inserir(self.banco,'Os pensamentos livres florescem.',pagina=2)
        inserir(self.banco,'O pensamento é livre.',pagina=3)
        r=self.buscar('"pensamento livre"')
        self.assertEqual(r['total'],1)
        self.assertEqual(r['passagens'][0]['pdf_pag'],1)

    def test_tokeniza_so_as_passagens_exibidas_com_contagens_completas(self):
        for pagina in range(1, 321):
            inserir(self.banco, 'A frequência existe.', pagina=pagina)
        with patch.object(P, 'palavras_com_posicao', wraps=P.palavras_com_posicao) as tokenizar:
            r = self.buscar('frequência', limite=7)
        self.assertEqual(r['total'], 320)
        self.assertEqual(r['livros'][0]['paginas'], 320)
        self.assertEqual(r['livros'][0]['proximas'], 320)
        self.assertEqual(len(r['passagens']), 7)
        self.assertLessEqual(tokenizar.call_count, 7)

    def test_candidato_fts_com_hifen_sem_posicao_e_ignorado(self):
        inserir(self.banco, 'A conhece-frequência existe.')
        self.assertEqual(self.buscar('frequência')['total'], 0)

    def test_filtros_combinados(self):
        inserir(self.banco,'A frequência existe.')
        inserir(self.banco,'A frequência existe.',obra=2)
        with N.conectar(self.banco) as c:
            c.execute('INSERT INTO colecoes VALUES(1,?)',('Métodos',))
        for filtro in ({'obras':[1]}, {'autor':'Silva'}, {'ano':'2020'}, {'citadas':True}, {'colecao':'Métodos'}):
            self.assertEqual(self.buscar('frequência',filtros=filtro)['total'],1)
        self.assertEqual(self.buscar('frequência',filtros={'autor':'Souza','ano':'2020'})['total'],0)

    def test_entrada_vazia_e_caracteres_fts(self):
        self.assertEqual(self.buscar('de a e')['total'],0)
        self.assertEqual(self.buscar('" OR * : -')['total'],0)

    def test_intervalo_ano_inclusivo_aberto_e_ano_desconhecido(self):
        inserir(self.banco, 'Frequência.', obra=1)
        inserir(self.banco, 'Frequência.', obra=2)
        self.assertEqual(self.buscar('frequência', filtros={'ano_de':2020,'ano_ate':2021})['total'],2)
        self.assertEqual(self.buscar('frequência', filtros={'ano_ate':2020})['total'],1)
        self.assertEqual(self.buscar('frequência', filtros={'ano_de':2021})['total'],1)
        with self.assertRaises(ValueError):
            self.buscar('frequência', filtros={'ano_de':2022,'ano_ate':2020})
        with N.conectar(self.banco) as c:
            c.execute("UPDATE obras SET ano='s.d.' WHERE id=1")
            c.execute("UPDATE obras SET ano='2021-05-01' WHERE id=2")
        self.assertEqual(self.buscar('frequência', filtros={'ano_de':1900,'ano_ate':2021})['total'],1)
        self.assertEqual(self.buscar('frequência')['total'],2)

    def test_correcao_rapida_preserva_antes_substitui_depois_e_cesta(self):
        inserir(self.banco, 'Frequência.', pagina=3)
        p = self.buscar('frequência')['passagens'][0]
        N.adicionar(p, self.banco)
        N.salvar_faixas(1, [(1,2,4),(3,5,10)], self.banco)
        N.corrigir_daqui(1, 4, 2, self.banco)
        with N.conectar(self.banco) as c:
            self.assertEqual([tuple(r) for r in c.execute('SELECT inicio,fim,deslocamento FROM faixas ORDER BY inicio')], [(1,2,4),(3,3,10),(4,5,-2)])
            self.assertEqual(N.pagina_impressa(c,1,5,None),'3')
        self.assertEqual(N.cesta(self.banco)[0]['impressa'],p['impressa'])
        with self.assertRaises(ValueError):
            N.corrigir_daqui(1, 8, 2, self.banco)
        self.assertEqual(self.buscar('frequência')['passagens'][0]['impressa'],'13')

    def test_sinonimos_backup_e_troca_atomica(self):
        anterior = self.sin.read_bytes()
        P.salvar_sinonimos('norma, passagem', self.sin)
        self.assertEqual(self.sin.with_suffix('.txt.bak').read_bytes(), anterior)
        self.assertEqual(self.sin.read_text(), 'norma, passagem\n')
        inserir(self.banco, 'Uma passagem.')
        self.assertEqual(self.buscar('norma')['total'],1)

    def test_falha_ao_salvar_sinonimos_preserva_original_e_limpa_temporario(self):
        anterior = self.sin.read_bytes()
        substituir = Path.replace
        def falhar(origem, destino):
            if destino == self.sin:
                raise OSError('Falha simulada')
            return substituir(origem, destino)
        with patch.object(Path, 'replace', falhar), self.assertRaises(OSError):
            P.salvar_sinonimos('outro, grupo', self.sin)
        self.assertEqual(self.sin.read_bytes(), anterior)
        self.assertEqual(self.sin.with_suffix('.txt.bak').read_bytes(), anterior)
        self.assertEqual(len(list(self.sin.parent.glob('sinonimos.txt.*'))),1)

    def test_trecho_parecido_acha_a_melhor_janela(self):
        b = ('zero um dois tres quatro cinco seis sete oito nove '*6+'a concordancia geral entre as avaliacoes feitas').split()
        a = 'a concordancia que ha entre as avaliacoes'.split()
        nota, i, f = N.trecho_parecido(a, b)
        self.assertGreater(nota, .7)
        self.assertEqual(' '.join(b[i:f]), 'a concordancia geral entre as avaliacoes')
        # What differs at the end still appears in the original.
        b = 'antes disso crer e expressao dos legitimos valores da nota em si mesma admitir'.split()
        _, i, f = N.trecho_parecido('crer e expressao dos legitimos valores da nota se encontram embrionarios'.split(), b)
        self.assertEqual(' '.join(b[i:f]), 'crer e expressao dos legitimos valores da nota em si mesma')
        self.assertEqual(N.trecho_parecido(a, 'nada em comum aqui'.split()), (0, 0, 0))

    def test_faixas_persistem_e_rejeitam_sobreposicao(self):
        inserir(self.banco,'A frequência existe.',pagina=4)
        N.salvar_faixas(1,[(3,5,-2)],self.banco)
        self.assertEqual(self.buscar('frequência')['passagens'][0]['impressa'],'2')
        with self.assertRaises(ValueError):
            N.salvar_faixas(1,[(1,4,0),(3,5,0)],self.banco)
        self.assertEqual(self.buscar('frequência')['passagens'][0]['impressa'],'2')

    def test_cesta_persistente_duplicata_e_anotacao(self):
        inserir(self.banco,'A frequência existe.')
        p=self.buscar('frequência')['passagens'][0]
        N.adicionar(p,self.banco)
        N.adicionar(p,self.banco)
        with N.conectar(self.banco) as c:
            c.execute("UPDATE cesta SET impressa='iv',anotacao='Minha nota'")
        itens=N.cesta(self.banco)
        self.assertEqual(len(itens),1)
        self.assertEqual(itens[0]['impressa'],'iv')
        self.assertEqual(itens[0]['anotacao'],'Minha nota')

    def test_conferencia_normalizada_e_hifenizacao(self):
        inserir(self.banco,'A frequência permanece além da norma.')
        r=N.conferir('A FREQU-\nÊNCIA permanece alem da norma',self.banco)
        self.assertTrue(r[0]['exata'])
        self.assertEqual(r[0]['trecho'],'A frequência permanece além da norma')

    def test_conferencia_original_hifenizado_preserva_recorte_inteiro(self):
        texto = 'Introdução. A frequ-\nência permanece além da norma. Final.'
        inserir(self.banco, texto)
        r = N.conferir('A frequência permanece além da norma', self.banco)
        self.assertTrue(r[0]['exata'])
        self.assertEqual(r[0]['trecho'], 'A frequ-\nência permanece além da norma')

    def test_conferencia_palavra_repetida_e_radicais_curtos(self):
        inserir(self.banco, 'Vida anterior. A vida após a norma existe. Eu sou o que sou.')
        r = N.conferir('A vida após a norma existe', self.banco)
        self.assertEqual(r[0]['trecho'], 'A vida após a norma existe')
        self.assertTrue(N.conferir('eu sou o que sou', self.banco)[0]['exata'])

    def test_busca_mantem_retrato_quando_escrita_confirma_antes_do_recorte(self):
        inserir(self.banco, 'A frequência antiga permanece.')
        def gravar(palavra):
            with N.conectar(self.banco) as c:
                c.execute('UPDATE paginas SET texto=?', (f'A frequência {palavra} permanece.',))
                c.execute('UPDATE paginas_fts SET stems=?', (' '.join(P.radicais(f'A frequência {palavra} permanece.')),))
        # One word is only counted; several are measured by their distance. Each path is interrupted by a writer.
        for consulta, passo in (('frequência', 'separar'), ('frequência permanece', 'melhor_janela')):
            with self.subTest(consulta):
                gravar('antiga')
                original = getattr(P, passo)
                def escrever(*args):
                    gravar('nova')
                    return original(*args)
                with patch.object(P, passo, side_effect=escrever) as interrompido:
                    r = self.buscar(consulta)
                interrompido.assert_called()
                self.assertIn('antiga', r['passagens'][0]['trecho'])
                self.assertIn('nova', self.buscar(consulta)['passagens'][0]['trecho'])

    def test_conferencia_sem_acento_independe_do_radical(self):
        inserir(self.banco,'A evolução da educação continua.')
        r=N.conferir('A EVOLUCAO da EDUCACAO continua',self.banco)
        self.assertTrue(r[0]['exata'])

    def test_conferencia_hifen_interno(self):
        inserir(self.banco,'O custo-benefício permite escolhas.')
        r=N.conferir('o custo beneficio permite escolhas',self.banco)
        self.assertTrue(r[0]['exata'])
        self.assertEqual(r[0]['trecho'],'O custo-benefício permite escolhas')

    def test_conferencia_aproximada(self):
        inserir(self.banco,'A frequência permanece além da norma.')
        r=N.conferir('A frequência continua além da norma',self.banco)
        self.assertTrue(r)
        self.assertFalse(r[0]['exata'])
        self.assertGreaterEqual(r[0]['score'],.68)

    def test_conferencia_nao_confunde_subpalavras(self):
        inserir(self.banco,'A casa inteira existe.')
        self.assertEqual(N.conferir('a asa inteira',self.banco),[])


class Bibliografia(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.bib=Path(self.tmp.name)/'livro.bib'
        self.bib.write_text('@book{jaExiste, title={A {frequência}}, author={Silva, Ana}, date={2020}}',encoding='utf-8')
        self.obra={'id':1,'chave':'AAA','titulo':'A frequência','autor':'Silva, Ana','ano':'2020','tipo':'book','bibkey':'jaExiste'}
        self.item={'obra':self.obra,'pdf_pag':8,'impressa':'5','trecho':'Breve passagem.','anotacao':'Nota do capítulo'}

    def test_parser_chaves_aninhadas_e_aspas(self):
        registros=E.entradas(self.bib.read_text()+'\n@article{outra,title="Título",year=2021,author={Souza, Bruno}}')
        self.assertEqual(len(registros),2)
        self.assertEqual(registros[0][1]['title'],'A {frequência}')
        self.assertEqual(registros[1][1]['year'],'2021')

    def test_exporta_somente_novas_deduplica(self):
        r=E.gerar([self.item],self.bib)
        self.assertEqual(r['bib'],'')
        self.assertEqual(r['tex'],r'\footcite[p.~5]{jaExiste}')
        self.obra['titulo']='Nova obra'
        r=E.gerar([self.item,self.item],self.bib)
        self.assertEqual(r['bib'].count('@book'),1)
        self.assertNotIn('@book{jaExiste,',r['bib'])
        self.assertIn('Nota do capítulo',r['md'])
        self.assertEqual(self.bib.read_text().count('@book'),1)

    def test_exportacao_rele_bibliografia_em_cada_chamada(self):
        self.assertEqual(E.gerar([self.item], self.bib)['bib'], '')
        self.bib.write_text('', encoding='utf-8')
        self.assertIn('@book{', E.gerar([self.item], self.bib)['bib'])
        self.bib.write_text('@book{atualizada,title={A frequência},author={Silva, Ana},date={2020}}', encoding='utf-8')
        r = E.gerar([self.item], self.bib)
        self.assertEqual(r['bib'], '')
        self.assertIn('{atualizada}', r['tex'])

    def test_copia_direta_rele_chave_e_bib_mesmo_para_obra_existente(self):
        self.item['impressa'] = ''
        r = E.copiar_passagem(self.item, self.bib)
        self.assertTrue(r['existe'])
        self.assertEqual(r['tex'],r'\footcite[p.~?]{jaExiste}')
        self.assertIn('@book{jaExiste,',r['bib'])
        self.bib.write_text('@book{chaveNova,title={A frequência},author={Silva, Ana},date={2020}}')
        r = E.copiar_passagem(self.item, self.bib)
        self.assertEqual(r['chave'],'chaveNova')
        self.assertEqual(r['tex'],E.gerar([self.item],self.bib)['tex'])
        self.bib.write_text('')
        self.assertFalse(E.copiar_passagem(self.item,self.bib)['existe'])

    def test_copia_direta_colisao_de_chave_e_escape(self):
        self.obra['titulo'] = 'Outra & obra'
        r = E.copiar_passagem(self.item,self.bib)
        self.assertNotEqual(r['chave'],'jaExiste')
        self.assertIn(r'Outra \& obra',r['bib'])
        self.assertEqual(r['tex'],E.gerar([self.item],self.bib)['tex'])

    def test_edicoes_diferentes_nao_se_confundem(self):
        self.obra['ano']='2022'
        self.assertIsNone(E.existente(self.obra,E.entradas(self.bib.read_text())))

    def test_edicao_e_tradutor_distintos_mesmo_ano(self):
        registros=E.entradas('@book{ed1,title={A frequência},author={Silva, Ana},date={2020},edition={2},translator={Costa, Maria}}')
        self.obra['edicao']='3'
        self.assertIsNone(E.existente(self.obra,registros))
        self.obra['edicao']='2'
        self.obra['tradutor']='Mota, João'
        self.assertIsNone(E.existente(self.obra,registros))

    def test_titulo_igual_nao_reutiliza_chave_de_outro_autor(self):
        self.obra['autor'] = 'Souza, Bruno'
        r = E.gerar([self.item], self.bib)
        self.assertIn('@book{', r['bib'])
        self.assertNotIn('{jaExiste}', r['tex'])

    def test_sobrenome_nao_pode_ser_subpalavra(self):
        self.obra['autor'] = 'Silva, Ana'
        registros = E.entradas('@book{outro,title={A frequência},author={Silvano, Bruno},date={2020}}')
        self.assertIsNone(E.existente(self.obra, registros))

    def test_pagina_desconhecida_exporta_interrogacao(self):
        self.item['impressa'] = ''
        self.assertEqual(E.gerar([self.item], self.bib)['tex'], r'\footcite[p.~?]{jaExiste}')

    def test_capitulo_e_intervalo_biblatex(self):
        self.obra.update(tipo='bookSection',titulo='Capítulo de teste',livro='Livro de teste',paginas='10--14')
        r=E.gerar([self.item],self.bib)
        self.assertIn('@incollection{',r['bib'])
        self.assertIn('booktitle = {Livro de teste}',r['bib'])
        self.assertIn('pages = {10--14}',r['bib'])

    def test_comentario_nao_vira_entrada_existente(self):
        self.assertEqual(E.entradas('% @book{fantasma,title={Ignorar}}'),[])

    def test_escapa_campos_latex(self):
        self.obra['titulo']='Texto & outra_obra 10%'
        r=E.gerar([self.item],self.bib)
        self.assertIn(r'Texto \& outra\_obra 10\%',r['bib'])


if __name__=='__main__':
    unittest.main()
