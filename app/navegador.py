"""Um navegador Playwright compartilhado, com uma aba isolada por tarefa.

Cada tarefa (thread_id) ganha um "contexto" próprio: cookies, logins e
abas não se misturam entre usuários. É a versão simples da "VM segura" do Muse.
"""
from playwright.async_api import Browser, Page, Playwright, async_playwright

from .config import HEADLESS


class Navegador:
    def __init__(self) -> None:
        self._pw: Playwright | None = None
        self._browser: Browser | None = None
        self._abas: dict[str, Page] = {}

    async def iniciar(self) -> None:
        self._pw = await async_playwright().start()
        self._browser = await self._pw.chromium.launch(headless=HEADLESS)

    async def aba(self, thread_id: str) -> Page:
        if thread_id not in self._abas:
            if self._browser is None:
                raise RuntimeError("Navegador não iniciado")
            ctx = await self._browser.new_context(
                locale="pt-BR",
                timezone_id="America/Bahia",
                viewport={"width": 1280, "height": 800},
            )
            self._abas[thread_id] = await ctx.new_page()
        return self._abas[thread_id]

    def tem_aba(self, thread_id: str) -> bool:
        return thread_id in self._abas

    async def fechar_aba(self, thread_id: str) -> None:
        aba = self._abas.pop(thread_id, None)
        if aba:
            await aba.context.close()

    async def parar(self) -> None:
        for tid in list(self._abas):
            await self.fechar_aba(tid)
        if self._browser:
            await self._browser.close()
        if self._pw:
            await self._pw.stop()


navegador = Navegador()
