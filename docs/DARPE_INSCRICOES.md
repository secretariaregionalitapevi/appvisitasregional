# Inscrições e fichas do DARPE

O app mobile independente fica em `../APP_FICHA_DARPE`, com a mesma UI/UX do APP_CARTAS: estilos de entrada e formulário reutilizados, administrações agrupadas, busca única da comum, resumo e revisão em diálogo. O painel raiz recebe as emissões pelo mesmo Supabase e usa os componentes `music-management.css` e `MusicManagement.cards` já utilizados nas cartas.

## Acesso

- Formulário público do app independente: `/ficha_darpe/`. O antigo `/darpe/inscricao/` redireciona para esse aplicativo.
- Gestão autenticada: `/darpe/inscricoes/`, também disponível em **Inscrições e fichas** no painel DARPE.
- O acesso municipal exclusivo Música do APP_CARTAS não concede acesso a esta gestão; é necessária permissão da pasta DARPE.

## Fluxo

1. Selecionar Músico, Organista ou Encarregado, município e comum do catálogo regional.
2. Preencher os campos da ficha fornecida e as funções nos atendimentos (Ministério, Atendente, Colaborador, Encarregado, Músico e Organista). A função inicial é preservada; Músico e Organista são mutuamente exclusivos. A consulta opcional ao SAM preenche somente nível e instrumento quando nome completo e comum possuem correspondência sem divergência nesses dados. Nunca retorna CPF, endereço ou telefone do SAM. Os campos continuam sujeitos à conferência.
3. Confirmar a autorização de dados e a declaração de voluntariado, revisar e enviar.

O ministério é preenchido automaticamente ao selecionar a comum no app independente, a partir de `cartas_ministerio_comuns`, exatamente a fonte das cartas. Ancião, cooperador do ofício e encarregados regional/local são reconsultados no servidor e conservados no snapshot antes da emissão. Relação incompleta bloqueia a emissão; o usuário não substitui os nomes por texto livre. A indicação “Sem Cooperador do Ofício” é usada somente se já estiver cadastrada na relação.

4. Baixar o PDF e coletar as assinaturas do voluntário, ancião, cooperador oficial e encarregados regional e local.
5. A secretaria anexa a ficha digitalizada no painel de inscrições ou no cadastro existente. São aceitos PDF, JPG e PNG, de até 20 MB. A etapa passa a **Documento recebido**, sem concluir o cadastro.
6. A secretaria abre o documento e confirma que todas as assinaturas necessárias foram colhidas. Somente então **Concluir cadastro** executa uma transação que confere o vínculo e o armazenamento, registra a autoria e conclui o cadastro. Uma devolução exige motivo, permite enviar uma ficha corrigida e preserva o histórico.

As emissões ficam em `darpe_inscricoes`; emitir o PDF não cria nem conclui um cadastro. Na conclusão com documento conferido, a transação vincula o cadastro existente por CPF/comum (ou nome/comum sem ambiguidade quando o legado não tem CPF) ou cria o novo cadastro oficial. Não sobrescreve os dados pessoais dos registros existentes. Vínculos em outra comum ou correspondências ambíguas são recusados. Município da comum e cidade de residência são campos separados; o território de acesso usa a comum.

Os cadastros existentes recebem o campo de ficha digitalizada e a etapa documental, inicialmente pendente. Sua situação operacional anterior é preservada. Novos cadastros manuais são rascunhos inativos até a conferência da ficha, quando são ativados. Repetir a conclusão é idempotente: não duplica cadastro, auditoria ou contagem. O painel não conta duas vezes a inscrição já vinculada ao cadastro oficial.

O PDF público só pode ser baixado pela sessão que enviou aquela ficha. Administradores precisam de autorização DARPE e território compatível em cada consulta, download e conferência. Os dados enviados são imutáveis, o banco impede duplicidade de CPF/comum em fichas pendentes ou recebidas e registra autor e data da conferência. Repetir o envio na mesma página com os mesmos dados recupera a ficha sem criar outra.

## Banco de dados

Em uma instalação nova, aplicar `067_darpe_inscricoes_publicas.sql` e depois `068_darpe_fichas_assinadas.sql` no Supabase compartilhado pelos dois aplicativos. Se a tabela de inscrições já existe, aplicar somente 068. Essa migração já inclui o complemento mobile de sessão e PDF, cria o bucket privado `darpe-fichas-assinadas` e protege a conclusão por documento e conferência. A cópia equivalente no app independente é `scripts/003_fichas_assinadas.sql`; executar 068 no painel ou 003 no app é suficiente, pois apontam para o mesmo banco. Não reaplicar as migrações antigas depois da nova.

Configurar `DARPE_FICHA_APP_URL` no Django e `ADMIN_PANEL_URL` no app independente para os endereços de produção. Em desenvolvimento os endereços padrão são `http://127.0.0.1:3011/ficha_darpe/` e `http://127.0.0.1:8000/darpe/inscricoes/`.

O painel oferece filtros territoriais, ano, mês, período, origem, função, situação e pesquisa, contadores, gráficos dos quatro agrupamentos e exportações PDF/Excel com o padrão institucional. Os PDFs emitidos originalmente são recuperados do armazenamento privado, com verificação de integridade. As digitalizações também são privadas e cada download revalida a pasta DARPE e o território do alvo.

O SQL pode ser reaplicado. Não expõe a tabela aos papéis `anon` ou `authenticated`; as operações passam pelo servidor com CSRF ativo. O limite de envios por sessão complementa o controle de tráfego da infraestrutura.

## WhatsApp

O fluxo Typebot fornecido pede o WhatsApp do secretário responsável pelas assinaturas. Esse dado foi preservado no formulário e no PDF. Nenhum webhook incorporado ao arquivo foi executado, e esta implementação não envia mensagens automaticamente. Uma futura integração precisa usar um serviço configurado no servidor e ser autorizada antes de enviar mensagens reais.

## Validação

```powershell
python manage.py check
python manage.py test ColorAdminApp.tests.tests_darpe_registration ColorAdminApp.tests.tests_darpe_inscricoes ColorAdminApp.tests.tests_darpe --noinput
node --check static/js/darpe-cadastro-ficha.js
node --check static/js/darpe-registration-dashboard.js
node --check static/js/darpe-signed-form.js
node scripts/validation/test_darpe_inscricoes_sql.mjs
node scripts/validation/test_darpe_assinaturas_sql.mjs
npm.cmd install --prefix tmp/darpe-dashboard-dom --no-save --ignore-scripts --no-audit --no-fund jsdom@26.1.0
node --test ColorAdminApp/tests/js/darpe_registration_dashboard.test.js
```

O teste SQL segue a infraestrutura local de validação já usada pelo projeto: PGlite em `tmp/ministry-sql/node_modules`. Os testes Django usam respostas de banco simuladas e constroem um PDF com dados fictícios em memória para conferir conteúdo, datas e paginação. Uma cópia também foi renderizada para inspeção visual durante a implementação. O PDF mantém os campos e declarações do DOCX fornecido com o cabeçalho institucional obrigatório de `REPORT_EXPORT_STANDARD.md`.

Os testes DOM executam o template Django renderizado e os scripts reais do painel. Cobrem o carregamento dos quatro indicadores, filtros, falha da API, resposta atrasada e compatibilidade com HTML anterior. Em falhas, o painel mantém os cartões e agrupamentos visíveis com valores indisponíveis, sem apresentar contagens fictícias. Os assets do painel usam a mesma versão para impedir mistura entre marcação e JavaScript de revisões distintas.
# Gestão unificada de cadastros e fichas

O painel agrupa pelo município e pela função, independentemente da origem da ficha.
O instrumento e a correspondência exata de nome completo/comum no SAM distinguem
músicos de organistas nos registros antigos. Dados insuficientes permanecem em
Cargo a conferir. CPF e comum identificam os vínculos entre cadastro e nova ficha,
sem mesclar pessoas com CPFs diferentes.

O botão Ações reúne visualização, edição, exclusão e documentos. Aplicar
`scripts/migrations/069_darpe_gestao_processos.sql` para habilitar a escrita.
Edições usam revisão concorrente e guardam o conteúdo anterior na auditoria.
Alterar os dados invalida a conferência atual da ficha e exige receber o documento
assinado novamente. A exclusão é lógica e preserva o histórico e os documentos.
Uma nova ficha assinada para a mesma identidade pode reutilizar o cadastro
arquivado, sem duplicar a pessoa.

Validação: `node scripts/validation/test_darpe_gestao_sql.mjs`, os testes Django de
DARPE e `node --test ColorAdminApp/tests/js/darpe_registration_dashboard.test.js`.
