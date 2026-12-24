"""Continuous PDF reader: scrolling between pages, zoom, exact selection and search highlight.

Only the visible pages (and their neighbours) are drawn. The queue is rebuilt at each scroll, so that
pages that have left the screen do not delay the ones that matter (an idea seen in TeXstudio).
"""
import bisect
import os
import time
from collections import OrderedDict

from PySide6.QtCore import QObject, QPoint, QPointF, QRectF, QRunnable, QThreadPool, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QImage, QKeySequence, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QAbstractScrollArea, QApplication, QFrame

from . import words as P
from . import pdf_text as PDF
from .i18n import tr

MARGEM, ESPACO = 14, 14
CONFORTAVEL = 1000
ZOOMS = (.5, .67, .8, .9, 1., 1.1, 1.25, 1.5, 1.75, 2., 2.5, 3.)
MEMORIA_IMAGENS = 220*1024*1024
FORMATOS_TECLA = {Qt.ControlModifier: 'tex',
                  Qt.ControlModifier | Qt.ShiftModifier: 'curta',
                  Qt.ControlModifier | Qt.AltModifier: 'bloco',
                  Qt.ControlModifier | Qt.ShiftModifier | Qt.AltModifier: 'simples'}


class _Sinais(QObject):
    pronto = Signal(object, object, object)     # marker, result, error


class _Pedido(QRunnable):
    def __init__(self, marca, funcao, sinais):
        super().__init__()
        self.marca, self.funcao, self.sinais = marca, funcao, sinais

    def run(self):
        try:
            resultado, erro = self.funcao(), None
        except Exception as e:
            resultado, erro = None, str(e)
        try:
            self.sinais.pronto.emit(self.marca, resultado, erro)
        except RuntimeError:
            pass                                # the window closed while the page was being drawn


class Leitor(QAbstractScrollArea):
    pagina_mudou = Signal(int)
    zoom_mudou = Signal()
    selecao_mudou = Signal()
    selecao_pronta = Signal()                   # the user released the mouse with text selected
    pedido_copia = Signal(str)
    pedido_menu = Signal(QPoint)
    grifo_clicado = Signal(object)              # number of the highlight, or None when clicking elsewhere
    abriu = Signal()
    falhou = Signal(str)

    def __init__(self, motor, pai=None):
        super().__init__(pai)
        self.motor = motor
        self.trabalho = QThreadPool(self)
        self.trabalho.setMaxThreadCount(motor.quantos)
        self.sinais = _Sinais(self)
        self.sinais.pronto.connect(self._receber)
        self.versao = 0                         # changes with each document
        self.em_curso = set()
        self.obra = None
        self.arquivo = self.identidade = None
        self.tamanhos, self.topos = [], [0]
        self.imagens = OrderedDict()            # page -> (requested width, QPixmap)
        self.falhas = {}
        self.reconhecida = lambda obra, p: None   # text read from the image of a scanned page
        self.textos, self.marcas, self.marcas_trecho = {}, {}, {}
        self.alvos, self.trecho = set(), ()
        self.grifos, self.grifo_atual = {}, None                # page -> [(number, colour, kind, has a note, boxes)]
        self.destino = None                     # (page, fraction of the top or None, already placed)
        self.modo_zoom, self.zoom, self.borda_texto = 'largura', 1., 0.
        self.ancora = self.foco = None          # (page, position in the text)
        self.arrastando = False
        self.ultimo_duplo, self.pos_duplo = 0, QPoint()
        self.pos_mouse = QPoint()
        self._pagina = 1
        self.mensagem = tr('Search for something or open a work from your library.')
        self.setFrameShape(QFrame.NoFrame)
        self.viewport().setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.verticalScrollBar().setSingleStep(36)
        self.horizontalScrollBar().setSingleStep(36)
        self.rolagem = QTimer(self)
        self.rolagem.setInterval(30)
        self.rolagem.timeout.connect(self._rolar_arrasto)
        self.setAccessibleName(tr('PDF reader'))

    # ---------- document ----------
    def abrir(self, obra, pagina=1, alvos=(), trecho=(), fracao=None):
        """Opens (or reuses) the work and shows the page; with a passage, or a fraction of the page, scrolls to it."""
        self.alvos, self.trecho = set(alvos), tuple(trecho)
        self.marcas, self.marcas_trecho = {}, {}
        self.obra = obra
        self.limpar_selecao()
        self.destino = [max(1, pagina), fracao, bool(alvos or trecho)]
        # The same path is not enough: the PDF may have been replaced in Zotero.
        identidade = identidade_do_arquivo(obra.get('arquivo'))
        if self.identidade == identidade and self.tamanhos:
            self._posicionar_destino()
            self.viewport().update()
            self._despachar()
            self.abriu.emit()
            return
        self.fechar_documento()
        self.obra = obra
        self.arquivo = obra.get('arquivo')
        self.identidade = identidade
        self._pagina = max(1, pagina)            # already valid while the work opens
        self.destino = [max(1, pagina), fracao, bool(alvos or trecho)]
        self.mensagem = tr('Opening the document…')
        self.viewport().update()
        arq = self.arquivo or ''
        self._lancar(('abrir', 0), lambda: self.motor.abrir(arq))

    def recarregar(self):
        obra, pagina, alvos, trecho = self.obra, self._pagina, self.alvos, self.trecho
        if obra:
            self.fechar_documento()
            self.abrir(obra, pagina, alvos, trecho)

    def fechar_documento(self):
        self.versao += 1
        self.em_curso.clear()
        self.arquivo = self.obra = self.identidade = None
        self.tamanhos, self.topos = [], [0]
        self.imagens.clear()
        self.falhas = {}
        self.textos, self.marcas, self.marcas_trecho = {}, {}, {}
        self.grifos, self.grifo_atual = {}, None
        self.destino = None
        self.limpar_selecao()
        self.mensagem = tr('Search for something or open a work from your library.')
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._medir()

    def _idioma(self):
        return (self.obra or {}).get('idioma')

    def ocupado(self):
        return bool(self.em_curso)

    def _lancar(self, tarefa, funcao):
        self.em_curso.add(tarefa)
        self.trabalho.start(_Pedido((self.versao, tarefa), funcao, self.sinais))

    def _receber(self, marca, resultado, erro):
        versao, tarefa = marca
        if versao != self.versao:
            return
        self.em_curso.discard(tarefa)
        tipo, p = tarefa
        if erro:
            if tipo == 'abrir':
                self.arquivo = None
                self.mensagem = erro
                self.falhou.emit(erro)
            else:
                self.falhas[p] = erro
            self.viewport().update()
            self._despachar()
            return
        if tipo == 'abrir':
            self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOn)     # changes the useful width: before measuring
            self.tamanhos = resultado
            self._pagina = min(self._pagina, len(resultado))
            self.mensagem = ''
            if self.modo_zoom == 'texto':
                self._ajustar_ao_texto(min(self.destino[0], len(resultado)) if self.destino else 1)
            self._medir()
            self._posicionar_destino()
            self.abriu.emit()
        else:
            imagem, texto = resultado
            if texto is not None:
                self.textos[p] = texto
            if imagem:
                pedida, (larg, alt, passo, dados) = imagem
                q = QImage(dados, larg, alt, passo, QImage.Format_RGB32)
                pix = QPixmap.fromImage(q)       # copies the bytes to graphics memory
                pix.setDevicePixelRatio(self.devicePixelRatioF())
                self.imagens[p] = (pedida, pix)
                self.imagens.move_to_end(p)
                self._economizar()
            if self.destino and self.destino[2] and p == self.destino[0]:
                self._posicionar_destino()
        self.viewport().update()
        self._despachar()

    def _economizar(self):
        total = sum(x.width()*x.height()*4 for _, x in self.imagens.values())
        visiveis = set(self.paginas_visiveis())
        for p in list(self.imagens):
            if total <= MEMORIA_IMAGENS:
                break
            if p not in visiveis:
                pix = self.imagens.pop(p)[1]
                total -= pix.width()*pix.height()*4

    def texto_da_pagina(self, p):
        """Text already read or, for copying, an immediate reading (a few milliseconds)."""
        if p not in self.textos and self.arquivo and 1 <= p <= len(self.tamanhos):
            self.textos[p] = self._ler_texto(self.obra, self.arquivo, p)
        return self.textos.get(p) or PDF.TextoPagina()

    def _ler_texto(self, obra, arquivo, p):
        """The text of the PDF or, in a scanned page, the one recognized from the image."""
        texto = PDF.montar_texto(*self.motor.texto(arquivo, p))
        return self.reconhecida(obra, p) or texto if len(texto.texto.strip()) < 20 else texto

    # ---------- measures ----------
    @property
    def total_paginas(self):
        return len(self.tamanhos)

    @property
    def pagina(self):
        return self._pagina

    def _util(self):
        """Width that counts as 100%: that of the panel, limited to what is comfortable on a wide monitor."""
        return max(80, min(CONFORTAVEL, self.viewport().width()-2*MARGEM))

    def largura_pagina(self, p=None):
        util = self._util()
        if self.modo_zoom == 'pagina' and self.tamanhos:
            w, h = self.tamanhos[(p or self._pagina)-1]
            return max(40, int(min(util, (self.viewport().height()-2*ESPACO)*w/h)))
        return max(40, int(util*self.zoom))

    def _alturas(self):
        return [self.largura_pagina(i+1)*h/w for i, (w, h) in enumerate(self.tamanhos)]

    def _medir(self):
        self.topos = [ESPACO]
        for a in self._alturas():
            self.topos.append(self.topos[-1]+int(a)+ESPACO)
        vista = self.viewport().size()
        maior = max((self.largura_pagina(i+1) for i in range(len(self.tamanhos))), default=0)
        self.verticalScrollBar().setRange(0, max(0, self.topos[-1]-vista.height()) if self.tamanhos else 0)
        self.verticalScrollBar().setPageStep(max(50, vista.height()-50))
        self.horizontalScrollBar().setRange(0, max(0, maior+2*MARGEM-vista.width()))
        self.horizontalScrollBar().setPageStep(vista.width())
        if self.modo_zoom == 'texto' and self.tamanhos:
            self.horizontalScrollBar().setValue(int(self.borda_texto*self.largura_pagina()+MARGEM))

    def retangulo_pagina(self, p):
        """Position of the page in the visible area."""
        larg = self.largura_pagina(p)
        vista = self.viewport().width()
        x = (vista-larg)/2 if larg+2*MARGEM <= vista else MARGEM-self.horizontalScrollBar().value()
        y = self.topos[p-1]-self.verticalScrollBar().value()
        return QRectF(int(x), y, larg, self.topos[p]-self.topos[p-1]-ESPACO)

    def pagina_em(self, y):
        """Page at the height y of the whole document."""
        return max(1, min(len(self.tamanhos), bisect.bisect_right(self.topos, y)))

    def paginas_visiveis(self):
        if not self.tamanhos:
            return []
        y = self.verticalScrollBar().value()
        return list(range(self.pagina_em(y), self.pagina_em(y+self.viewport().height())+1))

    # ---------- position ----------
    def _posicionar_destino(self):
        if not self.destino or not self.tamanhos:
            return
        p, fracao, procurar = self.destino
        p = min(p, len(self.tamanhos))
        self.destino[0] = p
        if procurar and p in self.textos:
            palavras = self._indices_trecho(p) or self._indices_busca(p)
            if palavras:
                fracao = self.textos[p].palavras[palavras[0]].caixa[1]
            self.destino = None
        elif not procurar:
            self.destino = None
        barra = self.verticalScrollBar()
        y = self.topos[p-1]-ESPACO//2
        if fracao is not None:
            altura = self.topos[p]-self.topos[p-1]
            alvo = self.topos[p-1]+fracao*altura-self.viewport().height()*.28
            y = max(y, alvo)
        barra.setValue(int(y))
        self._pagina = p
        self.pagina_mudou.emit(p)

    def ir_para(self, p, fracao=None):
        if not self.tamanhos:
            return
        self.destino = [max(1, min(len(self.tamanhos), p)), fracao, False]
        self._posicionar_destino()

    def scrollContentsBy(self, dx, dy):
        self.viewport().update()
        if not self.tamanhos:
            return
        y = self.verticalScrollBar().value()
        atual = self.pagina_em(y+self.viewport().height()*.35)
        if y >= self.verticalScrollBar().maximum() > 0:
            atual = max(atual, self.pagina_em(y+self.viewport().height()*.6))
        if atual != self._pagina:
            self._pagina = atual
            self.pagina_mudou.emit(atual)
        self._despachar()

    def _guardar_ponto(self, y_vista):
        """Page and fraction under a height of the screen, to keep the place when the zoom changes."""
        if not self.tamanhos:
            return None
        y = self.verticalScrollBar().value()+y_vista
        p = self.pagina_em(y)
        return p, (y-self.topos[p-1])/max(1, self.topos[p]-self.topos[p-1]), y_vista

    def _voltar_ponto(self, ponto):
        if ponto:
            p, fracao, y_vista = ponto
            self.verticalScrollBar().setValue(int(self.topos[p-1]+fracao*(self.topos[p]-self.topos[p-1])-y_vista))

    def definir_zoom(self, valor, y_vista=None):
        """valor: 'largura' (width), 'pagina' (page) or a fraction of the panel width."""
        ponto = self._guardar_ponto(self.viewport().height()*.35 if y_vista is None else y_vista)
        if valor == 'pagina':
            self.modo_zoom, self.zoom = 'pagina', 1.
        elif valor == 'largura':
            self.modo_zoom, self.zoom = 'largura', 1.
        elif valor == 'texto':
            self.modo_zoom = 'texto'
            self._ajustar_ao_texto(self._pagina)
        else:
            self.modo_zoom, self.zoom = 'livre', max(ZOOMS[0], min(ZOOMS[-1], float(valor)))
        self._medir()
        if self.modo_zoom == 'pagina' and self.tamanhos:
            self.verticalScrollBar().setValue(self.topos[self._pagina-1]-ESPACO)
        else:
            self._voltar_ponto(ponto)
        self.zoom_mudou.emit()
        self.viewport().update()
        self._despachar()

    def _ajustar_ao_texto(self, pagina):
        """Zoom in which the text block takes the full width; the paper margins are left out."""
        self.zoom, self.borda_texto = 1., 0.
        if not self.tamanhos:
            return
        inicio = max(1, min(pagina, len(self.tamanhos)-3))
        # Even and odd pages have mirrored margins: the block that covers both is used.
        caixas = [w.caixa for p in range(inicio, min(inicio+4, len(self.tamanhos)+1)) for w in self.texto_da_pagina(p).palavras]
        if len(caixas) < 60:
            return
        esquerda = sorted(c[0] for c in caixas)[len(caixas)//50]
        direita = sorted(c[2] for c in caixas)[-len(caixas)//50]
        self.zoom = max(1., min(2., 1/(direita-esquerda+.05)))
        self.borda_texto = max(0., esquerda-.025) if self.zoom > 1 else 0.

    def zoom_atual(self):
        return self.largura_pagina()/self._util() if self.modo_zoom == 'pagina' else self.zoom

    def mudar_zoom(self, passos, y_vista=None):
        z = self.zoom_atual()
        if passos > 0:
            novo = next((x for x in ZOOMS if x > z+.01), ZOOMS[-1])
        else:
            novo = next((x for x in reversed(ZOOMS) if x < z-.01), ZOOMS[0])
        self.definir_zoom(novo, y_vista)

    def resizeEvent(self, evento):
        ponto = self._guardar_ponto(0)
        super().resizeEvent(evento)
        self._medir()
        self._voltar_ponto(ponto)
        if self.destino:
            self._posicionar_destino()
        self._despachar()

    # ---------- drawing ----------
    def _pedida(self, p):
        return int(self.largura_pagina(p)*self.devicePixelRatioF())

    def _despachar(self):
        """Asks first for what is on the screen; then one page before and two after."""
        if not self.tamanhos or not self.arquivo:
            return
        visiveis = self.paginas_visiveis()
        if self.destino and self.destino[0] not in visiveis:
            visiveis.insert(0, self.destino[0])
        fila = visiveis+[visiveis[-1]+1, visiveis[0]-1, visiveis[-1]+2]
        arq, obra = self.arquivo, self.obra
        for p in fila:
            if len(self.em_curso) >= self.motor.quantos:
                return
            if not 1 <= p <= len(self.tamanhos) or p in self.falhas or ('pagina', p) in self.em_curso:
                continue
            larg = self._pedida(p)
            quer_imagem = self.imagens.get(p, (0,))[0] != larg
            quer_texto = p not in self.textos
            if not quer_imagem and not quer_texto:
                continue

            def ler(p=p, larg=larg, quer_imagem=quer_imagem, quer_texto=quer_texto):
                texto = self._ler_texto(obra, arq, p) if quer_texto else None
                return ((larg, self.motor.imagem(arq, p, larg)) if quer_imagem else None), texto
            self._lancar(('pagina', p), ler)

    def _indices_busca(self, p):
        if p not in self.marcas and p in self.textos:
            self.marcas[p] = PDF.palavras_marcadas(self.textos[p], self.alvos, self._idioma())
        return self.marcas.get(p, [])

    def _indices_trecho(self, p):
        if p not in self.marcas_trecho and p in self.textos:
            self.marcas_trecho[p] = PDF.palavras_do_trecho(self.textos[p], self.trecho, idioma=self._idioma()) if self.trecho else []
        return self.marcas_trecho.get(p, [])

    def caixa_na_tela(self, folha, caixa):
        x0, y0, x1, y1 = caixa
        return QRectF(folha.left()+x0*folha.width(), folha.top()+y0*folha.height(),
                      (x1-x0)*folha.width(), (y1-y0)*folha.height())

    def faixa_selecionada(self, p):
        if self.ancora is None or self.ancora == self.foco:
            return 0, 0
        (pa, a), (pb, b) = sorted((self.ancora, self.foco))
        if not pa <= p <= pb:
            return 0, 0
        fim = len(self.textos[p].texto) if p in self.textos else 0
        return (a if p == pa else 0), (b if p == pb else fim)

    def _linhas_selecionadas(self, p):
        """One box for each selected line of the page, in fractions of its size."""
        inicio, fim = self.faixa_selecionada(p)
        por_linha = OrderedDict()
        for w in self.textos[p].palavras if inicio < fim else ():
            a, b = max(inicio, w.inicio), min(fim, w.fim)
            if a < b:
                x0, x1 = w.limites(a-w.inicio)[0], w.limites(b-w.inicio-1)[1]
                l = por_linha.setdefault(w.linha, [x0, w.caixa[1], x1, w.caixa[3]])
                l[0], l[1], l[2], l[3] = min(l[0], x0), min(l[1], w.caixa[1]), max(l[2], x1), max(l[3], w.caixa[3])
        return list(por_linha.values())

    def caixas_selecionadas(self):
        """{page: [box of each line]} of the selection, to keep as a highlight."""
        a, b = self.paginas_selecionadas() or (1, 0)
        paginas = {p: self._linhas_selecionadas(p) for p in range(a, b+1) if self.texto_da_pagina(p).palavras}
        return {p: caixas for p, caixas in paginas.items() if caixas}

    def _caminho_selecao(self, p, folha):
        caminho = QPainterPath()
        for l in self._linhas_selecionadas(p):  # continuous line, without gaps between words
            caminho.addRect(self.caixa_na_tela(folha, l))
        caminho.setFillRule(Qt.WindingFill)
        return caminho

    def paintEvent(self, evento):
        tinta = QPainter(self.viewport())
        tinta.fillRect(self.viewport().rect(), QColor('#dfe3e8'))
        if not self.tamanhos:
            tinta.setPen(QColor('#56616c'))
            tinta.drawText(self.viewport().rect().adjusted(30, 30, -30, -30),
                           Qt.AlignCenter | Qt.TextWordWrap, self.mensagem)
            return
        for p in self.paginas_visiveis():
            folha = self.retangulo_pagina(p)
            tinta.setPen(QPen(QColor('#c3cad2'), 1))
            tinta.setBrush(Qt.white)
            tinta.drawRect(folha.adjusted(-1, -1, 0, 0))
            guardada = self.imagens.get(p)
            if guardada:
                tinta.setRenderHint(QPainter.SmoothPixmapTransform, guardada[0] != self._pedida(p))
                tinta.drawPixmap(folha, guardada[1], QRectF(guardada[1].rect()))
            else:
                tinta.setPen(QColor('#7a8590'))
                tinta.drawText(folha, Qt.AlignCenter | Qt.TextWordWrap, self.falhas.get(p) or tr('Page {n}…').format(n=p))
            self._pintar_grifos(tinta, p, folha)
            if p not in self.textos:
                continue
            palavras = self.textos[p].palavras
            selecao = self._caminho_selecao(p, folha)
            tinta.save()
            # Multiplying keeps the black letters sharp under the colour, like a highlighter.
            tinta.setCompositionMode(QPainter.CompositionMode_Multiply)
            tinta.setPen(Qt.NoPen)
            fundo = QPainterPath()
            fundo.addRect(folha)
            tinta.setClipPath(fundo.subtracted(selecao))
            trecho = self._indices_trecho(p)
            if trecho:
                tinta.setBrush(QColor('#fff6d2'))
                linhas = {}
                for i in trecho:
                    c = palavras[i].caixa
                    l = linhas.setdefault(palavras[i].linha, list(c))
                    l[0], l[1], l[2], l[3] = min(l[0], c[0]), min(l[1], c[1]), max(l[2], c[2]), max(l[3], c[3])
                for l in linhas.values():
                    tinta.drawRect(self.caixa_na_tela(folha, l).adjusted(-2, 0, 2, 0))
            tinta.setBrush(QColor('#ffe16b'))
            for i in self._indices_busca(p):
                tinta.drawRect(self.caixa_na_tela(folha, palavras[i].caixa))
            tinta.setClipping(False)
            tinta.setBrush(QColor('#a9cdf7'))
            tinta.drawPath(selecao)
            tinta.restore()

    # ---------- highlights ----------
    def definir_grifos(self, grifos):
        """The highlights of the open work, as highlights.listar returns them."""
        self.grifos = {}
        for g in grifos:
            for p, caixas in g['caixas'].items():
                self.grifos.setdefault(p, []).append((g['grifo'], g['cor'], g['tipo'], bool(g['anotacao']), caixas))
        if not any(g['grifo'] == self.grifo_atual for g in grifos):
            self.grifo_atual = None
        self.viewport().update()

    def marcar_grifo(self, ident):
        if ident != self.grifo_atual:
            self.grifo_atual = ident
            self.viewport().update()

    def _pintar_grifos(self, tinta, p, folha):
        if p not in self.grifos:
            return
        tinta.save()
        tinta.setClipRect(folha)
        for ident, cor, tipo, nota, caixas in self.grifos[p]:
            cor = QColor(cor)
            na_tela = [self.caixa_na_tela(folha, c) for c in caixas]
            tinta.setCompositionMode(QPainter.CompositionMode_Multiply)
            tinta.setPen(Qt.NoPen)
            if tipo == 'sublinhado':
                tinta.setBrush(cor)
                for r in na_tela:
                    tinta.drawRect(QRectF(r.left(), r.bottom()-max(1.5, r.height()*.09), r.width(), max(1.5, r.height()*.09)))
            else:
                tinta.setBrush(QColor(*(round(255-(255-v)*.5) for v in (cor.red(), cor.green(), cor.blue()))))
                caminho = QPainterPath()         # overlapping lines are painted only once
                caminho.setFillRule(Qt.WindingFill)
                for r in na_tela:
                    caminho.addRect(r)
                tinta.drawPath(caminho)
            tinta.setCompositionMode(QPainter.CompositionMode_SourceOver)
            if nota and na_tela:
                self._pintar_balao(tinta, na_tela[0], folha, cor)
            if ident == self.grifo_atual:
                tinta.setRenderHint(QPainter.Antialiasing)
                tinta.setBrush(Qt.NoBrush)
                tinta.setPen(QPen(cor.darker(135), 1.6))
                fora = QPainterPath()
                for r in na_tela:
                    linha = QPainterPath()
                    linha.addRoundedRect(r.adjusted(-3, -2, 3, 2), 2, 2)
                    fora = fora.united(linha)
                tinta.drawPath(fora)
                tinta.setRenderHint(QPainter.Antialiasing, False)
        tinta.restore()

    def _pintar_balao(self, tinta, linha, folha, cor):
        """Small balloon in the margin: this highlight has a note."""
        lado = max(9., min(16., folha.width()*.017))
        r = QRectF(max(folha.left()+3, linha.left()-lado-7), linha.top()+1, lado, lado*.8)
        balao = QPainterPath()
        balao.addRoundedRect(r, 2.5, 2.5)
        ponta = QPainterPath(QPointF(r.left()+lado*.25, r.bottom()-1))
        ponta.lineTo(r.left()+lado*.25, r.bottom()+lado*.3)
        ponta.lineTo(r.left()+lado*.6, r.bottom()-1)
        tinta.setRenderHint(QPainter.Antialiasing)
        tinta.setPen(QPen(cor.darker(150), 1))
        tinta.setBrush(cor)
        tinta.drawPath(balao.united(ponta))
        tinta.setRenderHint(QPainter.Antialiasing, False)

    def grifo_em(self, ponto):
        """Number of the highlight under the point; of two that overlap, the smaller one."""
        if not self.tamanhos:
            return None
        p = self.pagina_em(self.verticalScrollBar().value()+ponto.y())
        folha, achados = self.retangulo_pagina(p), []
        for ident, *_, caixas in self.grifos.get(p, ()):
            na_tela = [self.caixa_na_tela(folha, c).adjusted(-1, -1, 1, 1) for c in caixas]
            if any(r.contains(QPointF(ponto)) for r in na_tela):
                achados.append((sum(r.width()*r.height() for r in na_tela), ident))
        return min(achados)[1] if achados else None

    def retangulo_grifo(self, ident):
        """Area of the highlight on the screen, on its first visible page."""
        for p in self.paginas_visiveis():
            for outro, *_, caixas in self.grifos.get(p, ()):
                if outro == ident:
                    area = QRectF()
                    for c in caixas:
                        area = area.united(self.caixa_na_tela(self.retangulo_pagina(p), c))
                    return area
        return None

    # ---------- selection ----------
    def tem_selecao(self):
        return self.ancora is not None and self.ancora != self.foco

    def limpar_selecao(self):
        havia = self.tem_selecao()
        self.ancora = self.foco = None
        self.arrastando = False
        self.ultimo_duplo = 0
        self.rolagem.stop()
        self.viewport().update()
        if havia:
            self.selecao_mudou.emit()

    def selecionar(self, ancora, foco):
        self.ancora, self.foco = ancora, foco
        self.viewport().update()
        self.selecao_mudou.emit()

    def paginas_selecionadas(self):
        """First and last pages that really have selected letters."""
        if not self.tem_selecao():
            return None
        (pa, a), (pb, b) = sorted((self.ancora, self.foco))
        if pa < pb and a >= len(self.texto_da_pagina(pa).texto.rstrip()):
            pa += 1
        if pa < pb and b == 0:
            pb -= 1
        return pa, pb

    def texto_bruto_selecionado(self):
        """Joins neighbouring pages without page number or running header in the middle of the sentence."""
        if not self.tem_selecao():
            return ''
        (pa, a), (pb, b) = sorted((self.ancora, self.foco))
        cabecalhos = (self.obra.get('titulo'), self.obra.get('autor')) if self.obra else ()
        partes = []
        for p in range(pa, pb+1):
            pagina = self.texto_da_pagina(p)
            inicio, fim = (a if p == pa else 0), (b if p == pb else len(pagina.texto))
            repetidas = set()
            if any(inicio <= l[0].inicio and l[-1].fim <= fim for l in pagina.linhas()
                   if max(w.caixa[3] for w in l) < .12 or min(w.caixa[1] for w in l) > .88):
                for vizinha in (p-2, p-1, p+1, p+2):
                    if 1 <= vizinha <= len(self.tamanhos):
                        repetidas |= self.texto_da_pagina(vizinha).linhas_de_margem()
            parte = pagina.bruto_selecionado(inicio, fim, cabecalhos, repetidas).strip()
            if parte:
                partes.append(parte)
        return '\n'.join(partes)

    def selecionar_pagina(self):
        if self.tamanhos:
            self.selecionar((self._pagina, 0), (self._pagina, len(self.texto_da_pagina(self._pagina).texto)))
            self.selecao_pronta.emit()

    def _localizar(self, ponto, proxima=False):
        """(page, word) under the point; with proxima, the nearest one on the same line."""
        if not self.tamanhos:
            return None
        p = self.pagina_em(self.verticalScrollBar().value()+ponto.y())
        if proxima and p not in self.textos:
            return None
        palavras = self.textos[p].palavras if p in self.textos else ()
        if not palavras:
            return None
        folha = self.retangulo_pagina(p)
        x = (ponto.x()-folha.left())/folha.width()
        y = (ponto.y()-folha.top())/folha.height()
        fx, fy = 2/folha.width(), 1.5/folha.height()
        for w in palavras:
            c = w.caixa
            if c[0]-fx <= x <= c[2]+fx and c[1]-fy <= y <= c[3]+fy:
                return p, w
        if not proxima:
            return None
        proporcao = folha.height()/folha.width()
        dx = lambda c: max(c[0]-x, 0, x-c[2])
        na_altura = [w for w in palavras if w.caixa[1]-fy <= y <= w.caixa[3]+fy]
        if na_altura:
            return p, min(na_altura, key=lambda w: dx(w.caixa))
        # Between lines or in the margin: height weighs more than side distance.
        return p, min(palavras, key=lambda w: dx(w.caixa)*.25+max(w.caixa[1]-y, 0, y-w.caixa[3])*proporcao)

    def _posicao(self, p, palavra, ponto):
        folha = self.retangulo_pagina(p)
        x = (ponto.x()-folha.left())/folha.width()
        y = (ponto.y()-folha.top())/folha.height()
        if y > palavra.caixa[3] and not any(w.caixa[1] > palavra.caixa[3] for w in self.textos[p].palavras):
            return palavra.fim                  # below the last line: up to its end
        for i in range(len(palavra.texto)):
            e, d = palavra.limites(i)
            if x < (e+d)/2:
                return palavra.inicio+i
        return palavra.fim

    def _focar(self, ponto):
        achado = self._localizar(ponto, proxima=True)
        if achado and self.ancora is not None:
            novo = (achado[0], self._posicao(*achado, ponto))
            if novo != self.foco:
                self.foco = novo
                self.viewport().update()
                self.selecao_mudou.emit()

    def mousePressEvent(self, evento):
        self.setFocus(Qt.MouseFocusReason)
        if evento.button() != Qt.LeftButton:
            return
        ponto = evento.position()
        achado = self._localizar(ponto)
        estender = evento.modifiers() & Qt.ShiftModifier and self.ancora is not None
        if not achado and not estender:
            # Starting in the margin also works: the selection starts from the nearest word when dragging.
            self.limpar_selecao()
            perto = self._localizar(ponto, proxima=True)
            if perto:
                self.ancora = self.foco = (perto[0], self._posicao(*perto, ponto))
                self.arrastando = True
                self.pos_mouse = ponto.toPoint()
                self.rolagem.start()
            return
        if estender:
            self._focar(ponto)
        else:
            p, w = achado
            triplo = (time.monotonic()-self.ultimo_duplo < QApplication.doubleClickInterval()/1000
                      and (ponto.toPoint()-self.pos_duplo).manhattanLength() <= QApplication.startDragDistance())
            if triplo:
                linha = [x for x in self.textos[p].palavras if x.linha == w.linha]
                self.ultimo_duplo = 0
                self.selecionar((p, linha[0].inicio), (p, linha[-1].fim))
                return
            posicao = (p, self._posicao(p, w, ponto))
            self.selecionar(posicao, posicao)
        self.arrastando = True
        self.pos_mouse = ponto.toPoint()
        self.rolagem.start()

    def mouseMoveEvent(self, evento):
        ponto = evento.position()
        if self.arrastando:
            self.pos_mouse = ponto.toPoint()
            self._focar(ponto)
        else:
            self.viewport().setCursor(Qt.PointingHandCursor if self.grifos and self.grifo_em(ponto) is not None else
                                      Qt.IBeamCursor if self._localizar(ponto) else Qt.ArrowCursor)

    def mouseReleaseEvent(self, evento):
        if evento.button() != Qt.LeftButton:
            return
        arrastava, self.arrastando = self.arrastando, False
        self.rolagem.stop()
        if arrastava and not self.tem_selecao():
            self.ancora = self.foco = None
        if self.tem_selecao():
            self.selecao_pronta.emit()
        else:
            self.grifo_clicado.emit(self.grifo_em(evento.position()))

    def mouseDoubleClickEvent(self, evento):
        achado = self._localizar(evento.position()) if evento.button() == Qt.LeftButton else None
        if achado:
            p, w = achado
            self.arrastando = False
            self.rolagem.stop()
            self.ultimo_duplo, self.pos_duplo = time.monotonic(), evento.position().toPoint()
            self.selecionar((p, w.inicio), (p, w.fim))

    def _rolar_arrasto(self):
        if not self.arrastando:
            self.rolagem.stop()
            return
        vista = self.viewport().size()
        for barra, valor, limite in ((self.verticalScrollBar(), self.pos_mouse.y(), vista.height()),
                                     (self.horizontalScrollBar(), self.pos_mouse.x(), vista.width())):
            # The farther from the edge, the faster.
            passo = -min(70, 12+(24-valor)//2) if valor < 24 else min(70, 12+(valor-limite+24)//2) if valor > limite-24 else 0
            if passo:
                barra.setValue(barra.value()+passo)
                self._focar(QPointF(self.pos_mouse))

    def retangulo_foco(self):
        """Where the selection ended, to place the action bar."""
        if not self.tem_selecao() or self.foco[0] not in self.textos:
            return None
        p, pos = self.foco
        inicio = min(self.ancora, self.foco)
        for w in self.textos[p].palavras:
            if w.inicio <= (pos if self.foco == inicio else pos-1) < w.fim+1:
                return self.caixa_na_tela(self.retangulo_pagina(p), w.caixa)
        return None

    # ---------- keyboard and wheel ----------
    def wheelEvent(self, evento):
        if evento.modifiers() & Qt.ControlModifier:
            if evento.angleDelta().y():
                self.mudar_zoom(1 if evento.angleDelta().y() > 0 else -1, evento.position().y())
            evento.accept()
        else:
            super().wheelEvent(evento)

    def keyPressEvent(self, evento):
        mods = evento.modifiers() & ~Qt.KeypadModifier
        tecla = evento.key()
        v = self.verticalScrollBar()
        if tecla == Qt.Key_C and mods in FORMATOS_TECLA:
            self.pedido_copia.emit(FORMATOS_TECLA[mods])
        elif evento.matches(QKeySequence.SelectAll):
            self.selecionar_pagina()
        elif tecla == Qt.Key_Escape and self.tem_selecao():
            self.limpar_selecao()
        elif tecla in (Qt.Key_Space, Qt.Key_PageDown, Qt.Key_PageUp):
            sobe = tecla == Qt.Key_PageUp or mods & Qt.ShiftModifier
            v.setValue(v.value()+(-1 if sobe else 1)*v.pageStep())
        elif tecla == Qt.Key_Home:
            self.ir_para(1)
        elif tecla == Qt.Key_End:
            v.setValue(v.maximum())
        elif tecla in (Qt.Key_Left, Qt.Key_Right) and not self.horizontalScrollBar().maximum():
            self.ir_para(self._pagina+(1 if tecla == Qt.Key_Right else -1))
        else:
            super().keyPressEvent(evento)

    def contextMenuEvent(self, evento):
        self.pedido_menu.emit(evento.globalPos())


def identidade_do_arquivo(arquivo):
    try:
        st = os.stat(arquivo)
        return arquivo, st.st_mtime_ns, st.st_size
    except (OSError, TypeError):
        return arquivo, 0, 0


def radicais_do_trecho(texto, idioma=None):
    return tuple(P.radicais(P.prepara_texto_pagina(texto or '').strip(' …'), idioma))
