"""Login simples por senha.

Se MUSE_SENHA estiver vazia no .env, o login fica DESLIGADO (uso só no seu PC).
Antes de deixar o Muse acessível pela internet ou pelo celular, defina uma
senha forte em MUSE_SENHA.
"""
import hashlib
import hmac

from fastapi import Request

from .config import MUSE_SENHA

COOKIE = "muse_sessao"
VALIDADE = 60 * 60 * 24 * 30  # 30 dias


def ativo() -> bool:
    return bool(MUSE_SENHA)


def token() -> str:
    return hmac.new(MUSE_SENHA.encode(), b"muse-sessao-v1", hashlib.sha256).hexdigest()


def senha_ok(tentativa: str) -> bool:
    return hmac.compare_digest(tentativa.encode(), MUSE_SENHA.encode())


def autenticado(req: Request) -> bool:
    return (not ativo()) or hmac.compare_digest(req.cookies.get(COOKIE, ""), token())


def pagina(erro: bool = False) -> str:
    aviso = '<p class="erro">Senha incorreta.</p>' if erro else ""
    return f"""<!DOCTYPE html><html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Entrar · Meu Muse</title>
<style>
body{{margin:0;min-height:100vh;display:grid;place-items:center;background:#0f1115;color:#e8eaf0;font-family:system-ui,Segoe UI,Roboto,sans-serif}}
form{{background:#181b22;border:1px solid #2a2f3a;border-radius:14px;padding:28px;width:min(340px,90vw);display:flex;flex-direction:column;gap:12px}}
h1{{font-size:20px;margin:0 0 4px}} p{{margin:0;color:#9aa3b2;font-size:14px}}
input{{background:#0f1115;color:#e8eaf0;border:1px solid #2a2f3a;border-radius:8px;padding:12px;font:inherit}}
button{{border:0;border-radius:8px;padding:12px;font-weight:600;color:#fff;background:#4f8cff;cursor:pointer;font:inherit}}
.erro{{color:#e5484d}}
</style></head><body>
<form method="post" action="/login">
<h1>🤖 Meu Muse</h1><p>Digite a senha para entrar.</p>{aviso}
<input type="password" name="senha" placeholder="Senha" autofocus required>
<button>Entrar</button></form></body></html>"""


