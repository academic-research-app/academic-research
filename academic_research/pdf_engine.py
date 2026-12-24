"""Page engine: the Poppler library of the system (the same as in the GNOME document viewer) in a separate process.

Why a separate process: the document stays open between pages (about 15 ms per page, against 400 ms when
calling pdftoppm each time), and a damaged PDF brings down only this process, never the window.
libpoppler-glib and libcairo already come with most Linux desktops.

It talks through the standard streams: one JSON request per line; answer = size (4 bytes) + JSON + bytes.
"""
import contextlib
import json
import os
import queue
import struct
import subprocess
import sys
import threading
from array import array
from collections import OrderedDict
from pathlib import Path

ABERTOS = 3           # documents kept open in each process
LARGURA_MAXIMA = 6000


# ---------- child process (standard library only) ----------
def _servir():
    import ctypes as C
    v, d = C.c_void_p, C.c_double

    class Ret(C.Structure):
        _fields_ = [('x1', d), ('y1', d), ('x2', d), ('y2', d)]

    class Destino(C.Structure):
        _fields_ = [('tipo', C.c_int), ('pagina', C.c_int), ('e', d), ('b', d), ('dir', d),
                    ('t', d), ('z', d), ('nome', C.c_char_p), ('bits', C.c_uint)]

    class Acao(C.Structure):
        _fields_ = [('tipo', C.c_int), ('titulo', C.c_char_p), ('destino', C.POINTER(Destino))]

    class Erro(C.Structure):
        _fields_ = [('dominio', C.c_uint32), ('codigo', C.c_int), ('mensagem', C.c_char_p)]

    pop, cai = C.CDLL('libpoppler-glib.so.8'), C.CDLL('libcairo.so.2')
    gob, gli = C.CDLL('libgobject-2.0.so.0'), C.CDLL('libglib-2.0.so.0')

    def f(lib, nome, ret, *args):
        x = getattr(lib, nome)
        x.restype, x.argtypes = ret, args
        return x
    pd = C.POINTER(d)
    novo = f(pop, 'poppler_document_new_from_file', v, C.c_char_p, C.c_char_p, C.POINTER(C.POINTER(Erro)))
    n_paginas = f(pop, 'poppler_document_get_n_pages', C.c_int, v)
    pagina = f(pop, 'poppler_document_get_page', v, v, C.c_int)
    tamanho = f(pop, 'poppler_page_get_size', None, v, pd, pd)
    desenhar = f(pop, 'poppler_page_render', None, v, v)
    texto_de = f(pop, 'poppler_page_get_text', v, v)
    caixas_de = f(pop, 'poppler_page_get_text_layout', C.c_int, v, C.POINTER(C.POINTER(Ret)), C.POINTER(C.c_uint))
    ind_novo = f(pop, 'poppler_index_iter_new', v, v)
    ind_acao = f(pop, 'poppler_index_iter_get_action', C.POINTER(Acao), v)
    ind_prox = f(pop, 'poppler_index_iter_next', C.c_int, v)
    ind_filho = f(pop, 'poppler_index_iter_get_child', v, v)
    ind_livre = f(pop, 'poppler_index_iter_free', None, v)
    acha_dest = f(pop, 'poppler_document_find_dest', C.POINTER(Destino), v, C.c_char_p)
    solta = f(gob, 'g_object_unref', None, v)
    livre = f(gli, 'g_free', None, v)
    tela = f(cai, 'cairo_image_surface_create', v, C.c_int, C.c_int, C.c_int)
    estado = f(cai, 'cairo_surface_status', C.c_int, v)
    dados_de = f(cai, 'cairo_image_surface_get_data', v, v)
    passo_de = f(cai, 'cairo_image_surface_get_stride', C.c_int, v)
    descarrega = f(cai, 'cairo_surface_flush', None, v)
    pincel = f(cai, 'cairo_create', v, v)
    escala = f(cai, 'cairo_scale', None, v, d, d)
    branco = f(cai, 'cairo_set_source_rgb', None, v, d, d, d)
    pinta = f(cai, 'cairo_paint', None, v)
    fim_pincel = f(cai, 'cairo_destroy', None, v)
    fim_tela = f(cai, 'cairo_surface_destroy', None, v)

    abertos = OrderedDict()

    def documento(arq):
        st = os.stat(arq)
        chave = (arq, st.st_mtime_ns, st.st_size)
        if chave in abertos:
            abertos.move_to_end(chave)
            return abertos[chave]
        erro = C.POINTER(Erro)()
        doc = novo(Path(arq).as_uri().encode(), None, C.byref(erro))
        if not doc:
            raise ValueError('This PDF could not be opened (password-protected or damaged).')
        abertos[chave] = doc
        while len(abertos) > ABERTOS:
            solta(abertos.popitem(last=False)[1])
        return doc

    def com_pagina(arq, numero, acao):
        doc = documento(arq)
        if not 1 <= numero <= n_paginas(doc):
            raise ValueError('This page does not exist in the PDF.')
        pg = pagina(doc, numero - 1)
        if not pg:
            raise ValueError('This page of the PDF is damaged.')
        try:
            w, h = d(), d()
            tamanho(pg, w, h)
            return acao(pg, max(1., w.value), max(1., h.value))
        finally:
            solta(pg)

    def abrir(p):
        doc = documento(p['arq'])
        tamanhos = []
        for i in range(n_paginas(doc)):
            pg = pagina(doc, i)
            w, h = d(612), d(792)
            if pg:
                tamanho(pg, w, h)
                solta(pg)
            tamanhos.append((round(max(1., w.value), 2), round(max(1., h.value), 2)))
        return {'tamanhos': tamanhos}, b''

    def imagem(p):
        def acao(pg, w, h):
            larg = max(1, min(LARGURA_MAXIMA, int(p['larg'])))
            e = larg / w
            alt = max(1, min(4 * LARGURA_MAXIMA, round(h * e)))
            s = tela(0, larg, alt)                     # CAIRO_FORMAT_ARGB32 on white: always opaque, also under the notes of the PDF
            if estado(s):
                fim_tela(s)
                raise ValueError('Not enough memory to show the page at this zoom.')
            c = pincel(s)
            branco(c, 1, 1, 1)
            pinta(c)
            escala(c, e, alt / h)
            desenhar(pg, c)
            fim_pincel(c)
            descarrega(s)
            passo = passo_de(s)
            bruto = C.string_at(dados_de(s), passo * alt)
            fim_tela(s)
            return {'larg': larg, 'alt': alt, 'passo': passo}, bruto
        return com_pagina(p['arq'], p['pag'], acao)

    def texto(p):
        def acao(pg, w, h):
            ptr = texto_de(pg)
            t = C.string_at(ptr).decode('utf-8', 'replace') if ptr else ''
            livre(ptr)
            rs, n = C.POINTER(Ret)(), C.c_uint()
            medidas = array('f')
            if t and caixas_de(pg, C.byref(rs), C.byref(n)):
                for i in range(n.value):
                    r = rs[i]
                    medidas.extend((r.x1 / w, r.y1 / h, r.x2 / w, r.y2 / h))
                livre(rs)
            return {'texto': t}, medidas.tobytes()
        return com_pagina(p['arq'], p['pag'], acao)

    def sumario(p):
        doc = documento(p['arq'])
        itens = []

        def andar(i, nivel):
            while i and len(itens) < 3000:
                a = ind_acao(i)
                if a and a.contents.tipo == 2 and a.contents.destino:      # POPPLER_ACTION_GOTO_DEST
                    alvo = a.contents.destino.contents
                    n = alvo.pagina
                    if n < 1 and alvo.nome:
                        achado = acha_dest(doc, alvo.nome)
                        n = achado.contents.pagina if achado else 0
                    titulo = ' '.join((a.contents.titulo or b'').decode('utf-8', 'replace').split())
                    if n >= 1 and titulo:
                        itens.append((nivel, titulo, n))
                filho = ind_filho(i)
                if filho:
                    if nivel < 5:
                        andar(filho, nivel + 1)
                    ind_livre(filho)
                if not ind_prox(i):
                    break
        raiz = ind_novo(doc)
        if raiz:
            andar(raiz, 0)
            ind_livre(raiz)
        return {'itens': itens}, b''

    comandos = {'abrir': abrir, 'imagem': imagem, 'texto': texto, 'sumario': sumario}
    entrada, saida = sys.stdin.buffer, sys.stdout.buffer
    for linha in entrada:                              # ends by itself when the window closes
        try:
            p = json.loads(linha)
            cabeca, corpo = comandos[p['cmd']](p)
        except FileNotFoundError:
            cabeca, corpo = {'erro': 'PDF not found. Check that the file is still in its place.'}, b''
        except Exception as e:
            cabeca, corpo = {'erro': str(e) or 'Could not read the PDF.'}, b''
        cabeca['bytes'] = len(corpo)
        j = json.dumps(cabeca).encode()
        saida.write(struct.pack('>I', len(j)) + j)
        saida.write(corpo)
        saida.flush()


# ---------- window side ----------
class Motor:
    """Distributes requests among processes; safe to use from several threads."""

    def __init__(self, processos=2, prazo=60):
        self.prazo = prazo
        self.vagas = queue.LifoQueue()
        for _ in range(processos):
            self.vagas.put(None)
        self.quantos = processos
        self.fechado = False
        self.vivos = set()
        self.trava = threading.Lock()

    def _iniciar(self):
        python = '/usr/bin/python3' if Path('/usr/bin/python3').exists() else sys.executable
        ambiente = {k: x for k, x in os.environ.items() if k != '__PYVENV_LAUNCHER__'}
        proc = subprocess.Popen([python, '-I', str(Path(__file__).resolve()), '--motor'],
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, env=ambiente)
        with self.trava:
            if self.fechado:
                proc.kill()
                raise ValueError('The reader was closed.')
            self.vivos.add(proc)
        return proc

    def _encerrar(self, proc):
        with self.trava:
            self.vivos.discard(proc)
        proc.kill()
        proc.wait()
        for canal in (proc.stdin, proc.stdout):
            with contextlib.suppress(OSError):         # the request that never left
                canal.close()

    @staticmethod
    def _ler(canal, n):
        partes = []
        while n:
            b = canal.read(n)
            if not b:
                raise EOFError
            partes.append(b)
            n -= len(b)
        return b''.join(partes)

    def pedir(self, cmd, arq, **resto):
        if self.fechado:
            raise ValueError('The reader was closed.')
        pedido = json.dumps({'cmd': cmd, 'arq': str(arq), **resto}).encode() + b'\n'
        proc = self.vagas.get()
        try:
            for tentativa in range(2):                 # a dead process is replaced once
                if proc is None or proc.poll() is not None:
                    if proc is not None:
                        self._encerrar(proc)
                    proc = None
                    proc = self._iniciar()
                relogio = threading.Timer(self.prazo, proc.kill)
                relogio.start()
                try:
                    proc.stdin.write(pedido)
                    proc.stdin.flush()
                    n, = struct.unpack('>I', self._ler(proc.stdout, 4))
                    cabeca = json.loads(self._ler(proc.stdout, n))
                    corpo = self._ler(proc.stdout, cabeca.pop('bytes'))
                    break
                except (EOFError, OSError):
                    self._encerrar(proc)
                    proc = None
                    if tentativa or self.fechado:
                        from .i18n import tr
                        raise ValueError(tr('The PDF engine stopped while opening this page. The file may be damaged, or the '
                                            'libpoppler-glib8 library may be missing.')) from None
                finally:
                    relogio.cancel()
        finally:
            self.vagas.put(proc)
        if 'erro' in cabeca:
            from .i18n import tr
            raise ValueError(tr(cabeca['erro']))
        return cabeca, corpo

    def abrir(self, arq):
        return [tuple(t) for t in self.pedir('abrir', arq)[0]['tamanhos']]

    def imagem(self, arq, pagina, largura):
        c, dados = self.pedir('imagem', arq, pag=pagina, larg=largura)
        return c['larg'], c['alt'], c['passo'], dados

    def texto(self, arq, pagina):
        c, dados = self.pedir('texto', arq, pag=pagina)
        medidas = array('f')
        medidas.frombytes(dados)
        return c['texto'], medidas

    def sumario(self, arq):
        return [tuple(i) for i in self.pedir('sumario', arq)[0]['itens']]

    def fechar(self):
        with self.trava:
            self.fechado = True
            vivos, self.vivos = list(self.vivos), set()
        for p in vivos:
            p.kill()
            p.wait()


if __name__ == '__main__' and '--motor' in sys.argv:
    _servir()
