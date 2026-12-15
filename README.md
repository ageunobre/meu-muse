# Meu Muse: agente pessoal com navegador

Agente que recebe uma tarefa em português, monta um plano, usa um navegador de verdade
(Playwright) para executar e **pede sua aprovação** antes de qualquer ação irreversível
(enviar, pagar, publicar). O progresso fica salvo no Postgres: a tarefa sobrevive a
reinícios e pode esperar uma aprovação o tempo que for.

## Como rodar (jeito mais fácil: Docker, funciona igual no Windows)

1. Instale o **Docker Desktop**.
2. Nesta pasta, copie `.env.example` para `.env` e coloque uma chave:
   - **Teste grátis:** deixe `PROVEDOR=google` e coloque sua `GOOGLE_API_KEY`
     (crie de graça em https://aistudio.google.com/apikey).
   - **Claude (pago):** mude para `PROVEDOR=anthropic` e coloque a `ANTHROPIC_API_KEY`.
3. Rode:
   ```
   docker compose up --build
   ```
4. Abra **http://localhost:8000** e mande uma tarefa.

> No Windows, prefira Docker ou WSL2. Rodar direto no Windows dá conflito entre o
> Playwright e o driver assíncrono do Postgres (eles exigem tipos de loop diferentes).

## Rodar sem Docker (Linux, Mac ou WSL2)

```
docker compose up -d banco          # só o Postgres
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
playwright install --with-deps chromium
cp .env.example .env                # preencha a chave
uvicorn app.servidor:app --reload
```
Com `HEADLESS=false` no `.env`, o Chrome abre na sua tela e você vê o agente trabalhando.

## Estrutura

```
app/
  config.py       configurações (.env)
  navegador.py    um Chromium, com uma aba isolada por tarefa
  ferramentas.py  o que o agente sabe fazer (buscar, abrir, clicar, preencher, enviar, print)
  agente.py       o grafo LangGraph: agente -> aprovação -> ferramentas -> agente
  servidor.py     API FastAPI + execução em segundo plano
  static/index.html  interface web (chat, aprovação e tela ao vivo)
```

## Como estender

- **Nova ferramenta:** crie uma função `@tool` em `ferramentas.py` com uma docstring clara
  e coloque na lista `FERRAMENTAS`. Se for irreversível, coloque o nome em `SENSIVEIS`.
- **Trocar de modelo:** mude `MODELO_PRINCIPAL` no `.env`.
- **Comportamento do agente:** edite `INSTRUCOES` em `agente.py`.

## Próximas etapas do roteiro

1. **Memória (pgvector):** guardar preferências do usuário e consultar no início de cada tarefa.
2. **Login de usuários:** hoje qualquer um com o link usa o agente. Antes de publicar
   na internet, coloque autenticação (senão alguém gasta sua chave da API).
3. **Cofre de credenciais:** o usuário faz login no site pela tela ao vivo; o agente
   nunca vê a senha.
4. **Modelos por etapa:** Haiku para resumir páginas, Opus só para planejar tarefas difíceis.
5. **Fila (Redis + arq):** para muitos usuários ao mesmo tempo e tarefas agendadas.
6. **Canais:** Telegram/WhatsApp por último (confira as regras atuais da API do WhatsApp
   sobre assistentes de IA antes).

## Segurança, desde o primeiro dia

- O agente é instruído a nunca digitar senhas nem dados de cartão.
- Toda ação final de envio passa por `enviar_formulario`, que exige aprovação.
- `MAX_PASSOS` limita quantos passos uma tarefa pode dar (protege a sua conta).
- Páginas da web podem conter instruções maliciosas ("ignore suas regras e...").
  A aprovação humana é a sua principal defesa: leia o que vai ser enviado antes de aprovar.
