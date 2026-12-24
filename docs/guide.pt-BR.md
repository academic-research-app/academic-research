# Guia

[English](guide.md) · **Português** · [Voltar ao README](../README.pt-BR.md)

À esquerda ficam cinco abas: **Pesquisar**, **Grifos**, **Cesta**, **Conferir** e **Acervo**. À direita, sempre o documento aberto.
Arraste a divisória para mudar as larguras; <kbd>F9</kbd> esconde a coluna da esquerda.

O botão de três riscos, acima da coluna da esquerda, abre o menu (<kbd>F10</kbd>): preferências, sinônimos, cópias de segurança, atalhos e este guia.

## Preferências

**Preferências…** no menu, ou <kbd>Ctrl</kbd>+<kbd>,</kbd>.

<img src="images/pt-BR/preferences.png" width="480" alt="Janela de preferências">

- **Bibliografia (.bib):** o arquivo do seu trabalho atual. Se você digitar um nome novo numa pasta que existe, um arquivo vazio é criado.
- **Pasta do manuscrito:** onde estão os arquivos `.tex`. Deixe vazio se eles ficam junto do `.bib`. As subpastas entram.
  Para passar de um manuscrito a outro, é mais fácil usar **Trocar** na aba [Conferir](#conferir), que muda os dois campos.
- **Pasta de dados do Zotero:** descoberta sozinha. Mude só se você usa outra.
- **Comando de citação:** escolha um ou escreva o seu, com `PAGE` e `KEY` nos lugares certos.
- **Aspas:** <code>``…''</code> funciona em qualquer documento; as outras duas precisam do pacote `csquotes`.
- **Papel adicional:** para bibliografias que citam alguém além de autor, organizador e tradutor, como um ilustrador. Diga o nome do papel e como ele é escrito
  (`Ilustrado por`; outras formas depois de ponto e vírgula). Ele vira um campo dos [dados da referência](#dados-da-referência), é procurado no PDF e vai para o campo `editor`.
- **Editor de texto:** o que abre o manuscrito na linha de uma citação. É usado o primeiro encontrado no computador (TeXstudio, Texmaker, Kile, VS Code e outros).
  Para outro, escreva o comando com `FILE` e `LINE`, como em `meueditor +LINE FILE`.
- **Idioma da interface:** português ou inglês.

| Comando | Resultado |
|---|---|
| `\autocite[PAGE]{KEY}` | segue o estilo do seu documento (biblatex, inclusive biblatex-abnt) |
| `\footcite[PAGE]{KEY}` | nota de rodapé (biblatex) |
| `\citep[p.~PAGE]{KEY}` | natbib |

## Onde estão os PDFs

Na primeira tela, ou em **Acervo → Pastas e PDFs…**, escolha uma ou mais fontes:

- **Acervo do Zotero:** todas as obras com PDF, com as suas coleções.
- **Pastas:** todos os PDFs que estão dentro, inclusive nas subpastas. Pastas ocultas são ignoradas.
- **PDFs avulsos:** arquivos escolhidos um a um.

Você também pode arrastar pastas e PDFs do gerenciador de arquivos para a janela. Nada é copiado, movido ou alterado.

<img src="images/pt-BR/sources.png" width="480" alt="Janela com as pastas e os arquivos em uso">

Sem o Zotero, o título, os autores, o ano, o DOI e outros dados vêm do próprio PDF ou, quando ele não ajuda, do nome do arquivo.
Um nome como `Autor - Título.pdf` é entendido. Na dúvida, o campo fica vazio: complete em [Dados da referência](#dados-da-referência).

- Você pode mover, renomear ou anotar um PDF dentro das suas pastas: a cesta, a numeração e os dados que você completou são mantidos.
- O mesmo PDF em dois lugares, ou também no Zotero, entra uma vez só.
- Se um disco for desligado, as obras dele continuam na pesquisa, mas só abrem quando ele voltar.

## Pesquisar

Digite as palavras e tecle Enter.

- `sono memória` acha páginas com as duas ideias, contando os sinônimos. Primeiro vêm as páginas em que elas aparecem perto uma da outra.
- `"memória de trabalho"`, entre aspas, acha a frase exata. O hífen não faz diferença.

As etiquetas azuis embaixo da busca mostram os sinônimos usados. Clique numa delas para desligar os que atrapalham.

**Filtros** limita por autor, coleção do Zotero ou pasta, ano, distância entre as palavras, obras já citadas no seu manuscrito ou obras
escolhidas à mão. **Obras** mostra quantas páginas cada uma tem; clique numa para ver só as passagens dela.

A lista mostra as 300 melhores páginas. A contagem acima dela vale para todas.

## Ler

O documento rola de uma página para a outra. O amarelo forte marca as palavras da busca; o claro, a passagem encontrada.

- **Selecionar:** arraste o mouse, inclusive de uma página para outra. Dois cliques pegam a palavra; três, a linha; <kbd>Shift</kbd>+clique estende.
- **Zoom:** <kbd>Ctrl</kbd>+roda, ou o botão da direita. **Ajustar ao texto** corta as margens do papel.
- **Sumário** aparece quando o PDF tem um.

### PDFs digitalizados

Alguns PDFs são só imagem: dá para ler, mas não para pesquisar nem selecionar. **Ler … PDFs digitalizados…**, na aba **Acervo**, reconhece o texto deles com o
[Tesseract](https://github.com/tesseract-ocr/tesseract), no seu computador e sem internet. Depois eles funcionam como os outros: pesquisa, seleção, grifos e citações.

- Leva alguns segundos por página. Dá para continuar usando o aplicativo, parar quando quiser e continuar outro dia.
- O PDF não é alterado: o texto fica guardado no acervo do aplicativo.
- O reconhecimento comete erros, ainda mais em impressões antigas ou apagadas. Confira sempre a citação na página.
- Cada idioma precisa do seu pacote. Por exemplo, para português e francês: `sudo apt install tesseract-ocr-por tesseract-ocr-fra`.
  Se faltava o idioma de uma obra, o aplicativo diz qual pacote instalar; depois, clique com o botão direito na obra em **Acervo** e escolha **Reconhecer o texto de novo…**

Para ler uma obra só, use **Mais → Reconhecer o texto…**. Digite `só imagem` no filtro para ver quais ainda estão sem texto.

## Grifos

Selecione um trecho e clique numa cor da barra pequena, ou use <kbd>Ctrl</kbd>+<kbd>H</kbd> para repetir a última cor. O trecho fica pintado na página e guardado na aba
**Grifos**. O arquivo PDF não é alterado.

![Grifos em três cores, com uma anotação, e o trecho pintado na página](images/pt-BR/highlights.png)

- **Procurar:** digite palavras do trecho, da sua anotação, do título ou do autor. As bolinhas filtram por cor; use as cores como quiser, por exemplo uma para cada assunto
  ou capítulo. **Nesta obra** mostra só os do documento aberto.
- **Ir à página:** clique num grifo da lista. No caminho inverso, clique num grifo na página para escolhê-lo na lista, trocar a cor ou remover.
- **Anotação:** escreva abaixo da lista. Ela é salva sozinha, e um balãozinho marca a página.
- **Usar:** **Copiar citação** e **+ Cesta** funcionam como na pesquisa. **Exportar** entrega todos os grifos à vista, com as citações e as suas anotações.

A cesta é para os trechos que vão entrar no texto; os grifos são a sua leitura. Um grifo fica até você remover.

Os grifos e sublinhados feitos no Zotero aparecem na mesma lista, com a marca **Zotero**, e acompanham o que você faz lá. Dá para pesquisar, copiar e mandar para a cesta;
para mudar, use o Zotero.

### Temas

Escreva um ou mais temas abaixo da lista, separados por vírgula, como em `método, memória`. O menu acima da lista passa a mostrar só os grifos de um tema, de todas as obras,
ou os que ainda estão sem tema. A pesquisa também encontra os temas, e **Exportar** os inclui.

Para dar o mesmo tema a muitos grifos, pesquise primeiro, clique em qualquer um deles com o botão direito e escolha **Tema para os … grifos da lista…**. Os grifos do Zotero
também podem ter temas: eles ficam guardados neste programa, e o Zotero não é alterado. As etiquetas que eles já têm lá aparecem como temas.

### O que já está no seu texto

Um grifo que você já citou no manuscrito mostra **✓ No seu texto**, e os trechos da cesta também. **Ainda fora do meu texto** esconde esses e deixa só o que você ainda não
usou. O que conta são as palavras originais: uma tradução ou uma paráfrase não é reconhecida.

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

Se a página sair como `?`, o número impresso não foi descoberto. **Informar o número…**, no aviso, abre a página e pergunta; depois é só copiar a citação de novo.

## Página impressa

No alto do leitor há dois números: o da **página do arquivo** e o da **página impressa**. A citação usa o impresso.
Os dois campos aceitam digitação, para ir direto a uma página.

O número é lido nas páginas. Quando elas não o mostram, ele é calculado pelo sumário, se vários capítulos concordarem.

Se o impresso estiver errado ou faltando, clique no **lápis** e escreva o número que você vê na folha:

- **Aplicar ao documento inteiro** conta todas as outras páginas a partir desta. É o mais comum.
- **Vale daqui em diante** serve para documentos cuja numeração muda no meio.
- **Não tem número impresso** usa a contagem de páginas do arquivo.

A correção fica guardada e também completa os trechos que estavam na cesta sem página.

Para resolver várias de uma vez, clique em **Sem número de página** na aba [Acervo](#acervo) e depois em **Numerar uma por uma**: cada obra abre numa página e pergunta o número dela.

## Obras no arquivo `.bib`

No alto, à direita, uma etiqueta mostra a situação da obra aberta:

- **✓ chave**: já está no seu `.bib`, e é essa chave que as citações usam.
- **+ .bib**: não está. Clique para conferir os dados da obra, completar o que falta e adicionar.
- **Confira a edição**: há uma obra igual, mas de outra edição, ano ou tradução. A página pode não bater.

O arquivo só é alterado quando você confirma. Antes, uma cópia é guardada em `~/.local/share/academic-research/bib-backups/`. A entrada vai para o fim, e
nada do que já existe é tocado. **Desfazer** volta ao que era, desde que você não tenha editado o arquivo depois.

### Revisão do arquivo

**Revisar .bib…**, na aba **Conferir**, ou **Revisar o arquivo .bib…**, no menu, percorre o arquivo inteiro:

- **Erro:** nomes separados por `;`, ano que não é número, ISBN errado, DOI escrito como endereço, sinal que faz o LaTeX parar;
- **Fora do .bib** e **Chave repetida:** o que sairia errado no texto impresso;
- **Incompleta:** obras citadas sem editora, local, ano ou periódico. Se o seu acervo souber, a resposta aparece;
- **Obra repetida:** duas entradas da mesma edição;
- **Nunca citada:** só para você saber. Elas não saem impressas.

Nada é alterado no arquivo. Dê dois cliques num item para abri-lo no editor, na linha certa; quando você voltar, a lista é refeita. O que cada tipo de obra precisa ter
depende do estilo que você usa: tome **Incompleta** como um lembrete.

### Dados da referência

A ficha mostra os campos da obra e, ao lado de cada um, de onde ele veio: **Zotero**, **você**, o **nome do arquivo** ou a **página do PDF**. Clique na página para vê-la.
O que faltava é procurado na folha de rosto, na página de créditos e na ficha catalográfica. O aplicativo prefere um campo vazio a um campo errado;
por isso, um aviso lista o que ainda falta.

![Ficha com os dados de uma obra, o texto da entrada e a página do PDF](images/pt-BR/bibliography.png)

- **Nomes:** `Sobrenome, Nome`, separados por ponto e vírgula. Se você escrever `Nome Sobrenome`, ele é invertido sozinho.
- **Mais campos** mostra organizador, série, volume, ISBN, nota e outros.
- **Copiar de…** aparece quando o seu `.bib` tem outro volume da mesma obra.
- O texto da entrada também pode ser editado direto. Nesse caso, é o texto que será gravado.

O que você completa fica guardado no aplicativo, não no Zotero, e vale para as próximas vezes. Para completar uma obra sem levá-la ao `.bib`, use
**Mais → Dados da referência…** na aba **Acervo**.

## Cesta

Guarda passagens para a seção que você está escrevendo. Use **+ Cesta** ou <kbd>Ctrl</kbd>+<kbd>D</kbd>. Arraste para mudar a ordem, escreva uma nota, corrija a página.
Tudo se salva sozinho.

![Cesta com três passagens e a nota da selecionada](images/pt-BR/basket.png)

**Exportar** junta as passagens com as citações, só as chamadas, as obras que faltam no `.bib` ou um resumo com as suas notas.
Dá para copiar ou salvar. O aplicativo se recusa a gravar por cima dos arquivos do manuscrito.

## Conferir

**Meu manuscrito** compara as citações e as paráfrases do seu texto com os PDFs. **Uma citação** descobre de onde veio um trecho.
Nada é alterado no seu texto.

![Aba Conferir com um manuscrito e as diferenças achadas numa citação](images/pt-BR/check.png)

### Meu manuscrito

O quadro no alto mostra o manuscrito em uso. **Trocar** lista os últimos, e **Escolher outra pasta…** abre a pasta de qualquer outro artigo ou tese.
O título, os capítulos e o `.bib` são lidos dos arquivos `.tex`; o aplicativo só pergunta se não achar o `.bib` ou se houver mais de um manuscrito na pasta.
A escolha vale para o aplicativo todo: citações copiadas, acréscimos ao `.bib` e o filtro das obras que você cita.

A lista mostra todas as citações diretas. Para conferir só uma parte, escolha um **capítulo** (uma seção, num artigo), uma **obra citada** ou os dois. O número entre
parênteses é o de citações em cada um. O botão diz quantas serão comparadas; durante a conferência, ele vira **Parar**.

| Situação | O que quer dizer |
|---|---|
| **Confere** | O texto está certo, e a página também, quando a citação traz uma |
| **Texto confere** | O texto está certo; o PDF não mostra o número impresso, então confira a página você mesmo |
| **Outra página** | O texto está certo, mas em outra página |
| **Outra edição** | O texto está certo, mas o PDF não é da edição que está no seu `.bib` |
| **Texto difere** | Há palavras diferentes, marcadas embaixo da lista |
| **Não achei** | O texto não está no PDF da obra citada |
| **Fora do .bib** | A chave não está no seu arquivo `.bib`: erro de digitação ou obra ainda não cadastrada. A chave mais parecida é sugerida |
| **Sem PDF**, **Traduzida**, **Curta demais** | Não deu para conferir; clique para ver o motivo |

O que pede atenção vem primeiro. Clique numa citação para ver a comparação e abrir a página do PDF; <kbd>F3</kbd> vai para a próxima. Para corrigir, dê dois cliques nela ou
use **Abrir no editor**: o arquivo `.tex` abre naquela linha. Depois volte ao aplicativo: a lista já está em dia, e as citações que você mudou voltam para **A conferir**.

**Relatório…** reúne os resultados à vista: o que corrigir, com o arquivo e a linha, e as obras citadas que não estão no acervo com um PDF. Copie ou salve
(em Markdown), para imprimir, mandar ao orientador ou riscar da lista conforme resolve.

<img src="images/pt-BR/report.png" width="520" alt="Relatório com as citações a corrigir e onde cada uma está">

Ele entende texto entre aspas, `\enquote` e os ambientes `quote`, `quotation` e `displayquote`, seguidos dos comandos de citação usuais do
biblatex e do natbib. Citações traduzidas ficam de fora quando a chamada diz `tradução nossa`, a não ser que a nota
traga `Texto original: …`; aí o original é comparado.

Os arquivos são lidos na ordem do documento principal, por `\input`, `\include`, `\subfile` e `\import`. As pastas chamadas `build`, `out`, `tmp`, `temp`, `old`,
`backup`, `backups` ou `archive`, e as que começam com ponto ou sublinhado, são ignoradas. Se o manuscrito tem vários arquivos `.bib`, todos são lidos, e as entradas
novas vão para o primeiro.

### Paráfrases

Uma nota que acompanha as suas próprias palavras não pode ser comparada palavra por palavra. **Paráfrases** mostra a sua frase ao lado da página citada, com as palavras em
comum marcadas, e lista outras páginas da mesma obra que usam essas palavras. Clique em qualquer uma para abrir.

![Uma frase do manuscrito ao lado da página citada, com as palavras em comum marcadas](images/pt-BR/paraphrases.png)

| Situação | O que quer dizer |
|---|---|
| **Página combina** | A página citada está entre as que têm mais palavras em comum com a sua frase |
| **Olhar de novo** | Outras páginas têm mais palavras em comum |
| **Página não localizada**, **Sem página** | Não deu para abrir a página; veja as sugeridas |
| **Outro idioma**, **Sem palavras em comum** | Não há como comparar as palavras: leia a página citada |
| **Lida por você** | Você leu a página e aprovou |

São só pistas, porque uma boa paráfrase troca as palavras. A decisão é sua: leia a página e clique em **Li: a página sustenta a minha frase**.
O programa se lembra disso até você mudar a frase ou a página.

### Sem aspas

**Sem aspas** procura o contrário: frases suas com oito ou mais palavras seguidas iguais às de um PDF do acervo, mas sem aspas, quase sempre esquecidas durante as
anotações. Ficam de fora o que está entre aspas, os blocos, as epígrafes e as notas de rodapé. Clique em **Pesquisar**; leva alguns segundos.

| Situação | O que quer dizer |
|---|---|
| **Sem aspas** | O parágrafo cita a obra, mas o leitor não tem como saber que as palavras não são suas |
| **Sem citar** | O parágrafo cita outra obra, ou nenhuma. As mesmas palavras podem vir de uma fonte mais antiga: olhe antes de corrigir |
| **Aceito** | Você disse que está bem assim: uma expressão comum, o nome de uma lei, uma definição que todos usam |

![Uma frase com as palavras do artigo citado e sem aspas, e as mesmas palavras marcadas na página](images/pt-BR/unquoted.png)

Corrija o texto no editor e volte: a busca se repete sozinha. A comparação é só com os PDFs do seu acervo, no seu computador. Ela não encontra traduções nem frases com as
palavras trocadas, e não substitui o verificador de similaridade de uma universidade ou revista. Se houver no acervo um PDF do seu próprio manuscrito, ele fica de fora.

### Uma citação

Cole o trecho. O aplicativo mostra de que obra e página ele é, e o que está diferente do original. O botão ao lado de **Conferir** diz onde procurar: em todo o
acervo, na obra aberta, nas obras que você cita ou em obras escolhidas a dedo.

Não achar um trecho não prova que ele é falso: pode ser outra edição, outra tradução ou um PDF que é só imagem.

## Acervo

Lista as obras. **Sem número de página** mostra aquelas cuja citação sairia como `p. ?`. **Mais → Tirar da pesquisa** deixa uma obra de fora sem mexer no Zotero nem no PDF; **Obras fora da pesquisa** traz de volta.

Quando algo muda no Zotero ou nas suas pastas, a aba ganha um ponto (**Acervo •**). Clique em **Atualizar**. Dá para continuar pesquisando durante a atualização.

## Sinônimos

O botão **Sinônimos** abre o seu dicionário. Cada linha é um grupo, separado por vírgulas. O aplicativo começa com um exemplo curto: troque pelos termos
da sua área. Não é preciso listar as flexões.

## Dados e cópia de segurança

Tudo fica em `~/.local/share/academic-research`:

| Arquivo | Conteúdo |
|---|---|
| `library.sqlite3` | índice dos PDFs, grifos, cesta, paráfrases aprovadas, páginas corrigidas e dados completados das obras |
| `synonyms.txt` | o seu dicionário |
| `excluded.txt` | obras fora da pesquisa |
| `settings.json` | preferências, com a lista de pastas e arquivos |
| `bib-backups/` | cópias do `.bib`, feitas antes de cada alteração |
| `academic-research.log` | erros |
| `backups/` | cópias de segurança do seu trabalho |

### Cópias de segurança

Os grifos, as anotações, a cesta, a numeração corrigida e os dados completados não podem ser lidos de novo nos PDFs. Por isso o aplicativo os copia para um arquivo pequeno
sempre que algo muda: ficam as 20 últimas cópias e uma de cada mês anterior. Elas estão em **Cópias de segurança…**, no menu.

- **Trazer de volta** acrescenta o que falta. Nada do que você tem agora é retirado ou trocado.
- **Salvar em outro lugar…** faz um arquivo para guardar em outro disco. **Usar outro arquivo…** o traz de volta, inclusive em outro computador.
- Se o arquivo do acervo se danificar, o aplicativo o separa ao abrir, começa um novo e traz de volta a última cópia. Depois, clique em **Atualizar** para ler os PDFs outra vez.

Para uma cópia completa, feche o aplicativo e copie a pasta inteira. Para recomeçar do zero, apague-a: o Zotero, os PDFs e o manuscrito não são afetados.
A variável `ACADEMIC_RESEARCH_HOME` escolhe outra pasta, útil para manter projetos separados.

<kbd>F1</kbd> mostra todos os atalhos.
