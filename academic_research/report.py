"""The result of a check in Markdown, to print, to send to an adviser or to tick off while correcting the text."""
import re
from collections import Counter
from datetime import date

from .core import normalizar
from .i18n import tr, trn
from .manuscript import limpar_tex


def _md(texto):
    """The text of the author may have signs that Markdown would take as formatting."""
    return re.sub(r'([\\`*_\[\]<>#|~])', r'\\\1', re.sub(r'\s+', ' ', str(texto or '')).strip())


def _obra(chave, campos):
    """Author, title and edition, as needed to find the book."""
    nomes = lambda texto: ' / '.join(limpar_tex(a) for a in re.split(r'\s+and\s+', texto or '') if a.strip())
    titulo = ': '.join(limpar_tex(campos[k]) for k in ('title', 'subtitle') if campos.get(k))
    resto = [nomes(campos.get('translator')), *(limpar_tex(campos.get(k) or '') for k in ('publisher', 'journaltitle', 'journal'))]
    partes = [_md(nomes(campos.get('author') or campos.get('editor'))), f'*{_md(titulo)}*' if titulo else '', *map(_md, filter(None, resto)), _md((campos.get('date') or campos.get('year') or '')[:4])]
    return ', '.join(filter(None, partes)) or f'`{chave}`'


def _onde(i):
    pagina = tr('p. {n}').format(n=i['pagina']) if re.match(r'\d', str(i['pagina'] or '')) else _md(i['pagina'])
    return ' · '.join(filter(None, (f"{_md(i['arquivo'])}, {tr('line {n}').format(n=i['linha'])}", f"`{i['chave']}`", pagina)))


def gerar(itens, registros, titulo='', parte='', quando=None):
    """`itens` are the quotations (or paraphrases) with their results, in the order of the manuscript."""
    campos, grupos = dict(registros), {}
    for i in itens:
        grupos.setdefault('falta' if i.get('sem_pdf') else 'certo' if i.get('aprovada') else i['nivel'], []).append(i)
    quantos = {k: len(v) for k, v in grupos.items()}
    linhas = [f"# {tr('Check of the citations')}{': '+_md(titulo) if titulo else ''}", '',
              ' · '.join(filter(None, ((quando or date.today()).strftime(tr('%Y-%m-%d')), _md(parte), trn('{n} passage', '{n} passages', len(itens)) if itens and itens[0].get('sem_aspas') else trn('{n} citation', '{n} citations', len(itens))))), '']
    resumo = (('certo', trn('{n} matches', '{n} match', quantos.get('certo', 0))), ('perto', trn('{n} on a page that fits', '{n} on pages that fit', quantos.get('perto', 0))),
              ('atencao', trn('{n} needs attention', '{n} need attention', quantos.get('atencao', 0))),
              ('falta', trn('{n} without the PDF of the work', '{n} without the PDF of the work', quantos.get('falta', 0))),
              ('sem', trn('1 could not be checked', '{n} could not be checked', quantos.get('sem', 0))), ('novo', trn('1 not checked yet', '{n} not checked yet', quantos.get('novo', 0))))
    linhas += [f'- {texto}' for k, texto in resumo if quantos.get(k)]+['']
    if grupos.get('atencao'):
        linhas += [f"## {tr('To correct or look at again')}", '']
        for i in grupos['atencao']:
            linhas += [f"- [ ] **{_md(i['rotulo'])}** · {_onde(i)}", f"    - {_md(i.get('explica'))}", f"    - {tr('In your text')}: “{_md(i['texto'])}”"]
            if i.get('achado') and not i.get('parafrase') and normalizar(i['achado']) != normalizar(i['texto']):
                linhas += [f"    - {tr('In the document')}: “{_md(i['achado'])}”"]
        linhas.append('')
    if grupos.get('falta'):
        vezes = Counter(i['chave'] for i in grupos['falta'])
        linhas += [f"## {tr('Cited works without a PDF in your library')}", '']
        linhas += [f"- [ ] {_obra(k, campos.get(k, {}))} (`{k}`, {trn('{n} citation', '{n} citations', n)})" for k, n in vezes.most_common()]+['']
    for nivel, nome in (('sem', tr('Could not be compared')), ('perto', tr('Page fits')), ('novo', tr('To check')), ('certo', tr('Checked'))):
        if grupos.get(nivel):
            linhas += [f'## {nome}', '']+[f"- {_onde(i)}: “{_md(_curto(i['texto']))}”"+(f" ({_md(i['rotulo'])})" if i['rotulo'] not in (nome, tr('Matches')) else '') for i in grupos[nivel]]+['']
    return '\n'.join(linhas).rstrip()+'\n'


def _curto(texto, tamanho=90):
    texto = ' '.join(texto.split())
    return texto if len(texto) <= tamanho else texto[:tamanho].rsplit(' ', 1)[0]+' …'
