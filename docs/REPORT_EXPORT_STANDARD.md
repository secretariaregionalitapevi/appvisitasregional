# Padrão obrigatório para relatórios PDF e Excel

Este arquivo deve ser lido integralmente **antes** de montar ou alterar qualquer PDF, Excel, CSV imprimível ou relatório exportável deste projeto.

## Referências canônicas

Exceção expressa para a ficha de inscrição DARPE: o arquivo aprovado
`FICHA_INSCRICAO_DARPE.docx` controla integralmente o impresso. Usar o próprio
modelo como fundo e preencher somente seus espaços, sem cabeçalho genérico,
faixas azuis, metadados, rodapé ou campos adicionais. Preservar textos, divisões,
tipografia e áreas de assinatura. Esta regra vale também para reimpressões das
fichas emitidas anteriormente. Os relatórios administrativos continuam sujeitos
ao padrão geral abaixo.

A referência preenchida `FICHA DARPE - LUIZ CARLOS SILVA - BR-22-0673 - VILA DOUTOR CARDOSO.pdf`
fixa a tipografia dos dados: Arial 12 em negrito e maiúsculas na identificação e
endereço; Arial 11 em negrito no telefone e nomes do ministério. Preservar os
títulos, rótulos e declarações do documento aprovado. Local, data, nome e
assinatura na área de voluntariado são obrigatoriamente manuscritos: nunca
preencher esses espaços automaticamente, inclusive em reimpressões.

- PDF: função `generateStandardPdf` em `ColorAdminApp/templates/pages/musicalizacao.html`.
- Excel: função `export_report` em `ColorAdminApp/gem_sync_admin.py`.
- Identidade institucional: `CONGREGAÇÃO CRISTÃ NO BRASIL` e `Regional Itapevi - São Paulo`.

Não criar uma identidade alternativa. Se um relatório antigo divergir deste documento, adequá-lo ao padrão canônico quando ele for alterado.

## Cabeçalho obrigatório do PDF

Usar cabeçalho em três colunas:

1. Coluna esquerda vazia, com a mesma largura da coluna de metadados.
2. Coluna central, centralizada, nesta ordem:
   - `CONGREGAÇÃO CRISTÃ NO BRASIL` — 15 pt, negrito;
   - `Regional Itapevi - São Paulo` — 9 pt;
   - nome do módulo — 11–12 pt, negrito, azul institucional;
   - nome do relatório — 9 pt.
3. Coluna direita com página, emissão, recorte/localidade e **Responsável:** Secretaria Regional da Música. Apenas o rótulo Responsável deve estar em negrito; o valor deve usar texto regular.

Para A4 paisagem, usar como base:

- margens `[28, 100, 28, 34]`;
- colunas laterais com 190–220 pt;
- azul institucional `#1e4b7a`;
- azul claro de apoio `#eaf2f8` para faixas de recorte e resumos.

O rodapé deve informar o módulo/recorte e repetir a paginação ou identificação institucional. Exibir **Impresso por:** seguido do nome do usuário logado, com apenas o rótulo em negrito. O usuário que imprime não deve aparecer como responsável no cabeçalho. Esta regra vale para todos os relatórios, inclusive PDF gerado no navegador e rodapés de impressão do Excel.

## Aproveitamento da página

Exceção solicitada para a papeleta de atendimento do D.A.R.P.E.: usar `Responsável: Secretaria Regional do D.A.R.P.E`, com apenas o rótulo em negrito, na coluna direita logo abaixo de Localidade. Permitir quebra de linha dentro dessa coluna, mantendo o responsável integrado aos metadados. Preservar o cabeçalho em três colunas simétricas, espaçamento legível entre os metadados e o usuário logado apenas em **Impresso por:** no rodapé.

Na impressão da papeleta, ajustar automaticamente a composição à área útil do papel A5 ou A4 escolhido no navegador. Não enviar uma página fixa A4 diretamente ao leitor PDF para imprimir em A5. Preservar todas as páginas, o cabeçalho e o rodapé, sem cortes nem folhas extras.

Exceção solicitada para os PDFs de roteiros de visitas regionais: o valor de **Responsável:** é `Grupo de Visitas Regional`. Preservar a composição institucional e identificar o usuário no rodapé com **Impresso por:**.

- Tabelas devem ocupar a largura útil da página.
- Usar ao menos uma coluna com largura `*` quando a soma de larguras fixas deixar espaço ocioso.
- Não aceitar tabela concentrada à esquerda com grande vazio à direita.
- Escolher retrato ou paisagem conforme o número e o conteúdo das colunas, não por conveniência.
- Antes de concluir, gerar o arquivo e inspecionar cabeçalho, quebra de páginas, alinhamento, legibilidade e áreas vazias.

## Estrutura visual da tabela PDF

- Incluir faixa de contexto/recorte acima da tabela quando aplicável.
- Cabeçalho da tabela com fundo azul institucional, texto branco, negrito e centralizado.
- Alternar linhas brancas e `#f4f6f8`.
- Usar bordas discretas `#c8d1da`/`#d8dee5`.
- Repetir o cabeçalho da tabela em novas páginas (`headerRows: 1`).
- Não quebrar uma linha entre páginas (`dontBreakRows: true`).

## Cabeçalho e acabamento do Excel

- Mesclar a primeira linha por toda a largura do relatório para `CONGREGAÇÃO CRISTÃ NO BRASIL`.
- Usar a segunda linha para `Regional Itapevi - São Paulo` e identificação do módulo.
- Usar a terceira/quarta linha para título, recorte, emissão e **Responsável:** Secretaria Regional da Música. Identificar o usuário logado apenas no rodapé de impressão com **Impresso por:**.
- Aplicar azul institucional `#1e4b7a` tanto no cabeçalho principal quanto nos títulos das colunas.
- Não usar verde nos cabeçalhos de tabelas exportadas; todos os relatórios devem preservar a mesma estética azul.
- Congelar o cabeçalho da tabela, ativar filtro, ocultar gridlines e ajustar todas as larguras.
- Configurar impressão em orientação adequada, `fitToWidth = 1` e repetir o padrão em todas as abas relevantes.

## Validação obrigatória

Antes de entregar uma alteração:

1. Gerar ao menos um arquivo real ou um arquivo construído por teste automatizado.
2. Confirmar que o cabeçalho segue a referência canônica.
3. Confirmar que nenhuma coluna foi cortada e que a tabela usa a largura útil.
4. Confirmar nomes do arquivo, paginação, data/hora, responsável e recorte.
5. Executar os testes relacionados e `python manage.py check`.

## Formato obrigatório de datas

- Datas de execução e logs devem usar exatamente `dd/mm/AAAA HH:mm`.
- Datas pedagógicas de MSA, Método, Hinário, Provas, Escalas e Atividades devem usar `dd/mm/AAAA`, sem horário artificial.
- O banco deve preservar os tipos `date` e `timestamp`; a formatação acontece somente na apresentação/exportação.
- Não exportar datas ISO (`AAAA-mm-dd`) nem depender da formatação automática do Excel ou do navegador.
- Em nomes de arquivo, nos quais `/` e `:` não são permitidos, usar o equivalente seguro `dd_mm_AAAA_HH_mm` (ou `dd_mm_AAAA` quando não houver horário).

### Relatorios de presenca musical

Por solicitacao do usuario, os PDFs de presenca musical usam o titulo Relatório de Presença e a identificacao Impresso por. A faixa de contexto apresenta evento, data, municipios, cargo, situacao e quantidades, com rotulos em negrito. Nomes de download: [RELATÓRIO] TIPO_DO_EVENTO_dd_mm_AAAA, preservando os acentos via filename* UTF-8.

Cabeçalhos PDF: usar **Responsável:** Secretaria Regional da Música. No rodapé, usar **Impresso por:** para o usuário que gera o arquivo, com rótulos em negrito e valores regulares. Preservar campos de responsáveis por pessoas e atividades.

Excecao solicitada para nomes de PDFs de ensaios regionais: [RELATÓRIO] EnR_LOCAL_MMMaa.pdf, usando o local de realizacao e mes/ano do evento (exemplo EnR_ITAPEVI_MAI26).

No relatório unificado, identificar os municípios somente pela coluna lateral colorida, usando `CITY_COLORS`: Caucaia do Alto `#FFE699`, Cotia `#BDD7EE`, Vargem Grande Paulista `#D9E6AE` e Santana de Parnaíba `#D6E1EB` (azul acinzentado). Não adicionar outra linha horizontal com o nome da cidade. Repetir a coluna de identificação quando o bloco continuar em outra página. A legenda J/NJ/SE/EF deve ficar inteira na mesma linha, inclusive EF - Enfermo. Registros antigos como Não informado são apresentados como NJ em vermelho, preservando a prioridade da presença nominal e as demais situações registradas.

O Acompanhamento da Música segue a mesma regra geral de responsabilidade institucional no cabeçalho e usuário logado no rodapé, preservando emissão, recorte e paginação.

Os arquivos anuais integrados do Acompanhamento usam `[RELATÓRIO] INTEGRADO_LOCAL_ANUAL_aa`, com a extensão PDF ou XLSX. Exemplo: `[RELATÓRIO] INTEGRADO_ITAPEVI_ANUAL_26.pdf`. O local acompanha o recorte municipal; para toda a Regional, usar `REGIONAL`.

No PDF de Acompanhamento, o rodapé ocupa uma única linha: à esquerda, `Regional Itapevi - ANO - Município - SP`; à direita, `Impresso por: Nome - Página N`. Nas colunas de eventos, exibir o nome do encontro e, abaixo, a data uma única vez.

### Matriz de instrumentos do D.A.R.P.E.

Por solicitação expressa do usuário, a matriz de orientação de instrumentos preserva a composição do documento fornecido: título integrado, famílias Cordas/Madeiras/Metais com faixas amarela/azul/pêssego, marcações x e observações amarelas. A atualização reúne os antigos setores 4 e 5 no setor 4. Esta exceção se aplica somente ao documento de orientação, não aos relatórios institucionais do painel.
