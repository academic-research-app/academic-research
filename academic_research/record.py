"""The reference of a work: completes and checks its data before it goes to the .bib file, with the page of the PDF on the side."""
from pathlib import Path

from PySide6.QtCore import QStringListModel, Qt, QTimer
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (QCompleter, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QScrollArea,
    QSplitter, QStackedWidget, QVBoxLayout, QWidget)

from . import core as N
from . import export as E
from . import reference as K
from . import settings as S
from . import widgets as C
from .dialogs import Dialogo, fixa
from .i18n import tr, trn
from .manuscript import Manuscrito

TIPOS = ((tr('Book'), 'book'), (tr('Journal article'), 'journalArticle'), (tr('Book chapter'), 'bookSection'), (tr('Thesis'), 'thesis'),
         (tr('Report'), 'report'), (tr('Conference paper'), 'conferencePaper'), (tr('Other'), 'document'))
EXEMPLOS = {'autor': tr('Surname, Name; another author'), 'tradutor': tr('Surname, Name'), 'organizador': tr('Surname, Name'), 'contribuidor': tr('Surname, Name'),
            'edicao': tr('Only the number'), 'ano': tr('Year of this edition'), 'paginas': '10-25'}
ORIGENS = {'zotero': 'Zotero', 'voce': tr('you'), 'pdf': tr('PDF file'), 'name': tr('file name')}


class CompletaNome(QCompleter):
    """Suggests the names already in use; in a field with several names, completes only the last one."""
    def __init__(self, valores, varios, pai):
        super().__init__(pai)
        self.varios = varios
        self.setModel(QStringListModel(valores, self))
        self.setCaseSensitivity(Qt.CaseInsensitive)
        self.setFilterMode(Qt.MatchContains)

    def splitPath(self, texto):
        return [texto.rpartition(';')[2].strip()] if self.varios else [texto]

    def pathFromIndex(self, indice):
        valor = indice.data() or ''
        antes = self.widget().text().rpartition(';')[0] if self.varios else ''
        return antes+'; '+valor if antes else valor


class Ficha(QWidget):
    """The fields of a work. The text of the entry follows what is typed, and can also be edited directly."""
    def __init__(self, dialogo, item, conhecidos, registros, citadas):
        super().__init__()
        self.dialogo, self.item, self.obra, self.no_bib = dialogo, item, item['obra'], dialogo.no_bib
        self.usadas, self.citadas, self.conhecidos = {k for k, _ in registros}, citadas, conhecidos
        self.inicial = K.sugerir(self.obra)
        self.a_mao, self.montando = False, False
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 8, 0)
        lay.setSpacing(8)
        if self.no_bib and item['parecidas']:
            aviso = C.rotulo(tr('Note: another edition or year of this work is already in your .bib file ({keys}). '
                                'Save it only if it is really a different one.').format(keys=', '.join(item['parecidas'])), quebra=True)
            aviso.setStyleSheet(f'background:{C.AVISO_FUNDO}; color:{C.AVISO}; padding:6px 9px; border-radius:6px')
            lay.addWidget(aviso)
        self.aviso = C.rotulo('', quebra=True)
        lay.addWidget(self.aviso)
        self.grade = QGridLayout()
        self.grade.setHorizontalSpacing(8)
        self.grade.setVerticalSpacing(5)
        self.grade.setColumnStretch(1, 1)
        lay.addLayout(self.grade)
        self.tipo = C.Escolha(tr('Type of work'))
        self.tipo.preencher([(nome, valor, True) for nome, valor in TIPOS])
        atual = N.ficha_da(self.obra).get('tipo') or self.obra.get('tipo') or 'book'
        self.tipo.setCurrentIndex(self.tipo.findData(atual if self.tipo.findData(atual) >= 0 else 'document'))
        self.tipo_inicial = self.tipo.currentData()
        self.tipo.currentIndexChanged.connect(self.arrumar)
        self.grade.addWidget(C.rotulo(tr('Type')), 0, 0)
        self.grade.addWidget(self.tipo, 0, 1)
        self.campos, self.rotulos, self.origens = {}, {}, {}
        for nome in K.TODOS:
            valor, origem = self.inicial[nome]
            campo = QLineEdit(valor)
            campo.setCursorPosition(0)
            campo.setPlaceholderText(EXEMPLOS.get(nome, ''))
            campo.setAccessibleName(K.rotulo(nome))
            if conhecidos.get(nome):
                campo.setCompleter(CompletaNome(conhecidos[nome], nome in K.NOMES, campo))
            campo.textChanged.connect(self.mudou)
            rotulo = C.rotulo(K.rotulo(nome))
            rotulo.setBuddy(campo)
            de_onde = C.botao(' ', lambda n=nome: self.mostrar_origem(n), plano=True)
            de_onde.setFocusPolicy(Qt.NoFocus)
            self.campos[nome], self.rotulos[nome], self.origens[nome] = campo, rotulo, de_onde
        self.chave = QLineEdit(item['chave'])
        self.chave.setAccessibleName(tr('Key'))
        self.chave.textChanged.connect(self.atualizar)
        self.rotulo_chave = C.rotulo(tr('Key'))
        self.bt_chave = C.botao(tr('Suggest'), self.sugerir_chave, plano=True, dica=tr('Creates a key with the author, the year and the title'))
        self.nota_chave = C.rotulo('', 'suave', True)
        linha = QHBoxLayout()
        self.bt_mais = C.botao(tr('More fields'), self.alternar_mais, linha, plano=True)
        self.bt_mais.setCheckable(True)
        self.bt_irma = C.botao(' ', self.usar_irma, linha)
        self.bt_irma.setAutoDefault(False)
        linha.addStretch(1)
        lay.addLayout(linha)
        self.registros = registros
        self.editor = QPlainTextEdit()
        self.editor.setFont(fixa())
        self.editor.setMinimumHeight(190)
        self.editor.setAccessibleName(tr('Entry that will be saved'))
        self.editor.textChanged.connect(self.editou_texto)
        linha = QHBoxLayout()
        self.titulo_editor = C.rotulo(tr('How it will look in the file'), 'suave')
        linha.addWidget(self.titulo_editor, 1)
        self.bt_campos = C.botao(tr('Back to the fields'), self.voltar_aos_campos, linha, plano=True)
        lay.addLayout(linha)
        lay.addWidget(self.editor)
        lay.addStretch(1)
        for w in (self.editor, self.titulo_editor):
            w.setVisible(self.no_bib)
        self.arrumar()

    # ---------- fields ----------
    def arrumar(self, *_):
        """Puts in the grid the fields of the chosen type; the empty extra ones stay behind “More fields”."""
        principais, extras = K.campos_do_tipo(self.tipo.currentData())
        mais = self.bt_mais.isChecked()
        extras_a_vista = [c for c in extras if mais or self.campos[c].text().strip()]
        da_chave = (self.rotulo_chave, self.chave, self.bt_chave)
        for w in (*self.campos.values(), *self.rotulos.values(), *self.origens.values(), *da_chave, self.nota_chave):
            self.grade.removeWidget(w)
            w.setParent(self)
            w.hide()
        ordem, anterior = [*principais, *extras_a_vista], self.tipo
        for i, nome in enumerate(ordem, 1):
            for coluna, w in enumerate((self.rotulos[nome], self.campos[nome], self.origens[nome])):
                self.grade.addWidget(w, i, coluna)
                w.show()
            QWidget.setTabOrder(anterior, self.campos[nome])
            anterior = self.campos[nome]
        if self.no_bib:
            for coluna, w in enumerate(da_chave):
                self.grade.addWidget(w, len(ordem)+1, coluna)
                w.show()
            QWidget.setTabOrder(anterior, self.chave)
            self.grade.addWidget(self.nota_chave, len(ordem)+2, 1, 1, 2)
            self.nota_chave.show()
        self.a_vista = ordem
        self.atualizar()

    def alternar_mais(self):
        self.bt_mais.setText(tr('Fewer fields') if self.bt_mais.isChecked() else tr('More fields'))
        self.arrumar()

    def valor(self, nome):
        texto = ' '.join(self.campos[nome].text().split())
        if nome in K.NOMES and texto != self.inicial[nome][0]:
            return K.nomes_digitados(texto, self.conhecidos.get(nome, ()))
        return texto

    def dados(self):
        return {nome: self.valor(nome) for nome in self.a_vista}

    def mudou(self, *_):
        if not self.montando:
            self.atualizar()

    def mostrar_origem(self, nome):
        origem = self.inicial[nome][1]
        if isinstance(origem, int) and self.valor(nome) == self.inicial[nome][0]:
            self.dialogo.folha.mostrar(self.obra, origem)

    def usar_irma(self):
        if self.irma:
            self.montando = True
            for nome, valor in self.irma[1].items():
                self.campos[nome].setText(valor)
            self.montando = False
            self.arrumar()

    def nova_chave(self):
        d = self.dados()
        return K.B.gera_chave(d.get('autor') or d.get('organizador'), d.get('ano', '')[:4], d.get('titulo', ''), set(self.usadas))

    def sugerir_chave(self):
        self.chave.setText(self.nova_chave())

    # ---------- situation and text ----------
    def atualizar(self, *_):
        dados, tipo, chave = self.dados(), self.tipo.currentData(), self.chave.text().strip()
        for nome in self.a_vista:
            valor, origem = self.inicial[nome]
            igual = self.campos[nome].text() == valor and bool(valor)
            do_pdf = igual and isinstance(origem, int)
            texto = tr('PDF, p. {n}').format(n=origem) if do_pdf else ORIGENS.get(origem, '') if igual else ''
            botao = self.origens[nome]
            botao.setText(texto)
            botao.setToolTip(tr('Show this page on the side') if do_pdf else '')
            botao.setAccessibleName(f'{K.rotulo(nome)}: {texto}' if texto else '')
            botao.setEnabled(do_pdf)
        self.irma = K.irma(dados, self.registros) if not self.a_mao else None
        self.bt_irma.setVisible(bool(self.irma))
        if self.irma:
            nomes = ', '.join(K.rotulo(c).lower() for c in self.irma[1])
            self.bt_irma.setText(tr('Copy from {key}: {fields}').format(key=self.irma[0], fields=nomes))
            self.bt_irma.setToolTip('\n'.join(f'{K.rotulo(c)}: {v}' for c, v in self.irma[1].items()))
        citada = self.item['chave'] in self.citadas
        self.nota_chave.setText(tr('{key} is already cited in your text. If you change it here, change it there too.').format(key=self.item['chave']) if citada else
                                tr('The citations you have already copied use this key.'))
        self.nota_chave.setStyleSheet(f'color:{C.AVISO}' if citada and chave != self.item['chave'] else '')
        self.erros, faltam, avisos = K.conferir(dados, tipo, chave if self.no_bib else None, self.usadas | self.dialogo.outras_chaves(self))
        if self.a_mao:
            self.erros, faltam, avisos = [], [], [tr('You edited the text below: that text will be saved, and not the fields.')]
        elif faltam:
            avisos.insert(0, tr('Not found: {fields}. Look for it on the page beside and type it, or save as it is.').format(fields=', '.join(faltam)))
        self.aviso.setText('\n'.join([*self.erros, *avisos]))
        self.aviso.setVisible(bool(self.erros or avisos))
        cor, fundo = (C.AVISO, C.AVISO_FUNDO) if self.erros or faltam or self.a_mao else (C.SUAVE, 'transparent')
        self.aviso.setStyleSheet(f'background:{fundo}; color:{cor}; padding:6px 9px; border-radius:6px')
        self.bt_campos.setVisible(self.a_mao)
        if not self.a_mao:
            self.montando = True
            self.editor.setPlainText(K.montar(dados, tipo, chave))
            self.montando = False

    def editou_texto(self):
        if not self.montando and not self.a_mao:
            self.a_mao = True
            self.travar(True)

    def voltar_aos_campos(self):
        self.a_mao = False
        self.travar(False)

    def travar(self, sim):
        for w in (*self.campos.values(), self.tipo, self.chave, self.bt_chave, self.bt_mais):
            w.setEnabled(not sim)
        self.atualizar()

    def mudancas(self, chave=None):
        """What to keep in the application for the next times: only what differs from what is already known."""
        novas = {'chave_bib': chave} if chave else {}
        if self.a_mao:
            return novas
        dados = self.dados()
        if chave:                                       # everything that was confirmed
            atuais = {**self.obra, **N.ficha_da(self.obra)}
            novas.update({c: v for c, v in dados.items() if v != str(atuais.get(c) or '')})
        else:
            novas.update({c: v for c, v in dados.items() if v != self.inicial[c][0]})
            citavel = self.item['chave'] in self.citadas or self.item['existe'] or N.ficha_da(self.obra).get('chave_bib')
            if not citavel and {'autor', 'organizador', 'ano', 'titulo'} & novas.keys():
                novas['bibkey'] = self.nova_chave()     # the automatic key follows the corrected data
        if {'titulo', 'subtitulo'} & novas.keys():
            novas.update(titulo=dados['titulo'], subtitulo=dados['subtitulo'])
        if self.tipo.currentData() != self.tipo_inicial:
            novas['tipo'] = self.tipo.currentData()
        return novas


class Folha(QFrame):
    """The page of the PDF where the data usually are: title page and copyright page."""
    def __init__(self, janela):
        super().__init__()
        self.janela, self.obra, self.pagina, self.pedido = janela, None, 1, 0
        self.pixmap = QPixmap()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 0, 0, 0)
        linha = QHBoxLayout()
        self.bt_antes = C.botao('', lambda: self.mostrar(self.obra, self.pagina-1), linha, 'anterior', tr('Previous page'), plano=True)
        self.numero = C.rotulo('')
        self.numero.setAlignment(Qt.AlignCenter)
        linha.addWidget(self.numero, 1)
        self.bt_depois = C.botao('', lambda: self.mostrar(self.obra, self.pagina+1), linha, 'proxima', tr('Next page'), plano=True)
        lay.addLayout(linha)
        self.rolagem = QScrollArea()
        self.rolagem.setAlignment(Qt.AlignHCenter | Qt.AlignTop)
        self.rolagem.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.imagem = QLabel()
        self.imagem.setAlignment(Qt.AlignCenter)
        self.rolagem.setWidget(self.imagem)
        self.rolagem.setWidgetResizable(True)
        lay.addWidget(self.rolagem, 1)
        self.espera = QTimer(self)
        self.espera.setSingleShot(True)
        self.espera.setInterval(120)
        self.espera.timeout.connect(lambda: self.mostrar(self.obra, self.pagina))

    def mostrar(self, obra, pagina):
        if not obra:
            return
        total = obra.get('n_paginas') or 1
        self.obra, self.pagina = obra, max(1, min(total, pagina))
        self.numero.setText(tr('Page {n} of {total}').format(n=self.pagina, total=total))
        self.bt_antes.setEnabled(self.pagina > 1)
        self.bt_depois.setEnabled(self.pagina < total)
        self.pedido += 1
        pedido, arquivo, n = self.pedido, obra.get('arquivo'), self.pagina
        if not arquivo:
            self.imagem.setText(tr('This work has no PDF.'))
            return
        razao = self.devicePixelRatioF()
        largura = max(200, int((self.rolagem.viewport().width()-4)*razao))
        self.janela.executar(lambda _: self.janela.motor.imagem(arquivo, n, largura), lambda r: self.receber(pedido, razao, r),
                             lambda e: self.falhar(pedido, e))

    def receber(self, pedido, razao, resultado):
        if pedido != self.pedido:                        # another page was asked for, or the dialog was closed
            return
        larg, alt, passo, dados = resultado
        self.pixmap = QPixmap.fromImage(QImage(dados, larg, alt, passo, QImage.Format_RGB32))
        self.pixmap.setDevicePixelRatio(razao)
        self.imagem.setPixmap(self.pixmap)

    def falhar(self, pedido, erro):
        if pedido == self.pedido:
            self.imagem.setText(erro)

    def encerrar(self):
        self.espera.stop()                               # a resize just before closing must not draw the page again
        self.pedido, self.obra = -1, None

    def resizeEvent(self, evento):
        super().resizeEvent(evento)
        if self.obra:
            self.espera.start()


class DialogoBib(Dialogo):
    """Shows the data of each work and saves to the .bib file only after confirmation. With no_bib=False, the data stay only in the application."""
    def __init__(self, janela, itens, no_bib=True):
        super().__init__(janela, tr('Add to .bib') if no_bib else tr('Reference data'), 1180, 860 if no_bib else 640)
        self.resultado, self.fichas, self.no_bib = None, [], no_bib
        registros, n = janela.registros(), len(itens)
        self.lay.addWidget(C.rotulo(tr('Check and complete before saving. What was missing was looked up in the PDF itself; what is already in the file does not change.') if no_bib else
                                    tr('Check and complete. These data are used in the citations, in the search filters and in the .bib entry.'), quebra=True))
        if no_bib:
            self.lay.addWidget(C.RotuloCurto(S.short(Path(E.BIB).resolve()), 'suave'))
        linha = QHBoxLayout()
        self.bt_antes = C.botao('', lambda: self.ir(self.pilha.currentIndex()-1), linha, 'anterior', tr('Previous work'), plano=True)
        self.contagem = C.RotuloCurto('', 'titulo')
        linha.addWidget(self.contagem, 1)
        self.bt_depois = C.botao('', lambda: self.ir(self.pilha.currentIndex()+1), linha, 'proxima', tr('Next work'), plano=True)
        self.bt_antes.setVisible(n > 1)
        self.bt_depois.setVisible(n > 1)
        self.lay.addLayout(linha)
        divisor = QSplitter(Qt.Horizontal)
        self.pilha, self.folha = QStackedWidget(), Folha(janela)
        divisor.addWidget(self.pilha)
        divisor.addWidget(self.folha)
        divisor.setChildrenCollapsible(False)
        divisor.setSizes([680, 470])
        self.lay.addWidget(divisor, 1)
        conhecidos = K.conhecidos(janela.obras, registros)
        try:
            citadas = Manuscrito(E.PASTA).chaves() if E.ha_manuscrito() else set()
        except (OSError, ValueError):                     # without a manuscript, there is only no warning about the key
            citadas = set()
        for item in itens:
            ficha = Ficha(self, item, conhecidos, registros, citadas)
            self.fichas.append(ficha)
            rolagem = QScrollArea()
            rolagem.setWidgetResizable(True)
            rolagem.setFrameShape(QScrollArea.NoFrame)
            rolagem.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            rolagem.setWidget(ficha)
            rolagem.setMinimumWidth(ficha.minimumSizeHint().width()+rolagem.verticalScrollBar().sizeHint().width())     # in a small screen, nothing is cut
            self.pilha.addWidget(rolagem)
        guardado = tr('What you complete is kept in the application; Zotero and the PDF are not changed.')
        self.lay.addWidget(C.rotulo(guardado+' '+tr('A copy of the .bib file is kept before saving.') if no_bib else guardado, 'suave', True))
        self.rodape(trn('Save to .bib', 'Save the {n} works to .bib', n) if no_bib else tr('Save'), self.gravar)
        self.finished.connect(self.fechar_folha)
        self.ir(0)

    def fechar_folha(self, *_):
        self.folha.encerrar()

    @property
    def editores(self):
        return [f.editor for f in self.fichas]

    def outras_chaves(self, ficha):
        return {f.chave.text().strip() for f in self.fichas if f is not ficha}

    def ir(self, i):
        self.pilha.setCurrentIndex(i)
        ficha, n = self.fichas[i], len(self.fichas)
        self.contagem.definir((tr('{n} of {total}: ').format(n=i+1, total=n) if n > 1 else '')+(ficha.obra.get('titulo') or ''))
        self.bt_antes.setEnabled(i > 0)
        self.bt_depois.setEnabled(i < n-1)
        paginas = [o for _, o in ficha.inicial.values() if isinstance(o, int)]
        self.folha.mostrar(ficha.obra, max(set(paginas), key=paginas.count) if paginas else 1)

    def gravar(self):
        for i, ficha in enumerate(self.fichas):
            ficha.atualizar()
            if ficha.erros:
                self.ir(i)
                raise ValueError(' '.join(ficha.erros))
        if not self.no_bib:
            self.guardar([None]*len(self.fichas))
            self.accept()
            return
        self.resultado = E.adicionar_ao_bib([e.toPlainText() for e in self.editores])
        # The .bib file is already saved: a problem while keeping the data is shown, but cannot hold the window open.
        self.janela.proteger(lambda: self.guardar(self.resultado['chaves']))
        self.accept()

    def guardar(self, chaves):
        for ficha, chave in zip(self.fichas, chaves):
            mudancas = ficha.mudancas(chave)
            if mudancas:
                self.janela.obra_completada(ficha.obra, N.guardar_ficha(ficha.obra, mudancas, self.janela.banco))
