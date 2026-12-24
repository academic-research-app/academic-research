"""Takes the screenshots of the documentation.

    ACADEMIC_RESEARCH_HOME=<demo folder> ACADEMIC_RESEARCH_LANG=en python3 tools/screenshots.py docs/images/en

The demo library has six open-access articles (CC BY), listed at the end of the README.
Run it only on a demo library: whatever is on the screen goes into the pictures.
"""
import os
import sys
import time
from pathlib import Path

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('QT_SCALE_FACTOR', '1.5')
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from academic_research import dialogs as D
from academic_research import export as E
from academic_research import highlights as H
from academic_research import indexer as A
from academic_research import settings as S
from academic_research.app import Janela, identidade_aplicativo, tema_claro

if 'ACADEMIC_RESEARCH_HOME' not in os.environ:
    sys.exit('Set ACADEMIC_RESEARCH_HOME to the folder of a demo library.')
target = Path(sys.argv[1])
target.mkdir(parents=True, exist_ok=True)
app = QApplication([])
identidade_aplicativo(app)
tema_claro(app)
A.atualizar()
for p in H.listar():
    H.remover(p['grifo'])
config = S.DATA/'screenshots.ini'
config.unlink(missing_ok=True)
w = Janela(config=config)
w.resize(1380, 820)
w.show()


def wait(seconds=.3):
    end, limit = time.monotonic()+seconds, time.monotonic()+20
    while time.monotonic() < limit and (time.monotonic() < end or w.tarefas or w.leitor.ocupado() or w.espera_filtro.isActive()):
        app.processEvents()
        time.sleep(.005)


def shot(name, widget=None):
    wait()
    (widget or w).grab().save(str(target/f'{name}.png'))


def dialog(name, open_it, size=None):
    def take():
        d = app.activeModalWidget()
        if size:                  # the screen of the offscreen platform is smaller than a real one
            d.resize(*size)
        wait(.8)
        d.grab().save(str(target/f'{name}.png'))
        d.reject()
    QTimer.singleShot(500, take)
    open_it()


def choose(title, page=None):
    """Selects the first result of a work."""
    for i in range(w.lista.count()):
        p = w.resultados[i]
        if p['obra']['titulo'].startswith(title) and page in (None, p['impressa']):
            w.lista.setCurrentRow(i)
            return
    raise SystemExit(f'Not found: {title}')


def select(first, last):
    """Drags the mouse over a passage of the reader."""
    r = w.leitor
    page = r.pagina
    words = r.texto_da_pagina(page).palavras
    texts = [x.texto for x in words]
    begin = next(i for i in range(len(texts)) if texts[i:i+len(first)] == first)
    end = next(i for i in range(begin, len(texts)) if texts[i-len(last)+1:i+1] == last)
    sheet = r.retangulo_pagina(page)
    a, b = (r.caixa_na_tela(sheet, words[i].caixa) for i in (begin, end))
    v = r.viewport()
    start, stop = QPoint(int(a.left())+1, int(a.center().y())), QPoint(int(b.right())-1, int(b.center().y()))
    QTest.mousePress(v, Qt.LeftButton, pos=start)
    QTest.mouseMove(v, (start+stop)/2)
    QTest.mouseMove(v, stop)
    QTest.mouseRelease(v, Qt.LeftButton, pos=stop)


wait(1)
w.pesquisar('burnout healthcare')
wait()
choose('Relationships', '2')
shot('search')
select(['A', 'large', 'study'], ['at', '79%'])
shot('selection')
# Highlights, with a note in the interface language as the third argument and the themes as the next ones.
note = sys.argv[3] if len(sys.argv) > 3 else 'Compare with the rates before the pandemic.'
themes = iter(sys.argv[4:] or ['burnout', 'burnout, pandemic', 'method'])
for query, title, page, first, last, color in (
        ('burnout healthcare', 'Relationships', '2', ['that', 'nearly', 'three'], ['burnout', '(16).'], '#5fb236'),
        ('burnout healthcare', 'Relationships', '2', ['A', 'large', 'study'], ['at', '79%'], '#ffd400'),
        ('limitation questionnaire', 'Occupational', '13', ['A', 'limitation', 'of'], ['self-assessment', 'questionnaires,'], '#2ea8e5')):
    w.pesquisar(query)
    wait()
    choose(title, page)
    wait()
    select(first, last)
    w.grifos.grifar(color)
    w.grifos.temas.setText(next(themes))
    w.grifos.gravar_temas()
    if color == '#ffd400':
        marked = w.leitor.grifo_atual
w.mostrar_aba(1)
w.grifos.bt_todas.click()
w.grifos.lista.setCurrentRow(next(i for i, p in enumerate(w.grifos.lista.passagens()) if p['grifo'] != marked))
wait()
w.grifos.lista.setCurrentRow(next(i for i, p in enumerate(w.grifos.lista.passagens()) if p['grifo'] == marked))
wait(5)
w.grifos.nota.setPlainText(note)
shot('highlights')
w.mostrar_aba(0)
for query, title, page in (('burnout healthcare', 'Relationships', '2'), ('burnout definition', 'Harmonized', '99'), ('limitation questionnaire', 'Occupational', '13')):
    w.pesquisar(query)
    wait()
    choose(title, page)
    wait()
    w.adicionar()
w.mostrar_aba(2)
wait(5)                       # until the notice at the bottom disappears
w.lista_cesta.setCurrentRow(2)
wait()
w.nota_cesta.setPlainText(sys.argv[2] if len(sys.argv) > 2 else 'Use it in the limitations section.')
shot('basket')
w.mostrar_aba(3)
w.conferir_livro()
wait()
w.quadro_livro.setCurrentItem(w.quadro_livro.topLevelItem(1))
shot('check')
for kind, name in (('parafrases', 'paraphrases'), ('sem_aspas', 'unquoted')):
    w.mudar_tipo(kind)
    w.conferir_livro()
    wait()
    w.quadro_livro.setCurrentItem(w.quadro_livro.topLevelItem(0))
    shot(name)
dialog('sources', lambda: D.DialogoFontes(w).exec())
dialog('preferences', lambda: D.DialogoPreferencias(w).exec())
new = [o for o in w.obras if not E.situacao(o, w.registros())['existe']]
if new:
    dialog('bibliography', lambda: w.adicionar_obras_ao_bib(new[:1]), (1100, 800))
w.mostrar_aba(3)
w.mudar_tipo('citacoes')
w.quadro_livro.setCurrentItem(w.quadro_livro.topLevelItem(0))
w.conferir_livro()
wait()
dialog('report', w.mostrar_relatorio, (780, 620))
w.close()
