# Bot de rotina

Bot pessoal de hábitos e tarefas. Funciona no Telegram, com avisos e texto livre, e também no terminal.

## Avisos (horário de São Paulo)

| Horário | O que chega |
|---|---|
| 8h | Tudo do dia: hábitos, tarefas de hoje e atrasadas |
| 11h, 14h, 17h, 20h, 23h | Tarefas de hoje e atrasadas |
| 10h, 12h, 14h, 16h, 18h e de hora em hora até 23h | Hábitos não feitos |

Item feito para de aparecer. Sem nada pendente, nada é enviado. Para mudar os horários, edite `rotina/avisos.py`; fora do intervalo das 8h às 23h, mude também o agendamento em `template.yaml`.

## Listas e sequência

- "hoje", "amanhã" ou outro dia: hábitos e tarefas daquele dia. Hoje inclui as atrasadas.
- "sem data" ou `/semdata`: só as tarefas sem data.
- "todas": hábitos, tarefas agrupadas por dia e as sem data.
- Só conta sequência de dias o hábito criado com a palavra "sequência". Ex.: `/habito Duolingo com sequência`. Para mudar depois: `/editar N com sequência` ou `/editar N sem sequência`. Para corrigir o total: `/sequencia N DIAS`.

## Usar no terminal

```bash
python3 -m rotina
```

Digite `/ajuda` para ver os comandos. Os dados ficam em `rotina.db`, separados dos dados do Telegram.
Para usar outro arquivo: `python3 -m rotina outro.db`.

## Testar

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/pytest
```

## Publicar na AWS

Precisa da [AWS CLI](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html), da [SAM CLI](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/install-sam-cli.html) e de um bot criado no `@BotFather`.

```bash
aws login --region us-east-2
.venv/bin/python -m scripts.configurar_telegram token   # guarda o token na AWS
.venv/bin/python -m scripts.configurar_telegram id      # mostra o seu ID; mande um oi ao bot antes
scripts/publicar.sh SEU_ID
.venv/bin/python -m scripts.migrar                      # opcional: leva o rotina.db para a AWS
.venv/bin/python -m scripts.configurar_telegram webhook # liga o bot
```

Depois de mudar o código, basta rodar `scripts/publicar.sh SEU_ID` de novo.

Só o texto livre usa o Bedrock e é cobrado por uso. Comandos, botões e avisos não usam IA.

## Estrutura

| Arquivo | Papel |
|---|---|
| `rotina/modelos.py` | Hábito e Tarefa |
| `rotina/datas.py` | Virada do dia, sequência e leitura de datas |
| `rotina/servico.py` | As regras do bot |
| `rotina/avisos.py` | O que avisar em cada hora |
| `rotina/repositorio.py` | O contrato que qualquer banco precisa cumprir |
| `rotina/repositorio_sqlite.py` | O contrato em SQLite (terminal) |
| `rotina/repositorio_dynamodb.py` | O contrato em DynamoDB (AWS) |
| `rotina/comandos.py` | Recebe um texto, devolve uma resposta |
| `rotina/formato.py` | Negrito no Telegram e no terminal |
| `rotina/ia.py` | Transforma texto livre em ações, com o Bedrock |
| `rotina/telegram.py` | Envia mensagens e botões |
| `rotina/lambda_handler.py` | Entrada na AWS: mensagens e avisos |
| `rotina/terminal.py` | Lê do teclado e mostra na tela |
| `template.yaml` | Os recursos da AWS |
| `scripts/` | Publicar, configurar o Telegram e migrar os dados |
