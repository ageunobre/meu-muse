"""API web + execução das tarefas em segundo plano.

Rotas:
  POST /api/tarefas                 inicia uma tarefa (ou continua uma conversa)
  GET  /api/tarefas/{id}            status, mensagens e aprovação pendente
  POST /api/tarefas/{id}/decisao    aprovar ou negar uma ação sensível
  GET  /api/tarefas/{id}/tela       print atual do navegador da tarefa
  GET/POST/DELETE /api/memorias     o que o agente lembra sobre você
"""
import asyncio
import os
import uuid
from contextlib import asynccontextmanager

from urllib.parse import parse_qs

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from langgraph.types import Command
from pydantic import BaseModel

from . import login, memoria
from .agente import montar_grafo
from .config import DATABASE_URL, MAX_PASSOS, PASTA_DADOS
from .navegador import navegador

RODANDO: set[str] = set()
ERROS: dict[str, str] = {}
_tarefas_bg: set[asyncio.Task] = set()


def _checkpointer():
    """Postgres em produção; SQLite (um arquivo) para hospedagem simples."""
    if DATABASE_URL.startswith("sqlite"):
        from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

        caminho = DATABASE_URL.split("///", 1)[-1]
        return AsyncSqliteSaver.from_conn_string(caminho)
    from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

    return AsyncPostgresSaver.from_conn_string(DATABASE_URL)


@asynccontextmanager
async def ciclo_de_vida(app: FastAPI):
    async with _checkpointer() as saver:
        await saver.setup()  # cria as tabelas do checkpoint na 1ª vez
        app.state.grafo = montar_grafo(saver)
        await navegador.iniciar()
        yield
        await navegador.parar()


app = FastAPI(title="Meu Muse", lifespan=ciclo_de_vida)


@app.middleware("http")
async def exigir_login(request: Request, call_next):
    if request.url.path == "/login" or login.autenticado(request):
        return await call_next(request)
    if request.url.path.startswith("/api/"):
        return JSONResponse({"detail": "Faça login."}, status_code=401)
    return RedirectResponse("/login", status_code=303)


@app.get("/login")
async def tela_login():
    if not login.ativo():
        return RedirectResponse("/", status_code=303)
    return HTMLResponse(login.pagina())


@app.post("/login")
async def fazer_login(request: Request):
    dados = parse_qs((await request.body()).decode("utf-8", "ignore"))
    if login.ativo() and login.senha_ok(dados.get("senha", [""])[0]):
        resp = RedirectResponse("/", status_code=303)
        resp.set_cookie(login.COOKIE, login.token(), max_age=login.VALIDADE, httponly=True, samesite="lax")
        return resp
    await asyncio.sleep(1.5)  # atrasa quem tenta adivinhar a senha
    return HTMLResponse(login.pagina(erro=True), status_code=401)


@app.get("/logout")
async def sair():
    resp = RedirectResponse("/login", status_code=303)
    resp.delete_cookie(login.COOKIE)
    return resp


def _cfg(tid: str) -> dict:
    return {"configurable": {"thread_id": tid}, "recursion_limit": MAX_PASSOS}


async def _rodar(tid: str, entrada) -> None:
    RODANDO.add(tid)
    ERROS.pop(tid, None)
    try:
        await app.state.grafo.ainvoke(entrada, _cfg(tid))
    except Exception as e:
        ERROS[tid] = f"{type(e).__name__}: {e}"
    finally:
        RODANDO.discard(tid)


def _disparar(tid: str, entrada) -> None:
    t = asyncio.create_task(_rodar(tid, entrada))
    _tarefas_bg.add(t)
    t.add_done_callback(_tarefas_bg.discard)


def _texto(conteudo) -> str:
    if isinstance(conteudo, str):
        return conteudo
    return "\n".join(b.get("text", "") for b in conteudo if isinstance(b, dict) and b.get("type") == "text")


class NovaTarefa(BaseModel):
    texto: str
    thread_id: str | None = None


class Decisao(BaseModel):
    decisao: str  # "aprovar" ou "negar"


@app.post("/api/tarefas")
async def criar_tarefa(dados: NovaTarefa):
    tid = dados.thread_id or uuid.uuid4().hex[:12]
    if tid in RODANDO:
        raise HTTPException(409, "Essa tarefa ainda está rodando.")
    _disparar(tid, {"messages": [("user", dados.texto)]})
    return {"thread_id": tid}


@app.get("/api/tarefas/{tid}")
async def ver_tarefa(tid: str):
    snap = await app.state.grafo.aget_state(_cfg(tid))
    if not snap.values:
        if tid in RODANDO:
            return {"status": "rodando", "mensagens": [], "pendente": None, "erro": None}
        raise HTTPException(404, "Tarefa não encontrada.")

    pendentes = [i.value for t in snap.tasks for i in t.interrupts]
    if tid in RODANDO:
        status = "rodando"
    elif pendentes:
        status = "aguardando_aprovacao"
    elif tid in ERROS:
        status = "erro"
    else:
        status = "concluida"

    mensagens = []
    for m in snap.values.get("messages", []):
        if m.type == "human":
            mensagens.append({"de": "voce", "texto": _texto(m.content)})
        elif m.type == "ai":
            texto = _texto(m.content)
            if texto:
                mensagens.append({"de": "agente", "texto": texto})
            for c in getattr(m, "tool_calls", []) or []:
                mensagens.append({"de": "acao", "texto": f"{c['name']}({c['args']})"})
    return {
        "status": status,
        "mensagens": mensagens,
        "pendente": pendentes[0] if pendentes else None,
        "erro": ERROS.get(tid),
    }


@app.post("/api/tarefas/{tid}/decisao")
async def decidir(tid: str, dados: Decisao):
    if dados.decisao not in ("aprovar", "negar"):
        raise HTTPException(400, "Use 'aprovar' ou 'negar'.")
    if tid in RODANDO:
        raise HTTPException(409, "A tarefa está rodando.")
    _disparar(tid, Command(resume=dados.decisao))
    return {"ok": True}


@app.get("/api/tarefas/{tid}/tela")
async def tela(tid: str):
    caminho = os.path.join(PASTA_DADOS, "telas", f"{tid}.png")
    if navegador.tem_aba(tid):
        try:
            aba = await navegador.aba(tid)
            await aba.screenshot(path=caminho)
        except Exception:
            pass
    if not os.path.exists(caminho):
        raise HTTPException(404, "Sem tela ainda.")
    return FileResponse(caminho, media_type="image/png", headers={"Cache-Control": "no-store"})


class NovaMemoria(BaseModel):
    texto: str


@app.get("/api/memorias")
async def ver_memorias():
    return {"itens": memoria.listar()}


@app.post("/api/memorias")
async def adicionar_memoria(dados: NovaMemoria):
    if not memoria.adicionar(dados.texto):
        raise HTTPException(400, "Vazio ou já existe.")
    return {"itens": memoria.listar()}


@app.delete("/api/memorias/{indice}")
async def apagar_memoria(indice: int):
    if not memoria.remover(indice):
        raise HTTPException(404, "Item não encontrado.")
    return {"itens": memoria.listar()}


@app.get("/")
async def inicio():
    return FileResponse(os.path.join(os.path.dirname(__file__), "static", "index.html"))
