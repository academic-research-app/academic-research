from contextlib import closing
import os
import sqlite3
import tempfile
import unittest
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch
from academic_research import indexer as A
from academic_research import core as N
from tests.support import banco_teste, inserir


class Atualizacao(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.banco=banco_teste(self.tmp.name)
        self.zotero=Path(self.tmp.name)/'zotero.sqlite'
        with closing(sqlite3.connect(self.zotero)) as c, c:
            c.executescript('''CREATE TABLE items(itemID INTEGER,key TEXT);
              CREATE TABLE collections(collectionID INTEGER,collectionName TEXT);
              CREATE TABLE collectionItems(collectionID INTEGER,itemID INTEGER);
              INSERT INTO items VALUES(1,'AAA');
              INSERT INTO collections VALUES(1,'Teste de coleção');
              INSERT INTO collectionItems VALUES(1,1);''')
        self.pdf=Path(self.tmp.name)/'livro.pdf'
        self.pdf.write_bytes(b'PDF de teste')
        self.meta={'chave':'AAA','titulo':'A frequência','autor':'Silva, Ana','ano':'2020','tipo':'book','pdf':str(self.pdf)}
        inserir(self.banco,'Conteúdo antigo.',pagina=1)
        self.antes=self.zotero.read_bytes()
        for nome,acao in [('todos_com_pdf',lambda _:['AAA']),('metadados',lambda *_:dict(self.meta))]:
            p=patch.object(A.O,nome,side_effect=acao)
            p.start()
            self.addCleanup(p.stop)

    def rodar(self):
        return A.atualizar(banco=self.banco,zotero=self.zotero)

    def extracao(self):
        return 3,1,[(1,1,'Conteúdo novo.','conteud nov'),(2,2,'Texto novo.','text nov')],'portuguese'

    def test_incremental_metadados_colecoes_e_fonte_intacta(self):
        with patch.object(A,'extrair',return_value=self.extracao()) as ex:
            r=self.rodar()
            self.assertEqual(r['novas'],1)
            r=self.rodar()
            self.assertEqual(r['novas'],0)
            self.assertEqual(ex.call_count,1)
            st=self.pdf.stat()
            os.utime(self.pdf, ns=(st.st_atime_ns,st.st_mtime_ns+1000000000))
            self.assertEqual(self.rodar()['novas'],1)
        with N.conectar(self.banco) as c:
            self.assertEqual(c.execute('SELECT count(*) FROM paginas').fetchone()[0],2)
            self.assertEqual(c.execute('SELECT nome FROM colecoes').fetchone()[0],'Teste de coleção')
            self.assertEqual(c.execute('SELECT count(*) FROM paginas_norm').fetchone()[0],2)
        self.assertEqual(self.zotero.read_bytes(),self.antes)
        self.assertEqual(self.pdf.read_bytes(),b'PDF de teste')

    def test_dados_completados_sobrevivem_a_atualizacao(self):
        with patch.object(A, 'extrair', return_value=self.extracao()):
            self.rodar()
            obra = N.listar_obras(self.banco)[0]
            N.guardar_ficha(obra, {'editora': 'Casa Azul', 'subtitulo': 'ensaio', 'chave_bib': 'k'}, self.banco)
            self.assertFalse(A.zotero_mudou('outra assinatura', self.banco, self.zotero))
            self.rodar()
        depois = N.listar_obras(self.banco)[0]
        self.assertEqual((depois['editora'], N.ficha_da(depois)['subtitulo'], depois['titulo']), ('Casa Azul', 'ensaio', obra['titulo']))

    def test_falha_extracao_preserva_paginas(self):
        with patch.object(A,'extrair',side_effect=ValueError('PDF inválido')):
            r=self.rodar()
        self.assertEqual(len(r['erros']),1)
        with N.conectar(self.banco) as c:
            self.assertEqual(c.execute('SELECT texto FROM paginas').fetchone()[0],'Conteúdo antigo.')
        self.assertEqual(self.zotero.read_bytes(),self.antes)

    def test_falha_gravacao_reverte_texto_e_indices(self):
        with patch.object(A,'extrair',return_value=self.extracao()), patch.object(A.N,'normalizar',side_effect=ValueError('Falha simulada de índice')):
            r=self.rodar()
        self.assertEqual(len(r['erros']),1)
        self.assertEqual(N.buscar('conteúdo antigo',banco=self.banco)['total'],1)
        self.assertEqual(N.buscar('conteúdo novo',banco=self.banco)['total'],0)
        with N.conectar(self.banco) as c:
            self.assertEqual(c.execute('SELECT count(*) FROM paginas').fetchone()[0],1)

    def test_exclusao_preserva_cesta_e_remove_indices(self):
        p=N.buscar('conteúdo',banco=self.banco)['passagens'][0]
        N.adicionar(p,self.banco)
        with patch.object(A.O,'todos_com_pdf',return_value=[]):
            self.rodar()
        self.assertEqual(len(N.cesta(self.banco)),1)
        self.assertEqual(N.buscar('conteúdo',banco=self.banco)['total'],0)

    def test_copia_inclui_wal_sem_abrir_fonte(self):
        from contextlib import closing
        with closing(sqlite3.connect(self.zotero)) as fonte:
            fonte.execute('PRAGMA journal_mode=WAL')
            fonte.execute("UPDATE collections SET collectionName='Atualizada no WAL'")
            fonte.commit()
            antes={str(p):p.read_bytes() for p in (self.zotero,Path(str(self.zotero)+'-wal'))}
            destino=Path(self.tmp.name)/'copia.sqlite'
            A.copiar_zotero(self.zotero,destino)
            with closing(sqlite3.connect(destino)) as copia:
                self.assertEqual(copia.execute('SELECT collectionName FROM collections').fetchone()[0],'Atualizada no WAL')
            for caminho,dados in antes.items():
                self.assertEqual(Path(caminho).read_bytes(),dados)

    def test_deteccao_nao_confunde_ano_isolado(self):
        brutos=['Cabeçalho\n2020\nTexto']+['Texto\n'+str(i) for i in range(1,9)]
        paginas, conf=A.numero_impresso(brutos)
        self.assertIsNone(paginas[1])
        self.assertEqual(paginas[5],4)
        self.assertGreater(conf,.4)

    def test_copia_instavel_exige_fechar_zotero(self):
        destino = Path(self.tmp.name)/'instavel.sqlite'
        with patch.object(A, 'assinatura', side_effect=[str(i) for i in range(6)]):
            with self.assertRaisesRegex(ValueError, 'Close Zotero'):
                A.copiar_zotero(self.zotero, destino)

    def test_aviso_ignora_checkpoint_wal_mas_detecta_metadados(self):
        with closing(sqlite3.connect(self.zotero)) as fonte:
            fonte.execute('PRAGMA journal_mode=WAL')
            fonte.execute("UPDATE collections SET collectionName='Coleção no WAL'")
            fonte.commit()
            with patch.object(A,'extrair',return_value=self.extracao()):
                self.rodar()
            gravada = A.assinatura(self.zotero)
            fonte.execute('PRAGMA wal_checkpoint(TRUNCATE)')
            self.assertNotEqual(gravada,A.assinatura(self.zotero))
            antes = {p:p.read_bytes() for p in (self.zotero,Path(str(self.zotero)+'-wal'))}
            self.assertFalse(A.zotero_mudou(gravada,self.banco,self.zotero))
            for p,dados in antes.items():
                self.assertEqual(p.read_bytes(),dados)
            self.meta['titulo'] = 'Título realmente alterado'
            self.assertTrue(A.zotero_mudou(gravada,self.banco,self.zotero))
            self.meta['titulo'] = 'A frequência'
            fonte.execute("UPDATE collections SET collectionName='Coleção alterada'")
            fonte.commit()
            self.assertTrue(A.zotero_mudou(gravada,self.banco,self.zotero))

    def test_aviso_detecta_inclusao_exclusao_pdf_e_campo_removido(self):
        self.meta['editora'] = 'Editora de teste'
        with patch.object(A,'extrair',return_value=self.extracao()):
            self.rodar()
            for chaves in ([],['AAA','BBB']):
                with patch.object(A.O,'todos_com_pdf',return_value=chaves):
                    self.assertTrue(A.zotero_mudou('assinatura antiga',self.banco,self.zotero))
            self.meta.pop('editora')
            self.assertTrue(A.zotero_mudou('assinatura antiga',self.banco,self.zotero))
            self.rodar()
            self.assertFalse(A.zotero_mudou('assinatura antiga',self.banco,self.zotero))
            st = self.pdf.stat()
            os.utime(self.pdf,ns=(st.st_atime_ns,st.st_mtime_ns+1000000000))
            self.assertTrue(A.zotero_mudou('assinatura antiga',self.banco,self.zotero))

    def test_aviso_assinatura_igual_dispensa_copia(self):
        with patch.object(A,'copiar_zotero') as copiar:
            self.assertFalse(A.zotero_mudou(A.assinatura(self.zotero),self.banco,self.zotero))
        copiar.assert_not_called()

    def test_bloqueio_exclusivo_da_fonte_nao_bloqueia_copia(self):
        with closing(sqlite3.connect(self.zotero)) as fonte:
            fonte.execute('BEGIN EXCLUSIVE')
            try:
                with patch.object(A, 'extrair', return_value=self.extracao()):
                    self.assertEqual(self.rodar()['novas'], 1)
            finally:
                fonte.rollback()
        self.assertEqual(self.zotero.read_bytes(), self.antes)

    def test_busca_durante_transacao_de_atualizacao(self):
        gravando, liberar = threading.Event(), threading.Event()
        normalizar = N.normalizar
        def pausar(texto):
            gravando.set()
            if not liberar.wait(5):
                raise RuntimeError('Teste não liberou a escrita')
            return normalizar(texto)
        with patch.object(A, 'extrair', return_value=self.extracao()), patch.object(A.N, 'normalizar', side_effect=pausar):
            with ThreadPoolExecutor(max_workers=1) as pool:
                futuro = pool.submit(self.rodar)
                try:
                    self.assertTrue(gravando.wait(4))
                    self.assertEqual(N.buscar('conteúdo antigo', banco=self.banco)['total'], 1)
                    self.assertEqual(N.buscar('conteúdo novo', banco=self.banco)['total'], 0)
                finally:
                    liberar.set()
                self.assertEqual(futuro.result(timeout=4)['novas'], 1)
        self.assertEqual(N.buscar('conteúdo novo', banco=self.banco)['total'], 1)

    def test_pdf_fonte_ausente_mensagem_clara(self):
        with self.assertRaisesRegex(ValueError,'not found'):
            A.atualizar(banco=self.banco,zotero=Path(self.tmp.name)/'ausente.sqlite')
