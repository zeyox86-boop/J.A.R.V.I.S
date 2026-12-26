"""
Navigation web avec Playwright, limitée aux domaines autorisés.

* Chromium visible, ouvert par Playwright, sur un domaine de la liste blanche uniquement.
* Le texte de la page n'est jamais exécuté : il est seulement transmis à l'IA comme information.
* Installation : ``python -m playwright install chromium`` (fait par install.bat).
"""
from __future__ import annotations

from .logger import get_logger
from .security import check_web_url

log = get_logger("web")


class WebSession:
    def __init__(self) -> None:
        self._pw = None
        self._browser = None
        self._page = None

    def _ensure(self):
        if self._page is not None:
            return self._page
        try:
            from playwright.sync_api import sync_playwright  # type: ignore
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(f"Playwright indisponible ({exc}). Lancez install.bat.") from exc
        self._pw = sync_playwright().start()
        self._browser = self._pw.chromium.launch(headless=False)
        self._page = self._browser.new_page()
        return self._page

    def open(self, url: str, allowed_domains: list[str]) -> tuple[bool, str]:
        safe_url = check_web_url(url, allowed_domains)
        page = self._ensure()
        page.goto(safe_url, timeout=20000, wait_until="domcontentloaded")
        title = page.title()
        ok = page.url.startswith(("http://", "https://"))
        return ok, f"Page ouverte : « {title} » ({page.url})"

    def close(self) -> None:
        for closer in (getattr(self._browser, "close", None), getattr(self._pw, "stop", None)):
            if closer:
                try:
                    closer()
                except Exception:  # noqa: BLE001
                    pass
        self._page = self._browser = self._pw = None
