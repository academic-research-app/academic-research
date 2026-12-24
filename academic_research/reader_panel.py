"""Right-hand panel: navigation bar, contents, printed page and the continuous reader."""
from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QIntValidator
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QLineEdit, QMenu, QSpinBox, QToolButton,
    QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from . import widgets as C
from . import words as P
from .reader import Leitor
from .i18n import tr


class PainelLeitor(QWidget):
    pedir_impressa = Signal(int)          # go to the printed page
    corrigir_daqui = Signal(int, int)     # PDF page, printed number
    numerar_tudo = Signal(int, int)       # the same, for the whole document
    abrir_faixas = Signal()
    alternar_lateral = Signal()
    pedir_sumario = Signal(object)
    pesquisar_neste = Signal()

    def __init__(self, motor):
        super().__init__()
        self.setMinimumWidth(430)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)

        topo = QHBoxLayout()
        topo.setSpacing(6)
        self.bt_lateral = C.botao('', self.alternar_lateral.emit, topo, 'painel',
                                  tr('Show or hide the search column (F9)'), plano=True)
        self.titulo = C.RotuloCurto(tr('No document open'), 'titulo')
        topo.addWidget(self.titulo, 1)
        self.ficha_bib = QToolButton()
        self.ficha_bib.setProperty('ficha', True)
        self.ficha_bib.setPopupMode(QToolButton.InstantPopup)
        self.menu_bib = QMenu(self.ficha_bib)
        self.ficha_bib.setMenu(self.menu_bib)
        self.ficha_bib.hide()
        topo.addWidget(self.ficha_bib)
        lay.addLayout(topo)

        barra = self.barra = QHBoxLayout()
        barra.setSpacing(4)
        self.bt_sumario = C.botao(tr('Contents'), self.mostrar_sumario, barra, 'sumario',
                                  tr('Chapters and sections of this document'), plano=True)
        self.bt_neste = C.botao(tr('Search in this document'), self.pesquisar_neste.emit, barra, 'lupa',
                                tr('Limits the next search to the open document'), plano=True)
        barra.addStretch(1)
        self.bt_antes = C.botao('', lambda: self.leitor.ir_para(self.leitor.pagina-1), barra, 'anterior',
                                tr('Previous page (←)'), plano=True)
        self.campo_pdf = QLineEdit()
        self.campo_pdf.setValidator(QIntValidator(1, 99999, self))
        self.campo_pdf.setFixedWidth(52)
        self.campo_pdf.setAlignment(Qt.AlignRight)
        self.campo_pdf.setToolTip(tr('Page of the PDF file. Type the number and press Enter.'))
        self.campo_pdf.setAccessibleName(tr('PDF page'))
        self.campo_pdf.returnPressed.connect(self._ir_pdf)
        barra.addWidget(self.campo_pdf)
        self.total = C.rotulo('/ –', 'suave')
        barra.addWidget(self.total)
        self.bt_depois = C.botao('', lambda: self.leitor.ir_para(self.leitor.pagina+1), barra, 'proxima',
                                 tr('Next page (→)'), plano=True)
        barra.addSpacing(8)
        self.rotulo_impressa = C.rotulo(tr('printed p.'), 'suave')
        barra.addWidget(self.rotulo_impressa)
        self.campo_impressa = QLineEdit()
        self.campo_impressa.setFixedWidth(52)
        self.campo_impressa.setAlignment(Qt.AlignRight)
        self.campo_impressa.setPlaceholderText('?')
        self.campo_impressa.setToolTip(tr('Number printed on the page: this is what goes into the citation.\nType a number and press Enter '
                                          'to go to it.'))
        self.campo_impressa.setAccessibleName(tr('Printed page'))
        self.campo_impressa.returnPressed.connect(self._ir_impressa)
        barra.addWidget(self.campo_impressa)
        self.bt_corrigir = C.botao('', self.mostrar_correcao, barra, 'lapis',
                                   tr('Fix the printed number of this page'), plano=True)
        barra.addStretch(1)
        C.botao('', lambda: self.leitor.mudar_zoom(-1), barra, 'menos', tr('Zoom out (Ctrl+−)'), plano=True)
        self.bt_zoom = QToolButton()
        self.bt_zoom.setProperty('plano', True)
        self.bt_zoom.setMinimumWidth(58)
        self.bt_zoom.setPopupMode(QToolButton.InstantPopup)
        self.bt_zoom.setToolTip(tr('Page size'))
        menu = QMenu(self.bt_zoom)
        menu.addAction(tr('Fit width (Ctrl+0)'), lambda: self.leitor.definir_zoom('largura'))
        menu.addAction(tr('Fit text (no margins)'), lambda: self.leitor.definir_zoom('texto'))
        menu.addAction(tr('Whole page'), lambda: self.leitor.definir_zoom('pagina'))
        menu.addSeparator()
        for z in (.5, .8, 1., 1.25, 1.5, 2., 3.):
            menu.addAction(f'{z:.0%}', lambda v=z: self.leitor.definir_zoom(v))
        self.bt_zoom.setMenu(menu)
        barra.addWidget(self.bt_zoom)
        C.botao('', lambda: self.leitor.mudar_zoom(1), barra, 'mais', tr('Zoom in (Ctrl++)'), plano=True)
        lay.addLayout(barra)

        moldura = QFrame()
        moldura.setObjectName('cartao')
        dentro = QVBoxLayout(moldura)
        dentro.setContentsMargins(1, 1, 1, 1)
        self.leitor = Leitor(motor)
        dentro.addWidget(self.leitor)
        lay.addWidget(moldura, 1)
        self.selecao = C.BarraSelecao(self.leitor)
        self.grifo = C.BarraGrifo(self.leitor)

        self.leitor.pagina_mudou.connect(self._mudou_pagina)
        self.leitor.zoom_mudou.connect(self._mudou_zoom)
        self.leitor.abriu.connect(self._abriu)
        self.leitor.falhou.connect(lambda _: self._habilitar(False))
        self._montar_correcao()
        self._montar_sumario()
        self._mudou_zoom()
        self._habilitar(False)

    def resizeEvent(self, evento):
        """In a narrow window the two buttons with text keep only the icon and then the label of the page goes away
        (the tooltips say what they are), instead of being cut."""
        super().resizeEvent(evento)
        for modo, com_rotulo in ((Qt.ToolButtonTextBesideIcon, True), (Qt.ToolButtonIconOnly, True), (Qt.ToolButtonIconOnly, False)):
            for b in (self.bt_sumario, self.bt_neste):
                b.setToolButtonStyle(modo)
            self.rotulo_impressa.setVisible(com_rotulo)
            self.barra.invalidate()
            if self.barra.sizeHint().width() <= self.width():
                break

    # ---------- state ----------
    def _habilitar(self, sim):
        for w in (self.bt_sumario, self.bt_neste, self.bt_antes, self.bt_depois, self.campo_pdf,
                  self.campo_impressa, self.bt_corrigir):
            w.setEnabled(sim)

    def mostrar_obra(self, obra):
        if not obra or not self.leitor.obra or obra['id'] != self.leitor.obra['id']:
            self.janela_correcao.hide()          # they were valid for the work that was open
            self.janela_sumario.hide()
        if obra:
            detalhe = ' · '.join(x for x in (obra.get('autor') or '', str(obra.get('ano') or '')) if x)
            self.titulo.definir((obra.get('titulo') or tr('Untitled'))+(f' — {detalhe}' if detalhe else ''))
        else:
            self.titulo.definir(tr('No document open'))
            self.ficha_bib.hide()
            self.campo_pdf.clear()
            self.campo_impressa.clear()
            self.total.setText('/ –')
            self._habilitar(False)

    def _abriu(self):
        self._habilitar(True)
        self.total.setText(f'/ {self.leitor.total_paginas}')
        self._mudou_pagina(self.leitor.pagina)

    def _mudou_pagina(self, p):
        if not self.campo_pdf.hasFocus() or not self.campo_pdf.isModified():
            self.campo_pdf.setText(str(p))
        self.bt_antes.setEnabled(p > 1)
        self.bt_depois.setEnabled(p < self.leitor.total_paginas)

    def mostrar_impressa(self, numero):
        if not self.campo_impressa.hasFocus() or not self.campo_impressa.isModified():
            self.campo_impressa.setText(str(numero or ''))

    def _mudou_zoom(self):
        nomes = {'largura': tr('Width'), 'pagina': tr('Page'), 'texto': tr('Text')}
        self.bt_zoom.setText(nomes.get(self.leitor.modo_zoom) or f'{self.leitor.zoom:.0%}')

    def _ir_pdf(self):
        if self.campo_pdf.text():
            p = min(int(self.campo_pdf.text()), self.leitor.total_paginas)
            self.campo_pdf.setModified(False)
            self.leitor.setFocus()
            self.leitor.ir_para(p)

    def _ir_impressa(self):
        t = self.campo_impressa.text().strip()
        self.campo_impressa.setModified(False)
        if t.isdigit():
            self.pedir_impressa.emit(int(t))
            self.leitor.setFocus()

    # ---------- fixing the printed number ----------
    def _montar_correcao(self):
        self.janela_correcao = QFrame(self, Qt.Popup)
        self.janela_correcao.setObjectName('cartao')
        lay = QVBoxLayout(self.janela_correcao)
        lay.setContentsMargins(14, 12, 14, 12)
        self.texto_correcao = C.rotulo('')
        lay.addWidget(self.texto_correcao)
        linha = QHBoxLayout()
        linha.addWidget(QLabel(tr('This page is number')))
        self.numero_impresso = QSpinBox()
        self.numero_impresso.setRange(1, 100000)
        linha.addWidget(self.numero_impresso)
        linha.addStretch(1)
        lay.addLayout(linha)
        linha = QHBoxLayout()
        self.bt_tudo = C.botao(tr('Apply to the whole document'), lambda: self._corrigir(self.numerar_tudo), linha, principal=True,
                               dica=tr('All the other pages are counted from this one'))
        self.bt_daqui = C.botao(tr('Apply from here on'), self._corrigir, linha,
                                dica=tr('Renumbers from this page to the end of the PDF. Earlier pages do not change.'))
        lay.addLayout(linha)
        linha = QHBoxLayout()
        self.bt_pdf = C.botao(tr('It has no printed numbers'), self._usar_pdf, linha, plano=True,
                              dica=tr('Uses the page count of the PDF file as the page number of the whole document'))
        linha.addStretch(1)
        lay.addLayout(linha)
        C.botao(tr('Page ranges…'), self._faixas, linha, dica=tr('For documents whose numbering changes midway'))

    def mostrar_correcao(self):
        p = self.leitor.pagina
        t = self.campo_impressa.text()
        self.pagina_correcao = p
        self.texto_correcao.setText(tr('Page {n} of the PDF file. Look at the number printed on the page:').format(n=p))
        self.numero_impresso.setValue(int(t) if t.isdigit() and int(t) > 0 else p)
        self.janela_correcao.adjustSize()
        canto = self.bt_corrigir.mapToGlobal(QPoint(0, self.bt_corrigir.height()+4))
        tela = self.screen().availableGeometry()
        canto.setX(max(tela.left()+8, min(canto.x()-120, tela.right()-self.janela_correcao.width()-8)))
        self.janela_correcao.move(canto)
        self.janela_correcao.show()
        self.numero_impresso.setFocus()
        self.numero_impresso.selectAll()

    def _corrigir(self, sinal=None):
        self.janela_correcao.hide()
        self.numero_impresso.interpretText()
        (sinal or self.corrigir_daqui).emit(self.pagina_correcao, self.numero_impresso.value())

    def _usar_pdf(self):
        self.janela_correcao.hide()
        self.numerar_tudo.emit(1, 1)

    def _faixas(self):
        self.janela_correcao.hide()
        self.abrir_faixas.emit()

    # ---------- contents ----------
    def _montar_sumario(self):
        self.janela_sumario = QFrame(self, Qt.Popup)
        self.janela_sumario.setObjectName('cartao')
        lay = QVBoxLayout(self.janela_sumario)
        lay.setContentsMargins(8, 8, 8, 8)
        self.filtro_sumario = QLineEdit()
        self.filtro_sumario.setPlaceholderText(tr('Filter contents'))
        self.filtro_sumario.textChanged.connect(self._filtrar_sumario)
        lay.addWidget(self.filtro_sumario)
        self.arvore = QTreeWidget()
        self.arvore.setHeaderHidden(True)
        self.arvore.setColumnCount(2)
        self.arvore.itemClicked.connect(self._abrir_capitulo)
        self.arvore.itemActivated.connect(self._abrir_capitulo)
        lay.addWidget(self.arvore)
        self.vazio_sumario = C.rotulo(tr('This PDF has no table of contents.'), 'suave', True)
        lay.addWidget(self.vazio_sumario)
        self.arquivo_sumario = None

    def mostrar_sumario(self):
        if self.arquivo_sumario != self.leitor.arquivo:
            self.arquivo_sumario = self.leitor.arquivo
            self.arvore.clear()
            self.vazio_sumario.setText(tr('Reading the table of contents…'))
            self.vazio_sumario.show()
            self.arvore.hide()
            self.filtro_sumario.hide()
            self.pedir_sumario.emit(self.leitor.arquivo)
        self.janela_sumario.resize(min(460, max(320, self.width()-40)), min(560, max(220, self.height()-110)))
        self.janela_sumario.move(self.bt_sumario.mapToGlobal(QPoint(0, self.bt_sumario.height()+4)))
        self.janela_sumario.show()

    def receber_sumario(self, arquivo, itens):
        if arquivo != self.leitor.arquivo:
            return
        self.arvore.clear()
        pilha = []
        for nivel, titulo, pagina in itens:
            item = QTreeWidgetItem([titulo, str(pagina)])
            item.setData(0, Qt.UserRole, pagina)
            item.setToolTip(0, titulo)
            item.setTextAlignment(1, Qt.AlignRight | Qt.AlignVCenter)
            del pilha[nivel:]
            (pilha[-1].addChild if pilha else self.arvore.addTopLevelItem)(item)
            pilha.append(item)
        self.arvore.header().setStretchLastSection(False)
        self.arvore.header().setSectionResizeMode(0, self.arvore.header().ResizeMode.Stretch)
        self.arvore.header().setSectionResizeMode(1, self.arvore.header().ResizeMode.ResizeToContents)
        if self.arvore.topLevelItemCount() <= 12:
            self.arvore.expandToDepth(0)
        tem = bool(itens)
        self.vazio_sumario.setText(tr('This PDF has no table of contents.'))
        self.vazio_sumario.setVisible(not tem)
        self.arvore.setVisible(tem)
        self.filtro_sumario.setVisible(tem)
        self.filtro_sumario.clear()
        if not tem:
            self.janela_sumario.resize(320, 60)

    def _filtrar_sumario(self, texto):
        alvo = P.sem_acento(texto).casefold().strip()

        def visitar(item):
            filhos = any([visitar(item.child(i)) for i in range(item.childCount())])
            mostra = not alvo or alvo in P.sem_acento(item.text(0)).casefold() or filhos
            item.setHidden(not mostra)
            if alvo and filhos:
                item.setExpanded(True)
            return mostra
        for i in range(self.arvore.topLevelItemCount()):
            visitar(self.arvore.topLevelItem(i))

    def _abrir_capitulo(self, item, _=0):
        self.janela_sumario.hide()
        self.leitor.ir_para(item.data(0, Qt.UserRole))
        self.leitor.setFocus()
