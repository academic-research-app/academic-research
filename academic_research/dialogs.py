"""Dialogs: saving to the .bib file, export, synonyms, page numbering, choice of works and preferences."""
from pathlib import Path

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QColor, QFontDatabase
from PySide6.QtWidgets import (QApplication, QComboBox, QDialog, QFileDialog, QFormLayout, QHBoxLayout, QLineEdit, QListWidget,
    QHeaderView, QListWidgetItem, QMessageBox, QCheckBox, QPlainTextEdit, QTabWidget, QTextBrowser, QTreeWidget, QTreeWidgetItem, QVBoxLayout)

from . import bibtex as B
from . import bib_review as BR
from . import indexer as A
from . import settings as S
from . import tex as T
from . import widgets as C
from . import export as E
from . import core as N
from . import folders as G
from . import editor as V
from . import zotero as O
from . import words as P
from .i18n import LANGUAGES, tr, trn


def fixa():
    return QFontDatabase.systemFont(QFontDatabase.FixedFont)


class Dialogo(QDialog):
    def __init__(self, janela, titulo, largura, altura):
        super().__init__(janela)
        self.janela = janela
        self.setWindowTitle(titulo)
        tela = janela.screen().availableGeometry()
        self.resize(min(largura, tela.width()-60), min(altura, tela.height()-80))
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(16, 14, 16, 14)
        self.lay.setSpacing(10)

    def rodape(self, texto, acao, cancelar=tr('Cancel')):
        linha = QHBoxLayout()
        linha.addStretch(1)
        self.bt_cancelar = C.botao(cancelar, self.reject, linha)
        self.bt_cancelar.setAutoDefault(False)
        self.bt_principal = C.botao(texto, lambda: self.janela.proteger(acao), linha, principal=True)
        self.lay.addLayout(linha)
        return linha


class DialogoExportar(Dialogo):
    ABAS = (('trechos_tex', tr('Quotations (.tex)'), 'tex', tr('quotations')), ('tex', tr('Citations only (.tex)'), 'tex', tr('citations')),
            ('bib', tr('New works (.bib)'), 'bib', tr('new-works')), ('md', tr('Reading (.md)'), 'md', tr('passages')))

    def __init__(self, janela, itens, titulo=tr('Export the basket'), cabecalho=tr('Basket')):
        super().__init__(janela, titulo, 780, 600)
        self.itens, self.cabecalho = itens, cabecalho
        self.abas = QTabWidget()
        self.editores = {}
        for chave, nome, _, _ in self.ABAS:
            editor = QPlainTextEdit()
            editor.setReadOnly(True)
            editor.setFont(fixa())
            self.editores[chave] = editor
            self.abas.addTab(editor, nome)
        self.lay.addWidget(self.abas, 1)
        linha = self.rodape(tr('Copy'), self.copiar, tr('Close'))
        linha.insertWidget(0, C.botao(tr('Add new works to .bib…'), self.gravar_bib))
        self.bt_bib = linha.itemAt(0).widget()
        linha.insertWidget(linha.count()-1, C.botao(tr('Save to file…'), lambda: janela.proteger(self.salvar)))
        self.preparar()

    def preparar(self):
        r = E.gerar(self.itens, banco=self.janela.banco, cabecalho=self.cabecalho, **self.janela.opcoes_copia())
        for chave, texto in r.items():
            self.editores[chave].setPlainText(texto)
        self.bt_bib.setVisible(bool(r['bib']))
        if not r['bib']:
            self.editores['bib'].setPlaceholderText(tr('All works in the basket are already in your .bib file.'))

    def atual(self):
        chave, nome, extensao, base = self.ABAS[self.abas.currentIndex()]
        return self.editores[chave].toPlainText(), nome, extensao, base

    def copiar(self):
        texto, nome, _, _ = self.atual()
        if texto:
            QApplication.clipboard().setText(texto)
            self.bt_principal.setText(tr('Copied ✓'))

    def salvar(self):
        texto, _, extensao, base = self.atual()
        salvar_texto(self, texto, f'{base}.{extensao}')

    def gravar_bib(self):
        if self.janela.adicionar_obras_ao_bib([i['obra'] for i in self.itens]):
            self.preparar()


class DialogoRelatorio(Dialogo):
    """The result of the check, to keep, print or send."""
    def __init__(self, janela, texto):
        super().__init__(janela, tr('Report of the check'), 780, 620)
        self.texto = texto
        self.vista = QTextBrowser()
        self.vista.setOpenLinks(False)
        self.vista.setMarkdown(texto)
        self.vista.setAccessibleName(tr('Report of the check'))
        self.lay.addWidget(self.vista, 1)
        linha = self.rodape(tr('Save to file…'), self.salvar, tr('Close'))
        self.bt_copiar = C.botao(tr('Copy'), self.copiar)
        self.bt_copiar.setAutoDefault(False)
        linha.insertWidget(0, self.bt_copiar)

    def copiar(self):
        QApplication.clipboard().setText(self.texto)
        self.bt_copiar.setText(tr('Copied ✓'))

    def salvar(self):
        if salvar_texto(self, self.texto, tr('check-report')+'.md'):
            self.accept()


class DialogoRevisaoBib(Dialogo):
    """What is wrong or missing in the .bib file. It is corrected in the editor; on coming back, the list is made again."""
    def __init__(self, janela):
        super().__init__(janela, tr('Review of the .bib file'), 820, 600)
        self.revisao = None
        self.resumo = C.rotulo('', quebra=True)
        self.lay.addWidget(self.resumo)
        self.lista = QTreeWidget()
        self.lista.setAccessibleName(tr('Review of the .bib file'))
        self.lista.setRootIsDecorated(False)
        self.lista.setUniformRowHeights(True)
        self.lista.setHeaderLabels([tr('Status'), tr('Work'), tr('What to look at')])
        self.lista.setColumnWidth(0, 126)
        self.lista.setColumnWidth(1, 270)
        self.lista.header().setSectionResizeMode(2, QHeaderView.Stretch)
        self.lista.currentItemChanged.connect(lambda *_: self.mostrar())
        self.lista.itemDoubleClicked.connect(lambda *_: janela.proteger(self.editar))
        self.lay.addWidget(self.lista, 1)
        self.detalhe = C.rotulo('', quebra=True)
        self.detalhe.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.detalhe.setMinimumHeight(62)
        self.detalhe.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self.lay.addWidget(self.detalhe)
        self.lay.addWidget(C.rotulo(tr('Your .bib file is not changed here. Correct it in the editor and come back: the list is made again.'), 'suave', True))
        linha = self.rodape(tr('Open in the editor'), self.editar, tr('Close'))
        self.bt_salvar = C.botao(tr('Save to file…'), lambda: janela.proteger(self.salvar))
        self.bt_salvar.setAutoDefault(False)
        linha.insertWidget(0, self.bt_salvar)
        self.preencher()

    def preencher(self):
        citadas = (self.janela.leitura or {}).get('chaves')
        revisao = BR.revisar(E.bibs(), citadas, self.janela.obras)
        if revisao == self.revisao:
            return
        self.revisao, linha = revisao, max(0, self.lista.indexOfTopLevelItem(self.lista.currentItem()))
        self.resumo.setText(BR.resumo(revisao))
        self.lista.clear()
        for i in revisao['itens']:
            item = QTreeWidgetItem([i['rotulo'], i['nome'], i['explica']])
            item.setForeground(0, QColor({'erro': C.AVISO, 'aviso': C.DESTAQUE}.get(i['nivel'], C.SUAVE)))
            item.setToolTip(1, i['chave'])
            item.setToolTip(2, i['explica'])
            self.lista.addTopLevelItem(item)
        if self.lista.topLevelItemCount():
            self.lista.setCurrentItem(self.lista.topLevelItem(min(linha, self.lista.topLevelItemCount()-1)))
        self.bt_salvar.setEnabled(bool(revisao['itens']))
        self.mostrar()

    def atual(self):
        n = self.lista.indexOfTopLevelItem(self.lista.currentItem()) if self.lista.currentItem() else -1
        return self.revisao['itens'][n] if n >= 0 else None

    def mostrar(self):
        i = self.atual()
        onde = i and i['linha'] and f"{Path(i['caminho']).name}, {tr('line {n}').format(n=i['linha'])}"
        self.detalhe.setText('\n'.join(filter(None, (' · '.join(filter(None, (i['chave'], onde))), i['explica']))) if i else '')
        self.bt_principal.setEnabled(bool(onde))

    def editar(self):
        i = self.atual()
        if i and i['linha']:
            V.abrir(i['caminho'], i['linha'])

    def salvar(self):
        salvar_texto(self, BR.relatorio(self.revisao, self.janela.nome_manuscrito()), tr('bib-review')+'.md')

    def changeEvent(self, evento):
        super().changeEvent(evento)
        if evento.type() == QEvent.ActivationChange and self.isActiveWindow() and self.revisao:
            self.janela.proteger(self.preencher)


def salvar_texto(dialogo, texto, sugestao):
    """Asks for the name and saves, in the folder of the last export. Returns the path, or None."""
    janela, extensao = dialogo.janela, sugestao.rsplit('.', 1)[1]
    pasta = Path(janela.config.value('pasta_exportacao') or Path.home())
    nome, _ = QFileDialog.getSaveFileName(dialogo, tr('Save export'), str((pasta if pasta.exists() else Path.home())/sugestao), tr('File')+f' (*.{extensao})')
    if not nome:
        return None
    caminho = gravar_exportacao(nome, texto, [x for m in janela.manuscritos for x in (m['pasta'], m['bib'])])
    janela.config.setValue('pasta_exportacao', str(caminho.parent))
    janela.recado.mostrar(tr('File saved: {path}').format(path=caminho))
    return caminho


def gravar_exportacao(nome, texto, manuscritos=()):
    caminho = Path(nome).resolve()
    manuscritos = {Path(m).resolve() for m in (E.PASTA, *E.bibs(), *manuscritos)}
    # The file chooser already asks before replacing; this protects only the live files of your manuscripts.
    if caminho in manuscritos or caminho.exists() and caminho.suffix in ('.tex', '.bib') and any(map(caminho.is_relative_to, manuscritos)):
        raise ValueError(tr('This file is part of your manuscript. Choose another name so it is not replaced.'))
    tmp = caminho.with_name(caminho.name+'.novo')
    tmp.write_text(texto.rstrip()+'\n', encoding='utf-8')
    tmp.replace(caminho)
    return caminho


class DialogoSinonimos(Dialogo):
    def __init__(self, janela, sugestoes=()):
        super().__init__(janela, tr('Synonym dictionary'), 760, 620)
        self.lay.addWidget(C.rotulo(tr('Each line is a group: a search for one word also finds the others. Separate them with commas. '
                                       'Lines starting with # are comments.'), quebra=True))
        self.editor = QPlainTextEdit(P.SINONIMOS.read_text(encoding='utf-8') if P.SINONIMOS.exists() else '')
        self.lay.addWidget(self.editor, 1)
        linha = QHBoxLayout()
        self.novo = QLineEdit()
        self.novo.setPlaceholderText(tr('New group: word, expression, another word'))
        self.novo.returnPressed.connect(self.acrescentar)
        linha.addWidget(self.novo, 1)
        C.botao(tr('Add group'), self.acrescentar, linha).setAutoDefault(False)
        self.lay.addLayout(linha)
        if sugestoes:
            self.lay.addWidget(C.rotulo(tr('Frequent words near your last search. Click to add them to the new group:'), 'suave', True))
            caixa = QWidget()
            fluxo = C.Fluxo(caixa)
            for palavra in sugestoes:
                b = C.botao(palavra, lambda t=palavra: self.juntar(t), plano=True)
                b.setProperty('plano', None)
                b.setProperty('ficha', True)
                fluxo.addWidget(b)
            self.lay.addWidget(caixa)
        self.rodape(tr('Save and apply'), self.salvar)
        self.bt_principal.setAutoDefault(False)

    def termos(self):
        return list(dict.fromkeys(w.strip() for w in self.novo.text().split(',') if w.strip()))

    def juntar(self, palavra):
        self.novo.setText(', '.join(dict.fromkeys([*self.termos(), palavra])))

    def acrescentar(self):
        termos = self.termos()
        if len(termos) < 2:
            self.janela.erro(tr('Write at least two words or expressions separated by commas.'))
            return
        self.editor.appendPlainText(', '.join(termos))
        self.novo.clear()

    def salvar(self):
        P.salvar_sinonimos(self.editor.toPlainText())
        self.accept()


class DialogoFaixas(Dialogo):
    def __init__(self, janela, obra):
        super().__init__(janela, tr('Printed page numbers — {title}').format(title=obra['titulo'] or ''), 560, 430)
        self.obra = obra
        self.lay.addWidget(C.rotulo(tr('One range per line:  first PDF page, last PDF page, difference.\nPrinted page = PDF page + '
                                       'difference.\n\nExample: 15, 200, -14  → page 15 of the PDF is page 1 of the document.'), quebra=True))
        self.editor = QPlainTextEdit('\n'.join(', '.join(map(str, f)) for f in N.faixas_da_obra(obra['id'], janela.banco)))
        self.editor.setFont(fixa())
        self.lay.addWidget(self.editor, 1)
        self.lay.addWidget(C.rotulo(tr('Leave it blank to use automatic detection. The basket keeps the pages you have already '
                                       'corrected there.'), 'suave', True))
        self.rodape(tr('Save page numbers'), self.salvar)

    def salvar(self):
        faixas = []
        for l in self.editor.toPlainText().splitlines():
            if l.strip():
                partes = l.split(',')
                try:
                    if len(partes) != 3:
                        raise ValueError
                    faixas.append(tuple(int(x.strip().replace('−', '-')) for x in partes))
                except ValueError:
                    raise ValueError(tr('This line was not understood: “{line}”. Use three numbers separated by commas.').format(line=l.strip())) from None
        if any(f[1] > (self.obra.get('n_paginas') or 10000) for f in faixas):
            raise ValueError(tr('The PDF has {n} pages; one of the ranges goes beyond that.').format(n=self.obra.get('n_paginas')))
        N.salvar_faixas(self.obra['id'], faixas, self.janela.banco)
        self.accept()


class DialogoObras(Dialogo):
    """List with checkboxes: choose works for the search or bring back those left out."""
    def __init__(self, janela, titulo, itens, marcadas, texto_botao, explica=''):
        super().__init__(janela, titulo, 700, 600)
        if explica:
            self.lay.addWidget(C.rotulo(explica, 'suave', True))
        self.filtro = QLineEdit()
        self.filtro.setPlaceholderText(tr('Filter by title or author'))
        self.filtro.setClearButtonEnabled(True)
        self.lay.addWidget(self.filtro)
        self.lista = QListWidget()
        for ident, texto in itens:
            item = QListWidgetItem(texto)
            item.setData(Qt.UserRole, ident)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked if ident in marcadas else Qt.Unchecked)
            self.lista.addItem(item)
        self.lay.addWidget(self.lista, 1)
        self.filtro.textChanged.connect(self.filtrar)
        linha = self.rodape(texto_botao, self.accept)
        linha.insertWidget(0, C.botao(tr('Unselect all'), self.desmarcar))

    def filtrar(self, texto):
        alvos = N.normalizar(texto).split()
        for i in range(self.lista.count()):
            t = N.normalizar(self.lista.item(i).text())
            self.lista.item(i).setHidden(not all(a in t for a in alvos))

    def desmarcar(self):
        for i in range(self.lista.count()):
            self.lista.item(i).setCheckState(Qt.Unchecked)

    def marcadas(self):
        return {self.lista.item(i).data(Qt.UserRole) for i in range(self.lista.count())
                if self.lista.item(i).checkState() == Qt.Checked}


class DialogoLista(Dialogo):
    """Choose a single item."""
    def __init__(self, janela, titulo, explica, itens, texto_botao):
        super().__init__(janela, titulo, 560, 360)
        self.lay.addWidget(C.rotulo(explica, quebra=True))
        self.lista = QListWidget()
        self.lista.addItems(itens)
        self.lista.setCurrentRow(0)
        self.lista.itemDoubleClicked.connect(lambda _: self.accept())
        self.lay.addWidget(self.lista, 1)
        self.rodape(texto_botao, self.accept)


def readmitir_obras(janela):
    itens = sorted(O.obras_excluidas().items(), key=lambda x: x[1].casefold())
    if not itens:
        janela.recado.mostrar(tr('No work was left out of the search.'))
        return False
    d = DialogoObras(janela, tr('Works left out of the search'), [(k, t or k) for k, t in itens], set(), tr('Bring back'),
                     tr('Select the ones that should come back. They reappear after the update, if they are '
                        'still there.'))
    if d.exec() and d.marcadas():
        O.readmitir(d.marcadas())
        return True
    return False


ATALHOS = (
    ('Ctrl+F', tr('Go to the search box')), ('F3  /  Shift+F3', tr('Next / previous passage or quotation')),
    ('Ctrl+C', tr('Copy the selection for LaTeX (in the reader)')), ('Ctrl+Shift+C', tr('Copy quotation: text + citation')),
    ('Ctrl+Alt+C', tr('Copy block quotation (in the reader)')), ('Ctrl+Alt+Shift+C', tr('Copy plain text (in the reader)')),
    ('Ctrl+D', tr('Add to basket')), ('Ctrl+H', tr('Highlight the selection with the last colour')), (tr('Ctrl+wheel, Ctrl++, Ctrl+−'), tr('Zoom')), ('Ctrl+0', tr('Fit width')),
    (tr('← →,  PageUp/PageDown, Space'), tr('Move through the document')), ('F9', tr('Show or hide the left column')), ('F10', tr('Open the menu')),
    ('F11', tr('Full screen')), ('Ctrl+1 … Ctrl+5', tr('Search, Highlights, Basket, Check, Library')))


def mostrar_ajuda(janela):
    linhas = ''.join(f'<tr><td style="padding:3px 18px 3px 0"><b>{a}</b></td><td>{b}</td></tr>' for a, b in ATALHOS)
    caixa = QMessageBox(janela)
    caixa.setWindowTitle(tr('Keyboard shortcuts'))
    caixa.setTextFormat(Qt.RichText)
    caixa.setText(f'<table>{linhas}</table>')
    caixa.setInformativeText(tr('Full guide: {address}').format(address=tr('https://github.com/academic-research-app/academic-research/blob/main/docs/guide.md')))
    caixa.setStandardButtons(QMessageBox.Close)
    caixa.button(QMessageBox.Close).setText(tr('Close'))
    caixa.exec()


class DialogoFontes(Dialogo):
    """Where the PDFs are: Zotero, folders and files added one by one."""
    def __init__(self, janela):
        super().__init__(janela, tr('Where your PDFs are'), 720, 460)
        self.lay.addWidget(C.rotulo(tr('Everything is read in place: no PDF is copied, moved or changed.'), quebra=True))
        self.zotero = QCheckBox(tr('Zotero library ({path})').format(path=S.short(A.ZOTERO.parent)) if A.ZOTERO.exists() else tr('Zotero library (not found on this computer)'))
        # Checked only if it is already in use: whoever came here to choose folders may not want the whole Zotero library.
        self.zotero.setChecked(A.usa_zotero(janela.banco) and (S.values['use_zotero'] == 'yes' or bool(N.ler_estado('zotero', janela.banco))))
        self.zotero.setEnabled(A.ZOTERO.exists() or self.zotero.isChecked())
        self.marcada = self.zotero.isChecked()
        self.lay.addWidget(self.zotero)
        self.lay.addWidget(C.rotulo(tr('Folders (with their subfolders) and PDFs'), 'suave'))
        self.lista = QListWidget()
        self.lista.setSelectionMode(QListWidget.ExtendedSelection)
        self.lista.setAccessibleName(tr('Folders and PDFs'))
        self.lista.itemSelectionChanged.connect(self.habilitar)
        self.lay.addWidget(self.lista, 1)
        self.vazio = C.rotulo(tr('You can also drag folders and PDFs from the file manager to the window of the application.'), 'suave', True)
        self.lay.addWidget(self.vazio)
        linha = QHBoxLayout()
        for texto, acao in ((tr('Add folder…'), self.escolher_pasta), (tr('Add PDFs…'), self.escolher_pdfs)):
            C.botao(texto, acao, linha).setAutoDefault(False)
        self.bt_tirar = C.botao(tr('Remove from the list'), self.tirar, linha)
        self.bt_tirar.setAutoDefault(False)
        linha.addStretch(1)
        self.lay.addLayout(linha)
        self.antes = G.configurados()
        self.pastas, self.arquivos = map(list, self.antes)
        self.preencher()
        self.rodape(tr('Save and update'), self.salvar)

    def preencher(self):
        self.lista.clear()
        for caminho in (*self.pastas, *self.arquivos):
            item = QListWidgetItem(S.short(caminho))
            item.setData(Qt.UserRole, str(caminho))
            item.setToolTip(str(caminho))
            if not caminho.exists():
                item.setText(tr('{path}  (not available now)').format(path=S.short(caminho)))
                item.setForeground(QColor(C.AVISO))
            self.lista.addItem(item)
        self.habilitar()

    def habilitar(self):
        self.bt_tirar.setEnabled(bool(self.lista.selectedItems()))

    def acrescentar(self, novos):
        self.pastas, self.arquivos = G.juntar(novos, self.pastas, self.arquivos)
        self.preencher()

    def escolher_pasta(self):
        nome = QFileDialog.getExistingDirectory(self, tr('Choose a folder with PDFs'), str(self.pastas[-1].parent if self.pastas else Path.home()))
        if nome:
            self.acrescentar([nome])

    def escolher_pdfs(self):
        nomes, _ = QFileDialog.getOpenFileNames(self, tr('Choose the PDFs'), str(self.arquivos[-1].parent if self.arquivos else Path.home()), 'PDF (*.pdf *.PDF)')
        if nomes:
            self.acrescentar(nomes)

    def tirar(self):
        fora = {i.data(Qt.UserRole) for i in self.lista.selectedItems()}
        self.pastas, self.arquivos = ([c for c in lista if str(c) not in fora] for lista in (self.pastas, self.arquivos))
        self.preencher()

    def salvar(self):
        marcada = self.zotero.isChecked()
        saem = {str(c) for lista in self.antes for c in lista}-{str(c) for c in (*self.pastas, *self.arquivos)}
        if saem or self.marcada and not marcada:
            perdidas = [o for o in self.janela.obras if (self.marcada and not marcada and not N.de_pasta(o)) or
                        (N.de_pasta(o) and any(Path(o['arquivo']).is_relative_to(c) for c in saem)
                         and not any(Path(o['arquivo']).is_relative_to(c) for c in (*self.pastas, *self.arquivos)))]
            if perdidas and QMessageBox.question(self, self.windowTitle(), trn(
                    '{n} work will leave the search. Its PDF, your basket and the data you completed are kept.\n\nContinue?',
                    '{n} works will leave the search. Their PDFs, your basket and the data you completed are kept.\n\nContinue?', len(perdidas)),
                    QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Cancel) != QMessageBox.Yes:
                return
        G.guardar(self.pastas, self.arquivos)
        S.save(use_zotero='yes' if marcada else 'no')
        self.accept()


class DialogoPreferencias(Dialogo):
    """Files, citation style and interface language."""
    def __init__(self, janela):
        super().__init__(janela, tr('Preferences'), 760, 420)
        grade = QFormLayout()
        grade.setVerticalSpacing(10)
        self.bib = self.caminho(grade, tr('Bibliography (.bib)'), S.values['bib'], tr('Choose your .bib file'), self.escolher_bib)
        self.manuscrito = self.caminho(grade, tr('Manuscript folder'), S.values['manuscript'], tr('The same folder as the .bib file'),
                                       lambda: self.escolher_pasta(self.manuscrito))
        self.zotero = self.caminho(grade, tr('Zotero data folder'), S.values['zotero'], S.short(S.detected_zotero_folder()),
                                   lambda: self.escolher_pasta(self.zotero))
        self.citacao = QComboBox()
        self.citacao.setEditable(True)
        self.citacao.addItems(S.CITATIONS)
        self.citacao.setCurrentText(S.get('citation'))
        self.citacao.setToolTip(tr('PAGE and KEY are replaced in each citation. You can write any other command.'))
        grade.addRow(tr('Citation command'), self.citacao)
        self.aspas = QComboBox()
        for estilo, nome in (('tex', "``…''"), ('enquote', r'\enquote{…}  (csquotes)'), ('retas', '"…"  (csquotes, \\MakeOuterQuote{"})')):
            self.aspas.addItem(nome, estilo)
        self.aspas.setCurrentIndex(max(0, self.aspas.findData(S.get('quotes'))))
        grade.addRow(tr('Quotation marks'), self.aspas)
        self.exemplo = C.rotulo('', 'suave', True)
        self.exemplo.setFont(fixa())
        grade.addRow(tr('Example'), self.exemplo)
        self.papel, self.papel_escrito = QLineEdit(S.values['contributor']), QLineEdit(S.values['contributor_as'])
        self.papel.setPlaceholderText(tr('Name of the field, e.g. Illustrator'))
        self.papel_escrito.setPlaceholderText(tr('In the .bib file, e.g. Illustrated by'))
        linha = QHBoxLayout()
        for campo in (self.papel, self.papel_escrito):
            campo.setToolTip(tr('Adds one more person to the reference data of books, besides author, editor and translator. In the .bib file it goes '
                                'to editor and editortype. After a semicolon you can write other forms used on title pages.'))
            linha.addWidget(campo, 1)
        grade.addRow(tr('Additional role'), linha)
        self.editor = QLineEdit(S.values['editor'])
        achado = V.encontrado()
        self.editor.setPlaceholderText(tr('Found on this computer: {name}').format(name=achado[0]) if achado else tr('None was found: write its command'))
        self.editor.setClearButtonEnabled(True)
        self.editor.setToolTip(tr('Opens the manuscript at the line of a citation. In another editor, write its command with FILE and LINE, as in: myeditor +LINE FILE'))
        grade.addRow(tr('Text editor'), self.editor)
        self.idioma = QComboBox()
        self.idioma.addItem(tr('Same as the system'), '')
        for codigo, nome in LANGUAGES.items():
            self.idioma.addItem(nome, codigo)
        self.idioma.setCurrentIndex(max(0, self.idioma.findData(S.values['language'])))
        grade.addRow(tr('Interface language'), self.idioma)
        self.lay.addLayout(grade)
        self.lay.addStretch(1)
        self.citacao.currentTextChanged.connect(self.mostrar_exemplo)
        self.aspas.currentIndexChanged.connect(self.mostrar_exemplo)
        self.mostrar_exemplo()
        self.rodape(tr('Save'), self.salvar)

    def caminho(self, grade, nome, valor, dica, escolher):
        campo = QLineEdit(valor)
        campo.setCursorPosition(0)
        campo.setPlaceholderText(dica)
        campo.setClearButtonEnabled(True)
        linha = QHBoxLayout()
        linha.addWidget(campo, 1)
        C.botao(tr('Choose…'), escolher, linha).setAutoDefault(False)
        grade.addRow(nome, linha)
        return campo

    def escolher_bib(self):
        nome, _ = QFileDialog.getOpenFileName(self, tr('Choose your .bib file'), str(Path(self.bib.text() or Path.home()).expanduser()), 'BibTeX (*.bib)')
        if nome:
            self.bib.setText(S.short(nome))

    def escolher_pasta(self, campo):
        nome = QFileDialog.getExistingDirectory(self, tr('Choose the folder'), str(Path(campo.text() or Path.home()).expanduser()))
        if nome:
            campo.setText(S.short(nome))

    def mostrar_exemplo(self, *_):
        nota = B.citacao('garcia2021', '41', self.citacao.currentText().strip() or S.DEFAULTS['citation'])
        self.exemplo.setText(T.citar(tr('Sleep improves memory.'), nota, aspas=self.aspas.currentData()))

    def salvar(self):
        modelo = self.citacao.currentText().strip() or S.DEFAULTS['citation']
        if 'KEY' not in modelo or not modelo.startswith('\\'):
            raise ValueError(tr(r'The citation command must start with \ and contain KEY, as in \autocite[PAGE]{KEY}.'))
        bib, manuscrito, zotero = (c.text().strip() for c in (self.bib, self.manuscrito, self.zotero))
        if bib and not Path(bib).expanduser().exists():
            novo = Path(bib).expanduser()
            if novo.suffix != '.bib' or not novo.parent.is_dir():
                raise ValueError(tr('File not found: {path}').format(path=novo))
            novo.touch()                          # a new bibliography starts empty
        for pasta in (manuscrito, zotero):
            if pasta and not Path(pasta).expanduser().is_dir():
                raise ValueError(tr('Folder not found: {path}').format(path=pasta))
        if zotero and not (Path(zotero).expanduser()/'zotero.sqlite').exists():
            raise ValueError(tr('There is no zotero.sqlite in this folder: {path}').format(path=zotero))
        editor = V.validar(self.editor.text())
        idioma = self.idioma.currentData()
        mudou = idioma != S.values['language']
        S.save(language=idioma, bib=bib, manuscript=manuscrito, zotero=zotero, citation=modelo, quotes=self.aspas.currentData(),
               contributor=self.papel.text().strip(), contributor_as=self.papel_escrito.text().strip(), editor=editor)
        if E.das_preferencias() != (E.PASTA, E.BIB):
            E.usar(*E.das_preferencias())
        A.ZOTERO, P.ZOTERO_STORAGE = S.zotero_folder()/'zotero.sqlite', S.zotero_folder()/'storage'
        self.janela.recado.mostrar(tr('Preferences saved. The new language appears when you open the application again.') if mudou
                                   else tr('Preferences saved.'))
        self.accept()
