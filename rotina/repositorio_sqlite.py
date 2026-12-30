"""O contrato do banco implementado em SQLite. Todo o SQL do projeto fica aqui."""

import sqlite3
from datetime import date, datetime, time
from pathlib import Path

from rotina.modelos import Habito, Item, Tarefa

# AUTOINCREMENT garante que o número de um item apagado nunca seja reutilizado.
_TABELAS = """
CREATE TABLE IF NOT EXISTS itens (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    tipo         TEXT NOT NULL CHECK (tipo IN ('habito', 'tarefa')),
    nome         TEXT NOT NULL,
    virada       TEXT,
    data         TEXT,
    concluida_em TEXT,
    grupo        INTEGER,
    sequencia    INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS conclusoes (
    habito_id INTEGER NOT NULL,
    dia       TEXT NOT NULL,
    PRIMARY KEY (habito_id, dia)
);
"""


class RepositorioSQLite:
    def __init__(self, caminho: str | Path):
        self._con = sqlite3.connect(caminho)
        self._con.row_factory = sqlite3.Row
        self._con.executescript(_TABELAS)
        colunas = {linha["name"] for linha in self._con.execute("PRAGMA table_info(itens)")}
        if "grupo" not in colunas:  # Banco criado antes de existirem grupos.
            self._con.execute("ALTER TABLE itens ADD COLUMN grupo INTEGER")
        if "sequencia" not in colunas:  # Antes, todo hábito contava sequência.
            self._con.execute(
                "ALTER TABLE itens ADD COLUMN sequencia INTEGER NOT NULL DEFAULT 1"
            )

    def fechar(self) -> None:
        self._con.close()

    def criar_habito(
        self, nome: str, virada: time, conta_sequencia: bool = False
    ) -> Habito:
        with self._con:
            cursor = self._con.execute(
                "INSERT INTO itens (tipo, nome, virada, sequencia) VALUES ('habito', ?, ?, ?)",
                (nome, virada.isoformat(), conta_sequencia),
            )
        return Habito(cursor.lastrowid, nome, virada, conta_sequencia=conta_sequencia)

    def criar_tarefa(self, nome: str, data: date | None) -> Tarefa:
        with self._con:
            cursor = self._con.execute(
                "INSERT INTO itens (tipo, nome, data) VALUES ('tarefa', ?, ?)",
                (nome, _para_texto(data)),
            )
        return Tarefa(cursor.lastrowid, nome, data)

    def listar_tudo(self) -> list[Item]:
        """Inclui as tarefas concluídas. Usado para migrar para outro banco."""
        return [_para_item(linha) for linha in self._con.execute("SELECT * FROM itens ORDER BY id")]

    def ultimo_numero(self) -> int:
        """O maior número já usado, mesmo que o item tenha sido apagado."""
        linha = self._con.execute(
            "SELECT seq FROM sqlite_sequence WHERE name = 'itens'"
        ).fetchone()
        return linha["seq"] if linha else 0

    def buscar(self, item_id: int) -> Item | None:
        linha = self._con.execute("SELECT * FROM itens WHERE id = ?", (item_id,)).fetchone()
        return _para_item(linha) if linha else None

    def listar_habitos(self) -> list[Habito]:
        linhas = self._con.execute("SELECT * FROM itens WHERE tipo = 'habito' ORDER BY id")
        return [_para_item(linha) for linha in linhas]

    def listar_tarefas_abertas(self) -> list[Tarefa]:
        linhas = self._con.execute(
            "SELECT * FROM itens WHERE tipo = 'tarefa' AND concluida_em IS NULL ORDER BY id"
        )
        return [_para_item(linha) for linha in linhas]

    def salvar(self, item: Item) -> None:
        with self._con:
            if isinstance(item, Habito):
                self._con.execute(
                    "UPDATE itens SET tipo = 'habito', nome = ?, virada = ?, grupo = ?,"
                    " sequencia = ?, data = NULL, concluida_em = NULL WHERE id = ?",
                    (
                        item.nome, item.virada.isoformat(), item.grupo,
                        item.conta_sequencia, item.id,
                    ),
                )
            else:
                self._con.execute(
                    "UPDATE itens SET tipo = 'tarefa', nome = ?, data = ?, concluida_em = ?,"
                    " virada = NULL, grupo = NULL WHERE id = ?",
                    (item.nome, _para_texto(item.data), _para_texto(item.concluida_em), item.id),
                )

    def apagar(self, item_id: int) -> None:
        with self._con:
            self._con.execute("DELETE FROM conclusoes WHERE habito_id = ?", (item_id,))
            self._con.execute("DELETE FROM itens WHERE id = ?", (item_id,))

    def conclusoes(self, habito_id: int) -> set[date]:
        linhas = self._con.execute(
            "SELECT dia FROM conclusoes WHERE habito_id = ?", (habito_id,)
        )
        return {date.fromisoformat(linha["dia"]) for linha in linhas}

    def marcar(self, habito_id: int, dia: date) -> None:
        with self._con:
            self._con.execute(
                "INSERT OR IGNORE INTO conclusoes (habito_id, dia) VALUES (?, ?)",
                (habito_id, dia.isoformat()),
            )

    def desmarcar(self, habito_id: int, dia: date) -> None:
        with self._con:
            self._con.execute(
                "DELETE FROM conclusoes WHERE habito_id = ? AND dia = ?",
                (habito_id, dia.isoformat()),
            )


def _para_texto(valor: date | datetime | None) -> str | None:
    return valor.isoformat() if valor else None


def _para_item(linha: sqlite3.Row) -> Item:
    if linha["tipo"] == "habito":
        return Habito(
            linha["id"],
            linha["nome"],
            time.fromisoformat(linha["virada"]),
            linha["grupo"],
            bool(linha["sequencia"]),
        )
    return Tarefa(
        linha["id"],
        linha["nome"],
        date.fromisoformat(linha["data"]) if linha["data"] else None,
        datetime.fromisoformat(linha["concluida_em"]) if linha["concluida_em"] else None,
    )
