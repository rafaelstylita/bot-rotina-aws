# Bot de rotina

Bot pessoal de hábitos e tarefas no Telegram. Ele entende texto livre em português, envia avisos ao longo do dia do que falta fazer e conta a sequência de dias dos hábitos que você escolher. Roda na AWS, com Lambda, DynamoDB e Bedrock, e responde só ao dono.

![Conversa com o bot de rotina no Telegram](docs/capa.png)

## Exemplos

| Mensagem | O que acontece |
|---|---|
| `renovar o certificado do site amanhã` | Cria uma tarefa para amanhã |
| `testar o backup` | Cria uma tarefa sem data |
| `me lembra de revisar o pipeline sexta` | Cria a tarefa "revisar o pipeline" para sexta |
| `hábito novo: ler` | Cria um hábito, que volta todo dia |
| `já fiz o duolingo` | Marca o hábito como feito |
| `a sequência do duolingo é 5` | Corrige o total de dias seguidos |
| `apaga a tarefa de testar o backup` | Mostra o item e pede confirmação por botão |
| `o que tenho amanhã?` | Lista os hábitos e as tarefas de amanhã |

Também há comandos, como `/hoje`, `/tarefa`, `/habito` e `/concluir 3`. A lista completa está em `/ajuda`.

### Avisos

| Horário de São Paulo | O que chega |
|---|---|
| 8h | Hábitos, tarefas de hoje e atrasadas |
| 11h, 14h, 17h, 20h, 23h | Tarefas de hoje e atrasadas |
| 10h, 12h, 14h, 16h, 18h e de hora em hora até 23h | Hábitos não feitos |

Item feito para de aparecer. Sem nada pendente, nada é enviado.

## Arquitetura

```mermaid
flowchart LR
    T[Telegram] -->|webhook| L[Lambda]
    E[EventBridge Scheduler] -->|de hora em hora, 8h às 23h| L
    L --> D[(DynamoDB)]
    L -->|só texto livre| B[Bedrock]
    S[SSM Parameter Store] -->|token e segredo| L
    L -->|resposta ou aviso| T
```

| Recurso | Papel |
|---|---|
| Lambda com Function URL | Recebe as mensagens e roda o bot |
| DynamoDB | Guarda hábitos, tarefas e dias feitos |
| Bedrock (Amazon Nova 2 Lite) | Interpreta o texto livre |
| EventBridge Scheduler | Dispara os avisos |
| SSM Parameter Store | Guarda o token do Telegram e o segredo do webhook, criptografados |
| CloudWatch Logs | Guarda os registros por 14 dias |

### O caminho de uma mensagem

1. O Telegram chama a Function URL, que é pública.
2. O Lambda confere o segredo do webhook e se a mensagem é do dono.
3. O número da mensagem é gravado no DynamoDB, para ignorar repetições.
4. Comandos e botões vão direto para as regras do bot. Texto livre passa antes pelo Bedrock.
5. O código valida, executa, grava no DynamoDB e responde pelo Telegram.

## A decisão principal: a IA escolhe, o código executa

O modelo recebe a mensagem, um calendário e a lista de itens. Ele só pode escolher uma ou mais ações de uma lista fechada, como `criar_tarefa` ou `concluir`, e preencher os dados. Ele não acessa o banco nem escreve a resposta.

O código confere a escolha antes de executar:

- Sem uma pista como "hábito" ou "todo dia" no texto, o item vira tarefa.
- Se a IA puser a data de hoje sem que a pessoa tenha indicado um dia, a data é descartada.
- Se a pessoa citar o número de um item e a IA escolher outro, nada muda.
- Apagar por texto livre sempre exige confirmação.

Essas regras estão em [`rotina/ia.py`](rotina/ia.py). As três primeiras surgiram de erros que apareceram no uso real.

## Rodar no terminal

Precisa só do Python 3.12 ou mais novo. Usa SQLite, sem AWS e sem IA: todo texto sem `/` vira tarefa.

```bash
python3 -m rotina
```

Os dados ficam em `rotina.db`, separados dos dados do Telegram.

## Rodar os testes

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/pytest
```

Não precisa de conta na AWS: o DynamoDB é simulado com o moto, e o Bedrock e o Telegram são substituídos por versões falsas.

## Publicar na sua conta AWS

Você precisa da [AWS CLI](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html), da [SAM CLI](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/install-sam-cli.html), de um bot criado no `@BotFather` e do ambiente `.venv` da seção anterior.

```bash
aws login --region us-east-2

# Pede o token do @BotFather, sem mostrá-lo, e guarda na AWS
.venv/bin/python -m scripts.configurar_telegram token

# Mostra o seu ID; antes, mande um "oi" para o bot
.venv/bin/python -m scripts.configurar_telegram id

# Mostra as mudanças e pede confirmação antes de publicar
scripts/publicar.sh SEU_ID_DO_TELEGRAM

# Liga o bot
.venv/bin/python -m scripts.configurar_telegram webhook
```

- **Token:** não o escreva em arquivos nem na linha de comando. O script pede e guarda no Parameter Store.
- **Região:** o projeto usa `us-east-2` (Ohio). Para mudar, edite `scripts/aws.py` e `scripts/publicar.sh`. O modelo é chamado por um perfil `us.`, então fora dos Estados Unidos também é preciso ajustar o `template.yaml`.
- **Dados do terminal:** para levar o `rotina.db` à AWS, rode `.venv/bin/python -m scripts.migrar` depois de publicar.
- **Atualizações:** depois de mudar o código, rode `scripts/publicar.sh SEU_ID_DO_TELEGRAM` de novo.

## Custo aproximado

Só o texto livre usa IA. Pelos tokens medidos durante o desenvolvimento e pelo preço em Ohio em dezembro de 2026, cada mensagem custa cerca de US$ 0,001. Com 30 por dia, isso dá menos de US$ 1 por mês.

É uma estimativa, não o valor de uma fatura, e o custo por mensagem cresce com a quantidade de itens cadastrados. Os outros serviços devem caber no uso gratuito da AWS, se ele estiver disponível na sua conta.

## Limitações conhecidas

- **A IA erra algumas frases.** "quero ler todo dia" e "ler toda noite" mostram uma lista em vez de criar o hábito. "hábito novo: ler" funciona.
- **Um usuário só.** O bot ignora qualquer outra pessoa.
- **Só texto.** Áudios e imagens não são interpretados, e o texto livre vai até 500 caracteres.
- **Hábitos são diários.** Não há repetição semanal ou mensal.
- **Horários fixos no código.** Os avisos são definidos em `rotina/avisos.py`, e o fuso é o de São Paulo.

## Como foi feito

O código foi escrito com o [Claude Code](https://claude.com/claude-code). As decisões sobre o que o bot deveria fazer, os testes de uso no Telegram e os pedidos de ajuste foram meus.

Contei a história completa neste artigo: [Troquei meu grupo de tarefas no WhatsApp por um bot com IA na AWS](https://builder.aws.com/content/3OCvrApxmMGrmQjPaA3qy5eDgZ1/troquei-meu-grupo-de-tarefas-no-whatsapp-por-um-bot-com-ia-na-aws)

## Licença

[MIT](LICENSE)
