"""Theme, icons and reusable pieces of the interface."""
import html
import re
from pathlib import Path

from PySide6.QtCore import QByteArray, QEvent, QPoint, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QIcon, QPainter, QPalette, QPen, QPixmap, QTextDocument
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QFrame, QHBoxLayout, QLabel, QLayout, QListWidget, QVBoxLayout,
    QListWidgetItem, QPushButton, QSizePolicy, QStyle, QStyledItemDelegate, QStyleOptionComboBox, QStylePainter, QToolButton, QWidget)

from .colors import (AVISO, AVISO_FUNDO, BORDA, CERTO, CERTO_FUNDO, DESTAQUE, DESTAQUE_CLARO,
    DESTAQUE_ESCURO, FUNDO, MARCA, PAPEL, SUAVE, TINTA)
from .highlights import CORES, PADRAO, cor_proxima
from .i18n import tr

ICONES = (Path(__file__).resolve().parent/'icons').as_posix()
ESTILO = f'''
QWidget {{ color: {TINTA}; }}
QMainWindow, QDialog {{ background: {FUNDO}; }}
QToolTip {{ background: #ffffff; color: {TINTA}; border: 1px solid {BORDA}; padding: 4px; }}
QLineEdit, QSpinBox, QComboBox, QPlainTextEdit, QTextBrowser {{
  background: {PAPEL}; border: 1px solid {BORDA}; border-radius: 6px; padding: 4px 7px;
  selection-background-color: #a9cdf7; selection-color: {TINTA}; }}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus, QPlainTextEdit:focus {{ border: 1px solid {DESTAQUE}; }}
QLineEdit#busca {{ font-size: 12pt; padding: 7px 10px; border-radius: 8px; }}
QComboBox:disabled {{ color: #97a1ab; background: #f6f7f9; }}
QComboBox::drop-down {{ border: 0; width: 24px; }}
QComboBox::down-arrow {{ image: url("{ICONES}/down.svg"); width: 12px; height: 12px; }}
QComboBox QAbstractItemView {{ background: {PAPEL}; border: 1px solid {BORDA}; outline: 0; }}
Escolha QAbstractItemView::item {{ padding: 5px 6px; border: 0; }}
Escolha QAbstractItemView::item:selected {{ background: {DESTAQUE_CLARO}; color: {TINTA}; }}
Escolha QAbstractItemView::item:disabled {{ color: #97a1ab; }}
QSpinBox::up-button, QSpinBox::down-button {{ border: 0; background: transparent; width: 20px; }}
QSpinBox::up-arrow {{ image: url("{ICONES}/up.svg"); width: 10px; height: 10px; }}
QSpinBox::down-arrow {{ image: url("{ICONES}/down.svg"); width: 10px; height: 10px; }}
QPushButton, QToolButton {{
  background: {PAPEL}; border: 1px solid {BORDA}; border-radius: 6px; padding: 5px 11px; }}
QPushButton:hover, QToolButton:hover {{ background: #eef3f8; border-color: #b4c1cd; }}
QPushButton:pressed, QToolButton:pressed, QToolButton:checked, QPushButton:checked {{
  background: {DESTAQUE_CLARO}; border-color: #9dbdd6; color: {DESTAQUE_ESCURO}; }}
QPushButton:focus, QToolButton:focus {{ border-color: {DESTAQUE}; }}
QPushButton:disabled, QToolButton:disabled {{ color: #97a1ab; background: #f6f7f9; }}
QPushButton[principal="true"], QToolButton[principal="true"] {{
  background: {DESTAQUE}; border-color: {DESTAQUE}; color: white; font-weight: 600; }}
QPushButton[principal="true"]:hover, QToolButton[principal="true"]:hover {{ background: {DESTAQUE_ESCURO}; }}
QPushButton[principal="true"]:disabled, QToolButton[principal="true"]:disabled {{
  background: #b9c8d4; border-color: #b9c8d4; color: white; }}
QToolButton[popupMode="1"] {{ padding-right: 25px; }}
QToolButton::menu-button {{ border: 0; border-left: 1px solid {BORDA}; width: 20px; }}
QToolButton[principal="true"]::menu-button {{ border-left: 1px solid #6d9abb; }}
QToolButton::menu-indicator {{ image: none; }}
QToolButton[plano="true"] {{ background: transparent; border-color: transparent; padding: 5px; }}
QToolButton[plano="true"]:hover {{ background: #e4e9ee; }}
QToolButton[plano="true"]:checked {{ background: {DESTAQUE_CLARO}; }}
QToolButton[ficha="true"]:checked {{ background: {DESTAQUE_CLARO}; border-color: #9dbdd6; }}
QToolButton[ficha="true"] {{ border-radius: 11px; padding: 2px 10px; background: #e9edf1; border-color: #e9edf1; }}
QToolButton[ficha="true"]:hover {{ border-color: #b4c1cd; }}
QToolButton[ficha="true"][estado="ligada"] {{ background: {DESTAQUE_CLARO}; border-color: {DESTAQUE_CLARO}; color: {DESTAQUE_ESCURO}; }}
QToolButton[ficha="true"][estado="certo"] {{ background: {CERTO_FUNDO}; border-color: {CERTO_FUNDO}; color: {CERTO}; }}
QToolButton[ficha="true"][estado="aviso"] {{ background: {AVISO_FUNDO}; border-color: {AVISO_FUNDO}; color: {AVISO}; }}
QListWidget, QTreeWidget {{ background: {PAPEL}; border: 1px solid {BORDA}; border-radius: 8px; outline: 0; }}
QDialog QListWidget::item {{ padding: 4px 6px; }}
QTreeWidget::item {{ padding: 4px 2px; border: 0; }}
QTreeWidget::item:hover {{ background: #f3f7fa; }}
QTreeWidget::item:selected {{ background: {DESTAQUE_CLARO}; color: {TINTA}; }}
QHeaderView::section {{ background: #f7f9fa; color: {SUAVE}; border: 0; border-bottom: 1px solid {BORDA}; padding: 5px 6px; }}
QTabWidget::pane {{ border: 0; }}
QTabBar::tab {{ background: transparent; color: {SUAVE}; padding: 8px 10px; border: 0; border-bottom: 3px solid transparent; }}
QTabBar::tab:hover {{ color: {TINTA}; background: #e8edf1; }}
QTabBar::tab:selected {{ color: {DESTAQUE_ESCURO}; border-bottom-color: {DESTAQUE}; font-weight: 600; }}
QSplitter::handle:horizontal {{ background: transparent; width: 7px; }}
QSplitter::handle:hover {{ background: #cfd9e2; }}
QMenu {{ background: {PAPEL}; border: 1px solid {BORDA}; padding: 5px; }}
QMenu::item {{ padding: 6px 24px 6px 24px; border-radius: 4px; }}
QMenu::item:selected {{ background: {DESTAQUE_CLARO}; color: {TINTA}; }}
QMenu::item:disabled {{ color: #97a1ab; }}
QMenu::separator {{ height: 1px; background: {BORDA}; margin: 5px 8px; }}
QProgressBar {{ background: #e4e9ee; border: 0; border-radius: 5px; text-align: center; min-height: 18px; }}
QProgressBar::chunk {{ background: #9cc3e0; border-radius: 5px; }}
QScrollBar:vertical {{ background: transparent; width: 13px; margin: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 13px; margin: 0; }}
QScrollBar::handle {{ background: #b3bec8; border-radius: 4px; margin: 2px; }}
QScrollBar::handle:vertical {{ min-height: 34px; }}
QScrollBar::handle:horizontal {{ min-width: 34px; }}
QScrollBar::handle:hover {{ background: #8695a3; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QLabel[papel="suave"] {{ color: {SUAVE}; }}
QLabel[papel="titulo"] {{ font-size: 12pt; font-weight: 600; }}
QFrame#cartao {{ background: {PAPEL}; border: 1px solid {BORDA}; border-radius: 8px; }}
QFrame#barraSelecao {{ background: #26323e; border-radius: 8px; }}
QFrame#barraSelecao QToolButton {{ background: transparent; border: 0; color: white; padding: 6px 10px; }}
QFrame#barraSelecao QToolButton:hover {{ background: #3b4a59; }}
QToolButton[cor="true"] {{ background: transparent; border: 0; padding: 0; }}
QToolButton[cor="true"]:hover, QFrame#barraSelecao QToolButton[cor="true"]:hover {{ background: transparent; }}
QFrame#barraSelecao QToolButton[cor="true"] {{ padding: 0; }}
QFrame#recado {{ background: #26323e; border-radius: 8px; }}
QFrame#recado QLabel {{ color: white; }}
QFrame#recado QToolButton {{ background: transparent; border: 0; color: #9fd0f5; font-weight: 600; padding: 4px 8px; }}
QFrame#recado QToolButton:hover {{ background: #3b4a59; }}
'''

_TRACOS = {
    'anterior': 'M15 5l-7 7 7 7', 'proxima': 'M9 5l7 7-7 7', 'menos': 'M5 12h14', 'mais': 'M12 5v14M5 12h14',
    'cima': 'M12 19V5M6 11l6-6 6 6', 'baixo': 'M12 5v14M6 13l6 6 6-6',
    'lixo': 'M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v5M14 11v5',
    'sumario': 'M8 6h12M8 12h12M8 18h12M4 6h.01M4 12h.01M4 18h.01',
    'painel': 'M4 5h16v14H4zM10 5v14', 'lapis': 'M4 20l1-4L16 5l3 3L8 19z',
    'copiar': 'M9 9h11v11H9zM5 15H4V4h11v1', 'cesta': 'M4 9h16l-2 11H6zM8 9l4-6 4 6',
    'filtro': 'M4 5h16l-6 8v6l-4-2v-4z',
    'livro': 'M4 5q4-2 8 1 4-3 8-1v14q-4-2-8 1-4-3-8-1zM12 6v14', 'lupa': 'M10.500 4a6.500 6.500 0 1 0 0 13 6.500 6.500 0 0 0 0-13M15.500 15.500L20 20',
    'menu': 'M4 7h16M4 12h16M4 17h16',
    'caneta': 'M4 20h7M8 16l-3-3L15 3l5 5-9 9zM12 6l5 5',
    'opcoes': 'M5 12h.01M12 12h.01M19 12h.01', 'fechar': 'M6 6l12 12M18 6L6 18'}


def icone(nome, cor=TINTA):
    largura = 3 if nome in ('opcoes',) else 1.9
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{cor}" '
           f'stroke-width="{largura}" stroke-linecap="round" stroke-linejoin="round"><path d="{_TRACOS[nome]}"/></svg>')
    desenho = QSvgRenderer(QByteArray(svg.encode()))
    ic = QIcon()
    for lado in (18, 36):
        pix = QPixmap(lado, lado)
        pix.fill(Qt.transparent)
        p = QPainter(pix)
        desenho.render(p)
        p.end()
        ic.addPixmap(pix)
    return ic


def tema_claro(app):
    app.setStyle('Fusion')
    app.styleHints().setColorScheme(Qt.ColorScheme.Light)
    paleta = QPalette()
    cores = {'Window': FUNDO, 'WindowText': TINTA, 'Base': PAPEL, 'AlternateBase': '#f7f9fa', 'Text': TINTA,
             'Button': '#edf1f5', 'ButtonText': TINTA, 'BrightText': '#ffffff', 'Highlight': DESTAQUE,
             'HighlightedText': '#ffffff', 'ToolTipBase': '#ffffff', 'ToolTipText': TINTA, 'Link': '#185d9c',
             'LinkVisited': '#65519c', 'Light': '#ffffff', 'Midlight': '#e7ebef', 'Mid': '#a6afb8',
             'Dark': '#6d7883', 'Shadow': '#38434e', 'PlaceholderText': '#6b7783'}
    for papel, cor in cores.items():
        paleta.setColor(getattr(QPalette, papel), QColor(cor))
    for papel in (QPalette.Text, QPalette.WindowText, QPalette.ButtonText):
        paleta.setColor(QPalette.Disabled, papel, QColor('#8a949e'))
    app.setPalette(paleta)
    if app.styleSheet() != ESTILO:
        app.setStyleSheet(ESTILO)


def botao(texto='', acao=None, layout=None, icone_nome=None, dica='', principal=False, plano=False):
    """Plain button. With only an icon (or plano) it becomes a discreet QToolButton; the tooltip also serves screen readers."""
    b = QToolButton() if plano or not texto else QPushButton(texto)
    if texto and isinstance(b, QToolButton):
        b.setText(texto)
    if icone_nome:
        b.setIcon(icone(icone_nome, 'white' if principal else TINTA))
        b.setIconSize(QSize(18, 18))
        if texto and isinstance(b, QToolButton):
            b.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
    if plano:
        b.setProperty('plano', True)
    if principal:
        b.setProperty('principal', True)
    if dica:
        b.setToolTip(dica)
        b.setAccessibleName(texto or dica.split('(')[0].strip())
    if acao:
        b.clicked.connect(lambda *_: acao())
    if layout is not None:
        layout.addWidget(b)
    return b


def rotulo(texto='', papel=None, quebra=False):
    l = QLabel(texto)
    l.setTextFormat(Qt.PlainText)
    if papel:
        l.setProperty('papel', papel)
    l.setWordWrap(quebra)
    return l


def estado(widget, valor):
    if widget.property('estado') != valor:
        widget.setProperty('estado', valor)
        widget.style().unpolish(widget)
        widget.style().polish(widget)


class PontoCor(QToolButton):
    """Round button of a highlight colour; the one in use has a ring."""
    def __init__(self, cor, acao, dica='', escuro=False):
        super().__init__()
        self.cor, self.escuro = cor, escuro
        self.setProperty('cor', True)
        self.setFixedSize(27, 27)
        self.setCheckable(True)
        self.setAutoRaise(True)
        self.setFocusPolicy(Qt.NoFocus if escuro else Qt.TabFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(dica or CORES[cor])
        self.setAccessibleName(CORES[cor])
        self.clicked.connect(lambda *_: acao(cor))

    def paintEvent(self, _):
        tinta = QPainter(self)
        tinta.setRenderHint(QPainter.Antialiasing)
        meio, forte = QRectF(self.rect()).center(), self.underMouse() or self.hasFocus()
        if self.isChecked() or forte:
            tinta.setPen(QPen(QColor('white' if self.escuro else TINTA) if self.isChecked() else QColor('#8fa0b0'), 1.8))
            tinta.setBrush(Qt.NoBrush)
            tinta.drawEllipse(meio, 11, 11)
        tinta.setPen(Qt.NoPen)
        tinta.setBrush(QColor(self.cor))
        tinta.setOpacity(1. if self.isEnabled() else .35)
        tinta.drawEllipse(meio, 7.5, 7.5)


def bolinha(cor):
    """Icon of a highlight colour, for menus."""
    pix = QPixmap(32, 32)
    pix.fill(Qt.transparent)
    tinta = QPainter(pix)
    tinta.setRenderHint(QPainter.Antialiasing)
    tinta.setPen(Qt.NoPen)
    tinta.setBrush(QColor(cor))
    tinta.drawEllipse(4, 4, 24, 24)
    tinta.end()
    return QIcon(pix)


class Paleta(QHBoxLayout):
    """The highlight colours side by side; only one is in use."""
    def __init__(self, acao, escuro=False, dica='{color}'):
        super().__init__()
        self.setSpacing(1)
        self.pontos = {cor: PontoCor(cor, acao, dica.format(color=nome), escuro) for cor, nome in CORES.items()}
        for p in self.pontos.values():
            self.addWidget(p)

    def usar(self, cor):
        for c, p in self.pontos.items():
            p.setChecked(cor is not None and c == cor_proxima(cor))

    def habilitar(self, sim):
        for p in self.pontos.values():
            p.setEnabled(sim)


class RotuloCurto(QLabel):
    """One-line text that shrinks with an ellipsis and shows the whole in the tooltip."""
    def __init__(self, texto='', papel=None, corte=Qt.ElideRight):
        super().__init__()
        self.inteiro, self.corte = '', corte
        self.setTextFormat(Qt.PlainText)
        if papel:
            self.setProperty('papel', papel)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.definir(texto)

    def definir(self, texto):
        self.inteiro = texto
        self.setToolTip(texto)
        self._encurtar()

    def _encurtar(self):
        super().setText(self.fontMetrics().elidedText(self.inteiro, self.corte, max(20, self.width()-2)))

    def resizeEvent(self, evento):
        super().resizeEvent(evento)
        self._encurtar()


class Escolha(QComboBox):
    """Drop-down list that shrinks in a narrow column, but opens as wide as its contents."""
    def __init__(self, nome):
        super().__init__()
        self.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.setMinimumContentsLength(8)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setAccessibleName(nome)
        self.setItemDelegate(QStyledItemDelegate(self))    # the default one does not show which items are disabled
        self.currentTextChanged.connect(self.setToolTip)

    def preencher(self, itens):
        """itens: [(text, value, can be chosen)]. Keeps the choice if it still exists; otherwise goes back to the first."""
        atual = self.currentData()
        self.blockSignals(True)
        self.clear()
        for texto, valor, pode in itens:
            self.addItem(texto, valor)
            if not pode:
                # Qt keeps the flags of an item in this role. Do not use self.model().item() here: before PySide6 6.10, an
                # item that reached Python could later be taken for an event, and the program was closed (PYSIDE-3143).
                self.setItemData(self.count()-1, 0, Qt.UserRole-1)
        i = self.findData(atual)
        self.setCurrentIndex(i if i > 0 and itens[i][2] else 0)
        self.blockSignals(False)
        self.setToolTip(self.currentText())
        self.view().setMinimumWidth(min(620, max((self.fontMetrics().horizontalAdvance(t) for t, _, _ in itens), default=0)+44))

    def paintEvent(self, evento):
        """A long name ends in an ellipsis, without losing the count at the end: “Limitations of the… (9)”."""
        tinta, opcao = QStylePainter(self), QStyleOptionComboBox()
        self.initStyleOption(opcao)
        tinta.drawComplexControl(QStyle.CC_ComboBox, opcao)
        largura = self.style().subControlRect(QStyle.CC_ComboBox, opcao, QStyle.SC_ComboBoxEditField, self).width()-8
        nome, abre, fim = self.currentText().rpartition(' (')
        medida, fim = self.fontMetrics(), abre+fim if abre else ''
        opcao.currentText = medida.elidedText(nome or self.currentText(), Qt.ElideRight, largura-medida.horizontalAdvance(fim))+fim
        tinta.drawControl(QStyle.CE_ComboBoxLabel, opcao)


class Fluxo(QLayout):
    """Chips side by side, wrapping to the next line when they do not fit."""
    def __init__(self, pai=None, espaco=6):
        super().__init__(pai)
        self.itens, self.espaco = [], espaco
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item):
        self.itens.append(item)

    def count(self):
        return len(self.itens)

    def itemAt(self, i):
        return self.itens[i] if 0 <= i < len(self.itens) else None

    def takeAt(self, i):
        return self.itens.pop(i) if 0 <= i < len(self.itens) else None

    def expandingDirections(self):
        return Qt.Orientations()

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, largura):
        return self._dispor(QRect(0, 0, largura, 0), False)

    def setGeometry(self, area):
        super().setGeometry(area)
        self._dispor(area, True)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        t = QSize()
        for i in self.itens:
            t = t.expandedTo(i.minimumSize())
        return t

    def _dispor(self, area, aplicar):
        x, y, altura = area.x(), area.y(), 0
        for item in self.itens:
            s = item.sizeHint()
            larg = min(s.width(), area.width())
            if x > area.x() and x+larg > area.right()+1:
                x, y, altura = area.x(), y+altura+self.espaco, 0
            if aplicar:
                item.setGeometry(QRect(QPoint(x, y), QSize(larg, s.height())))
            x += larg+self.espaco
            altura = max(altura, s.height())
        return y+altura-area.y()

    def limpar(self):
        while self.itens:
            w = self.itens.pop().widget()
            if w:
                w.hide()
                w.deleteLater()


# ---------- list of passages ----------
def poucos_autores(autores):
    """More than three authors are shown as “First et al.”, so that the year always fits."""
    nomes = [n for n in re.split(r'\s*;\s*', autores or '') if n]
    return f'{nomes[0]} et al.' if len(nomes) > 3 else '; '.join(nomes)


def marcado_html(t):
    return (html.escape(t).replace('\x00', f'<span style="background-color:{MARCA}">')
            .replace('\x01', '</span>').replace('\n', '<br>'))


def resumo_marcado(marcado, tamanho=230):
    """Cuts a piece around the first highlighted word, without splitting words or highlights."""
    limpo = marcado.replace('\x00', '').replace('\x01', '')
    if len(limpo) <= tamanho+40:
        return marcado
    primeira = marcado.find('\x00')
    inicio = 0
    if primeira > 110:
        inicio = marcado.find(' ', primeira-80)+1
    fim, vistos = inicio, 0
    while fim < len(marcado) and vistos < tamanho:
        vistos += marcado[fim] not in '\x00\x01'
        fim += 1
    corte = marcado.rfind(' ', inicio, fim) if fim < len(marcado) else fim
    if corte <= inicio:
        corte = fim
    parte = marcado[inicio:corte]
    if parte.count('\x00') > parte.count('\x01'):
        proximo = marcado.find('\x01', corte)
        parte = marcado[inicio:proximo+1]
        corte = proximo+1
    return ('… ' if inicio else '')+parte+(' …' if corte < len(marcado) else '')


class Passagem(dict):
    """Dictionary that Qt keeps by reference; a plain dict would be copied at each reading."""


def passagens(lista):
    return [p if isinstance(p, Passagem) else Passagem(p) for p in lista]


class CartaoDelegate(QStyledItemDelegate):
    """Passage card: title, author, page and excerpt. The selected one opens in full."""
    def __init__(self, lista):
        super().__init__(lista)
        self.lista = lista
        self.guardados = {}

    def esquecer(self):
        self.guardados.clear()

    def _corpo(self, p, aberto, largura):
        temas = ' · '.join([*p.get('temas', ()), *p.get('etiquetas', ())])
        chave = (p.get('marcado') or p['trecho'], p.get('anotacao'), temas, aberto, largura)
        doc = self.guardados.get(chave)
        if doc is None:
            texto = p.get('marcado') or p['trecho']
            if not aberto:
                texto = resumo_marcado(texto)
            corpo = marcado_html(texto)
            if p.get('anotacao'):
                corpo += (f'<div style="margin-top:5px;color:{DESTAQUE_ESCURO}"><b>{tr("Note")}:</b> '
                          + html.escape(p['anotacao']).replace('\n', '<br>')+'</div>')
            if temas:
                corpo += f'<div style="margin-top:5px;color:{SUAVE}"><b>{tr("Themes")}:</b> {html.escape(temas)}</div>'
            doc = QTextDocument()
            doc.setDocumentMargin(0)
            doc.setDefaultFont(self.lista.font())
            doc.setHtml(f'<div style="color:{TINTA};line-height:118%">{corpo}</div>')
            doc.setTextWidth(max(80, largura))
            if len(self.guardados) > 1500:
                self.guardados.clear()
            self.guardados[chave] = doc
        return doc

    def _largura(self):
        return self.lista.viewport().width()-30

    def sizeHint(self, option, index):
        p = index.data(Qt.UserRole)
        aberto = index.row() == self.lista.currentRow()
        doc = self._corpo(p, aberto, self._largura())
        linha = QFontMetrics(self.lista.font()).height()
        return QSize(100, int(2*linha+doc.size().height())+31)

    def paint(self, tinta, option, index):
        p = index.data(Qt.UserRole)
        o = p['obra']
        r = option.rect
        ativo = index.row() == self.lista.currentRow()
        tinta.save()
        tinta.setClipRect(r)
        tinta.fillRect(r, QColor('#eef5fb') if ativo else QColor('#f7f9fb') if option.state & QStyle.State_MouseOver else QColor(PAPEL))
        if option.state & QStyle.State_Selected and not ativo:
            tinta.fillRect(r, QColor('#f4f8fc'))
        if p.get('cor'):
            tinta.fillRect(QRect(r.left(), r.top()+(0 if ativo else 6), 6 if ativo else 5, r.height()-(0 if ativo else 12)), QColor(p['cor']))
        elif ativo:
            tinta.fillRect(QRect(r.left(), r.top(), 4, r.height()), QColor(DESTAQUE))
        tinta.setPen(QColor('#e4e8ec'))
        tinta.drawLine(r.bottomLeft(), r.bottomRight())
        x, y, larg = r.left()+15, r.top()+10, r.width()-30
        fonte = QFont(self.lista.font())
        medida = QFontMetrics(fonte)
        # Page label, always in the same corner: it is what goes into the citation.
        impressa = p.get('impressa')
        etiqueta = f'p. {impressa}' if impressa else f"PDF {p['pdf_pag']}"
        w = medida.horizontalAdvance(etiqueta)+16
        caixa = QRectF(x+larg-w, y-1, w, medida.height()+4)
        tinta.setRenderHint(QPainter.Antialiasing)
        tinta.setPen(Qt.NoPen)
        tinta.setBrush(QColor('#e6ebf0' if impressa else AVISO_FUNDO))
        tinta.drawRoundedRect(caixa, 8, 8)
        tinta.setPen(QColor(TINTA if impressa else AVISO))
        tinta.drawText(caixa, Qt.AlignCenter, etiqueta)
        fonte.setBold(True)
        tinta.setFont(fonte)
        tinta.setPen(QColor(TINTA))
        tinta.drawText(QRectF(x, y, larg-w-10, medida.height()+2), Qt.AlignVCenter | Qt.AlignLeft,
                       QFontMetrics(fonte).elidedText(o.get('titulo') or tr('Untitled'), Qt.ElideRight, int(larg-w-10)))
        fonte.setBold(False)
        tinta.setFont(fonte)
        y += medida.height()+3
        partes = [poucos_autores(o.get('autor')) or tr('No author'), str(o.get('ano') or tr('n.d.'))]
        if 'score' in p and 'exata' in p:
            partes.insert(0, tr('Identical text') if p['exata'] else tr('{percent} similar').format(percent=f"{p['score']:.0%}"))
        elif p.get('perto') is False:
            partes.append(tr('words far apart'))
        if p.get('zotero'):
            partes.append('Zotero')
        if p.get('usado'):
            partes.insert(0, tr('✓ In your text'))
        tinta.setPen(QColor(SUAVE))
        tinta.drawText(QRectF(x, y, larg, medida.height()+2), Qt.AlignVCenter | Qt.AlignLeft,
                       medida.elidedText(' · '.join(partes), Qt.ElideRight, larg))
        y += medida.height()+7
        tinta.translate(x, y)
        self._corpo(p, ativo, self._largura()).drawContents(tinta)
        tinta.restore()


class ListaPassagens(QListWidget):
    """List of cards. The current item grows to show the whole excerpt."""
    def __init__(self):
        super().__init__()
        self.cartao = CartaoDelegate(self)
        self.setItemDelegate(self.cartao)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOn)
        self.setMouseTracking(True)
        self.verticalScrollBar().setSingleStep(24)
        self.currentRowChanged.connect(lambda _: self.remedir())
        self.espera = QTimer(self)
        self.espera.setSingleShot(True)
        self.espera.setInterval(60)
        self.espera.timeout.connect(self.remedir)

    def remedir(self):
        self.scheduleDelayedItemsLayout()
        if self.currentItem():
            QTimer.singleShot(0, lambda: self.currentItem() and self.scrollToItem(self.currentItem()))

    def resizeEvent(self, evento):
        super().resizeEvent(evento)
        if evento.size().width() != evento.oldSize().width():
            self.espera.start()

    def preencher(self, lista):
        self.blockSignals(True)
        self.clear()
        self.cartao.esquecer()
        for p in passagens(lista):
            item = QListWidgetItem()
            item.setData(Qt.UserRole, p)
            o = p['obra']
            pagina = tr('page {n}').format(n=p['impressa']) if p.get('impressa') else tr('page {n} of the PDF').format(n=p['pdf_pag'])
            item.setData(Qt.AccessibleTextRole, f"{o.get('titulo')}, {o.get('autor') or tr('no author')}, {pagina}. {p['trecho']}")
            self.addItem(item)
        self.blockSignals(False)

    def passagem(self):
        item = self.currentItem()
        return item.data(Qt.UserRole) if item else None

    def passagens(self):
        return [self.item(i).data(Qt.UserRole) for i in range(self.count())]


# ---------- floating notices ----------
class Recado(QFrame):
    """Brief confirmation at the bottom of the window, with an optional action (Undo, Add to .bib…)."""
    def __init__(self, janela):
        super().__init__(janela)
        self.setObjectName('recado')
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 7, 8, 7)
        self.texto = rotulo()
        self.texto.setWordWrap(True)
        self.acao = QToolButton()
        self.acao.clicked.connect(self._agir)
        self.funcao = None
        lay.addWidget(self.texto, 1)
        lay.addWidget(self.acao)
        self.tempo = QTimer(self)
        self.tempo.setSingleShot(True)
        self.tempo.timeout.connect(self.hide)
        janela.installEventFilter(self)
        self.hide()

    def mostrar(self, texto, acao='', funcao=None, duracao=None):
        self.texto.setText(texto)
        self.acao.setText(acao)
        self.acao.setVisible(bool(acao))
        self.funcao = funcao
        self._posicionar()
        self.show()
        self.raise_()
        self.tempo.start(duracao or (9000 if acao else 4500))

    def _agir(self):
        funcao, self.funcao = self.funcao, None
        self.hide()
        if funcao:
            funcao()

    def _posicionar(self):
        janela = self.parentWidget()
        maximo = min(760, janela.width()-60)
        natural = self.texto.fontMetrics().horizontalAdvance(self.texto.text())+self.acao.sizeHint().width()*bool(self.acao.text())+50
        self.setFixedWidth(max(200, min(maximo, natural)))
        self.setFixedHeight(max(self.sizeHint().height(), self.heightForWidth(self.width())))
        self.move((janela.width()-self.width())//2, janela.height()-self.height()-26)

    def eventFilter(self, objeto, evento):
        if evento.type() == QEvent.Resize and self.isVisible():
            self._posicionar()
        return False


class BarraSelecao(QFrame):
    """Actions next to the text selected in the reader."""
    pedido = Signal(str)
    grifar = Signal(str)                  # colour

    def __init__(self, leitor):
        super().__init__(leitor.viewport())
        self.leitor = leitor
        self.setObjectName('barraSelecao')
        self.setCursor(Qt.ArrowCursor)
        fora = QVBoxLayout(self)
        fora.setContentsMargins(4, 4, 4, 3)
        fora.setSpacing(1)
        cores = QHBoxLayout()
        cores.setContentsMargins(6, 0, 6, 0)
        self.paleta = Paleta(self.grifar.emit, True, tr('Highlight: {color} (Ctrl+H repeats the last colour)'))
        cores.addLayout(self.paleta)
        cores.addStretch(1)
        fora.addLayout(cores)
        lay = QHBoxLayout()
        lay.setSpacing(1)
        fora.addLayout(lay)
        self.botoes = {}
        for chave, texto, dica in (('curta', tr('Copy quotation'), tr('Text in quotation marks with its citation (Ctrl+Shift+C)')),
                                   ('tex', tr('Copy text'), tr('Text only, ready for LaTeX (Ctrl+C)')),
                                   ('cesta', tr('+ Basket'), tr('Keeps the selection in the basket (Ctrl+D)')),
                                   ('mais', '⋯', tr('More formats and options'))):
            b = QToolButton()
            b.setText(texto)
            b.setToolTip(dica)
            b.setAccessibleName(texto if chave != 'mais' else dica)
            b.setFocusPolicy(Qt.NoFocus)
            b.clicked.connect(lambda _=False, k=chave: self.pedido.emit(k))
            lay.addWidget(b)
            self.botoes[chave] = b
        leitor.selecao_pronta.connect(self.aparecer)
        leitor.selecao_mudou.connect(self._conferir)
        leitor.verticalScrollBar().valueChanged.connect(self._acompanhar)
        leitor.horizontalScrollBar().valueChanged.connect(self._acompanhar)
        leitor.zoom_mudou.connect(self._acompanhar)
        self.hide()

    def aparecer(self):
        self.adjustSize()
        self.show()
        self._acompanhar()

    def _conferir(self):
        if self.leitor.arrastando or not self.leitor.tem_selecao():
            self.hide()

    def _acompanhar(self, *_):
        if not self.isVisible():
            return
        r = self.leitor.retangulo_foco()
        if r is None:
            self.hide()
            return
        vista = self.leitor.viewport().rect()
        descendo = self.leitor.foco >= self.leitor.ancora
        y = r.bottom()+8 if descendo else r.top()-self.height()-8
        if y+self.height() > vista.bottom()-4:
            y = r.top()-self.height()-8
        y = max(4, min(y, vista.bottom()-self.height()-4))
        x = max(4, min(r.center().x()-self.width()/2, vista.right()-self.width()-4))
        self.move(int(x), int(y))
        self.raise_()


class BarraGrifo(QFrame):
    """What can be done with the highlight clicked on the page: change the colour, write a note, use it or remove it."""
    pedido = Signal(str)
    colorir = Signal(str)

    def __init__(self, leitor):
        super().__init__(leitor.viewport())
        self.leitor, self.ident = leitor, None
        self.setObjectName('barraSelecao')
        self.setCursor(Qt.ArrowCursor)
        fora = QVBoxLayout(self)
        fora.setContentsMargins(4, 4, 4, 3)
        fora.setSpacing(1)
        self.cores = QWidget()
        cores = QHBoxLayout(self.cores)
        cores.setContentsMargins(6, 0, 6, 0)
        self.paleta = Paleta(self.colorir.emit, True)
        cores.addLayout(self.paleta)
        cores.addStretch(1)
        fora.addWidget(self.cores)
        lay = QHBoxLayout()
        lay.setSpacing(1)
        fora.addLayout(lay)
        self.botoes = {}
        for chave, texto, dica in (('curta', tr('Copy quotation'), tr('Text in quotation marks with its citation')), ('nota', tr('Note'), tr('Write a note about this highlight')),
                                   ('cesta', tr('+ Basket'), tr('Keeps the highlight in the basket')), ('remover', tr('Remove'), tr('Remove the highlight (you can undo)'))):
            b = QToolButton()
            b.setText(texto)
            b.setToolTip(dica)
            b.setFocusPolicy(Qt.NoFocus)
            b.clicked.connect(lambda _=False, k=chave: self.pedido.emit(k))
            lay.addWidget(b)
            self.botoes[chave] = b
        leitor.verticalScrollBar().valueChanged.connect(self._acompanhar)
        leitor.horizontalScrollBar().valueChanged.connect(self._acompanhar)
        leitor.zoom_mudou.connect(self._acompanhar)
        leitor.selecao_mudou.connect(self.hide)
        self.hide()

    def aparecer(self, p):
        self.ident = p['grifo']
        self.paleta.usar(p['cor'])
        self.cores.setVisible(not p['zotero'])
        self.botoes['remover'].setVisible(not p['zotero'])
        self.botoes['nota'].setText(tr('See note') if p['zotero'] else tr('Note'))
        self.botoes['nota'].setVisible(bool(p['anotacao']) or not p['zotero'])
        self.adjustSize()
        self.show()
        self._acompanhar()

    def _acompanhar(self, *_):
        if not self.isVisible():
            return
        r = self.leitor.retangulo_grifo(self.ident)
        if r is None:
            self.hide()
            return
        vista = self.leitor.viewport().rect()
        y = r.bottom()+8 if r.bottom()+self.height()+12 < vista.bottom() else r.top()-self.height()-8
        self.move(int(max(4, min(r.center().x()-self.width()/2, vista.right()-self.width()-4))), int(max(4, min(y, vista.bottom()-self.height()-4))))
        self.raise_()
