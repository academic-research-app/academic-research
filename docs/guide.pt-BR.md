# Guia

[English](guide.md) · **Português** · [Voltar ao README](../README.pt-BR.md)

À esquerda ficam quatro abas: **Pesquisar**, **Cesta**, **Conferir** e **Acervo**. À direita, sempre o documento aberto.
Arraste a divisória para mudar as larguras; <kbd>F9</kbd> esconde a coluna da esquerda.

## Preferências

O botão com os controles deslizantes, ou <kbd>Ctrl</kbd>+<kbd>,</kbd>.

<img src="images/pt-BR/preferences.png" width="480" alt="Janela de preferências">

- **Bibliografia (.bib):** o arquivo do seu trabalho atual. Se você digitar um nome novo numa pasta que existe, um arquivo vazio é criado.
- **Pasta do manuscrito:** onde estão os arquivos `.tex`. Deixe vazio se eles ficam junto do `.bib`. As subpastas entram.
- **Pasta de dados do Zotero:** descoberta sozinha. Mude só se você usa outra.
- **Comando de citação:** escolha um ou escreva o seu, com `PAGE` e `KEY` nos lugares certos.
- **Aspas:** <code>``…''</code> funciona em qualquer documento; as outras duas precisam do pacote `csquotes`.
- **Idioma da interface:** português ou inglês.

| Comando | Resultado |
|---|---|
| `\autocite[PAGE]{KEY}` | segue o estilo do seu documento (biblatex, inclusive biblatex-abnt) |
| `\footcite[PAGE]{KEY}` | nota de rodapé (biblatex) |
| `\citep[p.~PAGE]{KEY}` | natbib |

## Pesquisar

Digite as palavras e tecle Enter.

- `sono memória` acha páginas com as duas ideias, contando os sinônimos. Primeiro vêm as páginas em que elas aparecem perto uma da outra.
- `"memória de trabalho"`, entre aspas, acha a frase exata. O hífen não faz diferença.

As etiquetas azuis embaixo da busca mostram os sinônimos usados. Clique numa delas para desligar os que atrapalham.

**Filtros** limita por autor, coleção do Zotero, ano, distância entre as palavras, obras já citadas no seu manuscrito ou obras
escolhidas à mão. **Obras** mostra quantas páginas cada uma tem; clique numa para ver só as passagens dela.

A lista mostra as 300 melhores páginas. A contagem acima dela vale para todas.

## Ler

O documento rola de uma página para a outra. O amarelo forte marca as palavras da busca; o claro, a passagem encontrada.

- **Selecionar:** arraste o mouse, inclusive de uma página para outra. Dois cliques pegam a palavra; três, a linha; <kbd>Shift</kbd>+clique estende.
- **Zoom:** <kbd>Ctrl</kbd>+roda, ou o botão da direita. **Ajustar ao texto** corta as margens do papel.
- **Sumário** aparece quando o PDF tem um.

Alguns PDFs são só imagem: dá para ler, mas não para pesquisar nem selecionar. Na aba **Acervo**, digite `só imagem` no filtro para ver quais são.

## Copiar

Ao soltar o mouse aparece uma barrinha com as opções. Pelo teclado:

| Atalho | O que copia |
|---|---|
| <kbd>Ctrl</kbd>+<kbd>C</kbd> | Só o texto, já em LaTeX |
| <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>C</kbd> | Citação com a chamada |
| <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>C</kbd> | Citação em bloco |
| <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>Shift</kbd>+<kbd>C</kbd> | Texto simples, sem LaTeX |

Uma seleção entre duas páginas é citada como `80--81`. Não são postas reticências nas pontas; para marcar um corte, use a opção de `[\ldots]`
no menu do botão direito.

Se a página sair como `?`, o número impresso não foi descoberto: corrija antes de usar a citação.

## Página impressa

No alto do leitor há dois números: o da **página do arquivo** e o da **página impressa**. A citação usa o impresso.
Os dois campos aceitam digitação, para ir direto a uma página.

Se o impresso estiver errado ou faltando, clique no **lápis**, escreva o número que você vê na folha e confirme. A correção vale dali em diante,
naquele documento, e fica guardada.

## Obras no arquivo `.bib`

No alto, à direita, uma etiqueta mostra a situação da obra aberta:

- **✓ chave**: já está no seu `.bib`, e é essa chave que as citações usam.
- **+ .bib**: não está. Clique para ver a entrada, corrigir o que quiser e adicionar.
- **Confira a edição**: há uma obra igual, mas de outra edição, ano ou tradução. A página pode não bater.

O arquivo só é alterado quando você confirma. Antes, uma cópia é guardada em `~/.local/share/academic-research/bib-backups/`. A entrada vai para o fim, e
nada do que já existe é tocado. **Desfazer** volta ao que era, desde que você não tenha editado o arquivo depois.

<img src="images/pt-BR/bibliography.png" width="480" alt="Revisão de uma entrada antes de gravar no .bib">

## Cesta

Guarda passagens para a seção que você está escrevendo. Use **+ Cesta** ou <kbd>Ctrl</kbd>+<kbd>D</kbd>. Arraste para mudar a ordem, escreva uma nota, corrija a página.
Tudo se salva sozinho.

![Cesta com três passagens e a nota da selecionada](images/pt-BR/basket.png)

**Exportar** junta as passagens com as citações, só as chamadas, as obras que faltam no `.bib` ou um resumo com as suas notas.
Dá para copiar ou salvar. O aplicativo se recusa a gravar por cima dos arquivos do manuscrito.

## Conferir

- **Uma citação:** cole o trecho. O aplicativo mostra de que obra e página ele é, e o que está diferente do original.
- **O manuscrito inteiro:** **Conferir todas as do meu manuscrito** compara cada citação direta dos seus `.tex` com os PDFs. O que pede atenção vem primeiro.

Ele entende texto entre aspas, `\enquote` e os ambientes `quote`, `quotation` e `displayquote`, seguidos dos comandos de citação usuais do
biblatex e do natbib. Paráfrases não são conferidas. Citações traduzidas ficam de fora quando a chamada diz `tradução nossa`, a não ser que a nota
traga `Texto original: …`; aí o original é comparado.

Não achar um trecho não prova que ele é falso: pode ser outra edição, outra tradução ou um PDF que é só imagem. Nada é alterado no seu texto.

## Acervo

Lista as obras. **Mais → Tirar da pesquisa** deixa uma obra de fora sem mexer no Zotero; **Obras fora da pesquisa** traz de volta.

Quando algo muda no Zotero, a aba ganha um ponto (**Acervo •**). Clique em **Atualizar do Zotero**. Dá para continuar pesquisando durante a atualização.

## Sinônimos

O botão **Sinônimos** abre o seu dicionário. Cada linha é um grupo, separado por vírgulas. O aplicativo começa com um exemplo curto: troque pelos termos
da sua área. Não é preciso listar as flexões.

## Dados e cópia de segurança

Tudo fica em `~/.local/share/academic-research`:

| Arquivo | Conteúdo |
|---|---|
| `library.sqlite3` | índice dos PDFs, cesta e páginas corrigidas |
| `synonyms.txt` | o seu dicionário |
| `excluded.txt` | obras fora da pesquisa |
| `settings.json` | preferências |
| `bib-backups/` | cópias do `.bib`, feitas antes de cada alteração |
| `academic-research.log` | erros |

Para fazer uma cópia de segurança, feche o aplicativo e copie essa pasta. Para recomeçar do zero, apague-a: o Zotero, os PDFs e o manuscrito não são afetados.
A variável `ACADEMIC_RESEARCH_HOME` escolhe outra pasta, útil para manter projetos separados.

<kbd>F1</kbd> mostra todos os atalhos.
