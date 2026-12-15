"""Memória permanente do usuário: uma lista curta de fatos e preferências.

Fica em dados/memoria.json (pasta que sobrevive a reinícios do Docker).
Com poucas dezenas de itens, mandar tudo para o modelo é simples e barato.
Quando crescer, troque por busca semântica com pgvector.
"""
import json
import os
import threading

from .config import PASTA_DADOS

_ARQ = os.path.join(PASTA_DADOS, "memoria.json")
_trava = threading.Lock()
LIMITE_ITENS = 50
LIMITE_TAMANHO = 300


def listar() -> list[str]:
    try:
        with open(_ARQ, encoding="utf-8") as f:
            dados = json.load(f)
        return [str(x) for x in dados] if isinstance(dados, list) else []
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def _salvar(itens: list[str]) -> None:
    tmp = _ARQ + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(itens, f, ensure_ascii=False, indent=1)
    os.replace(tmp, _ARQ)


def adicionar(fato: str) -> bool:
    fato = " ".join(fato.split())[:LIMITE_TAMANHO]
    if not fato:
        return False
    with _trava:
        itens = listar()
        if fato.lower() in (i.lower() for i in itens):
            return False
        itens.append(fato)
        _salvar(itens[-LIMITE_ITENS:])
        return True


def remover(indice: int) -> bool:
    with _trava:
        itens = listar()
        if 0 <= indice < len(itens):
            itens.pop(indice)
            _salvar(itens)
            return True
        return False


def como_texto() -> str:
    itens = listar()
    if not itens:
        return ""
    linhas = "\n".join(f"- {i}" for i in itens)
    return (
        "\n\nO QUE VOCÊ JÁ SABE SOBRE O USUÁRIO (use só quando ajudar na tarefa; "
        "não repita isso para ele sem necessidade):\n" + linhas
    )
