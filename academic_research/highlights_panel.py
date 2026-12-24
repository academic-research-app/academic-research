"""The Highlights tab: everything marked while reading, with its colour and note, to search, use in the text and find again in the PDF."""
from collections import Counter

from PySide6.QtCore import QStringListModel, Qt, QTimer
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QCompleter, QFrame, QHBoxLayout, QInputDialog, QLineEdit, QMenu, QPlainTextEdit, QSplitter, QStackedWidget,
    QVBoxLayout, QWidget)

from . import core as N
from . import dialogs as D
from . import highlights as H
from . import widgets as C
from .i18n import tr, trn
from .widgets import botao, rotulo


SEM_TEMA = '\0'                                         # no theme can have this name


class CompletaTemas(QCompleter):
    """Completes only the theme being written, after the last comma."""
    def __init__(self, campo):
        super().__init__(QStringListModel(campo), campo)
        self.campo = campo
        self.setCaseSensitivity(Qt.CaseInsensitive)

    def splitPath(self, texto):
        return [texto.rpartition(',')[2].strip()]

    def pathFromIndex(self, indice):
        antes = self.campo.text().rpartition(',')[0]
        return (antes+', ' if antes else '')+str(indice.data())


class PainelGrifos(QWidget):
    def __init__(self, janela):
        super().__init__()
        self.janela, self.leitor = janela, janela.leitor
        self.todos, self.editando, self.com_temas, self.marca = [], None, None, None
        fora = QVBoxLayout(self)
        fora.setContentsMargins(0, 10, 4, 4)
        self.centro = QStackedWidget()
        fora.addWidget(self.centro)
        self.centro.addWidget(self._vazio())
        cheio = QWidget()
        lay = QVBoxLayout(cheio)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        linha = QHBoxLayout()
        linha.setSpacing(4)
        self.bt_todas = botao(tr('All works'), lambda: self.escolher_alcance(False), linha, dica=tr('Highlights of the whole library'))
        self.bt_nesta = botao(tr('This work'), lambda: self.escolher_alcance(True), linha, dica=tr('Only those of the document open on the right'))
        grupo = QButtonGroup(self)
        for b in (self.bt_todas, self.bt_nesta):
            b.setCheckable(True)
            grupo.addButton(b)
        self.so_nesta = janela.config.value('grifos_so_nesta', False, type=bool)
        linha.addStretch(1)
        self.ordem = QComboBox()
        for texto, valor in ((tr('Page order'), 'pagina'), (tr('Newest first'), 'novos'), (tr('By colour'), 'cor')):
            self.ordem.addItem(texto, valor)
        self.ordem.setAccessibleName(tr('Order of the highlights'))
        self.ordem.currentIndexChanged.connect(lambda _: self.aplicar())
        linha.addWidget(self.ordem)
        botao(tr('Export…'), self.exportar, linha, dica=tr('Quotations, citations, bibliography or Markdown for the highlights of the list'))
        lay.addLayout(linha)
        self.campo = QLineEdit()
        self.campo.setPlaceholderText(tr('Search in the highlights, notes and themes'))
        self.campo.setClearButtonEnabled(True)
        self.campo.setAccessibleName(tr('Search in the highlights, notes and themes'))
        self.espera_busca = self._pausa(180, self.aplicar)
        self.campo.textChanged.connect(lambda _: self.espera_busca.start())
        lay.addWidget(self.campo)
        linha = QHBoxLayout()
        linha.setSpacing(1)
        self.cores = {cor: C.PontoCor(cor, lambda _: self.aplicar()) for cor in H.CORES}
        for ponto in self.cores.values():
            linha.addWidget(ponto)
        linha.addSpacing(8)
        self.resumo = C.RotuloCurto('', 'suave')
        linha.addWidget(self.resumo, 1)
        lay.addLayout(linha)
        linha = QHBoxLayout()
        self.tema = C.Escolha(tr('Theme'))
        self.tema.currentIndexChanged.connect(lambda _: self.aplicar())
        linha.addWidget(self.tema, 1)
        self.so_novos = QCheckBox(tr('Not in my text yet'))
        self.so_novos.setToolTip(tr('Hides the highlights already quoted in your manuscript'))
        self.so_novos.toggled.connect(lambda _: self.aplicar())
        linha.addWidget(self.so_novos)
        lay.addLayout(linha)
        divisor = QSplitter(Qt.Vertical)
        divisor.setChildrenCollapsible(False)
        self.lista = C.ListaPassagens()
        self.lista.setAccessibleName(tr('Highlights'))
        self.lista.currentItemChanged.connect(lambda item, _: self.selecionar(item))
        # A click on the current card also goes back to its page.
        self.lista.itemClicked.connect(lambda item: self.leitor.grifo_atual != item.data(Qt.UserRole)['grifo'] and self.selecionar(item))
        self.lista.itemActivated.connect(lambda _: self.leitor.setFocus())
        self.lista.setContextMenuPolicy(Qt.CustomContextMenu)
        self.lista.customContextMenuRequested.connect(self.menu)
        divisor.addWidget(self.lista)
        self.detalhe = QFrame()
        self.detalhe.setObjectName('cartao')
        d = QVBoxLayout(self.detalhe)
        d.setContentsMargins(12, 8, 12, 10)
        linha = QHBoxLayout()
        self.paleta = C.Paleta(self.colorir)
        linha.addLayout(self.paleta)
        linha.addStretch(1)
        self.aviso_zotero = rotulo(tr('From Zotero: change it there'), 'suave')
        linha.addWidget(self.aviso_zotero)
        d.addLayout(linha)
        self.temas = QLineEdit()
        self.temas.setPlaceholderText(tr('Themes, separated by commas'))
        self.temas.setAccessibleName(tr('Themes'))
        self.completa = CompletaTemas(self.temas)
        self.temas.setCompleter(self.completa)
        self.temas.editingFinished.connect(self.gravar_temas)
        d.addWidget(self.temas)
        self.nota = QPlainTextEdit()
        self.nota.setMinimumHeight(44)
        self.nota.setPlaceholderText(tr('Your note about this passage…'))
        self.nota.setAccessibleName(tr('Note'))
        self.espera_nota = self._pausa(500, self.gravar_nota)
        self.nota.textChanged.connect(lambda: self.editando is not None and self.espera_nota.start())
        d.addWidget(self.nota, 1)
        d.addStretch(0)                       # keeps the colors at the top when there is no note to show
        divisor.addWidget(self.detalhe)
        divisor.setStretchFactor(0, 4)
        divisor.setStretchFactor(1, 1)
        divisor.setSizes([430, 160])
        lay.addWidget(divisor, 1)
        acoes = QHBoxLayout()
        self.bt_copiar = janela.botao_copiar(acoes, self.copiar)
        self.bt_cesta = botao(tr('+ Basket'), self.levar_para_cesta, acoes, dica=tr('Keep it in the basket (Ctrl+D)'))
        acoes.addStretch(1)
        self.bt_remover = botao(tr('Remove'), self.remover, acoes, 'lixo', tr('Remove the highlight (you can undo)'), plano=True)
        lay.addLayout(acoes)
        self.centro.addWidget(cheio)

    def _vazio(self):
        vazio = QWidget()
        v = QVBoxLayout(vazio)
        v.setContentsMargins(10, 26, 10, 10)
        v.addWidget(rotulo(tr('No highlights yet'), 'titulo'))
        v.addWidget(rotulo(tr('Select a sentence in the reader and choose a colour. It stays marked on the page and is kept here, with its page and your '
                              'note, to be searched and cited. The PDF is not changed.\n\nHighlights made in Zotero also appear here.'), 'suave', True))
        v.addStretch(1)
        return vazio

    def _pausa(self, tempo, acao):
        espera = QTimer(self)
        espera.setSingleShot(True)
        espera.setInterval(tempo)
        espera.timeout.connect(acao)
        return espera

    # ---------- list ----------
    def carregar(self, selecionar=None):
        """Reads the highlights again and updates the list and the page."""
        self.gravar_nota()
        self.todos, self.marca = H.listar(self.janela.banco), H.marca_do_zotero(self.janela.banco)
        for p in self.todos:
            p['usado'] = self.janela.no_texto(p['trecho'])
        self.pintar()
        self.aplicar(selecionar)

    def marcar_usados(self):
        """The manuscript was read again: some highlights may be in it now, or no longer."""
        mudaram = False
        for p in self.todos:
            usado = self.janela.no_texto(p['trecho'])
            mudaram, p['usado'] = mudaram or usado != p.get('usado'), usado
        if mudaram:
            self.aplicar()

    def conhecidos(self):
        """The themes in use, with the number of highlights, in alphabetical order."""
        return sorted(Counter(t for p in self.todos for t in H.temas_de(p)).items(), key=lambda x: N.normalizar(x[0]))

    def mostrar_temas(self):
        temas, sem = self.conhecidos(), sum(not H.temas_de(p) for p in self.todos)
        self.tema.preencher([(tr('All themes'), '', True)]+[(f'{t} ({n})', t, True) for t, n in temas]
                            + ([(tr('Without a theme')+f' ({sem})', SEM_TEMA, True)] if temas and sem else []))
        self.tema.setEnabled(bool(temas))
        self.completa.model().setStringList([t for t, _ in temas])
        self.so_novos.setVisible(any(p.get('usado') for p in self.todos) or self.so_novos.isChecked())

    def limpar_filtros(self):
        """What has just been marked, or asked for, must be in view."""
        for w in (self.campo, self.tema, self.so_novos, *self.cores.values()):
            w.blockSignals(True)
        self.campo.clear()
        self.tema.setCurrentIndex(0)
        self.so_novos.setChecked(False)
        for ponto in self.cores.values():
            ponto.setChecked(False)
        for w in (self.campo, self.tema, self.so_novos, *self.cores.values()):
            w.blockSignals(False)

    def conferir_novos(self):
        """After looking at Zotero: rebuilds the list only if something came in, changed or left."""
        marca = H.marca_do_zotero(self.janela.banco)
        if marca != self.marca:
            self.carregar()

    def pintar(self):
        obra = self.leitor.obra
        self.leitor.definir_grifos([p for p in self.todos if obra and p['obra']['id'] == obra['id']])

    def mudou_obra(self):
        """Another document was opened in the reader."""
        self.janela.painel.grifo.hide()
        self.pintar()
        if self.so_nesta or self.bt_nesta.isEnabled() != bool(self.leitor.obra):
            self.aplicar()

    def escolher_alcance(self, so_nesta):
        self.so_nesta = so_nesta
        self.janela.config.setValue('grifos_so_nesta', so_nesta)
        self.aplicar()

    def achar(self, ident):
        return next((p for p in self.todos if p['grifo'] == ident), None)

    def aplicar(self, selecionar=None):
        """Applies the scope, the search, the colours and the order to the list."""
        self.gravar_nota()
        self.espera_busca.stop()
        self.centro.setCurrentIndex(1 if self.todos else 0)
        self.mostrar_temas()
        obra = self.leitor.obra
        so_nesta = self.so_nesta and bool(obra)
        self.bt_nesta.setEnabled(bool(obra))
        (self.bt_nesta if so_nesta else self.bt_todas).setChecked(True)
        achados = H.filtrar(self.todos, self.campo.text(), obra_id=obra['id'] if so_nesta else None)
        tema, so_novos = self.tema.currentData(), self.so_novos.isChecked()
        achados = [p for p in achados if not (so_novos and p.get('usado')) and (not tema or (tema in H.temas_de(p) if tema != SEM_TEMA else not H.temas_de(p)))]
        quantos = Counter(H.cor_proxima(p['cor']) for p in achados)
        for cor, ponto in self.cores.items():             # only the colours in use are offered
            ponto.setVisible(bool(quantos[cor]) or ponto.isChecked())
            ponto.setToolTip(tr('Only {color} ({n})').format(color=H.CORES[cor].lower(), n=quantos[cor]))
        cores = {cor for cor, ponto in self.cores.items() if ponto.isChecked()}
        lista = [p for p in achados if not cores or H.cor_proxima(p['cor']) in cores]
        ordem = self.ordem.currentData()
        if ordem == 'novos':
            lista.sort(key=lambda p: (p['criado'], p['grifo']), reverse=True)
        elif ordem == 'cor':
            lista.sort(key=lambda p: list(H.CORES).index(H.cor_proxima(p['cor'])))
        atual = selecionar or (self.lista.passagem() or {}).get('grifo')
        self.lista.preencher(lista)
        linha = next((i for i, p in enumerate(self.lista.passagens()) if p['grifo'] == atual), None)
        if linha is not None:
            self.lista.blockSignals(True)                 # rebuilding the list must not move the page
            self.lista.setCurrentRow(linha)
            self.lista.blockSignals(False)
            self.lista.remedir()
        obras = len({p['obra']['id'] for p in lista})
        texto = trn('{n} highlight', '{n} highlights', len(lista))
        if not lista:
            texto = tr('No highlight in this work yet.') if so_nesta and not self.campo.text().strip() and not cores and not tema and not so_novos else tr('No highlight found.')
        elif not so_nesta:
            texto += ' · '+trn('{n} work', '{n} works', obras)
        self.resumo.definir(texto)
        self.mostrar_detalhes()

    def selecionar(self, item):
        self.gravar_nota()
        self.mostrar_detalhes()
        if item:
            self.abrir(item.data(Qt.UserRole))

    def abrir(self, p):
        """Shows the highlight on its page."""
        self.janela.passagem = p
        obra = self.leitor.obra
        if obra and obra['id'] == p['obra']['id'] and self.leitor.total_paginas:
            self.leitor.ir_para(p['pdf_pag'], H.topo(p))
        else:
            self.janela.abrir_no_leitor(p['obra'], p['pdf_pag'], fracao=H.topo(p))
        self.leitor.marcar_grifo(p['grifo'])

    # ---------- details ----------
    def mostrar_detalhes(self):
        p = self.lista.passagem()
        self.editando = None
        self.detalhe.setVisible(bool(p))
        self.temas.setText(', '.join(p['temas']) if p else '')
        self.temas.setToolTip(tr('Tags in Zotero: {tags}').format(tags=', '.join(p['etiquetas'])) if p and p['etiquetas'] else
                              tr('To bring together highlights of different works. Example: method, memory'))
        self.nota.setPlainText(p['anotacao'] if p else '')
        self.nota.setReadOnly(bool(p and p['zotero']))
        self.nota.setVisible(not (p and p['zotero'] and not p['anotacao']))
        self.paleta.usar(p['cor'] if p else None)
        self.paleta.habilitar(bool(p) and not p['zotero'])
        self.aviso_zotero.setVisible(bool(p and p['zotero']))
        for b in (self.bt_copiar, self.bt_cesta):
            b.setEnabled(bool(p))
        self.bt_remover.setEnabled(bool(p) and not p['zotero'])
        self.editando = p['grifo'] if p and not p['zotero'] else None
        self.com_temas = p['grifo'] if p else None

    def gravar_temas(self):
        p = self.com_temas is not None and self.achar(self.com_temas)
        if p:
            temas = H.temas_digitados(self.temas.text(), [t for t, _ in self.conhecidos()])
            if temas != p['temas']:
                self.definir_temas([(p, temas)])

    def definir_temas(self, novos):
        """novos: [(highlight, its themes)]. The list stays as it is, so that the card does not run away while it is being filled in."""
        for p, temas in novos:
            self.janela.proteger(lambda p=p, temas=temas: H.definir_temas(p['grifo'], temas, self.janela.banco))
            self._atualizar_cartao(p, temas=temas, etiquetas=[t for t in p['etiquetas'] if t.casefold() not in {x.casefold() for x in temas}])
            if p['grifo'] == self.com_temas:           # or the old text of the field would be saved again on leaving it
                self.temas.setText(', '.join(temas))
        self.mostrar_temas()

    def tema_da_lista(self):
        """The same theme for everything in the list: search first, then give the theme to what was found."""
        self.gravar_nota()
        itens = self.lista.passagens()
        texto, sim = QInputDialog.getItem(self, tr('Theme for the whole list'), trn('Theme for the {n} highlight of the list:', 'Theme for the {n} highlights of the list:', len(itens)),
                                          [t for t, _ in self.conhecidos()], -1, True)
        temas = H.temas_digitados(texto, [t for t, _ in self.conhecidos()]) if sim else []
        antes = [(self.achar(p['grifo']), list(p['temas'])) for p in itens]
        novos = [(p, velhos+[t for t in temas if t.casefold() not in {x.casefold() for x in H.temas_de(p)}]) for p, velhos in antes]
        novos = [(p, t) for (p, t), (_, velhos) in zip(novos, antes) if t != velhos]
        if novos:
            self.definir_temas(novos)
            self.mostrar_detalhes()

            def desfazer():
                mudados = {p['grifo'] for p, _ in novos}
                self.definir_temas([(self.achar(p['grifo']), t) for p, t in antes if p['grifo'] in mudados and self.achar(p['grifo'])])
                self.aplicar()
            self.janela.recado.mostrar(trn('Theme given to {n} highlight.', 'Theme given to {n} highlights.', len(novos)), tr('Undo'), desfazer)

    def alternar_tema(self, tema, sim):
        p = self.achar((self.lista.passagem() or {}).get('grifo'))
        if p:
            self.definir_temas([(p, [t for t in p['temas'] if t != tema]+([tema] if sim else []))])
            self.mostrar_detalhes()

    def gravar_nota(self):
        self.gravar_temas()
        self.espera_nota.stop()
        p = self.editando is not None and self.achar(self.editando)
        texto = self.nota.toPlainText().strip()
        if not p or texto == p['anotacao']:
            return
        self.janela.proteger(lambda: H.editar(p['grifo'], 'anotacao', texto, self.janela.banco))
        self._atualizar_cartao(p, anotacao=texto)

    def _atualizar_cartao(self, p, **mudou):
        for x in [p]+[x for x in self.lista.passagens() if x['grifo'] == p['grifo']]:
            x.update(mudou)
            x.pop('procura', None)
        self.pintar()
        self.lista.scheduleDelayedItemsLayout()
        self.lista.viewport().update()

    def colorir(self, cor, ident=None):
        p = self.achar(ident) if ident else self.lista.passagem()
        if not p or p['zotero'] or self.janela.recusar_durante_atualizacao():
            return
        self.janela.proteger(lambda: H.editar(p['grifo'], 'cor', cor, self.janela.banco))
        self.janela.config.setValue('cor_grifo', cor)
        self.carregar()
        self.leitor.marcar_grifo(p['grifo'])

    # ---------- making and removing ----------
    def grifar(self, cor=None):
        """Marks the selected text. Without a colour, repeats the last one."""
        if self.janela.recusar_durante_atualizacao():
            return
        if not self.leitor.tem_selecao():
            self.janela.recado.mostrar(tr('Select some text first.'))
            return
        cor = cor or self.janela.config.value('cor_grifo') or H.PADRAO
        self.janela.config.setValue('cor_grifo', cor)

        def gravar():
            ident = H.guardar(self.janela.passagem_do_leitor(), self.leitor.caixas_selecionadas(), cor, self.janela.banco)
            self.leitor.limpar_selecao()
            self.janela.painel.selecao.paleta.usar(cor)
            if self.campo.text() or self.tema.currentData() or self.so_novos.isChecked() or any(x.isChecked() for x in self.cores.values()):
                self.gravar_nota()
                self.limpar_filtros()
            self.carregar(ident)
            self.leitor.marcar_grifo(ident)
            if self.janela.abas.currentWidget() is not self or not self.janela.abas.isVisible():
                self.janela.recado.mostrar(tr('Highlighted.'), tr('See highlights'), self.mostrar, 4000)
        self.janela.proteger(gravar)

    def mostrar(self):
        self.janela.abas.show()
        self.janela.abas.setCurrentWidget(self)

    def remover(self, ident=None):
        p = self.achar(ident) if ident else self.lista.passagem()
        if not p or p['zotero'] or self.janela.recusar_durante_atualizacao():
            return
        self.gravar_nota()

        def agir():
            ids = [x['grifo'] for x in self.lista.passagens()]
            restantes = [i for i in ids if i != p['grifo']]
            vizinho = restantes[min(ids.index(p['grifo']), len(restantes)-1)] if p['grifo'] in ids and restantes else None
            linhas = H.remover(p['grifo'], self.janela.banco)
            self.editando = self.com_temas = None
            self.carregar(vizinho)

            def desfazer():
                H.devolver(linhas, self.janela.banco)
                self.carregar(p['grifo'])
            self.janela.recado.mostrar(tr('Highlight removed.'), tr('Undo'), lambda: self.janela.proteger(desfazer))
        self.janela.proteger(agir)

    # ---------- click on the page ----------
    def clicou(self, ident):
        barra, p = self.janela.painel.grifo, self.achar(ident) if ident is not None else None
        self.leitor.marcar_grifo(p and p['grifo'])
        if not p:
            barra.hide()
            return
        for i, x in enumerate(self.lista.passagens()):
            if x['grifo'] == ident and i != self.lista.currentRow():
                self.gravar_nota()
                self.lista.blockSignals(True)             # the page is already in view
                self.lista.setCurrentRow(i)
                self.lista.blockSignals(False)
                self.lista.remedir()
                self.mostrar_detalhes()
        barra.aparecer(p)

    def acao_da_barra(self, qual):
        barra = self.janela.painel.grifo
        p = self.achar(barra.ident)
        barra.hide()
        if not p:
            return
        if qual == 'curta':
            self.copiar('curta', p)
        elif qual == 'cesta':
            self.janela.guardar(p)
        elif qual == 'remover':
            self.remover(p['grifo'])
        else:
            self.mostrar()
            if not any(x['grifo'] == p['grifo'] for x in self.lista.passagens()):
                self.gravar_nota()
                self.limpar_filtros()
            self.aplicar(p['grifo'])
            self.nota.setFocus()

    # ---------- using ----------
    def copiar(self, formato, p=None):
        self.gravar_nota()
        p = p or self.lista.passagem()
        j = self.janela
        if p:
            j.proteger(lambda: j.copiar_texto(j.preparar_texto_copia(p['trecho'], p['obra']), formato, p))
        else:
            j.recado.mostrar(tr('Choose a highlight first.'))

    def levar_para_cesta(self):
        self.gravar_nota()
        self.janela.guardar(self.lista.passagem())

    def exportar(self):
        self.gravar_nota()
        itens = self.lista.passagens()
        if itens:
            self.janela.proteger(lambda: D.DialogoExportar(self.janela, itens, tr('Export the highlights'), tr('Highlights')).exec())

    def menu(self, ponto):
        item = self.lista.itemAt(ponto)
        if not item:
            return
        self.lista.setCurrentItem(item)
        p, j = item.data(Qt.UserRole), self.janela
        menu = QMenu(self)
        j.acoes_copia_texto(menu, self.copiar)
        menu.addAction(tr('Copy only the citation'), lambda: j.proteger(lambda: j.copiar_metadados(p, 'tex')))
        menu.addSeparator()
        menu.addAction(tr('Add to basket'), self.levar_para_cesta)
        menu.addAction(tr('Remove'), self.remover).setEnabled(not p['zotero'])
        menu.addSeparator()
        sub = menu.addMenu(tr('Themes'))
        for tema, _ in self.conhecidos():
            a = sub.addAction(tema.replace('&', '&&'))
            a.setCheckable(True)
            a.setChecked(tema in H.temas_de(p))
            a.setEnabled(tema not in p['etiquetas'])
            a.triggered.connect(lambda sim, t=tema: self.alternar_tema(t, sim))
        sub.addAction(tr('New theme…'), self.temas.setFocus)
        n = len(self.lista.passagens())
        if n > 1:
            menu.addAction(trn('Theme for the {n} highlight of the list…', 'Theme for the {n} highlights of the list…', n), self.tema_da_lista)
        menu.exec(self.lista.viewport().mapToGlobal(ponto))
        menu.deleteLater()
