# Academic Research

[English](README.md) · **Português**

[![Testes](https://github.com/academic-research-app/academic-research/actions/workflows/build.yml/badge.svg)](https://github.com/academic-research-app/academic-research/actions/workflows/build.yml)
[![Versão](https://img.shields.io/github/v/release/academic-research-app/academic-research?label=vers%C3%A3o)](https://github.com/academic-research-app/academic-research/releases/latest)
[![Licença: GPL v3+](https://img.shields.io/badge/licen%C3%A7a-GPL--3.0--or--later-blue)](LICENSE)

Um aplicativo de Linux para quem escreve em **LaTeX** e guarda as fontes no **Zotero** ou em **pastas de PDFs**.
Ele pesquisa no texto completo dos seus PDFs, abre cada passagem na página certa, copia a citação pronta em LaTeX,
com a chave e o número da página, e confere cada citação direta do seu manuscrito com o original.

Tudo acontece no seu computador: sem conta, sem internet, sem IA.

![Resultados da busca à esquerda; à direita, o PDF aberto na passagem encontrada](docs/images/pt-BR/search.png)

## O que ele faz

**Encontra a passagem, não só o artigo.** Escreva um tema com suas palavras. A pesquisa junta flexões e sinônimos,
põe primeiro as páginas em que as palavras estão próximas e mostra a frase e a página. Entre aspas, procura a frase exata.
As flexões funcionam em português, inglês, espanhol, francês, alemão e italiano, mesmo num acervo misturado.

**Copia a citação pronta para colar.** Selecione o texto no PDF e tecle <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>C</kbd>:

```latex
``A large study in the United Kingdom found a significant increase in the prevalence of burnout
among healthcare personnel'' \autocite[2]{chen2022relationships}
```

As linhas e os hífens partidos são juntados, os símbolos do LaTeX são protegidos, e cabeçalhos e números de nota ficam de fora.
A página é a **impressa** na publicação, que raramente é a mesma do arquivo PDF.

![Uma frase selecionada no PDF, com as opções para copiar a citação](docs/images/pt-BR/selection.png)

**Guarda o que você grifa.** Pinte um trecho com uma das oito cores, escreva uma anotação e ache depois por palavra, cor ou obra, junto dos grifos
que você já fez no Zotero. O arquivo PDF não é alterado.

![Grifos em três cores, com uma anotação, e o trecho pintado na página](docs/images/pt-BR/highlights.png)

**Confere as citações do seu manuscrito.** Lê os seus arquivos `.tex`, procura cada citação direta no PDF citado e
mostra quais conferem, quais indicam a página errada e quais diferem do original, palavra por palavra. Confira o texto todo,
um capítulo ou uma obra citada, e alterne entre os seus artigos e a sua tese quando precisar. As paráfrases aparecem ao lado da página citada, para você julgar.
Ele também acha frases com as palavras de um PDF que ficaram sem aspas, e revisa o seu arquivo `.bib`: dados que faltam, erros e obras repetidas.

![O manuscrito em uso, os filtros por seção e por obra, a situação de cada citação e as diferenças para o PDF](docs/images/pt-BR/check.png)

**Trabalha com o seu arquivo `.bib`.** Reconhece as obras que já estão lá, quaisquer que sejam as chaves (inclusive as do Better BibTeX).
O que falta só é acrescentado depois que você revisa, numa ficha, com cópia de segurança e botão de desfazer. Editora, tradutor, ano e outros
dados que faltam são procurados na folha de rosto e na página de créditos do PDF, que aparece ao lado da ficha.

![A ficha com os dados de um artigo, onde cada um foi encontrado, e a primeira página do PDF](docs/images/pt-BR/bibliography.png)

**Não depende do Zotero.** Aponte uma ou mais pastas, ou arraste PDFs para a janela. Título, autores, ano e DOI são lidos dos próprios
arquivos, e você corrige o que for preciso.

**Junta passagens enquanto você escreve.** A cesta guarda citações com as suas notas, na ordem que você quiser, e exporta para
LaTeX ou Markdown.

## Instalar

### Debian 13, Ubuntu 25.04 ou mais novo, e derivados

Baixe o arquivo `.deb` da [versão mais recente](https://github.com/academic-research-app/academic-research/releases/latest) e,
na pasta onde ele foi salvo, rode:

```bash
sudo apt install ./academic-research_*_all.deb
```

O aplicativo aparece no menu como **Academic Research**. Para remover: `sudo apt remove academic-research`.

### Outras distribuições Linux

São necessários o Python 3.11 ou mais novo, o [pipx](https://pipx.pypa.io) e o Poppler (`poppler-utils` e `libpoppler-glib`; os nomes variam):

```bash
pipx install git+https://github.com/academic-research-app/academic-research
```

```bash
academic-research --install-launcher
```

O segundo comando põe o aplicativo no menu.

## Primeiros passos

1. Abra o aplicativo e clique em **Carregar meu acervo do Zotero** ou em **Escolher pastas ou PDFs…**. A primeira vez demora, porque todos os PDFs são lidos; depois, só o que mudou.
2. Abra as **Preferências** (<kbd>Ctrl</kbd>+<kbd>,</kbd>) e escolha o seu arquivo `.bib`, o comando de citação e o estilo das aspas.
3. Pesquise.

O [guia](docs/guide.pt-BR.md) explica cada parte do aplicativo, e o [registro de mudanças](CHANGELOG.md) (em inglês) conta o que há de novo. A interface segue o idioma do sistema; dá para trocar nas Preferências.

## Bom saber

- O Zotero e os PDFs são só lidos, nunca alterados. O aplicativo trabalha numa cópia temporária do banco do Zotero, que pode ficar aberto.
- Para pesquisar em PDFs digitalizados é preciso o [Tesseract](https://github.com/tesseract-ocr/tesseract), e o texto reconhecido pode ter erros: confira na página.
- O número impresso da página é descoberto sozinho. Quando estiver errado ou faltando, você corrige uma vez e a correção vale para o resto do documento.
- Uma citação não encontrada não está necessariamente errada: pode ser de outra edição ou tradução, ou de um PDF com texto ruim.
- Os seus dados ficam em `~/.local/share/academic-research`.

## Desenvolvimento

```bash
git clone https://github.com/academic-research-app/academic-research
cd academic-research
python3 -m venv .venv && .venv/bin/pip install -e .
.venv/bin/python -m tests
```

`packaging/build-deb.sh` monta o `.deb`. Os textos da interface estão em inglês no código, e cada arquivo em
`academic_research/locale/` os traduz: um idioma novo é um arquivo JSON. Os nomes de variáveis, funções e colunas do banco
estão em português, a língua em que o aplicativo nasceu; comentários e documentação estão em inglês. A tabela dos arquivos está no
[README em inglês](README.md#development).

[Relatos de problemas](https://github.com/academic-research-app/academic-research/issues) e contribuições são bem-vindos, em português ou inglês.

## Licença e créditos

[GPL-3.0-or-later](LICENSE). © 2026 Diego Ribeiro de Souza. Feito com [Qt for Python](https://doc.qt.io/qtforpython-6/),
[Poppler](https://poppler.freedesktop.org), [SQLite](https://sqlite.org) e [Snowball](https://snowballstem.org).
Sem vínculo com o Zotero.

As imagens mostram artigos de acesso aberto, distribuídos sob a licença [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/deed.pt-br),
citados no [README em inglês](README.md#license-and-credits).
