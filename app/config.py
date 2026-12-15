"""Configurações lidas do .env."""
import os

from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://muse:muse@localhost:5432/muse")

# Provedor do modelo: "google" (tem plano gratuito) ou "anthropic" (Claude, pago)
PROVEDOR = os.getenv("PROVEDOR", "google").lower()

# Nome do modelo. Se vazio, usa o padrão de cada provedor.
_PADRAO = {"google": "gemini-flash-latest", "anthropic": "claude-sonnet-5-5"}
MODELO_PRINCIPAL = os.getenv("MODELO_PRINCIPAL") or _PADRAO.get(PROVEDOR, "")

# true = navegador invisível (servidor); false = abre a janela (bom para depurar no PC)
HEADLESS = os.getenv("HEADLESS", "true").lower() == "true"

# Limite de passos por tarefa (evita loop infinito e conta alta)
MAX_PASSOS = int(os.getenv("MAX_PASSOS", "60"))

# Senha de acesso. Vazia = sem login (só use assim no seu próprio PC).
MUSE_SENHA = os.getenv("MUSE_SENHA", "").strip()

PASTA_DADOS = os.getenv("PASTA_DADOS", "dados")
os.makedirs(os.path.join(PASTA_DADOS, "telas"), exist_ok=True)
