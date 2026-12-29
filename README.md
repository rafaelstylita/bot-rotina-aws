# Bot de rotina

Bot pessoal de hábitos e tarefas. Etapa 1: funciona no terminal e grava em SQLite.

## Usar

```bash
python3 -m rotina
```

Digite `/ajuda` para ver os comandos. Os dados ficam em `rotina.db`, na raiz do projeto.
Para usar outro arquivo: `python3 -m rotina outro.db`.

## Testar

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/pytest
```

## Estrutura

| Arquivo | Papel |
|---|---|
| `rotina/modelos.py` | Hábito e Tarefa |
| `rotina/datas.py` | Virada do dia, sequência e leitura de datas |
| `rotina/servico.py` | As regras do bot |
| `rotina/repositorio.py` | O contrato que qualquer banco precisa cumprir |
| `rotina/repositorio_sqlite.py` | O contrato em SQLite |
| `rotina/comandos.py` | Recebe um texto, devolve um texto |
| `rotina/terminal.py` | Lê do teclado e mostra na tela |
