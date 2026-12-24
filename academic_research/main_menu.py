"""The menu at the top of the window, and what only it opens: the copies of the user's work and the About dialog."""
import platform
from datetime import datetime
from pathlib import Path

import PySide6
from PySide6.QtCore import QLocale, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QIcon, QKeySequence
from PySide6.QtWidgets import QApplication, QFileDialog, QHBoxLayout, QListWidget, QListWidgetItem, QMenu, QToolButton, QVBoxLayout

from . import __version__, backup as K, settings as S
from . import dialogs as D
from . import widgets as C
from .i18n import LANGUAGE, tr, trn

REPOSITORIO = 'https://github.com/academic-research-app/academic-research'
SITE = tr('https://academic-research-app.github.io/')
GUIA = tr('https://github.com/academic-research-app/academic-research/blob/main/docs/guide.md')


def abrir_endereco(endereco):
    QDesktopServices.openUrl(QUrl(endereco))


def criar_menu(janela):
    """The button with three lines, at the right of the tabs."""
    b = QToolButton()
    b.setIcon(C.icone('menu'))
    b.setProperty('plano', True)
    b.setPopupMode(QToolButton.InstantPopup)
    b.setToolTip(tr('Menu (F10)'))
    b.setAccessibleName(tr('Menu'))
    menu = QMenu(b)

    def acao(texto, funcao, teclas='', dica=''):
        a = menu.addAction(texto, funcao)
        if teclas:                                     # only shown: the window itself listens to them
            a.setShortcut(QKeySequence(teclas))
            a.setShortcutContext(Qt.WidgetShortcut)
            a.setShortcutVisibleInContextMenu(True)
        return a
    b.atualiza = acao(tr('Update the library'), janela.atualizar)
    acao(tr('Folders and PDFs…'), janela.escolher_fontes)
    menu.addSeparator()
    acao(tr('Preferences…'), janela.preferencias, 'Ctrl+,')
    acao(tr('Synonym dictionary…'), janela.editar_sinonimos)
    acao(tr('Review the .bib file…'), janela.revisar_bib)
    acao(tr('Copies of my work…'), lambda: DialogoCopias(janela).exec())
    menu.addSeparator()
    b.coluna = acao(tr('Left column'), janela.alternar_lateral, 'F9')
    b.cheia = acao(tr('Full screen'), janela.tela_cheia, 'F11')
    for a in (b.coluna, b.cheia):
        a.setCheckable(True)
    menu.addSeparator()
    acao(tr('Keyboard shortcuts'), lambda: D.mostrar_ajuda(janela), 'F1')
    acao(tr('Guide'), lambda: abrir_endereco(GUIA))
    acao(tr('Report a problem'), lambda: abrir_endereco(REPOSITORIO+'/issues'))
    acao(tr('About Academic Research'), lambda: DialogoSobre(janela).exec())
    menu.addSeparator()
    acao(tr('Quit'), janela.close, 'Ctrl+Q')

    def preparar():
        b.atualiza.setEnabled(not janela.atualizando and not janela.reconhecendo)
        b.coluna.setChecked(janela.abas.isVisible())
        b.cheia.setChecked(janela.isFullScreen())
    menu.aboutToShow.connect(preparar)
    b.setMenu(menu)
    return b


# ---------- copies ----------
def resumo(n):
    """“3 highlights, 12 passages in the basket”."""
    partes = (trn('{n} highlight', '{n} highlights', n['grifos']), trn('{n} passage in the basket', '{n} passages in the basket', n['cesta']),
              trn('page numbers of {n} work', 'page numbers of {n} works', n['paginas']), trn('data of {n} work', 'data of {n} works', n['fichas']),
              trn('{n} sentence you approved', '{n} sentences you approved', n['lidas']), trn('themes of {n} highlight from Zotero', 'themes of {n} highlights from Zotero', n['temas']))
    return ', '.join(p for p, k in zip(partes, ('grifos', 'cesta', 'paginas', 'fichas', 'lidas', 'temas')) if n[k])


def quando(d):
    try:
        t = datetime.fromisoformat(d['saved'])
    except (KeyError, ValueError, TypeError):
        return tr('unknown date')
    dias = (datetime.now().date()-t.date()).days
    dia = tr('Today') if dias == 0 else tr('Yesterday') if dias == 1 else QLocale(LANGUAGE).toString(t.date(), QLocale.LongFormat)
    return f'{dia}, {t:%H:%M}'


class DialogoCopias(D.Dialogo):
    """The copies made by the application, and how to keep one elsewhere or bring one back."""
    def __init__(self, janela):
        super().__init__(janela, tr('Copies of my work'), 680, 480)
        self.lay.addWidget(C.rotulo(tr('Your highlights, notes, basket, page numbers and completed data are copied by themselves whenever they change. '
                                       'The PDFs, and the highlights made in Zotero, stay where they are.'), quebra=True))
        self.lista = QListWidget()
        self.lista.setAccessibleName(tr('Copies, from the newest to the oldest'))
        self.lay.addWidget(self.lista, 1)
        self.lay.addWidget(C.rotulo(tr('Bringing back a copy only adds what is missing. Nothing you have now is removed.'), 'suave', True))
        linha = self.rodape(tr('Bring back'), self.trazer, tr('Close'))
        linha.insertWidget(0, C.botao(tr('Save a copy elsewhere…'), lambda: janela.proteger(self.salvar)))
        linha.insertWidget(1, C.botao(tr('Use another file…'), lambda: janela.proteger(self.de_arquivo)))
        for i in (0, 1):
            linha.itemAt(i).widget().setAutoDefault(False)
        self.lista.currentRowChanged.connect(lambda n: self.bt_principal.setEnabled(n >= 0))
        janela.guardar_notas()
        janela.proteger(lambda: K.guardar(janela.banco))
        self.preencher()

    def preencher(self):
        self.lista.clear()
        for arquivo in K.copias(self.janela.banco):
            try:
                d = K.abrir(arquivo)
            except ValueError:
                continue
            item = QListWidgetItem(f'{quando(d)}\n{resumo(K.quantos(d))}')
            item.setData(Qt.UserRole, str(arquivo))
            self.lista.addItem(item)
        if not self.lista.count():
            item = QListWidgetItem(tr('No copies yet: there is nothing to keep.'))
            item.setFlags(Qt.NoItemFlags)
            self.lista.addItem(item)
        self.bt_principal.setEnabled(False)

    def trazer(self, arquivo=None):
        item = self.lista.currentItem()
        arquivo = arquivo or item and item.data(Qt.UserRole)
        if arquivo and not self.janela.recusar_durante_atualizacao():
            self.janela.trazer_copia(K.abrir(arquivo))
            self.accept()

    def salvar(self):
        pasta = Path(self.janela.config.value('pasta_exportacao') or Path.home())
        sugestao = (pasta if pasta.is_dir() else Path.home())/f'academic-research-{datetime.now():%Y-%m-%d}.json'
        nome, _ = QFileDialog.getSaveFileName(self, tr('Save a copy elsewhere'), str(sugestao), tr('File')+' (*.json)')
        if nome:
            destino = Path(nome) if nome.endswith('.json') else Path(nome+'.json')
            K.gravar(destino, K.reunir(self.janela.banco))
            self.janela.recado.mostrar(tr('File saved: {path}').format(path=S.short(destino)))

    def de_arquivo(self):
        nome, _ = QFileDialog.getOpenFileName(self, tr('Use another file'), str(Path.home()), tr('File')+' (*.json)')
        if nome:
            self.trazer(nome)


# ---------- about ----------
class DialogoSobre(D.Dialogo):
    def __init__(self, janela):
        super().__init__(janela, tr('About Academic Research'), 540, 310)
        topo = QHBoxLayout()
        topo.setSpacing(16)
        imagem = C.rotulo()
        imagem.setPixmap(QIcon(str(S.ICON)).pixmap(72, 72))
        topo.addWidget(imagem, 0, Qt.AlignTop)
        textos = QVBoxLayout()
        textos.setSpacing(3)
        textos.addWidget(C.rotulo('Academic Research', 'titulo'))
        textos.addWidget(C.rotulo(tr('Version {n}').format(n=__version__), 'suave'))
        textos.addWidget(C.rotulo(tr('Searches your PDFs, keeps your highlights and checks the quotations of your LaTeX manuscript.'), quebra=True))
        topo.addLayout(textos, 1)
        self.lay.addLayout(topo)
        self.lay.addWidget(C.rotulo(tr('Everything happens on this computer: no account, no network, no AI. Your PDFs, your Zotero library and your '
                                       '.tex files are only read.'), quebra=True))
        ligacoes = ((tr('Website'), SITE), (tr('What’s new'), REPOSITORIO+'/blob/main/CHANGELOG.md'), (tr('Source code'), REPOSITORIO),
                    (tr('License: GPL-3.0-or-later'), REPOSITORIO+'/blob/main/LICENSE'))
        self.enderecos = C.rotulo()
        self.enderecos.setTextFormat(Qt.RichText)
        self.enderecos.setWordWrap(True)
        self.enderecos.setText(' &nbsp;·&nbsp; '.join(f'<a href="{e}">{n}</a>' for n, e in ligacoes))
        self.enderecos.setTextInteractionFlags(Qt.TextBrowserInteraction)
        self.enderecos.linkActivated.connect(abrir_endereco)
        self.lay.addWidget(self.enderecos)
        self.lay.addWidget(C.rotulo(tr('Built with Python, Qt for Python, Poppler, SQLite and Snowball.'), 'suave', True))
        self.lay.addWidget(C.rotulo(tr('Your data is in {path}').format(path=S.short(Path(janela.banco).parent)), 'suave', True))
        self.lay.addStretch(1)
        self.rodape(tr('Copy details'), self.copiar, tr('Close'))
        self.bt_principal.setToolTip(tr('Version and system, to report a problem. Nothing about your library.'))

    def copiar(self):
        QApplication.clipboard().setText(detalhes())
        self.bt_principal.setText(tr('Copied ✓'))


def detalhes():
    try:
        sistema = platform.freedesktop_os_release().get('PRETTY_NAME', '')
    except OSError:
        sistema = platform.system()
    return f'Academic Research {__version__}\n{sistema} ({QApplication.platformName()})\nPython {platform.python_version()}, PySide6 {PySide6.__version__}'
