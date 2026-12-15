"""Ferramentas que o agente pode usar.

Para criar uma ferramenta nova: escreva uma função com @tool e uma docstring
clara (o modelo lê a docstring para decidir quando usar) e coloque na lista
FERRAMENTAS. Se ela fizer algo irreversível (pagar, enviar, apagar), coloque
o nome também em SENSIVEIS: o agente vai parar e pedir sua aprovação antes.
"""
import base64
import os
from urllib.parse import parse_qs, quote_plus, urlparse

from langchain_core.runnables import RunnableConfig
from langchain_core.tools import tool

from . import memoria
from .config import PASTA_DADOS
from .navegador import navegador

LIMITE_TEXTO = 4000  # caracteres de cada página enviados ao modelo


def _tid(config: RunnableConfig) -> str:
    return config["configurable"]["thread_id"]


SINAIS_BLOQUEIO = (
    "não sou um robô", "nao sou um robo", "i'm not a robot", "captcha",
    "unusual traffic", "tráfego incomum", "access denied", "acesso negado",
    "hubo un error accediendo", "verify you are human", "are you a robot",
    "request blocked", "attention required",
)


def _bloqueada(texto: str) -> bool:
    t = texto.lower()[:3000]
    return any(s in t for s in SINAIS_BLOQUEIO)


async def _resumo(aba) -> str:
    try:
        texto = await aba.inner_text("body", timeout=10000)
    except Exception:
        texto = ""
    texto = "\n".join(l.strip() for l in texto.splitlines() if l.strip())
    cab = f"URL: {aba.url}\nTítulo: {await aba.title()}\n"
    if _bloqueada(texto) or len(texto) < 80:
        return cab + ("PÁGINA BLOQUEADA ou vazia (provável proteção contra robôs). "
                      "Não tente de novo: use outra fonte.")
    return cab + "\n" + texto[:LIMITE_TEXTO]


def _link_real(href: str) -> str:
    """Desfaz os redirecionamentos de links do DuckDuckGo e do Bing."""
    if href.startswith("//"):
        href = "https:" + href
    q = parse_qs(urlparse(href).query)
    if "uddg" in q:
        return q["uddg"][0]
    u = q.get("u", [""])[0]
    if "bing.com" in href and u.startswith("a1"):
        try:
            b = u[2:]
            return base64.urlsafe_b64decode(b + "=" * (-len(b) % 4)).decode()
        except Exception:
            pass
    return href


DOMINIOS_IGNORAR = ("bing.com", "microsoft.com", "msn.com", "duckduckgo.com", "live.com", "go.microsoft")


async def _resultados(aba, seletor: str) -> list[str]:
    """Lê a lista de resultados. Espera a página montar e, se o seletor
    não bater (o buscador mudou o layout), pega os links externos da página."""
    try:
        await aba.wait_for_selector(seletor, timeout=8000)
    except Exception:
        pass
    js = "els => els.map(e => [(e.innerText || '').trim(), e.href || ''])"
    itens = await aba.eval_on_selector_all(seletor, js)
    if not itens:
        itens = await aba.eval_on_selector_all("a[href]", js)
    out, vistos = [], set()
    for titulo, href in itens:
        titulo = " ".join(titulo.split())
        link = _link_real(href)
        dominio = urlparse(link).netloc.lower()
        if (len(titulo) < 12 or not link.startswith("http") or link in vistos
                or any(d in dominio for d in DOMINIOS_IGNORAR)):
            continue
        vistos.add(link)
        out.append(f"{len(out) + 1}. {titulo[:120]}\n   {link}")
        if len(out) == 10:
            break
    return out


@tool
async def buscar_na_web(consulta: str, config: RunnableConfig) -> str:
    """Pesquisa na web e devolve uma lista com título e link dos 10 primeiros
    resultados. Use isto ANTES de abrir páginas, para escolher bem onde entrar."""
    aba = await navegador.aba(_tid(config))
    fontes = [
        (f"https://html.duckduckgo.com/html/?q={quote_plus(consulta)}", "a.result__a"),
        (f"https://www.bing.com/search?q={quote_plus(consulta)}&setlang=pt-BR&cc=BR", "#b_results h2 a"),
    ]
    for url, seletor in fontes:
        try:
            await aba.goto(url, wait_until="domcontentloaded", timeout=30000)
            res = await _resultados(aba, seletor)
            if res:
                return f"Resultados para '{consulta}':\n" + "\n".join(res)
        except Exception:
            continue
    return ("Nenhum resultado lido nos buscadores. NÃO desista: abra direto um comparador de preços, "
            f"por exemplo https://www.buscape.com.br/search?q={quote_plus(consulta)} "
            f"ou https://www.zoom.com.br/search?q={quote_plus(consulta)}, ou sites de lojas menores.")


@tool
async def abrir_pagina(url: str, config: RunnableConfig) -> str:
    """Abre uma URL no navegador e devolve o texto visível da página."""
    aba = await navegador.aba(_tid(config))
    await aba.goto(url, wait_until="domcontentloaded", timeout=45000)
    return await _resumo(aba)


@tool
async def listar_links(config: RunnableConfig) -> str:
    """Lista os links e botões da página atual (texto e endereço)."""
    aba = await navegador.aba(_tid(config))
    itens = await aba.eval_on_selector_all(
        "a, button, input[type=submit]",
        """els => els.slice(0, 80).map(e =>
            ((e.innerText || e.value || '').trim().slice(0, 80)) + ' -> ' + (e.href || '[botão]'))""",
    )
    return "\n".join(i for i in itens if not i.startswith(" ->")) or "Nenhum link encontrado."


@tool
async def clicar(alvo: str, config: RunnableConfig) -> str:
    """Clica num elemento pelo texto visível (ex.: 'Entrar', 'Próximo') ou seletor CSS.
    NÃO use para o clique final que envia, paga ou confirma algo: use enviar_formulario."""
    aba = await navegador.aba(_tid(config))
    try:
        await aba.get_by_text(alvo, exact=False).first.click(timeout=8000)
    except Exception:
        await aba.click(alvo, timeout=8000)
    await aba.wait_for_load_state("domcontentloaded")
    return await _resumo(aba)


@tool
async def preencher(campo: str, valor: str, config: RunnableConfig) -> str:
    """Preenche um campo de formulário. 'campo' pode ser o rótulo, o placeholder
    ou um seletor CSS. Nunca use para digitar senhas ou dados de cartão."""
    aba = await navegador.aba(_tid(config))
    tentativas = [
        aba.get_by_label(campo, exact=False),
        aba.get_by_placeholder(campo, exact=False),
        aba.locator(campo),
    ]
    for loc in tentativas:
        try:
            await loc.first.fill(valor, timeout=5000)
            return f"Campo '{campo}' preenchido."
        except Exception:
            continue
    return f"ERRO: não encontrei o campo '{campo}'. Use listar_links ou abra a página de novo."


@tool
async def enviar_formulario(botao: str, o_que_vai_acontecer: str, config: RunnableConfig) -> str:
    """AÇÃO SENSÍVEL. Clica no botão final que envia, paga, publica, agenda ou
    confirma algo. Em 'o_que_vai_acontecer', explique em uma frase para o usuário
    o efeito do clique (ex.: 'Enviar o formulário de contato para a loja X').
    O usuário precisa aprovar antes."""
    aba = await navegador.aba(_tid(config))
    try:
        await aba.get_by_role("button", name=botao).first.click(timeout=8000)
    except Exception:
        await aba.get_by_text(botao, exact=False).first.click(timeout=8000)
    await aba.wait_for_load_state("domcontentloaded")
    return "Enviado.\n" + await _resumo(aba)


@tool
def lembrar(fato: str) -> str:
    """Guarda na memória permanente um fato ou preferência DURADOURA do usuário,
    escrito em uma frase curta (ex.: 'Tem a loja Nobre, que revende scooters 1000W').
    Use quando o usuário pedir para lembrar algo, ou quando ele disser uma
    preferência que vale para tarefas futuras. Nunca guarde senhas, códigos,
    números de documentos, dados de cartão ou de conta, nem dados de saúde."""
    return "Guardado na memória." if memoria.adicionar(fato) else "Isso já estava na memória."


FERRAMENTAS = [
    buscar_na_web,
    abrir_pagina,
    listar_links,
    clicar,
    preencher,
    enviar_formulario,
    lembrar,
]

# Ferramentas que exigem aprovação humana antes de rodar
SENSIVEIS = {"enviar_formulario"}
