"""O cérebro: um grafo LangGraph com 3 nós.

    agente ──(pediu ferramentas?)──> aprovacao ──> ferramentas ──> agente
       └──(não)──> FIM

- agente: o modelo decide o próximo passo.
- aprovacao: se alguma ferramenta é sensível, PAUSA o grafo e espera o usuário.
  (Fica num nó separado e sem efeitos colaterais porque, ao retomar, o LangGraph
  roda o nó de novo desde o início.)
- ferramentas: executa o que foi pedido (pulando o que o usuário negou).

O estado é salvo no Postgres a cada passo, então a tarefa sobrevive a
reinícios e pode ficar dias esperando uma aprovação.
"""
from langchain_anthropic import ChatAnthropic
from langchain_core.messages import SystemMessage, ToolMessage
from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.types import interrupt

from . import memoria
from .config import MODELO_PRINCIPAL, PROVEDOR
from .ferramentas import FERRAMENTAS, SENSIVEIS

INSTRUCOES = """Você é um agente pessoal que EXECUTA tarefas para o usuário usando um navegador.

ECONOMIA (muito importante: cada passo custa uma chamada e o limite diário é pequeno):
- Faça um plano de no máximo 3 passos e escreva-o em 1 a 3 linhas.
- Prefira buscar_na_web: ela já devolve títulos e links. Só abra páginas que
  provavelmente têm a resposta (lojas, comparadores, sites oficiais).
- Não abra a mesma página duas vezes e não liste links sem necessidade.
- Assim que tiver informação suficiente para responder, PARE e responda.
  Resposta boa com 2 fontes é melhor que gastar 10 passos atrás da perfeita.

BLOQUEIOS:
- Se uma ferramenta avisar "PÁGINA BLOQUEADA" (CAPTCHA, 'não sou um robô',
  acesso negado), NÃO tente de novo e NUNCA tente resolver CAPTCHA.
  Vá para outra fonte. Lojas grandes (Mercado Livre, Amazon, Google) costumam
  bloquear robôs: prefira lojas menores, sites de fabricantes e comparadores.
- Só desista depois de tentar pelo menos 3 fontes diferentes (buscador, comparador
  de preços como Buscapé/Zoom, e uma loja menor). Aí diga o que achou e o que bloqueou.

REGRAS:
1. Nunca invente informação: se não achou, diga que não achou.
2. Qualquer clique que envie, pague, publique, agende ou confirme algo usa
   enviar_formulario (o usuário vai aprovar). Nunca contorne isso com 'clicar'.
3. Nunca digite senhas, códigos de verificação ou dados de cartão. Se a página
   pedir login, pare e peça ao usuário para fazer o login.
4. Ao terminar, responda com um resumo curto, com os links das fontes.
5. MEMÓRIA: se o usuário pedir para lembrar algo, ou contar uma preferência que
   vale para o futuro, use a ferramenta lembrar (uma frase curta por fato).
   Tarefas do dia a dia, resultados de pesquisa e dados sensíveis NÃO vão para a memória.

Responda sempre em português do Brasil."""


class Estado(MessagesState):
    negadas: list[str]  # ids das chamadas que o usuário negou nesta rodada


_modelo = None


def modelo():
    """Cria o modelo na primeira chamada, conforme o PROVEDOR do .env."""
    global _modelo
    if _modelo is None:
        if PROVEDOR == "anthropic":
            base = ChatAnthropic(model=MODELO_PRINCIPAL, max_tokens=4096, max_retries=3)
        elif PROVEDOR == "google":
            from langchain_google_genai import ChatGoogleGenerativeAI

            # max_retries alto: o plano gratuito tem poucos pedidos por minuto
            base = ChatGoogleGenerativeAI(model=MODELO_PRINCIPAL, max_retries=6)
        else:
            raise ValueError(f"PROVEDOR desconhecido: {PROVEDOR} (use 'google' ou 'anthropic')")
        _modelo = base.bind_tools(FERRAMENTAS)
    return _modelo


_POR_NOME = {f.name: f for f in FERRAMENTAS}


async def no_agente(state: Estado, config: RunnableConfig):
    sistema = SystemMessage(INSTRUCOES + memoria.como_texto())
    resposta = await modelo().ainvoke([sistema, *state["messages"]], config)
    return {"messages": [resposta], "negadas": []}


def no_aprovacao(state: Estado):
    negadas = []
    for chamada in state["messages"][-1].tool_calls:
        if chamada["name"] in SENSIVEIS:
            decisao = interrupt(
                {
                    "id": chamada["id"],
                    "ferramenta": chamada["name"],
                    "argumentos": chamada["args"],
                }
            )
            if decisao != "aprovar":
                negadas.append(chamada["id"])
    return {"negadas": negadas}


async def no_ferramentas(state: Estado, config: RunnableConfig):
    saidas = []
    for chamada in state["messages"][-1].tool_calls:
        if chamada["id"] in state.get("negadas", []):
            resultado = "O usuário NEGOU esta ação. Não tente de novo; pergunte o que ele prefere."
        elif chamada["name"] not in _POR_NOME:
            resultado = f"ERRO: ferramenta '{chamada['name']}' não existe."
        else:
            try:
                resultado = await _POR_NOME[chamada["name"]].ainvoke(chamada["args"], config)
            except Exception as e:  # o erro vira informação para o agente se corrigir
                resultado = f"ERRO: {type(e).__name__}: {e}"
        saidas.append(ToolMessage(content=str(resultado), tool_call_id=chamada["id"]))
    return {"messages": saidas}


def _rota(state: Estado):
    return "aprovacao" if state["messages"][-1].tool_calls else END


def montar_grafo(checkpointer):
    g = StateGraph(Estado)
    g.add_node("agente", no_agente)
    g.add_node("aprovacao", no_aprovacao)
    g.add_node("ferramentas", no_ferramentas)
    g.add_edge(START, "agente")
    g.add_conditional_edges("agente", _rota, ["aprovacao", END])
    g.add_edge("aprovacao", "ferramentas")
    g.add_edge("ferramentas", "agente")
    return g.compile(checkpointer=checkpointer)
