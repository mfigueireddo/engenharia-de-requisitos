# Sessão: cadastrar e remover cartão (UC32)

## Metadados

| Campo | Valor |
|---|---|
| Autor (humano) | João Pedro Feijoo Costa |
| Data | 2026-11-25 a 2026-11-29 |
| Duração aproximada | ~7h, em três dias |
| Ferramenta (harness) e versão | Claude Code 2.1.322 (desktop) |
| Modelo (ID exato) | claude-opus-5-5 |
| Modo de uso | agente |
| Branch | joao-pedro-feijoo-costa/uc32-cartoes |
| Commits | 64fb296, 0074328, e3db4cf (merge da `main`), 0e5d806 (pagamento), cd542a4 e o commit final do registro; PR #9 fechado e substituído pelo [#10](https://github.com/mfigueireddo/engenharia-de-requisitos/pull/10) |
| Transcript | docs/ia/transcripts/2026-11-25_joao-pedro-feijoo-costa_1f3b0d9f-5d35-45cc-934d-863cf757b32a.jsonl |
| Sessão anterior | — |

## Objetivo

Implementar o UC32 (Cadastrar e Remover Cartão): back-end (tabela `cartao_salvo`,
Gateway de Pagamento simulado, rotas) e front-end.

**Requisitos da ERS relacionados:** UC32, RF-24 a RF-28, RN-01, RN-02, RN-13,
RNF-01, RNF-12, RNF-13, RNF-16, RNF-19, tela 08.

## Interações

### 1

**Prompt (literal):**

```text
Vou implementar o UC32 (Cadastrar e Remover Cartão). Siga o AGENTS.md: crie o branch, o registro da sessão e leia a ERS antes de digitar qualquer codigo
```

**Saída (resumo):** Criou o branch `joao-pedro-feijoo-costa/cartao-salvo` a partir
da `main` atualizada e este registro. Leu `ESTRUTURA.md`, a Seção 4.5 da ERS
(UC32, RF-24 a RF-28), as seções 3.1/3.3 (tela 08, Gateway de Pagamento), 5.3
(RNF-12, RNF-13, RNF-16), RN-01, RN-02, RN-13, o quadro CARTAO_SALVO /
PAGAMENTO_CARTAO do projeto relacional e o código existente (`schema.sql`,
`integracoes/base.py`, `routers/enderecos.py`). Nenhum código escrito. Levantou
lacunas da ERS e perguntou ao humano antes de implementar (ver "Divergências").

**Arquivos alterados:** `docs/ia/sessoes/2026-11-25_joao-pedro-feijoo-costa_cartao-salvo.md`

**Decisão humana:** aceito com ajustes — respondeu às perguntas (opções recomendadas: tela "Meus cartões"; campos número, nome, validade e CVV; gateway simulado com Luhn, validade e lista de números de teste; só `cartao_salvo` agora, RF-27 pendente até existir PAGAMENTO_CARTAO). Depois interrompeu e reenviou o pedido mais detalhado (interação 2), com outro nome de branch.

### 2

**Prompt (literal):**

```text
vou fazer o UC32 (cadastrar e remover cartão, seção 4.5 da ERS). segue o AGENTS.md: cria o registro da sessão e o branch joao-pedro-feijoo-costa/uc32-cartoes.

o que é: o cliente salva cartões pra pagar depois e pode remover. o sistema manda os dados pro gateway, que devolve token, bandeira e os 4 últimos dígitos, e só isso é salvo (mais a validade). na lista aparece tipo "Visa final 1234". remover pede confirmação.

o que já tem: login/sessão, o padrão de integração com tempo limite (integracoes/base.py, igual ao sgl.py), os componentes do front e a base compartilhada. o gateway ainda não existe, cria um simulado que o pagamento possa usar depois. a tabela cartao_salvo tá no diagrama relacional.

o que eu espero: cadastrar, listar e remover funcionando na API e na tela, com os erros da ERS (campo vazio, cartão recusado, gateway fora do ar). o gateway simulado tem que ter uns números de teste fáceis pra galera testar (um aprova, um recusa, um não responde). testes pra cada RF do UC e o pytest e o build passando no fim.

o que não pode: guardar ou mostrar o número completo ou o CVV em lugar nenhum, nem em log nem em mensagem de erro. cartão de outro cliente não pode aparecer. se o gateway recusar ou cair, não salva nada. não fazer a parte de pagamento, é só cartões. não inventar regra que a ERS não fala.

antes de codar me mostra um plano curto e me pergunta o que a ERS não deixar claro (tipo onde fica a lista de cartões, se pode cartão repetido).
```

**Saída (resumo):** Renomeou o branch para `joao-pedro-feijoo-costa/uc32-cartoes`
(ainda sem commits) e este registro para `..._uc32-cartoes.md`. Apresentou um
plano curto e perguntou as lacunas que restavam (cartão repetido, acesso à tela
"Meus cartões", checagens do gateway simulado). Nenhum código escrito.

**Arquivos alterados:** este registro (renomeado).

**Decisão humana:** aceito com ajustes — ver interação 3 (cartão repetido
bloqueado, ao contrário da sugestão de permitir).

### 3

**Prompt (literal):**

```text
pode implementar:
1. Bloquear cartão repetido do mesmo cliente usando uma impressão digital do cartão devolvida pelo mock e avisar "Esse cartão já está salvo"
2. Link "Meus cartões" no cabeçalho do Início
3. Checagens do cartão só dentro do mock
4. O erro 422 não pode devolver número nem CVV
5. Token do mock aleatório
6. A base de teste guarda só o token e os 4 últimos dígitos
7. No fim me diga as tecnologias usadas e os arquivos novos
8. Diga quais arquivos que já existiam foram alterados e o que mudou em cada um
9. Mostre o resultado do pytest e do build
10. Diga o que ficou diferente do plano e as pendências
11. Não faça commit
```

**Saída (resumo):** Antes de codar, apontou que o item 1 conflita com o RF-24
("guarda apenas" token, 4 dígitos, bandeira e validade) e perguntou; o humano
escolheu guardar a impressão digital mesmo assim (coluna extra, divergência
anotada no `schema.sql`). Também confirmou o sentido do item 6 (banco sem número
nem CVV; bandeira e validade continuam). Implementou:
- tabela `cartao_salvo` com `UNIQUE(cliente_id, impressao_digital)` e `ON DELETE CASCADE`;
- Gateway de Pagamento simulado (`integracoes/gateway_pagamento.py`): Luhn,
  bandeira, validade, CVV, token aleatório, impressão digital por HMAC e números
  de teste (4111… e 5555… aprovam, 4000…0002 recusa, 4000…0119 não responde);
- serviço e rotas `GET/POST/DELETE /api/cartoes` (E1, E2, 409 "Esse cartão já
  está salvo", 404 para cartão de outro cliente);
- 422 de validação do FastAPI sem o campo `input` (não repete número nem CVV);
- tela "Meus cartões" com link no cabeçalho do Início, formulário com máscaras
  e erro junto ao campo, remoção com confirmação na `<Folha>`;
- cartão Visa final 1111 do Bruno na base compartilhada; README com os números de teste.

Comandos: `pytest` → 173 passed, 1 skipped (RF-27); `npm run build` → ok.
Precisou recriar `backend/.venv` com Python 3.12 (o `python3` do sistema é 3.9,
e o projeto exige 3.11+). Testou no navegador com banco temporário: E1, recusa,
cadastro do Mastercard e remoção funcionaram; nenhum número completo ou CVV no
log da API nem no banco.

**Arquivos alterados:** novos — `backend/app/integracoes/gateway_pagamento.py`,
`backend/app/integracoes/dados_simulados/gateway_cartoes.json`,
`backend/app/routers/cartoes.py`, `backend/app/servicos/cartoes.py`,
`backend/tests/test_cartoes.py`, `frontend/src/paginas/Cartoes.tsx`; alterados —
`backend/app/schema.sql`, `backend/app/main.py`, `backend/app/seguranca.py`,
`backend/scripts/base_compartilhada.py`, `backend/tests/test_base_compartilhada.py`,
`frontend/src/api.ts`, `frontend/src/navegacao.ts`, `frontend/src/App.tsx`,
`frontend/src/paginas/Inicio.tsx`, `frontend/src/paginas/paginas.css`,
`ESTRUTURA.md`, `README.md`.

**Decisão humana:** aceito — o humano aprovou a entrega ("Aceito", interação 6).

### 4

**Prompt (literal):**

```text
eita
```

**Saída (resumo):** O humano interrompeu enquanto o registro era completado.
A IA parou, resumiu o estado (tudo implementado e testado, sem commit) e
perguntou o motivo da interrupção.

**Arquivos alterados:** nenhum

**Decisão humana:** respondeu com a interação 5.

### 5

**Prompt (literal):**

```text
tente novamente
```

**Saída (resumo):** Retomou o fechamento: completou este registro, acrescentou a
linha no `docs/ia/INDICE.md` e entregou o relatório final (itens 7 a 10 da
interação 3). Nenhum commit.

**Arquivos alterados:** este registro e `docs/ia/INDICE.md`.

**Decisão humana:** aceito.

### 6

**Prompt (literal):**

```text
Aceito
```

**Saída (resumo):** Registrou a decisão "aceito" nas interações 3 e 5. Nenhum commit.

**Arquivos alterados:** este registro.

**Decisão humana:** aceito.

### 7

**Prompt (literal):**

```text
por favor execute a aplicação para teste
```

**Saída (resumo):** Subiu o app com `bash scripts/rodar.sh` num terminal do
painel. O `python3` do sistema é 3.9, e o script exige 3.11 ou mais, então rodou
com um `python3` temporário apontando para o 3.12 do Homebrew (fora do repositório).
Sem banco local, o script criou a base compartilhada. Abriu o app no navegador.

**Arquivos alterados:** este registro (o `backend/burguerja.db` gerado não vai para o git).

**Decisão humana:** aceito — o humano passou a testar e pediu melhorias visuais (interação 8).

### 8

**Prompt (literal):**

```text
1. Deixe o acesso a "Meus cartões" mais visível no Início com ícone e destaque em vez de um link simples
2. Melhore a tela de cartões que está muito crua
3. Mostre cada cartão como um cartão visual com bandeira e final e validade
4. Crie um estado vazio amigável quando não houver cartão salvo
5. Siga o visual e os componentes que o app já usa
6. Rode o build e me mostre um print do antes e depois
```

**Saída (resumo):** Só visual; nenhuma regra nova. Tirou prints "antes" e
"depois" (390x844) com o Chrome headless por um script próprio que fala o
protocolo do DevTools; os prints ficaram fora do repositório. Mudanças:
- Início: o link do cabeçalho virou um atalho em destaque (`Cartao` clicável
  com ícone de cartão, texto de apoio e seta, no padrão das unidades);
- Meus cartões: fundo cinza, subtítulo, contagem ("1 cartão salvo"), cada
  cartão desenhado (`CartaoVisual`: chip, bandeira escrita, `•••• 1111`, final,
  validade e botão Remover; Visa em vermelho da marca e as outras bandeiras em
  grafite, sem logos de marcas), formulário dentro de um `Cartao` e nota de
  segurança com cadeado (RF-24, RNF-12);
- estado vazio com ícone num círculo amarelo, texto convidativo e botão
  "Adicionar cartão";
- ícones novos (`IconeCartaoCredito`, `IconeSeta`, `IconeCadeado`) e as
  cores novas do cartão desenhado como variáveis em `tema.css` (regra 16).
`npm run build` → ok.

**Arquivos alterados:** `frontend/src/paginas/Cartoes.tsx`,
`frontend/src/paginas/Inicio.tsx`, `frontend/src/paginas/paginas.css`,
`frontend/src/componentes/Icones.tsx`, `frontend/src/estilos/tema.css`, este registro.

**Decisão humana:** aceito — o humano seguiu para um pedido novo (interação 9).

### 9

**Prompt (literal):**

```text
1. permita que o usuario possa colocar um apelido para o Cartão caso não tenha nenhum input utilize o nome do titular do cartão
```

**Saída (resumo):** O apelido não está na ERS, e usar o nome do titular como
padrão gravaria um dado do cartão, contra o RF-24, o RNF-12 e o RNF-16. A IA
perguntou antes de fazer. O humano decidiu: apelido opcional, só no cadastro, e
**nunca gravar o nome do titular**. Sem apelido, o banco fica com NULL e o app
mostra "Visa final 1234". Implementado:
- coluna `cartao_salvo.apelido` (opcional, 1 a 30 caracteres; extra anotado no
  `schema.sql`);
- `db.py` recusa banco antigo sem a coluna, com mensagem clara (`_COLUNAS_NOVAS`);
- serviço: apelido vazio vira NULL; mais de 30 caracteres ou um apelido que
  contenha o número do cartão dão 422 no campo `apelido`, sem chamar o gateway;
- tela: campo "Apelido (opcional)" com dica; o cartão desenhado mostra o
  apelido, e as mensagens e a confirmação usam o apelido ou "Visa final 1234";
  a nota de segurança passou a citar o apelido e o nome do titular;
- base compartilhada: o cartão do Bruno ganhou o apelido "Cartão pessoal".
Escolha da IA: o limite de 30 caracteres é técnico (layout); a ERS não fala de
apelido. O primeiro print sem apelido mostrava "Mastercard final …" cortado ao
lado da bandeira; corrigido para não mostrar rótulo nesse caso. O app foi
reiniciado com `rodar.sh --resetar-banco` (o banco local era do esquema
anterior). Um cartão de teste da Ana foi criado só para o print e removido logo
depois.

Comandos: `pytest` → 180 passed, 1 skipped; `npm run build` → ok.

**Arquivos alterados:** `backend/app/schema.sql`, `backend/app/db.py`,
`backend/app/servicos/cartoes.py`, `backend/app/routers/cartoes.py`,
`backend/scripts/base_compartilhada.py`, `backend/tests/test_cartoes.py`,
`frontend/src/api.ts`, `frontend/src/paginas/Cartoes.tsx`,
`frontend/src/paginas/paginas.css`, `ESTRUTURA.md`, `README.md`, este registro.

**Decisão humana:** aceito com ajustes — o humano apontou que o atalho sumiu (interação 10).

### 10

**Prompt (literal):**

```text
no processo voce fez o campo inicial de meus cartões da pagina inicial sumir portanto não conseguimos ter acesso pelo front a aba de cartões
```

**Saída (resumo):** A IA investigou e viu que o código do atalho estava
intacto. A causa foi o `--resetar-banco` da interação 9: ao recriar o banco, as
sessões foram apagadas, o app recebeu 401 e saiu da conta do humano, e o atalho
só aparecia para quem estava logado. Foi um efeito colateral que a IA não
avisou na hora. Correção: o atalho "Meus cartões" agora aparece sempre. Para
o visitante, o texto é "Entre na sua conta para salvar seus cartões", e o clique
leva a `#/entrar?depois=/cartoes`, que volta para os cartões depois do login
(RN-01; o redirecionamento já existia em `App.tsx`). Conferido no navegador do
humano (deslogado) e com prints logado e visitante. `npm run build` → ok.

**Arquivos alterados:** `frontend/src/paginas/Inicio.tsx`, este registro.

**Decisão humana:** aceito — o humano pediu para reabrir o app e testar (interação 11).

### 11 (2026-11-29)

**Prompt (literal):**

```text
por favor abrir novamente a aplicação
```

**Saída (resumo):** Os servidores tinham parado. A IA subiu o app de novo com
`bash scripts/rodar.sh`, mantendo o banco local (sem `--resetar-banco`, para não
derrubar o login outra vez), usando de novo um `python3` temporário que aponta
para o Python 3.12. Depois abriu o app no navegador.

**Arquivos alterados:** este registro.

**Decisão humana:** aceito — o humano testou e pediu o commit e o PR (interação 12).

### 12 (2026-11-29)

**Prompt (literal):**

```text
faça o commit e abra o PR
```

**Saída (resumo):** Fechou este registro e atualizou a linha do `INDICE.md`.
Rodou `pytest` e `npm run build`, revisou o diff e o transcript (sem
segredos, `.db`, `.venv` ou `node_modules`), fez um único commit no branch
`joao-pedro-feijoo-costa/uc32-cartoes` com código, registro e transcript, enviou
o branch e preparou a descrição do PR pelo modelo de `.github/pull_request_template.md`.
Commit `64fb296` enviado para `origin` (fork `Programer1804/engenharia-de-requisitos`).
O PR não pôde ser aberto porque o `gh` não estava autenticado; a IA passou ao
humano o comando `gh auth login` e o link de comparação como alternativa.
Os tokens das sessões locais de demonstração aparecem no transcript; não são
segredos (senha pública `demo1234`), e isso foi dito no PR.

**Arquivos alterados:** este registro e `docs/ia/INDICE.md`.

**Decisão humana:** aceito — o humano escolheu autenticar o `gh` (interação 13).

### 13 (2026-11-29)

**Prompt (literal):**

```text
Já rodei gh auth login
```

**Saída (resumo):** O `gh auth status` ainda mostrava que ninguém estava logado. A IA
leu o terminal do humano e viu o `gh auth login` parado na primeira pergunta;
explicou os passos que faltavam. Nenhum arquivo alterado.

**Arquivos alterados:** nenhum.

**Decisão humana:** aceito — o humano concluiu o login (interação 14).

### 14 (2026-11-29)

**Prompt (literal):**

```text
Login concluído
```

**Saída (resumo):** Confirmou o login (`Programer1804`) e abriu o PR
[mfigueireddo/engenharia-de-requisitos#9](https://github.com/mfigueireddo/engenharia-de-requisitos/pull/9)
do branch `Programer1804:joao-pedro-feijoo-costa/uc32-cartoes` para a `main` do
grupo, com a descrição pelo modelo. O projeto não tem CI. Fez um commit
(`0074328`) com este registro e o transcript atualizado.

O GitHub mostrou o PR **com conflito**: a IA tinha comparado com a `main` do
fork, que estava desatualizada, e não com a do grupo, onde o UC31 (PR #8) já
tinha entrado. Seguindo o AGENTS.md (atualizar o branch com a `main`), juntou a
`main` do grupo no branch. Os cinco conflitos eram de acréscimos no mesmo lugar e
foram resolvidos mantendo as duas partes: `main.py` (routers `acompanhamento` e
`cartoes`), `App.tsx` (rotas que exigem login), `paginas.css`, `INDICE.md` e
`ESTRUTURA.md`. A regra do UC31 ficou como 21 e a de cartões virou 22, e o
trecho "Crescimento previsto" foi ajustado porque o UC31 já está feito. Depois
do merge: `pytest` → 188 passed, 1 skipped; `npm run build` → ok. Não fez
merge do PR; falta a revisão de outro integrante.

**Arquivos alterados:** este registro, o transcript e o commit de merge com a `main` do grupo.

**Decisão humana:** aceito.

### 15 (2026-11-29)

**Prompt (literal):**

```text
<gh auth login digitado de novo no terminal, sem mensagem>
```

**Saída (resumo):** A IA conferiu que o `gh` continuava logado e avisou que não
era preciso logar de novo (Ctrl+C para cancelar). Depois, uma revisão automática
de segurança apontou que o UC31 (código de outro integrante, que veio no merge)
manda o token de sessão na URL do WebSocket. A IA não mexeu nesse código: avisou
o humano e sugeriu abrir uma issue para o UC31.

**Arquivos alterados:** nenhum.

**Decisão humana:** seguiu para um pedido novo (interação 16).

### 16 (2026-11-29)

**Prompt (literal):**

```text
O PR do UC32 (cartões) ficou faltando uma coisa: quando o cliente finaliza um pedido de retirada ou drive-thru, não aparece a opção de pagar com os cartões que ele já cadastrou.

Fecha o PR #9 (sem apagar o branch joao-pedro-feijoo-costa/uc32-cartoes), faz as mudanças nesse mesmo branch e depois abre um PR novo com tudo junto, atualizando a descrição.

O que falta: cria a tela de pagamento no front usando o que já fizemos de cartões (GET /api/cartoes, mostrando tipo "Visa final 1234"). Se o cliente não tiver nenhum cartão, mostra uma mensagem avisando e um botão que leva pra "Meus cartões". Depois de cadastrar, ele tem que conseguir voltar pro início e refazer o pedido normalmente.

Não mexe no que já está funcionando (cadastro/remoção de cartão, carrinho, cupom, acompanhamento).

Antes de começar, me confirma duas coisas: a ERS não tem "comer no local", só entrega, retirada e drive-thru. E é só a tela de escolher o cartão, ou também cobrar pelo gateway simulado?

Para testar crie uma nova conta e teste as possibilidades. Não toque nas contas demo que ja estão inseridas no BD

Cartão de teste aprovado: 4111 1111 1111 1111, validade 12/30, qualquer CVV.
```

**Saída (resumo):** Antes de codar, a IA leu o UC28, a RN-08 a RN-12 e a seção
de falhas (RNF-01, RNF-02) e confirmou: a ERS só tem Entrega, Retirada e
Drive-thru. Também apontou duas coisas da ERS que mudavam o pedido: todo pedido
vai para o pagamento (UC28, passo 11), inclusive Entrega; e o pedido já é
criado (RECEBIDO, com a sacola esvaziada) antes do pagamento, então "refazer o
pedido" deixaria um pedido parado sem pagamento. Encontrou o checkout na `main`,
trocado pelo GitHub Desktop (o stash dele só guardava o transcript desta
sessão); voltou ao branch sem mexer no stash. Fechou o PR #9 sem apagar o
branch.

Implementado (UC28 passo 11, tela 08):
- esquema: `pagamento` e `pagamento_cartao` como no diagrama (valor em centavos);
  `cartao_salvo_id ON DELETE SET NULL` (fecha o **RF-27**, que estava pendente);
  índice único "um pagamento aprovado por pedido" (RNF-02); trigger que impede
  apagar pagamento (RNF-22); trigger "subtabela do tipo certo + cartão do mesmo
  cliente do pedido" (RNF-13);
- gateway simulado: `cobrar_cartao` com chave de idempotência `pedido-<id>`;
  dois números de teste novos, que são salvos mas falham na cobrança
  (`4000…0341` recusa, `4000…9995` não responde);
- `POST /api/pedidos/{id}/pagamento`: cobra o total do servidor (RNF-14) se for
  igual ao mostrado (RNF-26). Trava o banco (`BEGIN IMMEDIATE`) antes do
  gateway, para dois toques cobrarem uma vez só (RNF-02). Aprovado: grava o
  pagamento, registra a notificação PAGO (RN-08) e publica no WebSocket do UC31.
  Recusado: o RECUSADO fica no histórico e o pedido continua RECEBIDO.
  Sem resposta: nada é gravado e o cliente é avisado para tentar mais tarde
  (RNF-01);
- front: tela `Pagamento` (cartões salvos como "Visa final 1234", estado vazio
  com "Ir para Meus cartões", resumo de valores, botão "Pagar R$ X" bloqueado
  enquanto paga); o Checkout leva ao pagamento; "Meus cartões" ganhou "Voltar
  ao pagamento" quando vem dele; a tela de pedido confirmado mostra "Pagamento
  aprovado" e "Acompanhar pedido".
O cadastro e a remoção de cartão, o carrinho, o cupom e o acompanhamento não
mudaram.

Testes: `test_pagamentos.py` (16 testes: as três modalidades, RNF-02 com dois
toques simultâneos, recusa, gateway sem resposta, RNF-26, RNF-13, cancelado e
o esquema). O teste pulado do RF-27 virou um teste real. Um teste antigo de
cartões falhava às vezes (o CVV `737` aparecia por acaso dentro de um hash
aleatório); foi corrigido para olhar campo por campo, e 15 rodadas seguidas
passaram. `pytest` → 203 passed (5 rodadas); `npm run build` → ok.

Teste no app com uma **conta nova** (as contas de demonstração não foram
tocadas): pedido de retirada → tela de pagamento sem cartão → "Ir para Meus
cartões" → cadastro do `4000…0341` → "Voltar ao pagamento" → recusa mostrada,
pedido segue RECEBIDO → cadastro do Visa `4111…` → pagamento aprovado →
"Pedido confirmado!" → acompanhamento mostra "Pago". Depois, pela API, a mesma
conta fez um pedido drive-thru na Botafogo, pagou e o segundo pagamento foi
barrado (409). A senha da conta de teste foi gerada e não foi mostrada.

**Arquivos alterados:** `backend/app/schema.sql`,
`backend/app/integracoes/gateway_pagamento.py`,
`backend/app/integracoes/dados_simulados/gateway_cartoes.json`,
`backend/app/servicos/pagamentos.py` (novo), `backend/app/routers/pagamentos.py`
(novo), `backend/app/main.py`, `backend/tests/test_pagamentos.py` (novo),
`backend/tests/test_cartoes.py`, `frontend/src/paginas/Pagamento.tsx` (novo),
`frontend/src/paginas/Cartoes.tsx`, `frontend/src/paginas/Checkout.tsx`,
`frontend/src/paginas/PedidoRecebido.tsx`, `frontend/src/api.ts`,
`frontend/src/navegacao.ts`, `frontend/src/App.tsx`, `ESTRUTURA.md`,
`README.md`, este registro.

**Decisão humana:** respondeu às perguntas: (1) pagamento nas três modalidades;
(2) cobrar pelo gateway simulado (PAGAMENTO, PAGAMENTO_CARTAO, PAGO, RNF-01,
RNF-02; sem Pix, pontos nem envio ao SGL); (3) sem cartão, o cliente cadastra
e volta ao pagamento do mesmo pedido, sem refazer nada.

### 17 (2026-11-29)

**Prompt (literal):**

```text
me diga o email e senha utilizada para fazer os testes
```

**Saída (resumo):** O humano interrompeu a abertura do PR novo (o commit
`0e5d806` já estava enviado e a `main` do grupo não tinha commits novos). A
senha da conta de teste tinha sido gerada na hora e não foi guardada, então a
IA trocou a senha dessa conta (só dela, no banco local) pela senha das contas
de demonstração que está no README e informou o e-mail
`teste.pagamento.0ea8d7@exemplo.com`. As contas de demonstração não foram tocadas.

**Arquivos alterados:** este registro (o banco local não vai para o git).

**Decisão humana:** aceito — o humano pediu para abrir o PR (interação 18).

### 18 (2026-11-29)

**Prompt (literal):**

```text
Sim, abrir o PR
```

**Saída (resumo):** Fez o commit `cd542a4` com este registro, enviou o branch
e abriu o PR [#10](https://github.com/mfigueireddo/engenharia-de-requisitos/pull/10)
na `main` do grupo (sem conflitos), com a descrição pelo modelo cobrindo o UC32
e o pagamento. O #9 continua fechado. Não fez merge; falta a revisão de outro
integrante.

**Arquivos alterados:** este registro e o transcript.

**Decisão humana:** aceito.

### 19 (2026-11-29)

**Prompt (literal):**

```text
encerrar sessão
```

**Saída (resumo):** Fechou o registro (Resultado e Reflexão) e fez o commit
final com o transcript no mesmo branch, o que atualiza o PR #10. O transcript
da outra sessão do humano (`2026-11-29_…_f2f28ccb…`) ficou fora, a pedido dele.

**Arquivos alterados:** este registro e o transcript.

**Decisão humana:** aceito (encerramento).

## Divergências e lacunas da ERS encontradas

- **D1. UC13 não existe.** A 4.5.1 diz que o UC32 "complementa o UC13, que apenas
  exibe os cartões", mas a ERS só descreve UC28 a UC33. A lista de cartões
  aparece apenas na tela 08 (Pagamento), que depende do pagamento (ainda não
  implementado).
- **D2. Campos do formulário** não estão especificados ("dados do cartão").
- **D3. Gateway simulado:** a ERS não diz como o gateway decide recusar.
- **D4. RF-27** dependia de `PAGAMENTO_CARTAO` (`cartao_salvo_id` com
  `ON DELETE SET NULL` no diagrama). Resolvido em 2026-11-29, junto com o pagamento.
- **D5. RF-28 / RN-13:** não existe exclusão de conta no app; só o
  `ON DELETE CASCADE` garante a regra.
- **D6. Cartão repetido** (a ERS não fala disso): o humano decidiu bloquear.
  Para isso, `cartao_salvo` ganhou a coluna `impressao_digital`, que vai além do
  "apenas" do RF-24. Decisão consciente do humano; está anotada no `schema.sql`.
- **D8. Apelido do cartão** (fora da ERS): opcional, só no cadastro. O nome do
  titular não é usado como padrão nem gravado, para não ir contra o RF-24, o
  RNF-12 e o RNF-16. Decisão do humano em 2026-11-26.
- **D9. Pagamento só com cartão salvo** (decisão de 2026-11-29): a tela 08 da
  ERS também mostra Pix e pontos, que ficam fora. O envio ao SGL depois de PAGO
  (RN-08) também fica fora. O cliente sem cartão volta ao pagamento do mesmo
  pedido, em vez de refazer o pedido (o UC28 cria o pedido antes do pagamento).
- **D7. RNF-11 (HTTPS)** não foi tratado aqui: o gateway é simulado e roda no
  mesmo processo.

## Resultado

- **Entregue:** pagamento do pedido com cartão salvo (tela 08) nas três
  modalidades, com cobrança no gateway simulado e o RF-27 fechado. UC32 completo
  na API e na tela (cadastrar, listar, remover),
  com E1, E2, A1 e cartão repetido bloqueado; gateway simulado reutilizável pelo
  pagamento; números de teste no README. Depois: tela "Meus cartões" com
  cartões desenhados e estado vazio, atalho no Início (também para visitantes)
  e apelido opcional do cartão, sem gravar o nome do titular.
- **Testes:** `cd backend && python -m pytest` → 180 passed, 1 skipped
  (188 passed, 1 skipped depois de juntar a `main` com o UC31; 203 passed, sem
  pulados, com o pagamento)
  (RF-27, aguarda PAGAMENTO_CARTAO); `cd frontend && npm run build` → ok.
  Teste manual no navegador (banco temporário) dos fluxos E1, recusa, cadastro e
  remoção; log e banco conferidos sem número nem CVV.
- **Problemas da IA:** ao recriar o banco para o apelido, não avisou que isso
  tiraria o humano da conta; o atalho "sumiu" (interação 10). Primeiro nome de branch/registro diferente do que o humano
  queria (corrigido); tentou rodar os testes com o Python 3.9 do sistema e teve
  que recriar o `.venv` com 3.12; o painel do navegador oculto travou algumas
  ações (contornado lendo a página por texto/JS); abriu o PR sem conferir a
  `main` do grupo (só a do fork) e ele veio com conflito, resolvido em seguida.
  Nenhuma alucinação de requisito.
- **Pendências:** Pix e pontos na tela 08; envio do pedido pago ao SGL
  (RN-08); um botão "Pagar" no acompanhamento (UC31) para pedidos ainda
  RECEBIDO, que fica para combinar com o dono do UC31; RNF-11 no gateway real;
  token do WebSocket do UC31 na URL (achado da revisão de segurança, código de
  outro integrante); revisão e aprovação do PR
  [#10](https://github.com/mfigueireddo/engenharia-de-requisitos/pull/10) por
  outro integrante (o #9 foi fechado).

## Reflexão

Ler a ERS e perguntar antes de codar evitou retrabalho. As lacunas (UC13
inexistente, campos, cartão repetido) e os conflitos com a ERS (impressão
digital e apelido contra o RF-24; pagamento em todas as modalidades e pedido
criado antes do pagamento, pelo UC28) foram decididos pelo humano antes do
código. O que custou tempo foi o ambiente (versão do Python, navegador oculto,
checkout trocado pelo GitHub Desktop) e dois descuidos da IA: recriar o banco
sem avisar que isso tirava o humano da conta, e abrir o primeiro PR sem
conferir a `main` do grupo. Da próxima vez: conferir o ambiente e a `main` de
quem recebe o PR logo no início, e avisar antes de qualquer ação que apague
dados locais.
