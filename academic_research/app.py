#!/usr/bin/env python3
"""The Academic Research window. All processing is local."""
import json
import logging
import os
import shutil
import sys
import uuid
from collections import Counter
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, QRunnable, QSettings, Qt, QThreadPool, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QComboBox, QCompleter, QFileDialog, QFormLayout,
    QFrame, QGridLayout, QHBoxLayout, QHeaderView, QLineEdit, QMainWindow, QMenu, QMessageBox,
    QPlainTextEdit, QProgressBar, QSpinBox, QSplitter, QStackedWidget, QTabWidget, QTextBrowser, QToolButton,
    QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget, QWidgetAction, QButtonGroup)

from . import indexer as A
from . import widgets as C
from . import checking as L
from . import manuscript as M
from . import dialogs as D
from . import folders as G
from . import backup as K
from . import editor as V
from . import main_menu as U
from . import recognition as R
from . import report as Y
from . import highlights as H
from . import record as F
from . import zotero as O
from . import export as E
from . import core as N
from . import tex as T
from . import unquoted as Q
from .widgets import botao, rotulo, tema_claro
from .reader import radicais_do_trecho
from .pdf_engine import Motor
from . import __version__, settings as S
from .i18n import number, tr, trn
from .reader_panel import PainelLeitor
from .highlights_panel import PainelGrifos

# Position of each tab, also used by the shortcuts Ctrl+1 to Ctrl+5.
BUSCA, GRIFOS, CESTA, CONFERIR, ACERVO = range(5)


def criar_atalho(pasta=None, comando=None):
    """Adds the application to the desktop menu of the current user."""
    pasta = Path(pasta or Path(os.environ.get('XDG_DATA_HOME') or Path.home()/'.local/share')/'applications')
    exe = str(comando or shutil.which('academic-research') or Path(sys.argv[0]).resolve())
    for sinal in ('\\', '"', '`', '$'):
        exe = exe.replace(sinal, '\\'+sinal)
    exe = exe.replace('%', '%%')
    texto = (S.HERE/'academic-research.desktop').read_text(encoding='utf-8')
    texto = texto.replace('Exec=academic-research', f'Exec="{exe}"').replace('Icon=academic-research', f'Icon={S.ICON}')
    pasta.mkdir(parents=True, exist_ok=True)
    caminho = pasta/'academic-research.desktop'
    caminho.write_text(texto, encoding='utf-8')
    return caminho


def curto(texto, tamanho=42):
    return texto if len(texto) < tamanho else texto[:tamanho-2].rstrip()+'…'


def identidade_aplicativo(app):
    app.setApplicationName('academic-research')
    app.setApplicationDisplayName('Academic Research')
    QGuiApplication.setDesktopFileName('academic-research')
    app.setWindowIcon(QIcon(str(S.ICON)))
    if sys.platform.startswith('linux'):
        # Linux limits comm/PR_SET_NAME to 15 bytes (academic-research has 17).
        import ctypes
        libc = ctypes.CDLL(None, use_errno=True)
        if libc.prctl(15, b'academic-research', 0, 0, 0) != 0:
            logging.warning('Could not change the short process name')


class Sinais(QObject):
    resultado = Signal(object)
    erro = Signal(str)
    progresso = Signal(int, str)
    fim = Signal()


class Tarefa(QRunnable):
    def __init__(self, funcao):
        super().__init__()
        self.funcao = funcao
        self.sinais = Sinais()

    def run(self):
        try:
            try:
                self.sinais.resultado.emit(self.funcao(self.sinais.progresso.emit))
            except RuntimeError:
                raise
            except Exception as e:
                logging.exception('Failure in a local operation')
                self.sinais.erro.emit(str(e) or type(e).__name__)
            finally:
                self.sinais.fim.emit()
        except RuntimeError:
            logging.warning('The window closed before the operation finished')


@lru_cache(maxsize=20000)
def _para_ordenar(texto):
    return N.P.sem_acento(texto).casefold()


class LinhaOrdenavel(QTreeWidgetItem):
    """A table row that sorts by value, not by how the text looks."""
    def __lt__(self, outra):
        col = self.treeWidget().sortColumn() if self.treeWidget() else 0
        a, b = self.data(col, Qt.UserRole+1), outra.data(col, Qt.UserRole+1)
        if a is None or b is None:
            return _para_ordenar(self.text(col)) < _para_ordenar(outra.text(col))
        return a < b


class Janela(QMainWindow):
    def __init__(self, banco=N.BANCO, config=None):
        super().__init__()
        tema_claro(QApplication.instance())
        self.banco = banco
        config = Path(config) if config else Path(banco).parent/'window.ini'
        config.parent.mkdir(parents=True, exist_ok=True)
        self.config = QSettings(str(config), QSettings.IniFormat)
        N.iniciar(banco)
        self.setWindowIcon(QIcon(str(S.ICON)))
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(3)
        self.tarefas = {}
        self.fechando = False
        self.atualizando = self.reconhecendo = self.parar = False
        self.reconhecidas, self.a_reconhecer = set(), set()  # scanned works: already with text; still without it
        self.passagem = None                 # the last passage opened, from any tab
        self.sem_numero, self.numerando = set(), False       # works without printed numbers; asking for them one by one
        self.sem_pagina = None               # (work, function) of the citation copied as “p. ?”
        self.resultados = []
        self.resultado = None
        self.contexto = None
        self.obras = []
        self.busca_versao = self.livro_versao = self.conferencia_versao = 0
        self.desligados = set()
        self.obras_escolhidas = set()
        self.livro_filtrado = None
        self.cache_vocabulario = {}
        self.cache_registros = (None, [])
        self.situacoes = {}
        self.leitura = None                  # what the .tex files of the manuscript have, or None until they are read
        self.leitura_versao = 0
        self.procura_texto = None, H.NoTexto('')
        self.registros_vistos = []           # the .bib entries that were valid in the last reading
        self.resultados_livro = {}           # identity of the quotation -> result of the last check
        self.sem_aspas = None                # passages with the words of a PDF and no quotation marks, or None until they are looked for
        self.conferindo = None
        self.onde = ('acervo', set())        # where to look for the pasted quotation: library, cited works or chosen works
        self.restaurar_manuscritos()

        self.motor = Motor(2)
        self.painel = PainelLeitor(self.motor)
        self.leitor = self.painel.leitor
        self.abas = QTabWidget()
        self.abas.setDocumentMode(True)
        self.abas.tabBar().setDrawBase(False)
        self.abas.setMinimumWidth(430)
        self.bt_menu = U.criar_menu(self)
        canto = QWidget()
        canto.setAutoFillBackground(True)            # covers the line that the style draws under the corner
        cl = QHBoxLayout(canto)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.addWidget(self.bt_menu)
        self.abas.setCornerWidget(canto)
        self.construir_busca()
        self.grifos = PainelGrifos(self)
        self.abas.addTab(self.grifos, tr('Highlights'))
        self.construir_cesta()
        self.construir_conferencia()
        self.construir_acervo()
        self.divisor = QSplitter(Qt.Horizontal)
        self.divisor.setChildrenCollapsible(False)
        self.divisor.addWidget(self.abas)
        self.divisor.addWidget(self.painel)
        self.divisor.setStretchFactor(0, 0)
        self.divisor.setStretchFactor(1, 1)
        central = QWidget()
        lay = QVBoxLayout(central)
        lay.setContentsMargins(12, 6, 12, 12)
        lay.addWidget(self.divisor)
        self.setCentralWidget(central)
        self.setAcceptDrops(True)                      # PDFs and folders dragged from the file manager

        self.recado = C.Recado(self)

        self.ligar_leitor()
        self.criar_atalhos()
        self.carregar_acervo()
        self.carregar_cesta()
        self.grifos.carregar()
        self.restaurar_janela()
        self.assinatura_conferida, self.verificando, self.pedido_fontes, self.ciclos, self.ultimo_aviso = None, False, 0, 0, None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.verificar_fontes)
        self.timer.start(30000)
        self.timer_copias = QTimer(self)
        self.timer_copias.timeout.connect(self.copiar_trabalho)
        self.timer_copias.start(10*60000)
        self.verificar_fontes()
        self.reler_manuscrito()
        self.consulta.setFocus()

    # ---------- infrastructure ----------
    def ligar_leitor(self):
        self.painel.leitor.reconhecida = lambda obra, p: R.pagina(obra, p, self.banco)
        p = self.painel
        p.alternar_lateral.connect(self.alternar_lateral)
        p.pedir_impressa.connect(self.ir_para_impressa)
        p.corrigir_daqui.connect(lambda pdf, n: self.proteger(lambda: self.corrigir_daqui(pdf, n)))
        p.numerar_tudo.connect(lambda pdf, n: self.proteger(lambda: self.numerar_tudo(pdf, n)))
        p.abrir_faixas.connect(self.corrigir_paginas)
        p.pesquisar_neste.connect(lambda: self.leitor.obra and self.pesquisar_em(self.leitor.obra))
        p.pedir_sumario.connect(self.ler_sumario)
        p.selecao.pedido.connect(self.acao_da_selecao)
        p.selecao.grifar.connect(self.grifos.grifar)
        p.selecao.paleta.usar(self.config.value('cor_grifo') or C.PADRAO)
        p.grifo.pedido.connect(self.grifos.acao_da_barra)
        p.grifo.colorir.connect(lambda cor: self.grifos.colorir(cor, p.grifo.ident) or p.grifo.paleta.usar(cor))
        self.leitor.grifo_clicado.connect(self.grifos.clicou)
        self.leitor.pagina_mudou.connect(lambda _: self.atualizar_impressa())
        self.leitor.pedido_copia.connect(self.copiar_texto_leitor)
        self.leitor.pedido_menu.connect(self.menu_leitor)
        self.leitor.falhou.connect(lambda e: self.recado.mostrar(e))
        # The menu is rebuilt when opened: the situation may have changed in another program.
        p.menu_bib.aboutToShow.connect(self.montar_menu_bib)

    def criar_atalhos(self):
        def atalho(teclas, acao):
            s = QShortcut(QKeySequence(teclas), self)
            s.activated.connect(acao)
        for teclas in ('Ctrl+F', 'Ctrl+L', 'Ctrl+K'):
            atalho(teclas, self.focar_busca)
        atalho('F3', lambda: self.andar_passagem(1))
        atalho('Shift+F3', lambda: self.andar_passagem(-1))
        atalho('Ctrl+D', self.adicionar_o_que_estiver)
        atalho('Ctrl+H', self.grifos.grifar)
        atalho('Ctrl+Shift+C', self.copiar_o_que_estiver)
        for t in ('Ctrl++', 'Ctrl+='):
            atalho(t, lambda: self.leitor.mudar_zoom(1))
        atalho('Ctrl+-', lambda: self.leitor.mudar_zoom(-1))
        atalho('Ctrl+0', lambda: self.leitor.definir_zoom('largura'))
        atalho('F9', self.alternar_lateral)
        atalho('F11', self.tela_cheia)
        atalho('F1', lambda: D.mostrar_ajuda(self))
        atalho('F10', self.abrir_menu)
        atalho('Ctrl+Q', self.close)
        atalho('Ctrl+,', self.preferencias)
        for i in range(5):
            atalho(f'Ctrl+{i+1}', lambda i=i: self.mostrar_aba(i))

    def mostrar_aba(self, i):
        self.abas.show()
        self.abas.setCurrentIndex(i)

    def alternar_lateral(self):
        self.abas.setVisible(not self.abas.isVisible())

    def tela_cheia(self):
        self.setWindowState(self.windowState() ^ Qt.WindowFullScreen)

    def abrir_menu(self):
        self.abas.show()                     # the menu lives in the left column
        self.bt_menu.showMenu()

    def erro(self, texto):
        if K.parece_dano(texto):
            K.marcar_dano(self.banco)
            texto = tr('The file of the library is damaged. Close the application and open it again: your highlights and your basket come back from the last copy, '
                       'and the PDFs are read again.')
        QMessageBox.warning(self, tr('Could not complete the action'), texto)

    def proteger(self, acao):
        try:
            return acao()
        except Exception as e:
            logging.exception('Window failure')
            self.erro(str(e) or type(e).__name__)

    def executar(self, funcao, retorno, erro=None, progresso=None):
        chave = uuid.uuid4().hex
        tarefa = Tarefa(funcao)
        self.tarefas[chave] = tarefa
        tarefa.sinais.resultado.connect(lambda r: None if self.fechando else retorno(r))
        tarefa.sinais.erro.connect(lambda e: None if self.fechando else (erro or self.erro)(e))
        if progresso:
            tarefa.sinais.progresso.connect(progresso)
        tarefa.sinais.fim.connect(lambda: self.finalizar_tarefa(chave))
        self.pool.start(tarefa)

    def finalizar_tarefa(self, chave):
        self.tarefas.pop(chave, None)

    def restaurar_janela(self):
        tela = self.screen().availableGeometry()
        self.resize(min(1480, tela.width()-40), min(940, tela.height()-70))
        geometria = self.config.value('geometria')
        if geometria:
            self.restoreGeometry(geometria)
        # A larger monitor in the saved settings must not leave the window out of reach.
        maximizada = self.isMaximized()
        normal = self.normalGeometry() if maximizada else self.geometry()
        normal.setWidth(min(normal.width(), tela.width()-20))
        normal.setHeight(min(normal.height(), tela.height()-40))
        normal.moveLeft(max(tela.left()+10, min(normal.left(), tela.right()-normal.width()-10)))
        normal.moveTop(max(tela.top()+30, min(normal.top(), tela.bottom()-normal.height()-30)))
        if maximizada:
            self.setWindowState(Qt.WindowNoState)
        self.setGeometry(normal)
        estado = self.config.value('divisor')
        self.divisor_escolhido = bool(estado and self.divisor.restoreState(estado))
        self.divisor.splitterMoved.connect(lambda *_: setattr(self, 'divisor_escolhido', True))
        self.dividir()
        if maximizada:
            self.setWindowState(Qt.WindowMaximized)
        zoom = self.config.value('zoom', 'largura')
        self.leitor.definir_zoom(zoom if zoom in ('largura', 'pagina', 'texto') else float(zoom))
        self.bt_filtros.setChecked(self.config.value('filtros_abertos', False, type=bool))
        self.largura.setValue(self.config.value('distancia', 40, type=int))

    def dividir(self):
        """Until the user drags the divider, the column follows the size of the window."""
        if not self.divisor_escolhido:
            esquerda = min(560, int(self.width()*.36))
            self.divisor.setSizes([esquerda, self.width()-esquerda])

    def resizeEvent(self, evento):
        super().resizeEvent(evento)
        if hasattr(self, 'divisor_escolhido'):
            self.dividir()

    def salvar_janela(self):
        if not self.isFullScreen():
            self.config.setValue('geometria', self.saveGeometry())
        if self.divisor_escolhido and self.abas.isVisible():
            self.config.setValue('divisor', self.divisor.saveState())
        self.config.setValue('zoom', self.leitor.modo_zoom if self.leitor.modo_zoom != 'livre' else self.leitor.zoom)
        self.config.setValue('filtros_abertos', self.bt_filtros.isChecked())
        self.config.setValue('distancia', self.largura.value())
        self.config.sync()

    def closeEvent(self, evento):
        """Closes on the first click: finishes the work being saved and drops the rest."""
        self.guardar_notas()
        self.proteger(self.salvar_janela)
        self.fechando = True
        self.timer.stop()
        self.timer_copias.stop()
        self.hide()
        self.motor.fechar()
        self.leitor.trabalho.waitForDone(3000)
        self.pool.waitForDone(30000)
        self.copiar_trabalho(esperar=True)
        evento.accept()

    # ---------- copies of the user's work ----------
    def guardar_notas(self):
        """Saves what is still being typed in the notes."""
        self.gravar_detalhes_cesta()
        self.grifos.gravar_nota()

    def copiar_trabalho(self, esperar=False):
        """A copy of the highlights and the basket, if they changed. A failure is only recorded: it must not interrupt the reading."""
        def copiar(_=None):
            try:
                K.guardar(self.banco)
            except Exception:
                logging.exception('Copy of the work')
        copiar() if esperar else self.executar(copiar, lambda _: None)

    def trazer_copia(self, copia):
        self.guardar_notas()
        K.guardar(self.banco)
        r = K.restaurar(copia, self.banco)
        self.carregar_acervo()
        self.carregar_cesta()
        self.grifos.carregar()
        self.atualizar_impressa()
        texto = U.resumo(r)
        self.recado.mostrar(tr('Brought back: {what}.').format(what=texto) if texto else tr('Everything in this copy is already here.'))

    def trazer_ultima(self):
        self.proteger(lambda: self.trazer_copia(K.abrir(K.copias(self.banco)[0])))

    # ---------- manuscript ----------
    def restaurar_manuscritos(self):
        """The manuscripts used before. The one in use comes first, and is the one saved in the settings."""
        self.manuscritos = []
        try:
            for m in json.loads(self.config.value('manuscritos') or '[]'):
                if Path(m['pasta']).is_dir() and Path(m['bib']).is_file():
                    self.manuscritos.append({k: str(m[k]) for k in ('pasta', 'bib', 'nome')})
        except (ValueError, TypeError, KeyError):
            logging.warning('The list of manuscripts was not understood')
        self.adotar_manuscrito()

    def adotar_manuscrito(self, nome=''):
        """Puts the manuscript in use at the top of the list and its name in the title of the window."""
        if E.ha_manuscrito():
            pasta = str(E.PASTA)
            nome = nome or next((m['nome'] for m in self.manuscritos if m['pasta'] == pasta), '') or E.PASTA.name
            self.manuscritos = [{'pasta': pasta, 'bib': str(E.BIB), 'nome': nome}]+[m for m in self.manuscritos if m['pasta'] != pasta]
            self.config.setValue('manuscritos', json.dumps(self.manuscritos[:8], ensure_ascii=False))
        self.setWindowTitle(self.nome_manuscrito() or 'Academic Research')

    def nome_manuscrito(self):
        return self.manuscritos[0]['nome'] if E.ha_manuscrito() else ''

    def usar_manuscrito(self, m):
        """Starts checking another manuscript and citing with the keys of its .bib file. The choice is saved in the settings."""
        pasta, bib = Path(m['pasta']), Path(m['bib'])
        if E.ha_manuscrito() and (pasta, bib) == (E.PASTA, E.BIB):
            return
        S.save(bib=S.short(bib), manuscript='' if pasta == bib.parent else S.short(pasta))
        E.usar(pasta, bib)
        self.trocou_manuscrito(m['nome'])
        self.recado.mostrar(tr('The manuscript is now “{name}”. Copied citations use its .bib file.').format(name=self.nome_manuscrito()))

    def trocou_manuscrito(self, nome=''):
        if self.conferindo:                  # what the check in progress finds is not about the new one
            self.conferindo['parar'] = True
            self.conferindo = None
        self.adotar_manuscrito(nome)
        self.leitura, self.resultados_livro, self.sem_aspas = None, {}, None
        self.mudar_modo(self.config.value('conferir_modo', int(E.ha_manuscrito()), type=int), lembrar=False)
        self.mostrar_manuscrito()
        self.depois_do_bib()
        self.reler_manuscrito()
        if self.citadas.isChecked():
            self.mudou_filtro()

    def montar_menu_manuscritos(self):
        menu = self.bt_trocar.menu()
        menu.clear()
        nomes = Counter(m['nome'] for m in self.manuscritos)
        for m in self.manuscritos:
            nome, pasta = m['nome'], Path(m['pasta'])
            a = menu.addAction(f'{nome} ({pasta.parent.name}/{pasta.name})' if nomes[nome] > 1 else nome, lambda m=m: self.usar_manuscrito(m))
            a.setCheckable(True)
            a.setChecked(m is self.manuscritos[0])
        menu.addSeparator()
        menu.addAction(tr('Choose another folder…'), self.escolher_manuscrito)

    def escolher_manuscrito(self):
        pasta = QFileDialog.getExistingDirectory(self, tr('Manuscript folder'), str(E.PASTA.parent if E.ha_manuscrito() else Path.home()))
        if pasta:
            self.abrir_manuscrito(pasta)

    def abrir_manuscrito(self, pasta):
        """Reads the chosen folder, and switches only if it really has a LaTeX text and a .bib file."""
        def receber(m):
            pastas = m.pastas()
            if not m.arquivos:
                self.recado.mostrar(tr('No .tex files were found in “{name}”.').format(name=m.pasta.name))
            elif pastas and m.pasta not in pastas:       # the document is further inside
                escolhida = pastas[0] if len(pastas) == 1 else self.perguntar_documento(m.pasta, pastas)
                if escolhida:
                    self.abrir_manuscrito(escolhida)
            else:
                bib = self.bib_do_manuscrito(m)
                if bib:
                    self.usar_manuscrito({'pasta': str(m.pasta), 'bib': str(bib), 'nome': m.nome()})
        self.executar(lambda _: M.Manuscrito(pasta), receber)

    def perguntar_documento(self, raiz, pastas):
        d = D.DialogoLista(self, tr('Which manuscript?'), tr('This folder has more than one document. Choose the one you want to check.'),
                           [str(p.relative_to(raiz)) for p in pastas], tr('Use this one'))
        return pastas[d.lista.currentRow()] if d.exec() else None

    def bib_do_manuscrito(self, m):
        """The .bib file that the TeX indicates, or the only one in the folder. When in doubt, asks."""
        indicados, da_pasta = m.bibs(), sorted(m.pasta.glob('*.bib'))
        if indicados or len(da_pasta) == 1:
            return (indicados or da_pasta)[0]
        inicio = m.pasta if da_pasta or not E.BIB.is_file() else E.BIB
        return QFileDialog.getOpenFileName(self, tr('Which .bib file does “{name}” use?').format(name=m.nome()), str(inicio), 'BibTeX (*.bib)')[0]

    def reler_manuscrito(self):
        """Reads the .tex files again, outside the window. The list is rebuilt only if something changed."""
        if E.ha_manuscrito():
            self.leitura_versao += 1
            versao, pasta = self.leitura_versao, E.PASTA
            # Nobody asked for this reading: a failure is only written on the tab, without a dialog to close.
            self.executar(lambda _: M.ler(pasta), lambda lido: versao == self.leitura_versao and self.receber_manuscrito(lido), self.estado_livro.setText)

    def receber_manuscrito(self, lido):
        if not S.values['bib'] and lido['bibs']:         # only the folder was chosen: the TeX says which .bib file it uses
            S.save(bib=S.short(lido['bibs'][0]))
            E.usar(E.PASTA, lido['bibs'][0])
            self.depois_do_bib()
        outros = E.OUTROS
        E.usar(E.PASTA, E.BIB, lido['bibs'])
        if E.OUTROS != outros:
            self.depois_do_bib()
        registros = self.registros()
        if lido == self.leitura and registros is self.registros_vistos:
            return
        antes, agora = dict(self.registros_vistos), dict(registros)
        self.esquecer_conferencias(lambda chave, _: antes.get(chave) != agora.get(chave))
        if self.sem_aspas and self.leitura and (lido['versao'] != self.leitura['versao'] or antes != agora):
            self.sem_aspas['velha'] = True
        self.leitura, self.registros_vistos = lido, registros
        self.adotar_manuscrito(lido['nome'])
        self.mostrar_manuscrito()
        self.marcar_usados()
        self.refazer_sem_aspas()

    def marcar_usados(self):
        """The sign on the highlights and on the basket of what is already in the manuscript."""
        self.grifos.marcar_usados()
        for p in self.lista_cesta.passagens():
            p['usado'] = self.no_texto(p['trecho'])
        self.lista_cesta.viewport().update()

    def no_texto(self, trecho):
        lido = self.leitura or {}
        if lido.get('texto') is not self.procura_texto[0]:
            self.procura_texto = lido.get('texto'), H.NoTexto(lido.get('texto') or '')
        return self.procura_texto[1].tem(trecho)

    def refazer_sem_aspas(self):
        """Whoever corrects a passage in the editor and comes back finds the search already repeated."""
        if self.sem_aspas and self.sem_aspas.get('velha') and self.tipo_livro() == 'sem_aspas' and self.modo_livro() and not self.conferindo:
            self.conferir_livro()

    def esquecer_conferencias(self, qual):
        """Drops the results that are no longer valid. `qual` receives the key of the work and the result."""
        velhos = [k for k, r in self.resultados_livro.items() if qual(k[0], r)]
        for k in velhos:
            del self.resultados_livro[k]
        return bool(velhos)

    def acompanhar_manuscrito(self):
        """Whoever corrects the text in the editor and comes back here finds the list up to date."""
        if self.abas.currentIndex() == CONFERIR and self.modo_livro() and not self.conferindo:
            self.reler_manuscrito()

    def changeEvent(self, evento):
        super().changeEvent(evento)
        if evento.type() == QEvent.ActivationChange and self.isActiveWindow() and self.leitura_versao:
            self.acompanhar_manuscrito()

    # ---------- .bib file ----------
    def registros(self):
        """Entries of the .bib files, read again whenever they change (also in KBibTeX, JabRef or TeXstudio)."""
        marca = []
        for bib in E.bibs():
            try:
                st = bib.stat()
                marca.append((str(bib), st.st_mtime_ns, st.st_size))
            except OSError:
                marca.append((str(bib), None, None))
        if marca != self.cache_registros[0]:
            self.cache_registros = (marca, E.ler_registros())
            self.situacoes = {}
        return self.cache_registros[1]

    def situacao(self, obra):
        registros = self.registros()
        chave = obra.get('chave') or obra.get('id')
        if chave not in self.situacoes:
            self.situacoes[chave] = E.situacao(obra, registros)
        return self.situacoes[chave]

    def atualizar_ficha_bib(self):
        ficha, obra = self.painel.ficha_bib, self.leitor.obra
        if not obra:
            ficha.hide()
            return
        s = self.situacao(obra)
        if s['existe'] and not s['incerta']:
            C.estado(ficha, 'certo')
            ficha.setText('✓ '+s['chave'])
            ficha.setToolTip(tr('This work is already in your .bib file under this key.'))
        elif s['existe']:
            C.estado(ficha, 'aviso')
            ficha.setText(tr('Check the edition'))
            campos = dict(self.registros())[s['chave']]
            dados = ', '.join(x for x in (tr('edition {n}').format(n=campos['edition']) if campos.get('edition') else '',
                                          campos.get('date') or campos.get('year') or '') if x)
            ficha.setToolTip(tr('Recognized in your .bib file as {key} ({details}).\nThe year or edition of this PDF is not known: '
                               'check that it is the same one before citing the page.').format(key=s['chave'], details=dados))
        else:
            C.estado(ficha, 'ligada')
            ficha.setText(tr('+ .bib'))
            ficha.setToolTip(tr('This work is not in your .bib file yet.'))
        ficha.show()

    def montar_menu_bib(self):
        menu = self.painel.menu_bib
        menu.clear()
        obra = self.leitor.obra
        if not obra:
            return
        s = self.situacao(obra)
        if s['existe']:
            menu.addAction(tr('Copy the key {key}').format(key=s['chave']), lambda: self.copiar_pronto(s['chave'], tr('Key copied: {key}').format(key=s['chave'])))
        else:
            menu.addAction(tr('Add to .bib…'), lambda: self.adicionar_obras_ao_bib([obra]))
        menu.addAction(tr('Reference data…'), lambda: self.completar_obra(obra))
        menu.addAction(tr('Copy .bib entry'), lambda: self.copiar_metadados_leitor('bib'))
        menu.addAction(tr('Copy citation for this page'), lambda: self.copiar_metadados_leitor('tex'))
        menu.addAction(tr('Copy reference as plain text'), lambda: self.copiar_metadados_leitor('referencia'))

    def adicionar_obras_ao_bib(self, obras):
        """Asks, saves and offers to undo. Returns True if something was saved."""
        def agir():
            if not E.BIB.exists():
                self.recado.mostrar(tr('Choose your .bib file first.'), tr('Preferences'), self.preferencias, 12000)
                return False
            novas = [i for i in E.preparar_adicao(obras) if not i['existe']]
            if not novas:
                self.recado.mostrar(tr('It is already in your .bib file.') if len(obras) == 1 else tr('They are all in your .bib file already.'))
                return False
            d = F.DialogoBib(self, novas)
            if not d.exec() or not d.resultado:
                return False
            r = d.resultado
            self.depois_do_bib()

            def desfazer():
                self.proteger(lambda: E.desfazer_adicao(r))
                self.depois_do_bib()
                self.recado.mostrar(tr('Your .bib file is back to what it was.'))
            self.recado.mostrar(tr('Saved to your .bib file: {keys}').format(keys=', '.join(r['chaves'])), tr('Undo'), desfazer, 12000)
            return True
        return bool(self.proteger(agir))

    def completar_obra(self, obra):
        """Corrects the data of a work without saving anything to the .bib file."""
        def agir():
            item = E.preparar_adicao([obra])[0]
            if F.DialogoBib(self, [item], no_bib=False).exec():
                self.depois_do_bib()
        if not self.recusar_durante_atualizacao():
            self.proteger(agir)

    def obra_completada(self, obra, novas):
        """Takes what was completed to all the copies of this work that are on the screen."""
        for o in (obra, self.leitor.obra or {}, *self.obras, *(p['obra'] for p in self.resultados)):
            if o.get('chave') == obra.get('chave'):
                o.update(novas)
        self.situacoes = {}

    def depois_do_bib(self):
        self.registros()
        self.atualizar_ficha_bib()
        self.preencher_acervo()
        self.carregar_cesta()

    # ---------- Search tab ----------
    def construir_busca(self):
        aba = QWidget()
        lay = QVBoxLayout(aba)
        lay.setContentsMargins(0, 10, 4, 4)
        lay.setSpacing(8)
        linha = QHBoxLayout()
        self.consulta = QLineEdit()
        self.consulta.setObjectName('busca')
        self.consulta.setPlaceholderText(tr('Topic, words or "exact phrase"'))
        self.consulta.setClearButtonEnabled(True)
        self.consulta.setAccessibleName(tr('Search your library'))
        self.consulta.returnPressed.connect(self.buscar)
        self.historico = QCompleter(self.config.value('historico', [], type=list) or [], self)
        self.historico.setCaseSensitivity(Qt.CaseInsensitive)
        self.historico.setFilterMode(Qt.MatchContains)
        self.consulta.setCompleter(self.historico)
        linha.addWidget(self.consulta, 1)
        self.bt_buscar = botao(tr('Search'), self.buscar, linha, principal=True)
        self.bt_buscar.setMinimumHeight(36)
        lay.addLayout(linha)

        opcoes = QHBoxLayout()
        opcoes.setSpacing(4)
        self.bt_filtros = botao(tr('Filters'), None, opcoes, 'filtro', tr('Author, year, collection, proximity'), plano=True)
        self.bt_filtros.setCheckable(True)
        botao(tr('Synonyms'), self.editar_sinonimos, opcoes, 'livro', tr('Edit the synonym dictionary'), plano=True)
        opcoes.addStretch(1)
        lay.addLayout(opcoes)

        self.quadro_filtros = QFrame()
        self.quadro_filtros.setObjectName('cartao')
        f = QGridLayout(self.quadro_filtros)
        f.setContentsMargins(12, 10, 12, 10)
        f.setHorizontalSpacing(8)
        self.autor = QLineEdit()
        self.autor.setPlaceholderText(tr('Any author'))
        self.autor.setClearButtonEnabled(True)
        self.autor.returnPressed.connect(self.buscar)
        self.ano_de, self.ano_ate = QSpinBox(), QSpinBox()
        for ano, texto in ((self.ano_de, tr('any')), (self.ano_ate, tr('today'))):
            ano.setRange(0, 2100)
            ano.setSpecialValueText(texto)
            ano.setButtonSymbols(QSpinBox.NoButtons)
            ano.setAlignment(Qt.AlignCenter)
            ano.setFixedWidth(58)
        self.colecao = QComboBox()
        self.colecao.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.largura = QSpinBox()
        self.largura.setRange(1, 1000)
        self.largura.setPrefix(tr('within '))
        self.largura.setSuffix(tr(' words'))
        self.largura.setValue(40)
        self.largura.setToolTip(tr('When you search for several words, pages where they appear within this distance come first.'))
        self.citadas = QCheckBox(tr('Only works cited in my manuscript'))
        f.addWidget(rotulo(tr('Author'), 'suave'), 0, 0)
        f.addWidget(self.autor, 0, 1)
        f.addWidget(rotulo(tr('Collection or folder'), 'suave'), 1, 0)
        f.addWidget(self.colecao, 1, 1)
        anos = QHBoxLayout()
        anos.setSpacing(8)
        for w in (self.ano_de, rotulo(tr('to'), 'suave'), self.ano_ate):
            anos.addWidget(w)
        anos.addStretch(1)
        f.addWidget(rotulo(tr('Year'), 'suave'), 2, 0)
        f.addLayout(anos, 2, 1)
        perto = QHBoxLayout()
        perto.addWidget(self.largura)
        perto.addStretch(1)
        f.addWidget(rotulo(tr('Near'), 'suave'), 3, 0)
        f.addLayout(perto, 3, 1)
        f.addWidget(self.citadas, 4, 0, 1, 2)
        baixo = QHBoxLayout()
        self.bt_obras = botao(tr('Choose works…'), self.escolher_obras, baixo)
        baixo.addStretch(1)
        self.bt_limpar = botao(tr('Clear filters'), self.limpar_filtros, baixo, plano=True)
        f.addLayout(baixo, 5, 0, 1, 2)
        f.setColumnStretch(1, 1)
        self.quadro_filtros.hide()
        self.bt_filtros.toggled.connect(self.quadro_filtros.setVisible)
        lay.addWidget(self.quadro_filtros)
        # Changing a filter repeats the current search, after a short pause for those who are typing.
        self.espera_filtro = QTimer(self)
        self.espera_filtro.setSingleShot(True)
        self.espera_filtro.setInterval(500)
        self.espera_filtro.timeout.connect(lambda: self.contexto and self.consulta.text().strip() and self.buscar())
        for sinal in (self.autor.textChanged, self.ano_de.valueChanged, self.ano_ate.valueChanged,
                      self.colecao.currentIndexChanged, self.largura.valueChanged, self.citadas.toggled):
            sinal.connect(self.mudou_filtro)

        self.quadro_fichas = QWidget()
        self.fichas = C.Fluxo(self.quadro_fichas)
        self.quadro_fichas.hide()
        lay.addWidget(self.quadro_fichas)

        self.ocupado = QProgressBar()
        self.ocupado.setRange(0, 0)
        self.ocupado.setTextVisible(False)
        self.ocupado.setStyleSheet('QProgressBar { min-height: 3px; max-height: 3px; }')
        politica = self.ocupado.sizePolicy()
        politica.setRetainSizeWhenHidden(True)
        self.ocupado.setSizePolicy(politica)
        self.ocupado.hide()
        lay.addWidget(self.ocupado)

        self.quadro_resultados = QWidget()
        r = QVBoxLayout(self.quadro_resultados)
        r.setContentsMargins(0, 0, 0, 0)
        r.setSpacing(7)
        linha = QHBoxLayout()
        linha.setSpacing(4)
        self.bt_passagens = botao(tr('Passages'), lambda: self.ver_resultados(0), linha)
        self.bt_livros = botao(tr('Works'), lambda: self.ver_resultados(1), linha, dica=tr('How many pages each work has on the topic'))
        grupo = QButtonGroup(self)
        for b in (self.bt_passagens, self.bt_livros):
            b.setCheckable(True)
            grupo.addButton(b)
        self.bt_passagens.setChecked(True)
        linha.addStretch(1)
        self.ordem = QComboBox()
        self.ordem.addItems([tr('Most relevant'), tr('Page order')])
        self.ordem.setToolTip(tr('Order of the passages'))
        self.ordem.currentIndexChanged.connect(lambda _: self.mostrar_passagens())
        linha.addWidget(self.ordem)
        r.addLayout(linha)
        self.contagem = rotulo('', 'suave', True)
        r.addWidget(self.contagem)
        self.pilha = QStackedWidget()
        self.lista = C.ListaPassagens()
        self.lista.setAccessibleName(tr('Passages found'))
        self.lista.currentItemChanged.connect(lambda atual, _: self.selecionar_passagem(atual))
        self.lista.itemActivated.connect(lambda _: self.leitor.setFocus())
        self.lista.setContextMenuPolicy(Qt.CustomContextMenu)
        self.lista.customContextMenuRequested.connect(lambda p: self.menu_passagem(self.lista, p))
        self.pilha.addWidget(self.lista)
        self.livros = QTreeWidget()
        self.livros.setRootIsDecorated(False)
        self.livros.setUniformRowHeights(True)
        self.livros.setHeaderLabels([tr('Work'), tr('Author'), tr('Near'), tr('Pages')])
        self.livros.headerItem().setToolTip(2, tr('Pages where the words appear together, within the distance set in the filters'))
        self.livros.headerItem().setToolTip(3, tr('All pages that contain the words'))
        self.livros.setSortingEnabled(True)
        cab = self.livros.header()
        cab.setStretchLastSection(False)
        cab.setSectionResizeMode(0, QHeaderView.Stretch)
        for i, w in ((1, 104), (2, 62), (3, 66)):
            cab.setSectionResizeMode(i, QHeaderView.Interactive)
            self.livros.setColumnWidth(i, w)
        self.livros.itemClicked.connect(lambda item, _: self.filtrar_livro(item.data(0, Qt.UserRole)))
        self.livros.itemActivated.connect(lambda item, _: self.filtrar_livro(item.data(0, Qt.UserRole)))
        self.pilha.addWidget(self.livros)
        r.addWidget(self.pilha, 1)
        acoes = QHBoxLayout()
        self.bt_copiar = self.botao_copiar(acoes, self.copiar_trecho_busca, True)
        self.bt_adicionar = botao(tr('+ Basket'), self.adicionar, acoes, dica=tr('Keep it in the basket (Ctrl+D)'))
        acoes.addStretch(1)
        r.addLayout(acoes)

        self.inicio = QWidget()
        i = QVBoxLayout(self.inicio)
        i.setContentsMargins(10, 26, 10, 10)
        i.setSpacing(9)
        self.titulo_inicio = rotulo(tr('What are you looking for?'), 'titulo')
        i.addWidget(self.titulo_inicio)
        self.texto_inicio = rotulo(tr('Describe a topic in your own words. The search covers inflections and synonyms and shows the '
                                      'work and the page.'), 'suave', True)
        i.addWidget(self.texto_inicio)
        self.quadro_exemplos = QWidget()
        self.exemplos = C.Fluxo(self.quadro_exemplos)
        i.addWidget(self.quadro_exemplos)
        i.addStretch(1)
        self.centro = QStackedWidget()
        self.centro.addWidget(self.inicio)
        self.centro.addWidget(self.quadro_resultados)
        lay.addWidget(self.centro, 1)
        self.mostrar_inicio()
        self.abas.addTab(aba, tr('Search'))

    def mostrar_inicio(self, titulo=None, texto=None, sugestoes=None):
        """Screen without results: first steps, or what to try when nothing was found."""
        if titulo is None and not self.obras:
            titulo = tr('Welcome')
            texto = tr('Where are your PDFs? They are only read, never changed. You can use Zotero, folders of your computer or both, and '
                       'also drag PDFs to this window. Then choose your .bib file in Preferences.')
            sugestoes = [(tr('Load my Zotero library'), self.carregar_zotero), (tr('Choose folders or PDFs…'), self.escolher_fontes)]
            sugestoes = (sugestoes if A.ZOTERO.exists() else sugestoes[::-1])+[(tr('Preferences'), self.preferencias)]
            if K.copias(self.banco) and not N.cesta(self.banco) and not H.listar(self.banco):       # the library was lost, or came from another computer
                sugestoes.append((tr('Bring back my highlights and basket'), self.trazer_ultima))
        self.titulo_inicio.setText(titulo or tr('What are you looking for?'))
        self.texto_inicio.setText(texto or tr('Describe a topic in your own words. The search covers inflections and synonyms and shows the '
                                              'work and the page. Use quotation marks for an exact phrase.'))
        self.exemplos.limpar()
        if sugestoes is None:
            recentes = (self.config.value('historico', [], type=list) or [])[:6]
            sugestoes = [(t, lambda t=t: self.pesquisar(t)) for t in
                         recentes or (tr('sleep and memory'), tr('"working memory"'), tr('burnout teachers'))]
        for texto_botao, acao in sugestoes:
            b = botao(texto_botao, acao, plano=True)
            b.setProperty('plano', None)
            b.setProperty('ficha', True)
            self.exemplos.addWidget(b)
        self.quadro_exemplos.updateGeometry()
        self.centro.setCurrentIndex(0)

    def botao_copiar(self, layout, copiar, principal=False):
        b = QToolButton()
        b.setText(tr('Copy quotation'))
        b.setToolTip(tr('Copies the passage in quotation marks with its citation, ready for LaTeX.\nThe arrow offers other formats.'))
        b.setPopupMode(QToolButton.MenuButtonPopup)
        b.setProperty('principal', principal)
        menu = QMenu(b)
        b.setMenu(menu)
        menu.aboutToShow.connect(lambda: (menu.clear(), self.acoes_copia_texto(menu, copiar), menu.addSeparator(),
                                          self.menu_cortes(menu)))
        b.clicked.connect(lambda: copiar('curta'))
        layout.addWidget(b)
        return b

    def focar_busca(self):
        self.mostrar_aba(BUSCA)
        self.consulta.setFocus()
        self.consulta.selectAll()

    def pesquisar(self, texto):
        self.mostrar_aba(BUSCA)
        self.consulta.setText(texto)
        self.buscar()

    def filtros_atuais(self):
        filtros = {'obras': list(self.obras_escolhidas), 'autor': self.autor.text().strip(), 'ano_de': self.ano_de.value(),
                   'ano_ate': self.ano_ate.value(), 'colecao': self.colecao.currentData()}
        if self.citadas.isChecked():
            citadas = self.obras_citadas()
            escolhidas = citadas & self.obras_escolhidas if self.obras_escolhidas else citadas
            filtros['obras'] = list(escolhidas) or [-1]
        return filtros

    def obras_citadas(self):
        """Works whose keys appear in the .tex files of the manuscript."""
        chaves = E.chaves_citadas()
        return {o['id'] for o in self.obras if o['no_livro'] or self.situacao(o)['chave'] in chaves}

    def quantos_filtros(self):
        return sum(map(bool, (self.obras_escolhidas, self.autor.text().strip(), self.ano_de.value() or self.ano_ate.value(),
                              self.colecao.currentData(), self.citadas.isChecked())))

    def mudou_filtro(self, *_):
        n = self.quantos_filtros()
        self.bt_filtros.setText(tr('Filters ({n})').format(n=n) if n else tr('Filters'))
        self.espera_filtro.start()

    def limpar_filtros(self):
        self.obras_escolhidas = set()
        self.autor.clear()
        self.ano_de.setValue(0)
        self.ano_ate.setValue(0)
        self.colecao.setCurrentIndex(0)
        self.citadas.setChecked(False)
        self.mostrar_escolha()
        self.mudou_filtro()

    def mostrar_escolha(self):
        n = len(self.obras_escolhidas)
        self.bt_obras.setText(tr('Choose works…') if not n else trn('1 work chosen', '{n} works chosen', n))
        self.montar_fichas()

    def perguntar_obras(self, marcadas):
        """The chosen set, or None if the user gave up."""
        itens = [(o['id'], f"{o['titulo']} — {o['autor'] or tr('no author')} ({o['ano'] or tr('n.d.')})") for o in self.obras]
        d = D.DialogoObras(self, tr('Search only these works'), itens, marcadas, tr('Use selection'),
                           tr('With nothing selected, the search covers the whole library.'))
        return d.marcadas() if d.exec() else None

    def escolher_obras(self):
        escolhidas = self.perguntar_obras(self.obras_escolhidas)
        if escolhidas is not None:
            self.obras_escolhidas = escolhidas
            self.mostrar_escolha()
            self.mudou_filtro()

    def pesquisar_em(self, obra):
        self.obras_escolhidas = {obra['id']}
        self.mostrar_escolha()
        self.mudou_filtro()
        self.focar_busca()

    def buscar(self):
        texto = self.consulta.text().strip()
        self.espera_filtro.stop()
        self.busca_versao += 1
        versao = self.busca_versao
        if not texto:
            self.ocupado.hide()
            self.contexto = None
            self.montar_fichas()
            self.mostrar_inicio()
            return
        filtros = self.filtros_atuais()
        if filtros['ano_de'] and filtros['ano_ate'] and filtros['ano_de'] > filtros['ano_ate']:
            self.recado.mostrar(tr('The first year is later than the last one. Adjust the filters.'))
            return
        # Refused synonyms stay refused while the word is in the search.
        largura, desligados = self.largura.value(), set(self.desligados)
        contexto = (texto, desligados, filtros, largura)
        self.ocupado.show()

        def receber(r):
            if versao == self.busca_versao:
                self.ocupado.hide()
                self.receber_busca(r, contexto)

        def falhar(e):
            if versao == self.busca_versao:
                self.ocupado.hide()
                self.erro(e)
        self.executar(lambda _: N.buscar(texto, desligados, filtros, largura, banco=self.banco), receber, falhar)

    def guardar_historico(self, texto):
        h = [texto]+[t for t in (self.config.value('historico', [], type=list) or []) if t.casefold() != texto.casefold()]
        self.config.setValue('historico', h[:30])
        self.historico.model().setStringList(h[:30])

    def receber_busca(self, r, contexto=None):
        self.contexto, self.resultado, self.resultados = contexto, r, C.passagens(r['passagens'])
        self.livro_filtrado = None
        self.montar_fichas()
        if not r['total']:
            self.lista.preencher([])
            self.livros.clear()
            self.explicar_vazio(r)
            return
        if contexto:
            self.guardar_historico(contexto[0])
        self.livros.setSortingEnabled(False)
        self.livros.clear()
        for ordem, livro in enumerate(r['livros']):
            o = livro['obra']
            item = LinhaOrdenavel([o['titulo'] or '', (o['autor'] or '').split(';')[0], str(livro['proximas']), str(livro['paginas'])])
            item.setData(0, Qt.UserRole, o['id'])
            item.setToolTip(0, f"{o['titulo']} — {o['autor'] or tr('no author')}, {o['ano'] or tr('n.d.')}")
            for col, valor in ((2, livro['proximas']), (3, livro['paginas'])):
                item.setData(col, Qt.UserRole+1, valor)
                item.setTextAlignment(col, Qt.AlignRight | Qt.AlignVCenter)
            self.livros.addTopLevelItem(item)
        self.livros.header().setSortIndicator(-1, Qt.AscendingOrder)
        self.livros.setSortingEnabled(True)
        n = len(r['livros'])
        self.bt_livros.setText(tr('Works ({n})').format(n=n))
        self.ver_resultados(0)
        self.mostrar_passagens(self.resultados)
        self.centro.setCurrentIndex(1)

    def explicar_vazio(self, r):
        texto = tr('No page in your library contains all of these words.')
        opcoes = []
        if not r['conceitos']:
            texto = tr('These are only linking words (of, for, that…). Add a word with content.')
        elif self.quantos_filtros():
            texto += tr(' Some filters are on.')
            opcoes.append((tr('Search without filters'), lambda: (self.limpar_filtros(), self.buscar())))
        soltas = [c['rotulo'] for c in r['conceitos'] if not c['exata']]
        if len(r['conceitos']) > 1:
            opcoes += [(tr('Only {word}').format(word=c['rotulo']), lambda t=c['rotulo']: self.pesquisar(t)) for c in r['conceitos']]
        elif r['conceitos'] and not soltas:
            opcoes.append((tr('Search without quotation marks'), lambda: self.pesquisar(self.consulta.text().replace('"', ' ').strip())))
        self.mostrar_inicio(tr('Nothing found'), texto, opcoes)

    def montar_fichas(self):
        """Chips for what is in force: filtered work, chosen works and the synonyms of each word."""
        self.fichas.limpar()

        def ficha(texto, dica, acao=None, menu=None, ligada=True):
            b = QToolButton()
            b.setProperty('ficha', True)
            b.setProperty('estado', 'ligada' if ligada else '')
            b.setText(texto)
            b.setToolTip(dica)
            b.setAccessibleName(texto)
            if acao:
                b.clicked.connect(lambda: acao())
            if menu:
                b.setPopupMode(QToolButton.InstantPopup)
                b.setMenu(menu(b))
            self.fichas.addWidget(b)
        obras = {o['id']: o for o in getattr(self, 'obras', [])}
        curto = lambda t: t if len(t) < 42 else t[:40].rstrip()+'…'
        if self.livro_filtrado:
            ficha('✕  '+curto(obras.get(self.livro_filtrado, {}).get('titulo') or tr('Work')), tr('Back to all works'),
                  lambda: self.filtrar_livro(None))
        elif self.obras_escolhidas:
            def soltar():
                self.obras_escolhidas = set()
                self.mostrar_escolha()
                self.mudou_filtro()
            nome = (obras.get(next(iter(self.obras_escolhidas)), {}).get('titulo') if len(self.obras_escolhidas) == 1
                    else trn('{n} work', '{n} works', len(self.obras_escolhidas)))
            ficha('✕  '+tr('Only in: {title}').format(title=curto(nome or tr('Work'))), tr('Back to the whole library'), soltar)
        for c in (self.resultado or {}).get('conceitos', []) if self.contexto else []:
            if c['opcoes']:
                ativos = len(c['usados'])-1
                ficha((trn('{word} + {n} synonym', '{word} + {n} synonyms', ativos, word=c['rotulo']) if ativos
                       else tr('{word} (no synonyms)').format(word=c['rotulo']))+'  ▾',
                      tr('Used in the search: {words}').format(words=', '.join(c['usados'])), menu=lambda b, c=c: self.menu_sinonimos(b, c), ligada=bool(ativos))
        self.quadro_fichas.setVisible(self.fichas.count() > 0)
        self.quadro_fichas.updateGeometry()

    def menu_sinonimos(self, pai, conceito):
        """Checkboxes that stay open while choosing; the search runs again when the menu closes."""
        menu = QMenu(pai)
        antes = set(self.desligados)
        termo = conceito['rotulo']
        caixas = {}

        def caixa(texto, marcada):
            q = QCheckBox(texto)
            q.setChecked(marcada)
            q.setStyleSheet('padding: 3px 14px 3px 8px')
            a = QWidgetAction(menu)
            a.setDefaultWidget(q)
            menu.addAction(a)
            return q
        todos = caixa(tr('Use synonyms'), termo not in self.desligados)
        menu.addSeparator()
        for t in conceito['opcoes']:
            caixas[t] = caixa(t, (termo, t) not in self.desligados)
            caixas[t].setEnabled(todos.isChecked())
            caixas[t].toggled.connect(lambda sim, t=t: (self.desligados.discard if sim else self.desligados.add)((termo, t)))

        def alternar(sim):
            (self.desligados.discard if sim else self.desligados.add)(termo)
            for q in caixas.values():
                q.setEnabled(sim)
        todos.toggled.connect(alternar)
        menu.addSeparator()
        menu.addAction(tr('Edit dictionary…'), self.editar_sinonimos)
        menu.aboutToHide.connect(lambda: self.desligados != antes and QTimer.singleShot(0, self.buscar))
        return menu

    def ver_resultados(self, qual):
        self.pilha.setCurrentIndex(qual)
        (self.bt_livros if qual else self.bt_passagens).setChecked(True)
        self.ordem.setVisible(qual == 0)
        if qual:
            self.contagem.setText(tr('Click a work to see only its passages.'))
        else:
            self.contar()

    def filtrar_livro(self, oid):
        self.livro_versao += 1
        versao, busca = self.livro_versao, self.busca_versao
        if oid is None or not self.contexto:
            self.livro_filtrado = None
            self.montar_fichas()
            self.ver_resultados(0)
            self.mostrar_passagens(self.resultados)
            return
        texto, desligados, filtros, largura = self.contexto
        self.ocupado.show()

        def receber(r):
            if versao == self.livro_versao and busca == self.busca_versao:
                self.ocupado.hide()
                self.livro_filtrado, self.total_livro = oid, r['total']
                self.montar_fichas()
                self.mostrar_passagens(r['passagens'])
                self.ver_resultados(0)

        def falhar(e):
            self.ocupado.hide()
            self.erro(e)
        self.executar(lambda _: N.buscar(texto, desligados, dict(filtros, obras=[oid]), largura, banco=self.banco), receber, falhar)

    def mostrar_passagens(self, passagens=None):
        """Fills the list in the chosen order and opens the first one (or keeps the current one when sorting)."""
        manter = self.lista.passagem() if passagens is None else None
        if passagens is not None:
            self.passagens_atuais = C.passagens(passagens)
        atuais = getattr(self, 'passagens_atuais', [])
        if self.ordem.currentIndex() == 1:
            atuais = sorted(atuais, key=lambda p: ((p['obra']['titulo'] or '').casefold(), p['obra']['id'], p['pdf_pag']))
        self.lista.preencher(atuais)
        self.contar()
        if atuais:
            linha = next((i for i, p in enumerate(atuais) if p is manter), 0) if manter else 0
            self.lista.setCurrentRow(linha)

    def contar(self):
        if not self.resultado:
            return
        n = self.lista.count()
        total, livros = self.resultado['total'], len(self.resultado['livros'])
        if self.livro_filtrado:
            texto = trn('{n} page in this work', '{n} pages in this work', self.total_livro)
            total = self.total_livro
        else:
            texto = tr('{pages} in {works}').format(pages=trn('{n} page', '{n} pages', total), works=trn('{n} work', '{n} works', livros))
        self.contagem.setText(texto+(' · '+tr('the best {n} are listed').format(n=n) if n < total else ''))

    def andar_passagem(self, passo):
        if self.abas.currentIndex() == CONFERIR and self.modo_livro():
            q = self.quadro_livro
            if q.topLevelItemCount():
                q.setCurrentItem(q.topLevelItem(max(0, min(q.topLevelItemCount()-1, q.indexOfTopLevelItem(q.currentItem())+passo))))
            return
        lista = {CESTA: self.lista_cesta, CONFERIR: self.achados, GRIFOS: self.grifos.lista}.get(self.abas.currentIndex(), self.lista)
        if lista.count():
            lista.setCurrentRow(max(0, min(lista.count()-1, lista.currentRow()+passo)))

    def selecionar_passagem(self, item):
        if item:
            conceitos = (self.resultado or {}).get('conceitos', [])
            self.abrir_passagem(item.data(Qt.UserRole), {tuple(a) for c in conceitos for a in c['alts']})

    def abrir_passagem(self, p, alvos=()):
        self.passagem = p
        self.abrir_no_leitor(p['obra'], p['pdf_pag'], alvos, radicais_do_trecho(p['trecho'], p['obra'].get('idioma')))

    def abrir_no_leitor(self, obra, pagina=1, alvos=(), trecho=(), fracao=None):
        self.painel.mostrar_obra(obra)
        self.leitor.abrir(obra, pagina, alvos, trecho, fracao)
        self.grifos.mudou_obra()
        self.atualizar_ficha_bib()
        if obra['id'] in self.so_imagem:
            self.recado.mostrar(tr('This PDF is image-only: you can read it, but not search it or copy its text.'),
                                *(() if self.reconhecendo else (tr('Recognize the text…'), lambda: self.reconhecer([obra]))))

    # ---------- reader ----------
    def atualizar_impressa(self):
        obra = self.leitor.obra
        if obra:
            self.painel.mostrar_impressa(self.impressa(obra, self.leitor.pagina))

    def impressa(self, obra, pagina):
        p = self.passagem
        if p and p.get('id') and p['obra']['id'] == obra['id'] and p['pdf_pag'] == pagina and p.get('impressa'):
            return p['impressa']             # number corrected by hand in that basket passage
        return N.impressa_da_pagina(obra, pagina, self.banco)

    def ir_para_impressa(self, numero):
        def agir():
            obra = self.leitor.obra
            pdf = N.pdf_da_impressa(obra, numero, self.banco) if obra else None
            if pdf:
                self.leitor.ir_para(pdf)
            else:
                self.atualizar_impressa()
                self.recado.mostrar(tr('Printed page {n} was not located. Fix the numbering with the pencil next to it.').format(n=numero))
        self.proteger(agir)

    def corrigir_daqui(self, pdf, numero):
        obra = self.leitor.obra
        if not obra or not self.leitor.total_paginas or self.recusar_durante_atualizacao():
            return
        N.corrigir_daqui(obra['id'], pdf, numero, self.banco)
        self.depois_da_numeracao(obra['id'])
        self.avisar_numeracao(tr('Numbering fixed from page {n} of the PDF onwards.').format(n=pdf))

    def numerar_tudo(self, pdf, numero):
        obra = self.leitor.obra
        if obra and self.leitor.total_paginas and not self.recusar_durante_atualizacao():
            N.numerar_tudo(obra['id'], pdf, numero, self.banco)
            self.depois_da_numeracao(obra['id'])
            self.avisar_numeracao(tr('The whole document is numbered.'))

    def avisar_numeracao(self, texto):
        """After a fix: copies again the citation that had come out as “p. ?”, or goes on to the next work without numbers."""
        refazer, self.sem_pagina = self.sem_pagina, None
        if refazer and refazer[0] == self.leitor.obra['id']:
            self.recado.mostrar(texto, tr('Copy the citation again'), refazer[1])
        elif self.numerando and self.sem_numero:
            self.recado.mostrar(texto, tr('Next work ({n} left)').format(n=len(self.sem_numero)), self.numerar_proxima, 20000)
        else:
            self.numerando = False
            self.recado.mostrar(texto)

    def numerar_proxima(self):
        """Opens the next work of the list without numbers, on a page that must have one, with the question already on the screen."""
        obras = [o for o in self.obras_a_vista() if o['id'] in self.sem_numero]
        atual = self.leitor.obra['id'] if self.leitor.obra else None
        ids = [o['id'] for o in obras]
        obra = next(iter(obras[ids.index(atual)+1:] if atual in ids else obras), obras[0] if obras else None)
        if obra:
            self.numerando = True
            self.perguntar_numero(obra, self.pagina_com_numero(obra))

    @staticmethod
    def pagina_com_numero(obra):
        """A page well inside the document: the first ones rarely show their number."""
        total = obra['n_paginas'] or 1
        return max(1, min(total, max(8, total//3)))

    def perguntar_numero(self, obra, pdf):
        """Shows a page of the work and asks for the number printed on it."""
        self.passagem = None
        self.abrir_no_leitor(obra, pdf)

        def quando_abrir():
            if self.leitor.obra and self.leitor.obra['id'] == obra['id'] and self.leitor.total_paginas:
                self.leitor.ir_para(pdf)
                QTimer.singleShot(0, self.painel.mostrar_correcao)
        if self.leitor.total_paginas and not self.leitor.ocupado():
            quando_abrir()
        else:
            self.leitor.abriu.connect(quando_abrir, Qt.SingleShotConnection)

    def corrigir_paginas(self, obra=None):
        obra = obra or self.leitor.obra
        if obra and not self.recusar_durante_atualizacao() and D.DialogoFaixas(self, obra).exec():
            self.depois_da_numeracao(obra['id'])
            self.recado.mostrar(tr('Page numbers saved.'))

    def depois_da_numeracao(self, oid):
        """Applies the new numbering to the passages already listed, for immediate copies."""
        vistas = {id(p): p for p in [*self.resultados, *getattr(self, 'passagens_atuais', []), *self.achados.passagens()]}
        do_livro = [p for p in vistas.values() if p['obra']['id'] == oid]
        impressa = N.numeracao(do_livro[0]['obra'], self.banco) if do_livro else None
        for p in do_livro:
            p['impressa'] = impressa(p['pdf_pag'])
        self.lista.viewport().update()
        self.achados.viewport().update()
        self.grifos.carregar()
        self.atualizar_impressa()
        self.sem_numero = N.obras_sem_numero(self.banco)
        self.filtrar_acervo()
        obra = next((o for o in self.obras if o['id'] == oid), None)
        if obra and N.completar_cesta(obra, self.banco):
            self.carregar_cesta()
        if self.esquecer_conferencias(lambda _, r: r.get('passagem') and r['passagem']['obra']['id'] == oid):
            self.mostrar_citacoes()          # their pages were compared with the old numbering

    def ler_sumario(self, arquivo):
        self.executar(lambda _: self.motor.sumario(arquivo), lambda itens: self.painel.receber_sumario(arquivo, itens),
                      erro=lambda _: self.painel.receber_sumario(arquivo, []))

    def passagem_do_leitor(self):
        """The selection (or the open page) as a passage, with the page the text really came from."""
        obra = self.leitor.obra
        if not obra or not self.leitor.total_paginas:
            return None
        a, b = self.leitor.paginas_selecionadas() or (self.leitor.pagina, self.leitor.pagina)
        ia, ib = self.impressa(obra, a), self.impressa(obra, b)
        impressa = ia if a == b else f'{ia}-{ib}' if ia and ib else ''
        return {'obra': obra, 'pdf_pag': a, 'pdf_fim': b, 'impressa': impressa, 'trecho': self.texto_selecionado()}

    def texto_selecionado(self):
        return self.preparar_texto_copia(self.leitor.texto_bruto_selecionado(), self.leitor.obra)

    def acao_da_selecao(self, qual):
        if qual == 'cesta':
            self.adicionar_selecao()
        elif qual == 'mais':
            b = self.painel.selecao.botoes['mais']
            self.menu_leitor(b.mapToGlobal(b.rect().bottomLeft()))
        else:
            self.copiar_texto_leitor(qual)

    def menu_leitor(self, ponto):
        menu = self.criar_menu_leitor()
        menu.exec(ponto)
        menu.deleteLater()

    def criar_menu_leitor(self):
        menu = QMenu(self)
        tem = self.leitor.tem_selecao()
        self.acoes_copia_texto(menu, self.copiar_texto_leitor, tem, atalhos=True)
        a = menu.addAction(tr('Add selection to basket'), self.adicionar_selecao)
        a.setEnabled(tem)
        a.setShortcut('Ctrl+D')
        sub = menu.addMenu(tr('Highlight'))
        sub.setEnabled(tem)
        for cor, nome in H.CORES.items():
            a = sub.addAction(C.bolinha(cor), nome, lambda c=cor: self.grifos.grifar(c))
            if cor == (self.config.value('cor_grifo') or H.PADRAO):
                a.setShortcut('Ctrl+H')
        menu.addSeparator()
        aberto = bool(self.leitor.total_paginas)
        for texto, acao in ((tr('Copy citation for this page'), lambda: self.copiar_metadados_leitor('tex')),
                            (tr('Select the whole page'), self.leitor.selecionar_pagina),
                            (tr('Search in this document'), lambda: self.pesquisar_em(self.leitor.obra))):
            menu.addAction(texto, acao).setEnabled(aberto)
        a = menu.addAction(tr('Search the selected text in the library'), self.pesquisar_selecao)
        a.setEnabled(tem)
        menu.addSeparator()
        self.menu_cortes(menu)
        return menu

    def pesquisar_selecao(self):
        palavras = self.texto_selecionado().replace('"', ' ').split()
        if palavras:
            texto = ' '.join(palavras[:12])
            self.limpar_filtros()
            self.pesquisar(texto if len(palavras) == 1 else f'"{texto}"')

    # ---------- copying ----------
    def preparar_texto_copia(self, texto, obra):
        """Joins broken lines and words, checking the spelling in the pages of the work itself."""
        oid = (obra or {}).get('id')
        vocabulario = set()
        for m in T.PARTIDA.finditer(texto):
            chave = (oid, m[1].casefold(), m[3].casefold())
            if chave not in self.cache_vocabulario:
                self.cache_vocabulario[chave] = N.vocabulario_copia(m[0], oid, self.banco) if oid else set()
            vocabulario.update(self.cache_vocabulario[chave])
        texto = T.texto_simples(texto, vocabulario)
        return T.juntar_letra_solta(texto, lambda a, b: N.palavra_inteira(a, b, oid, self.banco)) if oid else texto

    def opcoes_copia(self):
        return {'aspas': S.get('quotes'), **{chave: self.config.value('copia/'+chave, False, type=bool) for chave in ('corte_inicio', 'corte_fim')}}

    def menu_cortes(self, menu):
        sub = menu.addMenu(tr(r'Mark omissions with [\ldots]'))
        for chave, titulo in (('corte_inicio', tr('At the beginning of the quotation')), ('corte_fim', tr('At the end of the quotation'))):
            acao = sub.addAction(titulo)
            acao.setCheckable(True)
            acao.setChecked(self.opcoes_copia()[chave])
            acao.toggled.connect(lambda sim, k=chave: self.config.setValue('copia/'+k, sim))

    def acoes_copia_texto(self, menu, copiar, habilitada=True, atalhos=False):
        for formato, titulo, atalho in (('curta', tr('Copy quotation with citation'), 'Ctrl+Shift+C'),
                                        ('tex', tr('Copy text only (LaTeX)'), 'Ctrl+C'),
                                        ('bloco', tr('Copy block quotation'), 'Ctrl+Alt+C'),
                                        ('simples', tr('Copy plain text (no LaTeX)'), 'Ctrl+Alt+Shift+C')):
            acao = menu.addAction(titulo, lambda f=formato: copiar(f))
            acao.setEnabled(habilitada)
            if atalhos:
                acao.setShortcut(atalho)

    def copiar_pronto(self, texto, aviso, acao='', funcao=None):
        QApplication.clipboard().setText(texto)
        self.recado.mostrar(aviso, acao, funcao)

    def copiar_texto(self, texto, formato, passagem):
        if not texto:
            self.recado.mostrar(tr('Select some text first.'))
            return
        if formato == 'simples':
            self.copiar_pronto(texto, tr('Text copied, without LaTeX commands.'))
        elif formato == 'tex':
            self.copiar_pronto(T.converter(texto, **self.opcoes_copia()), tr('Text copied for LaTeX.'))
        else:
            r = E.copiar_passagem(passagem)
            self.copiar_pronto(T.citar(texto, r['tex'], bloco=formato == 'bloco', **self.opcoes_copia()),
                               *self.aviso_da_nota(r, passagem, tr('Quotation copied'), lambda p: self.copiar_texto(texto, formato, p)))

    def aviso_da_nota(self, r, passagem, inicio, refazer=None):
        """What the author must know before pasting: unknown page, new work or uncertain edition."""
        pagina = str(passagem.get('impressa') or '')
        texto = tr('{what}: {key}, p. {page}.').format(what=inicio, key=r['chave'], page=pagina or '?')
        if not pagina:
            texto += tr(' The printed page number was not detected.')
            obra = passagem['obra']
            if refazer and obra['id'] in self.sem_numero:
                return texto, tr('Say the number…'), lambda: self.numerar_e_refazer(passagem, refazer)
            texto += tr(' Check the page and fix it with the pencil in the reader.')
        if passagem['obra'].get('id') in self.reconhecidas:
            texto += tr(' The text came from an image: check it against the page.')
        if not r['existe']:
            obra = passagem['obra']
            return texto+tr(' The work is not in your .bib file yet.'), tr('Add to .bib'), lambda: self.adicionar_obras_ao_bib([obra])
        if self.situacao(passagem['obra'])['incerta']:
            texto += tr(' Check that the PDF is the same edition as in your .bib file.')
        return texto, '', None

    def numerar_e_refazer(self, passagem, refazer):
        """Asks for the number of the page just cited; then the citation can be copied again, now complete."""
        def copiar():
            impressa = N.numeracao(passagem['obra'], self.banco)
            paginas = [impressa(p) for p in dict.fromkeys((passagem['pdf_pag'], passagem.get('pdf_fim') or passagem['pdf_pag']))]
            refazer({**passagem, 'impressa': '-'.join(paginas) if all(paginas) else ''})
        self.sem_pagina = passagem['obra']['id'], lambda: self.proteger(copiar)
        self.perguntar_numero(passagem['obra'], passagem['pdf_pag'])

    def copiar_texto_leitor(self, formato):
        def copiar():
            p = self.passagem_do_leitor() if self.leitor.tem_selecao() else None
            self.copiar_texto(p and p['trecho'], formato, p)
            self.painel.selecao.hide()
        self.proteger(copiar)

    def copiar_trecho_busca(self, formato):
        p = self.lista.passagem()
        if p:
            self.proteger(lambda: self.copiar_texto(self.preparar_texto_copia(T.sem_chamadas(p['trecho'].strip(' …')), p['obra']), formato, p))
        else:
            self.recado.mostrar(tr('Choose a passage first.'))

    def copiar_metadados_leitor(self, formato):
        def copiar():
            p = self.passagem_do_leitor()
            if p:
                self.copiar_metadados(p, formato)
        self.proteger(copiar)

    def copiar_metadados(self, p, formato):
        r = E.copiar_passagem(p)
        if formato == 'tex':
            self.copiar_pronto(r['tex'], *self.aviso_da_nota(r, p, tr('Citation copied'), lambda p: self.copiar_metadados(p, formato)))
        elif formato == 'bib':
            self.copiar_pronto(r['bib'], (tr('.bib entry copied. The work is already in your .bib file as {key}.') if r['existe']
                                          else tr('.bib entry copied. Suggested key: {key}.')).format(key=r['chave']))
        else:
            self.copiar_pronto(r['referencia'], tr('Reference copied.'))

    def copiar_o_que_estiver(self):
        if self.leitor.tem_selecao():
            self.copiar_texto_leitor('curta')
        elif self.abas.currentIndex() == CESTA:
            self.copiar_trecho_cesta('curta')
        elif self.abas.currentIndex() == GRIFOS:
            self.grifos.copiar('curta')
        elif self.abas.currentIndex() == CONFERIR:
            self.copiar_achado('curta')
        else:
            self.copiar_trecho_busca('curta')

    def menu_passagem(self, lista, ponto):
        item = lista.itemAt(ponto)
        if not item:
            return
        lista.setCurrentItem(item)
        p = item.data(Qt.UserRole)
        menu = QMenu(self)
        self.acoes_copia_texto(menu, self.copiar_trecho_busca if lista is self.lista else self.copiar_achado)
        menu.addAction(tr('Copy only the citation'), lambda: self.proteger(lambda: self.copiar_metadados(p, 'tex')))
        menu.addAction(tr('Copy reference as plain text'), lambda: self.proteger(lambda: self.copiar_metadados(p, 'referencia')))
        menu.addSeparator()
        menu.addAction(tr('Add to basket'), lambda: self.guardar(p))
        menu.addAction(tr('See only this work'), lambda: self.filtrar_livro(p['obra']['id'])).setEnabled(lista is self.lista)
        menu.exec(lista.viewport().mapToGlobal(ponto))
        menu.deleteLater()

    # ---------- basket ----------
    def recusar_durante_atualizacao(self):
        if self.atualizando:
            self.recado.mostrar(tr('Wait until the library finishes updating before changing this.'))
        return self.atualizando

    def guardar(self, p):
        if not p or not p['trecho'] or self.recusar_durante_atualizacao():
            return

        def gravar():
            nova = N.adicionar(p, self.banco)
            self.carregar_cesta()
            self.recado.mostrar(tr('Added to the basket.') if nova else tr('This passage was already in the basket.'), tr('See basket'), lambda: self.mostrar_aba(CESTA), 4000)
        self.proteger(gravar)

    def adicionar(self):
        p = self.lista.passagem()
        if p:
            self.guardar(dict(p, trecho=T.sem_chamadas(p['trecho'].strip(' …'))))
        else:
            self.recado.mostrar(tr('Choose a passage first.'))

    def adicionar_selecao(self):
        self.proteger(lambda: self.guardar(self.passagem_do_leitor() if self.leitor.tem_selecao() else None))

    def adicionar_o_que_estiver(self):
        if self.leitor.tem_selecao():
            self.adicionar_selecao()
        elif self.abas.currentIndex() == CONFERIR:
            self.guardar(self.passagem_conferida())
        elif self.abas.currentIndex() == GRIFOS:
            self.grifos.levar_para_cesta()
        elif self.abas.currentIndex() == BUSCA:
            self.adicionar()

    def construir_cesta(self):
        aba = QWidget()
        fora = QVBoxLayout(aba)
        fora.setContentsMargins(0, 10, 4, 4)
        self.centro_cesta = QStackedWidget()
        fora.addWidget(self.centro_cesta)
        vazio = QWidget()
        v = QVBoxLayout(vazio)
        v.setContentsMargins(10, 26, 10, 10)
        v.addWidget(rotulo(tr('The basket is empty'), 'titulo'))
        v.addWidget(rotulo(tr('Gather here the passages for the chapter or article you are writing. Use “+ Basket” in the '
                              'search or select some text in the reader. Then export everything to LaTeX at once.'), 'suave', True))
        v.addStretch(1)
        self.centro_cesta.addWidget(vazio)
        cheia = QWidget()
        lay = QVBoxLayout(cheia)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        topo = QHBoxLayout()
        self.resumo_cesta = rotulo('', 'suave')
        topo.addWidget(self.resumo_cesta, 1)
        botao(tr('Export…'), self.exportar_cesta, topo, principal=True, dica=tr('Quotations, citations, bibliography or Markdown for the whole basket'))
        lay.addLayout(topo)
        divisor = QSplitter(Qt.Vertical)
        divisor.setChildrenCollapsible(False)
        self.lista_cesta = C.ListaPassagens()
        self.lista_cesta.setAccessibleName(tr('Passages in the basket'))
        self.lista_cesta.setDragDropMode(QAbstractItemView.InternalMove)
        self.lista_cesta.model().rowsMoved.connect(lambda *_: QTimer.singleShot(0, self.gravar_ordem))
        self.lista_cesta.currentItemChanged.connect(lambda atual, _: self.selecionar_cesta(atual))
        divisor.addWidget(self.lista_cesta)
        detalhe = QFrame()
        detalhe.setObjectName('cartao')
        f = QFormLayout(detalhe)
        f.setContentsMargins(12, 10, 12, 10)
        f.setLabelAlignment(Qt.AlignRight | Qt.AlignTop)
        self.trecho_cesta = QPlainTextEdit()
        self.trecho_cesta.setMinimumHeight(56)
        self.trecho_cesta.setToolTip(tr('You can trim the passage; the original document does not change.'))
        self.nota_cesta = QPlainTextEdit()
        self.nota_cesta.setMinimumHeight(40)
        self.nota_cesta.setPlaceholderText(tr('Your note: where to use it, which argument it supports…'))
        self.pagina_cesta = QLineEdit()
        self.pagina_cesta.setMaximumWidth(130)
        self.pagina_cesta.setPlaceholderText(tr('unknown'))
        self.pagina_cesta.setToolTip(tr('Applies only to this passage. Accepts roman numerals (xii) and ranges (80-81).'))
        for texto, campo in ((tr('Passage'), self.trecho_cesta), (tr('Note'), self.nota_cesta), (tr('Page'), self.pagina_cesta)):
            f.addRow(rotulo(texto, 'suave'), campo)
        divisor.addWidget(detalhe)
        divisor.setStretchFactor(0, 3)
        divisor.setStretchFactor(1, 1)
        divisor.setSizes([400, 210])
        lay.addWidget(divisor, 1)
        acoes = QHBoxLayout()
        self.botao_copiar(acoes, self.copiar_trecho_cesta)
        acoes.addStretch(1)
        botao('', lambda: self.mover_cesta(-1), acoes, 'cima', tr('Move up'), plano=True)
        botao('', lambda: self.mover_cesta(1), acoes, 'baixo', tr('Move down'), plano=True)
        self.bt_remover = botao(tr('Remove'), self.remover_cesta, acoes, 'lixo', tr('Remove from the basket (you can undo)'), plano=True)
        lay.addLayout(acoes)
        self.centro_cesta.addWidget(cheia)
        self.abas.addTab(aba, tr('Basket'))
        self.editando = None
        self.espera_cesta = QTimer(self)
        self.espera_cesta.setSingleShot(True)
        self.espera_cesta.setInterval(500)
        self.espera_cesta.timeout.connect(self.gravar_detalhes_cesta)
        for sinal in (self.trecho_cesta.textChanged, self.nota_cesta.textChanged, self.pagina_cesta.textEdited):
            sinal.connect(lambda *_: self.editando is not None and self.espera_cesta.start())

    def carregar_cesta(self, selecionar=None):
        self.gravar_detalhes_cesta()
        atual = selecionar or (self.lista_cesta.passagem() or {}).get('id')
        itens = N.cesta(self.banco)
        for p in itens:
            p['usado'] = self.no_texto(p['trecho'])
        self.editando = None
        self.lista_cesta.preencher(itens)
        n = len(itens)
        self.abas.setTabText(CESTA, tr('Basket ({n})').format(n=n) if n else tr('Basket'))
        self.resumo_cesta.setText(trn('{n} passage', '{n} passages', n)+' · '+tr('drag to change the order'))
        self.centro_cesta.setCurrentIndex(1 if n else 0)
        linha = next((i for i, p in enumerate(itens) if p['id'] == atual), None)
        if linha is not None:
            self.lista_cesta.blockSignals(True)      # reloading must not change the work open in the reader
            self.lista_cesta.setCurrentRow(linha)
            self.lista_cesta.blockSignals(False)
            self.lista_cesta.remedir()
        self.mostrar_detalhes_cesta()

    def selecionar_cesta(self, item):
        self.gravar_detalhes_cesta()
        self.mostrar_detalhes_cesta()
        if item:
            self.abrir_passagem(item.data(Qt.UserRole))

    def mostrar_detalhes_cesta(self):
        p = self.lista_cesta.passagem()
        self.editando = None
        for campo, valor in ((self.trecho_cesta, 'trecho'), (self.nota_cesta, 'anotacao')):
            campo.setPlainText(p[valor] if p else '')
            campo.setEnabled(bool(p))
        self.pagina_cesta.setText(p['impressa'] if p else '')
        self.pagina_cesta.setEnabled(bool(p))
        self.editando = p and p['id']

    def gravar_detalhes_cesta(self):
        """Saves only what changed in the text, note or page of the passage being edited."""
        self.espera_cesta.stop()
        if self.editando is None:
            return
        for i in range(self.lista_cesta.count()):
            item = self.lista_cesta.item(i)
            p = item.data(Qt.UserRole)
            if p['id'] != self.editando:
                continue
            valores = {'trecho': self.trecho_cesta.toPlainText().strip(), 'anotacao': self.nota_cesta.toPlainText().strip(),
                       'impressa': self.pagina_cesta.text().strip()}
            if not valores['trecho']:
                del valores['trecho']
            mudou = {k: v for k, v in valores.items() if v != p[k]}
            if mudou:
                def gravar():
                    for k, v in mudou.items():
                        N.editar_cesta(p['id'], k, v, self.banco)
                self.proteger(gravar)
                p.update(mudou)
                self.lista_cesta.blockSignals(True)
                item.setData(Qt.UserRole, p)
                self.lista_cesta.blockSignals(False)
                self.lista_cesta.scheduleDelayedItemsLayout()
                if self.passagem and self.passagem.get('id') == p['id']:
                    self.passagem = p
                    self.atualizar_impressa()
            return

    def gravar_ordem(self):
        N.ordenar_cesta([p['id'] for p in self.lista_cesta.passagens()], self.banco)

    def mover_cesta(self, passo):
        self.gravar_detalhes_cesta()
        ids = [p['id'] for p in self.lista_cesta.passagens()]
        i = self.lista_cesta.currentRow()
        if i >= 0 and 0 <= i+passo < len(ids):
            ids[i], ids[i+passo] = ids[i+passo], ids[i]
            N.ordenar_cesta(ids, self.banco)
            self.carregar_cesta()

    def remover_cesta(self):
        p = self.lista_cesta.passagem()
        if not p:
            return
        self.gravar_detalhes_cesta()

        def remover():
            linhas = N.remover_cesta([p['id']], self.banco)
            i = self.lista_cesta.currentRow()
            restantes = [x['id'] for x in self.lista_cesta.passagens() if x['id'] != p['id']]
            self.editando = None
            self.carregar_cesta(restantes[min(i, len(restantes)-1)] if restantes else None)

            def desfazer():
                N.devolver_cesta(linhas, self.banco)
                self.carregar_cesta(p['id'])
            self.recado.mostrar(tr('Passage removed from the basket.'), tr('Undo'), lambda: self.proteger(desfazer))
        self.proteger(remover)

    def copiar_trecho_cesta(self, formato):
        self.gravar_detalhes_cesta()
        p = self.lista_cesta.passagem()
        if p:
            self.proteger(lambda: self.copiar_texto(self.preparar_texto_copia(p['trecho'], p['obra']), formato, p))
        else:
            self.recado.mostrar(tr('Choose a passage in the basket first.'))

    def exportar_cesta(self):
        self.gravar_detalhes_cesta()

        def abrir():
            D.DialogoExportar(self, N.cesta(self.banco)).exec()
        self.proteger(abrir)

    # ---------- quotation check ----------
    def construir_conferencia(self):
        aba = QWidget()
        lay = QVBoxLayout(aba)
        lay.setContentsMargins(0, 10, 4, 4)
        lay.setSpacing(8)
        linha = QHBoxLayout()
        linha.setSpacing(4)
        self.bt_meu_livro = botao(tr('My manuscript'), lambda: self.mudar_modo(1), linha,
                                  dica=tr('Compare the quotations and paraphrases of your manuscript with the PDFs'))
        self.bt_citacao = botao(tr('One quotation'), lambda: self.mudar_modo(0), linha, dica=tr('Find out which work and page a passage comes from'))
        grupo = QButtonGroup(self)
        for b in (self.bt_meu_livro, self.bt_citacao):
            b.setCheckable(True)
            grupo.addButton(b)
        linha.addStretch(1)
        lay.addLayout(linha)
        self.pilha_conferencia = QStackedWidget()
        self.pilha_conferencia.addWidget(self.construir_citacao())
        self.pilha_conferencia.addWidget(self.construir_livro())
        lay.addWidget(self.pilha_conferencia, 1)
        self.abas.addTab(aba, tr('Check'))
        self.mudar_modo(self.config.value('conferir_modo', int(E.ha_manuscrito()), type=int), lembrar=False)
        self.mostrar_manuscrito()
        self.abas.currentChanged.connect(lambda _: self.acompanhar_manuscrito())

    def mudar_modo(self, qual, lembrar=True):
        self.pilha_conferencia.setCurrentIndex(1 if qual else 0)
        (self.bt_meu_livro if qual else self.bt_citacao).setChecked(True)
        if lembrar:
            self.config.setValue('conferir_modo', 1 if qual else 0)
            self.acompanhar_manuscrito()

    def modo_livro(self):
        return self.pilha_conferencia.currentIndex() == 1

    def passagem_conferida(self):
        """The passage in focus in the tab, in either mode."""
        if not self.modo_livro():
            return self.achados.passagem()
        linha = self.quadro_livro.currentItem()
        return self.no_quadro[linha.data(0, Qt.UserRole)].get('passagem') if linha else None

    def copiar_achado(self, formato):
        p = self.passagem_conferida()
        if p:
            self.proteger(lambda: self.copiar_texto(self.preparar_texto_copia(p['trecho'], p['obra']), formato, p))
        else:
            self.recado.mostrar(tr('Check a quotation first.'))

    # One quotation: paste a passage and find out where it comes from.
    def construir_citacao(self):
        quadro = QWidget()
        lay = QVBoxLayout(quadro)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        self.citacao = QPlainTextEdit()
        self.citacao.setPlaceholderText(tr('Paste a quotation here to find out which work and page it comes from, and whether it matches '
                                           'the original.'))
        self.citacao.setMaximumHeight(96)
        lay.addWidget(self.citacao)
        linha = QHBoxLayout()
        self.bt_conferir = botao(tr('Check'), self.conferir, linha, principal=True)
        self.bt_onde = self.botao_menu(self.montar_menu_onde, linha, tr('Where to look for the quotation'))
        linha.addStretch(1)
        lay.addLayout(linha)
        self.estado_conferencia = rotulo('', 'suave', True)
        lay.addWidget(self.estado_conferencia)
        self.bt_ampliar = botao(tr('Search the whole library'), lambda: self.definir_onde('acervo'))
        self.bt_ampliar.hide()
        linha = QHBoxLayout()
        linha.addWidget(self.bt_ampliar)
        linha.addStretch(1)
        lay.addLayout(linha)
        divisor = QSplitter(Qt.Vertical)
        divisor.setChildrenCollapsible(False)
        self.achados = C.ListaPassagens()
        self.achados.setAccessibleName(tr('Where the quotation was found'))
        self.achados.currentItemChanged.connect(lambda atual, _: self.selecionar_achado(atual))
        self.achados.setContextMenuPolicy(Qt.CustomContextMenu)
        self.achados.customContextMenuRequested.connect(lambda p: self.menu_passagem(self.achados, p))
        divisor.addWidget(self.achados)
        self.diferencas = QTextBrowser()
        self.diferencas.setOpenLinks(False)
        self.diferencas.setMinimumHeight(90)
        divisor.addWidget(self.diferencas)
        divisor.setSizes([300, 170])
        lay.addWidget(divisor, 1)
        self.acoes_conferencia = QWidget()
        acoes = QHBoxLayout(self.acoes_conferencia)
        acoes.setContentsMargins(0, 0, 0, 0)
        self.botao_copiar(acoes, self.copiar_achado)
        botao(tr('+ Basket'), lambda: self.guardar(self.achados.passagem()), acoes)
        acoes.addStretch(1)
        self.acoes_conferencia.setEnabled(False)
        lay.addWidget(self.acoes_conferencia)
        self.definir_onde('acervo')
        return quadro

    def botao_menu(self, montar, layout, dica):
        """Button that only opens a menu, built on the spot."""
        b = QToolButton()
        b.setPopupMode(QToolButton.InstantPopup)
        b.setToolTip(dica)
        b.setAccessibleName(dica)
        b.setMenu(QMenu(b))
        b.menu().aboutToShow.connect(montar)
        layout.addWidget(b)
        return b

    def texto_onde(self):
        """Where the quotation is searched for: on the button and in the middle of a sentence."""
        tipo, ids = self.onde
        if tipo == 'citadas':
            return tr('Only in cited works'), tr('the works cited in “{name}”').format(name=self.nome_manuscrito())
        if tipo == 'obras' and len(ids) == 1:
            titulo = next((o['titulo'] for o in self.obras if o['id'] in ids), None) or tr('Untitled')
            return tr('Only in “{title}”').format(title=curto(titulo, 28)), tr('“{title}”').format(title=titulo)
        if tipo == 'obras':
            return tr('Only in {n} works').format(n=len(ids)), tr('the {n} chosen works').format(n=len(ids))
        return tr('In the whole library'), tr('the whole library')

    def definir_onde(self, tipo, ids=(), refazer=True):
        """Changes where to look. If a quotation is already there, looks for it again."""
        self.onde = ('acervo', set()) if tipo == 'obras' and not ids else (tipo, set(ids))
        self.bt_onde.setText(self.texto_onde()[0]+'  ▾')
        if refazer and len(self.texto_colado().split()) >= 3:
            self.conferir()

    def montar_menu_onde(self):
        menu, obra = self.bt_onde.menu(), self.leitor.obra
        menu.clear()
        opcoes = [(tr('In the whole library'), 'acervo', set())]
        if obra:
            opcoes.append((tr('Only in “{title}”, open on the right').format(title=curto(obra['titulo'] or tr('Untitled'), 48)), 'obras', {obra['id']}))
        if E.ha_manuscrito():
            opcoes.append((tr('Only in the works cited in “{name}”').format(name=curto(self.nome_manuscrito(), 40)), 'citadas', set()))
        for texto, tipo, ids in opcoes:
            a = menu.addAction(texto, lambda tipo=tipo, ids=ids: self.definir_onde(tipo, ids))
            a.setCheckable(True)
            a.setChecked(self.onde == (tipo, ids))
        menu.addSeparator()
        menu.addAction(tr('Choose works…'), self.escolher_onde)

    def escolher_onde(self):
        ids = self.perguntar_obras(self.onde[1])
        if ids is not None:
            self.definir_onde('obras', ids)

    def texto_colado(self):
        return N.normalizar(M.limpar_tex(self.citacao.toPlainText()))

    def conferir(self):
        texto = M.limpar_tex(self.citacao.toPlainText())
        if len(self.texto_colado().split()) < 3:
            self.recado.mostrar(tr('Paste at least three words of the quotation.'))
            return
        self.mudar_modo(0)
        self.conferencia_versao += 1
        versao, (tipo, ids), onde = self.conferencia_versao, self.onde, self.texto_onde()[1]
        if tipo != 'obras':
            ids = self.obras_citadas() if tipo == 'citadas' else None
        self.estado_conferencia.setText(tr('Searching {where}…').format(where=onde))
        self.bt_ampliar.hide()
        self.bt_conferir.setEnabled(False)

        def receber(r):
            if versao == self.conferencia_versao:
                self.bt_conferir.setEnabled(True)
                self.receber_conferencia(r, texto, onde, ids is not None)

        def falhar(e):
            if versao == self.conferencia_versao:
                self.bt_conferir.setEnabled(True)
                self.estado_conferencia.setText('')
            self.erro(e)
        self.executar(lambda _: N.conferir(texto, self.banco, obras=ids), receber, falhar)

    def receber_conferencia(self, achados, texto, onde, so_em_parte):
        self.texto_conferido = texto
        self.achados.preencher(achados)
        self.diferencas.clear()
        self.acoes_conferencia.setEnabled(bool(achados))
        exatas = sum(p['exata'] for p in achados)
        self.bt_ampliar.setVisible(so_em_parte and not exatas)
        if not achados:
            self.estado_conferencia.setText(tr('This text was not found in {where}. It may come from another edition or translation, or from a PDF '
                                               'without text; this does not prove that the quotation is wrong.').format(where=onde))
            return
        self.estado_conferencia.setText(trn('Identical text in {n} place.', 'Identical text in {n} places.', exatas) if exatas else
                                        tr('No identical text in {where}. These are the closest matches; see the differences below.').format(where=onde))
        self.achados.setCurrentRow(0)

    def selecionar_achado(self, item):
        if item:
            p = item.data(Qt.UserRole)
            self.diferencas.setHtml(L.diferencas_html(self.texto_conferido, p['trecho']))
            self.abrir_passagem(p)

    # My manuscript: choose the manuscript, the chapter and the work, and compare the quotations with the PDFs.
    def construir_livro(self):
        quadro = QWidget()
        lay = QVBoxLayout(quadro)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        cartao = QFrame()
        cartao.setObjectName('cartao')
        c = QHBoxLayout(cartao)
        c.setContentsMargins(12, 8, 8, 8)
        textos = QVBoxLayout()
        textos.setSpacing(1)
        self.rotulo_manuscrito = C.RotuloCurto('', 'titulo')
        self.rotulo_pasta = C.RotuloCurto('', 'suave', Qt.ElideMiddle)
        textos.addWidget(self.rotulo_manuscrito)
        textos.addWidget(self.rotulo_pasta)
        c.addLayout(textos, 1)
        self.bt_escolher = botao(tr('Choose…'), self.escolher_manuscrito, c, principal=True)
        self.bt_trocar = self.botao_menu(self.montar_menu_manuscritos, c, tr('Check another manuscript'))
        self.bt_trocar.setText(tr('Switch')+'  ▾')
        lay.addWidget(cartao)
        linha = QHBoxLayout()
        linha.setSpacing(4)
        self.bt_diretas = botao(tr('Direct quotations'), lambda: self.mudar_tipo('citacoes'), linha, dica=tr('Text in quotation marks or in a block, compared word by word'))
        self.bt_parafrases = botao(tr('Paraphrases'), lambda: self.mudar_tipo('parafrases'), linha,
                                   dica=tr('Your own words with a citation: shows the cited page beside your sentence, for you to decide'))
        self.bt_sem_aspas = botao(tr('No quotes'), lambda: self.mudar_tipo('sem_aspas'), linha,
                                  dica=tr('Passages of your text with the same words as a PDF of the library, but without quotation marks'))
        grupo = QButtonGroup(self)
        for b in (self.bt_diretas, self.bt_parafrases, self.bt_sem_aspas):
            b.setCheckable(True)
            grupo.addButton(b)
        self.bt_diretas.setChecked(True)
        linha.addStretch(1)
        lay.addLayout(linha)
        linha = QHBoxLayout()
        self.capitulo, self.obra_citada = C.Escolha(tr('Chapter')), C.Escolha(tr('Cited work'))
        self.capitulo.currentIndexChanged.connect(lambda _: self.mostrar_obras_citadas())
        self.obra_citada.currentIndexChanged.connect(lambda _: self.mostrar_citacoes())
        linha.addWidget(self.capitulo, 1)
        linha.addWidget(self.obra_citada, 1)
        lay.addLayout(linha)
        linha = QHBoxLayout()
        self.bt_livro = botao(tr('Check'), self.conferir_livro, linha, principal=True,
                              dica=tr('Compares each item of the list with the PDF of the cited work. Nothing is changed.'))
        self.bt_relatorio = botao(tr('Report…'), self.mostrar_relatorio, linha, dica=tr('What to correct and which works are missing, to save or print'))
        linha.addStretch(1)
        self.bt_revisar_bib = botao(tr('Review .bib…'), self.revisar_bib, linha, dica=tr('Missing data, mistakes, repeated works and works never cited'), plano=True)
        lay.addLayout(linha)
        self.estado_livro = rotulo('', 'suave', True)
        lay.addWidget(self.estado_livro)
        self.quadro_livro = QTreeWidget()
        self.quadro_livro.setAccessibleName(tr('Citations of the manuscript'))
        self.quadro_livro.setRootIsDecorated(False)
        self.quadro_livro.setHeaderLabels([tr('Status'), tr('Text'), tr('Page')])
        self.quadro_livro.setUniformRowHeights(True)
        self.quadro_livro.setColumnWidth(0, 116)
        self.quadro_livro.setColumnWidth(2, 62)
        self.quadro_livro.header().setStretchLastSection(False)
        self.quadro_livro.header().setSectionResizeMode(1, QHeaderView.Stretch)
        self.quadro_livro.currentItemChanged.connect(lambda atual, _: self.selecionar_do_livro(atual))
        self.no_quadro = []                  # the quotations of the list; each row keeps only its position here
        divisor = QSplitter(Qt.Vertical)
        divisor.setChildrenCollapsible(False)
        divisor.addWidget(self.quadro_livro)
        self.detalhe_livro = QTextBrowser()
        self.detalhe_livro.setOpenLinks(False)
        self.detalhe_livro.anchorClicked.connect(lambda url: self.abrir_no_editor() if url.toString() == 'editor' else self.abrir_pagina_sugerida(url.toString()))
        self.detalhe_livro.setMinimumHeight(110)
        divisor.addWidget(self.detalhe_livro)
        divisor.setSizes([300, 250])
        lay.addWidget(divisor, 1)
        self.bt_aprovar = botao(tr('I read it: the page supports my sentence'), self.aprovar)
        self.bt_aprovar.hide()
        linha = QHBoxLayout()
        self.bt_editor = botao(tr('Open in the editor'), self.abrir_no_editor, linha, 'lapis', tr('Opens your text editor at the line of this citation'))
        self.bt_editor.setEnabled(False)
        self.quadro_livro.itemDoubleClicked.connect(lambda *_: self.abrir_no_editor())
        linha.addWidget(self.bt_aprovar)
        linha.addStretch(1)
        lay.addLayout(linha)
        return quadro

    def do_manuscrito(self):
        """The items of the chosen kind: direct quotations, paraphrases or passages without quotation marks."""
        return ((self.sem_aspas if self.tipo_livro() == 'sem_aspas' else self.leitura) or {}).get(self.tipo_livro(), [])

    def tipo_livro(self):
        return 'parafrases' if self.bt_parafrases.isChecked() else 'sem_aspas' if self.bt_sem_aspas.isChecked() else 'citacoes'

    def mudar_tipo(self, qual):
        {'citacoes': self.bt_diretas, 'parafrases': self.bt_parafrases, 'sem_aspas': self.bt_sem_aspas}[qual].setChecked(True)
        self.mostrar_manuscrito()
        self.refazer_sem_aspas()

    def revisar_bib(self):
        if not E.BIB.is_file():
            self.recado.mostrar(tr('Choose your .bib file first.'), tr('Preferences…'), self.preferencias)
            return
        self.proteger(lambda: D.DialogoRevisaoBib(self).exec())

    def abrir_pagina_sugerida(self, qual):
        linha = self.quadro_livro.currentItem()
        i = self.no_quadro[linha.data(0, Qt.UserRole)] if linha else {}
        p = i.get('passagem') if qual == 'citada' else i.get('outras', [])[int(qual.partition(':')[2])]
        if p:
            self.abrir_parafrase(i, p)

    def abrir_parafrase(self, i, p):
        self.abrir_passagem(p, {(x,) for x in i['radicais']})

    def aprovar(self):
        """Only the author can say that a paraphrase is faithful, or that a passage is fine without quotation marks. The answer is
        kept until the sentence changes."""
        linha = self.quadro_livro.currentItem()
        i = self.no_quadro[linha.data(0, Qt.UserRole)] if linha else None
        if not i:
            return
        sim, n = not i.get('aprovada'), linha.data(0, Qt.UserRole)

        def gravar():
            N.aprovar_parafrase(Q.marca(i) if i.get('sem_aspas') else L.marca_parafrase(i), sim, self.banco)
            self.mostrar_citacoes()
            if sim and self.no_quadro:              # the next one to read takes its place in the list
                self.quadro_livro.setCurrentItem(self.quadro_livro.topLevelItem(min(n, len(self.no_quadro)-1)))
        self.proteger(gravar)

    def mostrar_manuscrito(self):
        """Name, folder, chapters, works and quotations of the manuscript in use. The number after each name counts quotations."""
        ha = E.ha_manuscrito()
        self.rotulo_manuscrito.definir(self.nome_manuscrito() or tr('No manuscript yet'))
        self.rotulo_pasta.definir(S.short(E.PASTA) if ha else tr('Choose the folder of your .tex files.'))
        self.rotulo_pasta.setToolTip('\n'.join(map(str, (E.PASTA, *E.bibs()))) if ha else '')
        self.bt_escolher.setVisible(not ha)
        self.bt_trocar.setVisible(ha)
        lido = self.leitura or {'citacoes': [], 'parafrases': [], 'capitulos': [], 'nivel': 'chapter'}
        for b, nome, quais in ((self.bt_diretas, tr('Direct quotations'), lido['citacoes']), (self.bt_parafrases, tr('Paraphrases'), lido['parafrases']),
                               (self.bt_sem_aspas, tr('No quotes'), (self.sem_aspas or {}).get('sem_aspas'))):
            b.setText(f'{nome} ({len(quais)})' if quais else nome)
        self.bt_revisar_bib.setVisible(E.BIB.is_file())
        quantas = Counter(c['capitulo'] for c in self.do_manuscrito())
        todos = {'chapter': tr('All chapters'), 'section': tr('All sections')}.get(lido['nivel'], tr('All files'))
        self.capitulo.preencher([(todos, '', True)]+[
            (f"{c['titulo']} ({quantas[c['titulo']]})", c['titulo'], bool(quantas[c['titulo']])) for c in lido['capitulos']
            if quantas[c['titulo']] or c['tipo'] == 'numerado'])
        self.mostrar_obras_citadas()

    def mostrar_obras_citadas(self):
        citacoes = M.recortar(self.do_manuscrito(), self.capitulo.currentData())
        quantas, campos = Counter(c['chave'] for c in citacoes), dict(self.registros())
        nomes = sorted(((E.nome_curto(k, campos.get(k, {})), k) for k in quantas), key=lambda x: N.normalizar(x[0]))
        self.obra_citada.preencher([(tr('All works'), '', True)]+[(f'{nome} ({quantas[k]})', k, True) for nome, k in nomes])
        self.mostrar_citacoes()

    def mostrar_citacoes(self, abrir=False):
        """The chosen quotations, with the last result of each one. First, what needs attention."""
        q, atual = self.quadro_livro, None
        antes = q.currentItem() and M.identidade(self.no_quadro[q.currentItem().data(0, Qt.UserRole)])
        cores = {'atencao': C.AVISO, 'certo': C.CERTO, 'perto': C.DESTAQUE}
        ordem = {'atencao': 0, 'novo': 1, 'perto': 2, 'sem': 3, 'certo': 4}
        tipo = self.tipo_livro()
        citacoes = M.recortar(self.do_manuscrito(), self.capitulo.currentData(), self.obra_citada.currentData())
        novas = L.PARAFRASE_NOVA if tipo == 'parafrases' else L.A_CONFERIR
        itens = [dict(c) if tipo == 'sem_aspas' else {**c, **self.resultados_livro.get(M.identidade(c), novas)} for c in citacoes]
        lidas = N.parafrases_lidas(self.banco) if tipo != 'citacoes' else ()
        for i in itens if lidas else ():
            if tipo == 'sem_aspas' and Q.marca(i) in lidas:
                i.update(Q.ACEITO)
            elif tipo == 'parafrases' and L.marca_parafrase(i) in lidas:
                i.update(L.APROVADA, aprovada=True)
        self.no_quadro = sorted(itens, key=lambda i: ordem[i['nivel']])
        q.blockSignals(True)
        q.clear()
        for n, i in enumerate(self.no_quadro):
            linha = QTreeWidgetItem([i['rotulo'], i['texto'], i['pagina'] or '–'])
            linha.setData(0, Qt.UserRole, n)
            linha.setForeground(0, QColor(cores.get(i['nivel'], C.SUAVE)))
            linha.setToolTip(1, f"{i['texto']}\n\n{i['chave']} · {i['capitulo']}")
            q.addTopLevelItem(linha)
            if atual is None and M.identidade(i) == antes:
                atual = linha
        if atual:
            q.setCurrentItem(atual)
        q.blockSignals(False)
        self.selecionar_do_livro(atual, abrir)
        self.mostrar_estado_livro()

    def selecionar_do_livro(self, linha, abrir=True):
        self.detalhe_livro.clear()
        i = self.no_quadro[linha.data(0, Qt.UserRole)] if linha else {}
        self.bt_editor.setEnabled(bool(i))
        self.bt_aprovar.setVisible(bool(i.get('parafrase') or i.get('sem_aspas')))
        if i.get('sem_aspas'):
            self.bt_aprovar.setText(tr('Show it as a problem again') if i.get('aprovada') else tr('It is fine without quotation marks'))
        else:
            self.bt_aprovar.setText(tr('Read again') if i.get('aprovada') else tr('I read it: the page supports my sentence'))
        if linha:
            self.detalhe_livro.setHtml(L.detalhe_html(i))
            if abrir and i.get('passagem'):
                if 'radicais' in i:
                    self.abrir_parafrase(i, i['passagem'])
                else:
                    self.abrir_passagem(i['passagem'])

    def mostrar_relatorio(self):
        """The items in view, in the order of the manuscript, with their results."""
        ordem = {M.identidade(c): n for n, c in reversed(list(enumerate(self.do_manuscrito())))}
        itens = sorted((i for i in self.no_quadro if not (i.get('sem_aspas') and i.get('aprovada'))), key=lambda i: ordem.get(M.identidade(i), 0))
        parte = [{'citacoes': tr('Direct quotations'), 'parafrases': tr('Paraphrases'), 'sem_aspas': tr('Same words, without quotation marks')}[self.tipo_livro()],
                 *(c.currentText().rsplit(' (', 1)[0] for c in (self.capitulo, self.obra_citada) if c.currentData())]
        D.DialogoRelatorio(self, Y.gerar(itens, self.registros(), self.nome_manuscrito(), ' · '.join(parte))).exec()

    def abrir_no_editor(self):
        """The .tex file at the line of the citation: whoever found a problem corrects it there, and this list follows."""
        linha = self.quadro_livro.currentItem()
        if linha:
            i = self.no_quadro[linha.data(0, Qt.UserRole)]
            nome = self.proteger(lambda: V.abrir(i['caminho'], i['linha']))
            if nome:
                self.recado.mostrar(tr('Opened in {name}: {file}, line {n}').format(name=nome, file=i['arquivo'], n=i['linha']))

    def mostrar_estado_livro(self):
        """The button and the sentence above the list: what is missing, what is known, or why there is nothing to check."""
        ocupado, n, lido = bool(self.conferindo), len(self.no_quadro), self.leitura
        niveis = Counter('lida' if i.get('aprovada') else i['nivel'] for i in self.no_quadro)
        for w in (self.capitulo, self.obra_citada):
            w.setEnabled(not ocupado and w.count() > 1)
        self.bt_trocar.setEnabled(not ocupado)
        parafrases, sem_aspas = self.bt_parafrases.isChecked(), self.bt_sem_aspas.isChecked()
        self.detalhe_livro.setPlaceholderText('' if not n else tr('Click a sentence to see it beside the cited page.') if parafrases else
                                              tr('Click a quotation to see the comparison and open the page of the PDF.'))
        por_ver = [i for i in self.no_quadro if M.identidade(i) not in self.resultados_livro]
        self.bt_livro.setEnabled(ocupado or n > 0)
        self.bt_livro.setText(tr('Stop') if ocupado else tr('Check') if not n else tr('Check again') if not por_ver else
                              trn('Compare {n} paraphrase', 'Compare {n} paraphrases', n) if parafrases else trn('Check {n} quotation', 'Check {n} quotations', n))
        self.bt_relatorio.setVisible(not ocupado and any(i['nivel'] == 'atencao' if sem_aspas else i['nivel'] != 'novo' for i in self.no_quadro))
        if sem_aspas and not ocupado:
            self.bt_livro.setEnabled(bool(lido and lido['arquivos']))
            self.bt_livro.setText(tr('Search again') if self.sem_aspas else tr('Search'))
        if ocupado:
            return
        if not E.ha_manuscrito():
            texto = tr('Each direct quotation is then compared with the PDF of the cited work. Nothing is changed in your text.')
        elif not lido:
            texto = tr('Reading the manuscript…')
        elif not lido['arquivos']:
            texto = tr('There are no .tex files in this folder.')
        elif sem_aspas:
            texto = self.estado_sem_aspas(niveis)
        elif not self.do_manuscrito():
            texto = (tr('This manuscript does not cite any work yet.') if not lido['notas'] else tr('No paraphrases: all the citations go with direct quotations.') if parafrases else
                     tr('No direct quotations. The citations of this manuscript go with paraphrases: see them in the button above.'))
        elif niveis['novo'] == n:
            texto = (trn('{n} paraphrase, not compared yet.', '{n} paraphrases, not compared yet.', n) if parafrases else
                     trn('{n} direct quotation, not checked yet.', '{n} direct quotations, not checked yet.', n))
        else:
            # “1” is written out where the English text would be the same for one and for many.
            frases = {'atencao': trn('{n} needs attention', '{n} need attention', niveis['atencao']),
                      'perto': trn('{n} on a page that fits', '{n} on pages that fit', niveis['perto']),
                      'lida': trn('{n} read by you', '{n} read by you', niveis['lida']),
                      'certo': trn('{n} matches', '{n} match', niveis['certo']),
                      'sem': trn('1 could not be checked', '{n} could not be checked', niveis['sem']),
                      'novo': trn('1 not checked yet', '{n} not checked yet', niveis['novo'])}
            texto = ', '.join(frase for nivel, frase in frases.items() if niveis[nivel])+'.'
        self.estado_livro.setText(texto)

    def estado_sem_aspas(self, niveis):
        if self.sem_aspas is None:
            return tr('Looks for sentences of yours with eight or more words in a row equal to a PDF of the library, and without quotation marks. '
                      'Translations and changed sentences are not found.')
        n = niveis['atencao']
        texto = (trn('{n} passage has the words of a PDF and no quotation marks.', '{n} passages have the words of a PDF and no quotation marks.', n) if n else
                 tr('No passage with the words of a PDF was left without quotation marks.'))
        if niveis['lida']:
            texto += ' '+trn('{n} accepted by you.', '{n} accepted by you.', niveis['lida'])
        if self.sem_aspas['proprias']:
            texto += ' '+tr('Not compared, because it seems to be your own manuscript: {works}.').format(works='; '.join(self.sem_aspas['proprias']))
        return texto

    def conferir_livro(self):
        """Compares the chosen quotations with the PDFs. During the check, the same button stops it."""
        if self.conferindo:
            self.conferindo['parar'] = True
            self.bt_livro.setEnabled(False)
            return
        self.mudar_modo(1)
        controle = self.conferindo = {'parar': False}
        pasta, registros = E.PASTA, self.registros()
        recorte = self.capitulo.currentData(), self.obra_citada.currentData()
        quais = self.tipo_livro()

        def trabalho(progresso):
            lido = M.ler(pasta)              # what is saved now is what counts
            if quais == 'sem_aspas':
                return lido, Q.procurar(pasta, self.banco, registros, lambda n, total: progresso(n, str(total)), lambda: controle['parar'] or self.fechando)
            citacoes = M.recortar(lido[quais], *recorte)
            return lido, L.conferir_citacoes(citacoes, self.banco, registros, lambda n: progresso(n, str(len(citacoes))),
                                             lambda: controle['parar'] or self.fechando)

        def andamento(n, total):
            if controle is self.conferindo:
                self.estado_livro.setText(tr('Searching page {n} of {total}…').format(n=number(n), total=number(int(total))) if quais == 'sem_aspas' else
                                          tr('Checking {n} of {total}…').format(n=n, total=total))

        def receber(r):
            if controle is self.conferindo:
                if self.sem_aspas and quais == 'sem_aspas':
                    self.sem_aspas['velha'] = False
                self.receber_manuscrito(r[0])
                self.conferindo = None
                if quais == 'sem_aspas':
                    if r[1]:                 # None: it was stopped, and the last list stays
                        self.sem_aspas = {'sem_aspas': r[1]['itens'], 'proprias': r[1]['proprias']}
                    elif self.sem_aspas:
                        self.sem_aspas['velha'] = False
                    self.mostrar_manuscrito()
                else:
                    self.resultados_livro.update(r[1])
                    self.mostrar_citacoes(abrir=True)

        def falhar(e):
            if controle is self.conferindo:
                self.conferindo = None
                self.mostrar_estado_livro()
            self.erro(e)
        self.mostrar_estado_livro()
        self.estado_livro.setText(tr('Reading the manuscript…') if quais == 'sem_aspas' else tr('Opening the cited works…'))
        self.executar(trabalho, receber, falhar, andamento)

    # ---------- library ----------
    def construir_acervo(self):
        aba = QWidget()
        lay = QVBoxLayout(aba)
        lay.setContentsMargins(0, 10, 4, 4)
        lay.setSpacing(8)
        self.filtro_acervo = QLineEdit()
        self.filtro_acervo.setPlaceholderText(tr('Filter by title, author, year, collection or folder'))
        self.filtro_acervo.setClearButtonEnabled(True)
        self.filtro_acervo.textChanged.connect(self.filtrar_acervo)
        lay.addWidget(self.filtro_acervo)
        self.resumo_acervo = rotulo('', 'suave')
        lay.addWidget(self.resumo_acervo)
        linha = QHBoxLayout()
        self.bt_sem_numero = botao('', self.filtrar_acervo, linha, dica=tr('The printed page numbers of these works were not found: their citations come out as “p. ?”'))
        self.bt_sem_numero.setCheckable(True)
        self.bt_numerar = botao(tr('Number them one by one'), self.numerar_proxima, linha, principal=True,
                                dica=tr('Opens a page of each work and asks for the number printed on it'))
        self.bt_reconhecer = botao('', self.reconhecer_ou_parar, linha, dica=tr('Reads the images of the pages, so that you can search and copy. The PDFs are not changed.'))
        linha.addStretch(1)
        lay.addLayout(linha)
        self.acervo = QTreeWidget()
        self.acervo.setAccessibleName(tr('Works in the library'))
        self.acervo.setRootIsDecorated(False)
        self.acervo.setUniformRowHeights(True)
        self.acervo.setHeaderLabels([tr('Title'), tr('Author'), tr('Year'), '.bib'])
        self.acervo.header().setStretchLastSection(False)
        self.acervo.header().setSectionResizeMode(0, QHeaderView.Stretch)
        for i, w in ((1, 116), (2, 46), (3, 62)):
            self.acervo.setColumnWidth(i, w)
        self.acervo.itemActivated.connect(lambda item, _: self.abrir_do_acervo())
        self.acervo.setContextMenuPolicy(Qt.CustomContextMenu)
        self.acervo.customContextMenuRequested.connect(self.menu_acervo)
        self.acervo.itemSelectionChanged.connect(self.habilitar_acervo)
        lay.addWidget(self.acervo, 1)
        acoes = QHBoxLayout()
        self.bt_abrir = botao(tr('Open'), self.abrir_do_acervo, acoes, principal=True)
        self.bt_nele = botao(tr('Search in it'), lambda: self.obra_do_acervo() and self.pesquisar_em(self.obra_do_acervo()), acoes)
        self.bt_mais = botao(tr('More ▾'), lambda: self.menu_acervo(None), acoes)
        acoes.addStretch(1)
        lay.addLayout(acoes)
        quadro = QFrame()
        quadro.setObjectName('cartao')
        z = QVBoxLayout(quadro)
        z.setContentsMargins(12, 10, 12, 10)
        linha = QHBoxLayout()
        self.estado_zotero = rotulo('', quebra=True)
        linha.addWidget(self.estado_zotero, 1)
        self.bt_atualiza = botao(tr('Update'), self.atualizar, linha)
        self.bt_fontes = botao(tr('Folders and PDFs…'), self.escolher_fontes, linha, dica=tr('Choose where your PDFs are: Zotero, folders or files'))
        z.addLayout(linha)
        self.progresso = QProgressBar()
        self.progresso.hide()
        z.addWidget(self.progresso)
        self.bt_retiradas = botao(tr('Works left out of the search…'), self.readmitir, z, plano=True)
        lay.addWidget(quadro)
        self.abas.addTab(aba, tr('Library'))

    def carregar_acervo(self):
        antes, self.obras = self.obras, N.listar_obras(self.banco)
        existem = {o['id'] for o in self.obras}
        self.obras_escolhidas &= existem
        if self.onde[0] == 'obras':
            self.definir_onde('obras', self.onde[1] & existem, refazer=False)
        if antes != self.obras and self.esquecer_conferencias(lambda *_: True):
            self.mostrar_citacoes()          # a PDF that came or went can change any result
        self.so_imagem = N.obras_so_imagem(self.banco)
        self.sem_numero = N.obras_sem_numero(self.banco)
        self.reconhecidas, self.a_reconhecer = R.obras(self.banco), R.pendentes(self.banco)
        with N.conectar(self.banco) as c:
            self.colecoes = {}
            for oid, nome in c.execute('SELECT obra_id,nome FROM colecoes'):
                self.colecoes.setdefault(oid, []).append(nome)
        atual = self.colecao.currentData()
        self.colecao.blockSignals(True)
        self.colecao.clear()
        self.colecao.addItem(tr('All'), '')
        for nome in sorted({n for ns in self.colecoes.values() for n in ns}, key=str.casefold):
            self.colecao.addItem(nome, nome)
        self.colecao.setCurrentIndex(max(0, self.colecao.findData(atual)))
        self.colecao.blockSignals(False)
        self.situacoes = {}
        self.mostrar_escolha()
        self.preencher_acervo()
        if not self.contexto:
            self.mostrar_inicio()

    def preencher_acervo(self):
        atual = self.obra_do_acervo()
        self.acervo.setSortingEnabled(False)
        self.acervo.clear()
        for o in self.obras:
            s = self.situacao(o)
            marca, ordem = ('', 2) if not s['existe'] else (tr('edition?'), 1) if s['incerta'] else ('✓', 0)
            item = LinhaOrdenavel([o['titulo'] or tr('Untitled'), (o['autor'] or '').split(';')[0], str(o['ano'] or ''), marca])
            item.setData(0, Qt.UserRole, o['id'])
            item.setData(3, Qt.UserRole+1, ordem)
            item.setToolTip(0, f"{o['titulo']}\n"+tr('{n} pages').format(n=o['n_paginas'] or '?')+
                            ('\n'+(tr('Folders: {names}') if N.de_pasta(o) else tr('Collections: {names}')).format(names=', '.join(self.colecoes[o['id']])) if o['id'] in self.colecoes else ''))
            if o['id'] in self.so_imagem:
                item.setText(0, item.text(0)+tr(' (image only)'))
                item.setToolTip(0, item.toolTip(0)+tr('\nThis PDF is image-only: you can read it, but not search or copy it.'))
                for coluna in range(3):
                    item.setForeground(coluna, QColor(C.SUAVE))
            elif o['id'] in self.reconhecidas:
                item.setToolTip(0, item.toolTip(0)+tr('\nIts text was recognized from the images: check each quotation against the page.'))
            item.setToolTip(3, tr('In your .bib file as {key}').format(key=s['chave']) if s['existe'] else tr('Not in your .bib file yet'))
            item.setData(0, Qt.UserRole+2, N.normalizar(' '.join([o['titulo'] or '', o['autor'] or '', str(o['ano'] or ''),
                                                                  tr('image only') if o['id'] in self.so_imagem else '',
                                                                  *self.colecoes.get(o['id'], [])])))
            self.acervo.addTopLevelItem(item)
            if atual and o['id'] == atual['id']:
                self.acervo.setCurrentItem(item)
        self.acervo.setSortingEnabled(True)
        if self.acervo.header().sortIndicatorSection() > 3 or not getattr(self, 'acervo_ordenado', False):
            self.acervo.sortByColumn(0, Qt.AscendingOrder)
            self.acervo_ordenado = True
        self.filtrar_acervo()
        self.habilitar_acervo()

    def filtrar_acervo(self, *_):
        alvos = N.normalizar(self.filtro_acervo.text()).split()
        if not self.sem_numero:
            self.bt_sem_numero.setChecked(False)
        so_sem = self.bt_sem_numero.isChecked()
        self.bt_sem_numero.setText(tr('Without page numbers ({n})').format(n=len(self.sem_numero)))
        self.bt_sem_numero.setVisible(bool(self.sem_numero))
        self.bt_numerar.setVisible(so_sem)
        self.mostrar_reconhecer()
        n = 0
        for i in range(self.acervo.topLevelItemCount()):
            item = self.acervo.topLevelItem(i)
            mostra = all(a in item.data(0, Qt.UserRole+2) for a in alvos) and (not so_sem or item.data(0, Qt.UserRole) in self.sem_numero)
            item.setHidden(not mostra)
            n += mostra
        texto = (tr('{n} of {total} works').format(n=n, total=len(self.obras)) if alvos or so_sem else
                 trn('{n} work', '{n} works', len(self.obras)))
        if self.so_imagem and not alvos and not so_sem:
            texto += ' · '+trn('{n} is image-only and is not searchable', '{n} are image-only and are not searchable', len(self.so_imagem))
        self.resumo_acervo.setText(texto)

    def obras_a_vista(self):
        """The works of the Library tab in the order of the screen."""
        por_id = {o['id']: o for o in self.obras}
        itens = [self.acervo.topLevelItem(i) for i in range(self.acervo.topLevelItemCount())]
        return [por_id[i.data(0, Qt.UserRole)] for i in itens if not i.isHidden()]

    def obra_do_acervo(self):
        item = self.acervo.currentItem()
        oid = item.data(0, Qt.UserRole) if item and not item.isHidden() else None
        return next((o for o in getattr(self, 'obras', []) if o['id'] == oid), None)

    def habilitar_acervo(self):
        for b in (self.bt_abrir, self.bt_nele, self.bt_mais):
            b.setEnabled(bool(self.obra_do_acervo()))

    def abrir_do_acervo(self):
        o = self.obra_do_acervo()
        if o:
            self.passagem = None
            self.abrir_no_leitor(o)
            self.leitor.setFocus()

    def menu_acervo(self, ponto):
        o = self.obra_do_acervo()
        if not o:
            return
        p = {'obra': o, 'pdf_pag': 1, 'impressa': '', 'trecho': ''}
        menu = QMenu(self)
        menu.addAction(tr('Open'), self.abrir_do_acervo)
        menu.addAction(tr('Search in this document'), lambda: self.pesquisar_em(o))
        menu.addSeparator()
        if not self.situacao(o)['existe']:
            menu.addAction(tr('Add to .bib…'), lambda: self.adicionar_obras_ao_bib([o]))
        menu.addAction(tr('Reference data…'), lambda: self.completar_obra(o))
        menu.addAction(tr('Copy .bib entry'), lambda: self.proteger(lambda: self.copiar_metadados(p, 'bib')))
        menu.addSeparator()
        if o['id'] in self.sem_numero:
            menu.addAction(tr('Say the number of a page…'), lambda: self.perguntar_numero(o, self.pagina_com_numero(o)))
        menu.addAction(tr('Printed page numbers…'), lambda: self.corrigir_paginas(o))
        if o['id'] in self.a_reconhecer and not self.reconhecendo:
            menu.addAction(tr('Recognize the text…'), lambda: self.reconhecer([o]))
        elif o['id'] in self.reconhecidas and not self.reconhecendo:
            menu.addAction(tr('Recognize the text again…'), lambda: self.reconhecer([o], True))
        menu.addAction(tr('Leave out of the search…'), lambda: self.retirar_obra(o))
        menu.exec(self.acervo.viewport().mapToGlobal(ponto) if ponto else self.bt_mais.mapToGlobal(self.bt_mais.rect().bottomLeft()))
        menu.deleteLater()

    # ---------- scanned PDFs ----------
    def mostrar_reconhecer(self):
        self.bt_reconhecer.setText(tr('Stop the recognition') if self.reconhecendo else
                                   trn('Read {n} scanned PDF…', 'Read {n} scanned PDFs…', len(self.a_reconhecer)))
        self.bt_reconhecer.setVisible(self.reconhecendo or bool(self.a_reconhecer) and not self.bt_sem_numero.isChecked())

    def reconhecer_ou_parar(self):
        if self.reconhecendo:
            self.parar = True
            self.bt_reconhecer.setEnabled(False)
            self.progresso.setFormat(tr('Stopping…'))
        else:
            self.reconhecer([o for o in self.obras if o['id'] in self.a_reconhecer])

    def reconhecer(self, obras, de_novo=False):
        """Reads the images of the pages with Tesseract. It takes long: runs in the background and can stop at any page."""
        if not obras or self.recusar_durante_atualizacao():
            return
        titulo = tr('Recognize the text')
        if not R.instalados():
            QApplication.clipboard().setText(R.COMANDO)
            QMessageBox.information(self, titulo, tr('Tesseract reads the images, on this computer and without the network, but it is not installed. '
                                                     'Install it with this command, already copied, and try again:')+'\n\n'+R.COMANDO)
            return
        paginas = sum(len(R.faltam(o, self.banco, de_novo)) for o in obras)
        if QMessageBox.question(self, titulo, trn('{n} page', '{n} pages', paginas)+' · '+trn('about {n} minute', 'about {n} minutes', R.minutos(paginas))+'\n\n'+
                                tr('You can keep using the application. If you stop or close it, the next time continues from where it was. The PDFs are not changed.\n\n'
                                   'The recognition makes mistakes, more so in old or faint prints: check each quotation against the page.'),
                                QMessageBox.Ok | QMessageBox.Cancel, QMessageBox.Ok) != QMessageBox.Ok:
            return
        self.reconhecendo, self.parar, self.verificando = True, False, False
        self.pedido_fontes += 1
        self.bt_atualiza.setEnabled(False)
        self.progresso.setValue(0)
        self.progresso.setFormat(tr('Preparing…'))
        self.progresso.show()
        self.mostrar_reconhecer()

        def andamento(valor, texto):
            if not self.parar:
                self.progresso.setValue(valor)
                self.progresso.setFormat(texto)
                self.abas.setTabText(ACERVO, tr('Library {n}%').format(n=valor))

        def terminar():
            self.reconhecendo = self.parar = False
            self.cache_vocabulario.clear()
            self.abas.setTabText(ACERVO, tr('Library'))
            self.bt_atualiza.setEnabled(True)
            self.bt_reconhecer.setEnabled(True)
            self.progresso.hide()
            self.assinatura_conferida = self.ultimo_aviso = None
            self.verificar_fontes()                      # what changed in the meantime
            self.carregar_acervo()
            if self.leitor.obra and self.leitor.obra['id'] in {o['id'] for o in obras}:
                self.leitor.recarregar()

        def receber(r):
            terminar()
            texto = tr('Stopped. What was read is already in the search.') if r['cancelada'] else trn(
                'Text recognized in {n} work.', 'Text recognized in {n} works.', r['obras'])
            problemas = (tr('See the problems'), lambda: QMessageBox.information(self, titulo, '\n'.join(r['erros'][:25]))) if r['erros'] else ()
            self.recado.mostrar(texto, *problemas)
            if self.contexto and self.consulta.text().strip():
                self.buscar()

        def falhar(e):
            terminar()
            self.erro(e)
        self.executar(lambda progresso: R.reconhecer(obras, progresso, self.banco, lambda: self.parar or self.fechando, de_novo), receber, erro=falhar, progresso=andamento)

    def retirar_obra(self, o):
        if self.recusar_durante_atualizacao():
            return
        resposta = QMessageBox.question(self, tr('Leave out of the search'), tr('Leave “{title}” out of the search?\n\nIts PDF stays where it is, '
                                          'on your computer. To bring it back: Library → Works left out of the search.').format(title=o['titulo']),
                                        QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Cancel)
        if resposta != QMessageBox.Yes:
            return

        def agir():
            A.retirar_da_pesquisa(o, self.banco)
            if self.leitor.obra and self.leitor.obra['id'] == o['id']:
                self.leitor.fechar_documento()
                self.painel.mostrar_obra(None)
            self.carregar_acervo()
            self.grifos.carregar()
            self.recado.mostrar(tr('Left out of the search: {title}').format(title=o['titulo'] or ''))
        self.proteger(agir)

    def readmitir(self):
        if not self.recusar_durante_atualizacao() and self.proteger(lambda: D.readmitir_obras(self)):
            self.atualizar()

    # ---------- Zotero and folders ----------
    def atualizar(self):
        if self.atualizando:
            return
        if self.reconhecendo:
            self.recado.mostrar(tr('The text of the scanned PDFs is being recognized. Wait or stop it before updating.'))
            return
        self.atualizando, self.verificando = True, False
        self.pedido_fontes += 1
        self.bt_atualiza.setEnabled(False)
        self.bt_fontes.setEnabled(False)
        self.progresso.setValue(0)
        self.progresso.setFormat(tr('Preparing…'))
        self.progresso.show()
        self.estado_zotero.setText(tr('Updating. You can keep searching.'))

        def andamento(valor, texto):
            self.progresso.setValue(valor)
            self.progresso.setFormat(texto)
            self.abas.setTabText(ACERVO, tr('Library {n}%').format(n=valor))

        def terminar():
            self.cache_vocabulario.clear()
            self.atualizando = False
            self.abas.setTabText(ACERVO, tr('Library'))
            self.bt_atualiza.setEnabled(True)
            self.bt_fontes.setEnabled(True)
            self.progresso.hide()
            self.assinatura_conferida = self.ultimo_aviso = None
            self.verificar_fontes()

        def receber(r):
            terminar()
            self.carregar_acervo()
            self.grifos.carregar()
            texto = tr('Your library is up to date.') if not r['novas'] else trn('{n} new or changed work.', '{n} new or changed works.', r['novas'])
            if r['erros']:
                rel = Path(self.banco).parent/'last-update.txt'
                rel.write_text('\n'.join(r['erros']), encoding='utf-8')
                self.recado.mostrar(texto+' '+trn('{n} could not be read.', '{n} could not be read.', len(r['erros'])), tr('See which'),
                                    lambda: QMessageBox.information(self, tr('Works with problems'), '\n'.join(r['erros'][:25])))
            else:
                self.recado.mostrar(texto)
            if r['novas'] and self.contexto and self.consulta.text().strip():
                self.buscar()

        def falhar(e):
            terminar()
            self.erro(e)
        self.executar(lambda progresso: A.atualizar(progresso, self.banco, cancelado=lambda: self.fechando), receber,
                      erro=falhar, progresso=andamento)

    def carregar_zotero(self):
        S.save(use_zotero='yes')
        self.atualizar()

    def escolher_fontes(self):
        if not self.recusar_durante_atualizacao() and D.DialogoFontes(self).exec():
            self.atualizar()

    def dragEnterEvent(self, evento):
        if self.pdfs_arrastados(evento):
            evento.acceptProposedAction()

    def dropEvent(self, evento):
        novos = self.pdfs_arrastados(evento)
        evento.acceptProposedAction()
        self.proteger(lambda: self.acrescentar_pdfs(novos))

    def pdfs_arrastados(self, evento):
        caminhos = [Path(u.toLocalFile()) for u in evento.mimeData().urls() if u.isLocalFile()]
        return [c for c in caminhos if c.is_dir() or G.e_pdf(c)]

    def acrescentar_pdfs(self, novos):
        """Folders and PDFs dragged to the window become part of the library."""
        if self.recusar_durante_atualizacao():
            return
        depois = G.juntar(novos, *G.configurados())
        # Dragging again a PDF that had been left out of the search is a way of asking for it back.
        fora = {k for k in O.chaves_excluidas() if k.startswith(N.DE_PASTA)}
        voltam = fora & {G.chave_de(G.impressao(c)) for c in novos if c.is_file()} if fora else set()
        if voltam:
            O.readmitir(voltam)
        elif depois == G.configurados() and not A.pastas_mudaram(self.banco):
            self.recado.mostrar(tr('It is already in your library.'))
            return
        G.guardar(*depois)
        self.atualizar()

    def mostrar_fontes(self, texto, mudou=False):
        self.estado_zotero.setText(texto)
        self.estado_zotero.setStyleSheet(f'color:{C.AVISO}; font-weight:600' if mudou else '')
        self.abas.setTabText(ACERVO, tr('Library •') if mudou else tr('Library'))
        self.abas.setTabToolTip(ACERVO, texto if mudou else '')
        if mudou:
            self.recado.mostrar(texto, tr('Update'), self.atualizar, 12000)

    def verificar_fontes(self):
        """Compares with Zotero and with the folders outside the window. Without folders, only when the Zotero file changed since the last time."""
        if self.atualizando or self.reconhecendo or self.fechando or self.verificando:
            return
        try:
            agora = A.assinatura(A.ZOTERO)
            self.ciclos += 1
            if agora == self.assinatura_conferida and (not any(G.configurados()) or self.ciclos % 4):     # folders: every two minutes
                return
        except Exception:
            logging.exception('Zotero check')
            return
        self.assinatura_conferida, self.verificando = agora, True
        self.pedido_fontes += 1
        pedido = self.pedido_fontes

        def receber(r):
            if pedido != self.pedido_fontes:            # the library was updated in the meantime
                return
            self.verificando = False
            if r['zotero'] in ('mudou', 'igual'):       # highlights made in Zotero come in without an update
                self.grifos.conferir_novos()
            pastas = any(G.configurados())
            if r['zotero'] == 'nunca' and not r['pastas']:
                texto, mudou = tr('Update to load your Zotero library and collections.'), True
            elif r['zotero'] in ('mudou', 'nunca') and r['pastas']:
                texto, mudou = tr('Zotero and your folders have changed since the last reading.'), True
            elif r['zotero'] in ('mudou', 'nunca'):
                texto, mudou = tr('Zotero has changed since the last reading.'), True
            elif r['pastas']:
                texto, mudou = tr('The PDFs in your folders have changed since the last reading.'), True
            elif r['zotero'] == 'ausente' and not (pastas and not self.obras):
                texto, mudou = tr('Zotero not found. The search still works with what was already read.') if self.obras else tr('Zotero not found. You can choose folders with PDFs.'), False
            else:
                texto, mudou = tr('Your library is in sync with Zotero.') if r['zotero'] == 'igual' and not pastas else tr('Your library is up to date.'), False
            if r['ausentes']:
                texto += ' '+tr('Not available now, or without PDFs: {places}.').format(places=', '.join(r['ausentes']))
            novidade = (texto, mudou) != self.ultimo_aviso
            self.ultimo_aviso = texto, mudou
            self.mostrar_fontes(texto, mudou) if novidade or not mudou else None

        def falhar(_):
            if pedido == self.pedido_fontes:
                self.verificando, self.assinatura_conferida = False, None     # Zotero is writing right now; tries again in the next cycle
        self.executar(lambda _: A.conferir_fontes(self.banco), receber, erro=falhar)

    def editar_sinonimos(self):
        d = D.DialogoSinonimos(self, (self.resultado or {}).get('sugestoes', []))
        if d.exec():
            self.recado.mostrar(tr('Dictionary saved.'))
            if self.consulta.text().strip():
                self.buscar()

    def preferencias(self):
        zotero, manuscrito = A.ZOTERO, (E.PASTA, E.BIB)
        if self.recusar_durante_atualizacao() or not D.DialogoPreferencias(self).exec():
            return
        if (E.PASTA, E.BIB) != manuscrito:
            self.trocou_manuscrito()
        if A.ZOTERO != zotero:
            self.assinatura_conferida = None
            self.verificar_fontes()


def main():
    if '--version' in sys.argv:
        print('Academic Research', __version__)
        return 0
    if '--install-launcher' in sys.argv:
        print(criar_atalho())
        return 0
    S.DATA.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(filename=S.DATA/'academic-research.log', level=logging.ERROR, format='%(asctime)s %(message)s')
    app = QApplication(['academic-research', *sys.argv[1:]])
    identidade_aplicativo(app)

    def falha_na_janela(tipo, erro, rastro):
        logging.error('Interface failure', exc_info=(tipo, erro, rastro))
        QMessageBox.warning(None, tr('Could not complete the action'), str(erro) or tipo.__name__)
    sys.excepthook = falha_na_janela
    try:
        voltaram = K.recomecar() if K.danificado() else False
        janela = Janela()
        janela.show()
        if voltaram is not False:
            QMessageBox.information(janela, 'Academic Research', tr('The file of the library was damaged and was put aside.')+' '+(
                tr('Brought back from the last copy: {what}.').format(what=U.resumo(voltaram)) if voltaram and U.resumo(voltaram) else
                tr('There was no copy of highlights or basket to bring back.'))+'\n\n'+tr('Now update the library, so that the PDFs are read again.'))
        return app.exec()
    except Exception as exc:
        logging.exception('Failed to open')
        QMessageBox.critical(None, 'Academic Research', tr('The application could not be opened.')+'\n'+str(exc))
        return 1


if __name__ == '__main__':
    sys.exit(main())
