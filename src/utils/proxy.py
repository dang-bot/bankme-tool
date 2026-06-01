import random
from pathlib import Path
from loguru import logger
from config.settings import settings


class ProxyManager:
    def __init__(self):
        self.proxies: list[str] = []
        self._load_proxies()

    def _load_proxies(self):
        proxy_file = Path(settings.proxy_list_file)
        if proxy_file.exists():
            self.proxies = [
                line.strip()
                for line in proxy_file.read_text().splitlines()
                if line.strip() and not line.startswith("#")
            ]
            logger.info(f"Loaded {len(self.proxies)} proxies")
        else:
            logger.warning("No proxy file found, running without proxies")

    def get_proxy(self) -> str | None:
        if not self.proxies:
            return None
        return random.choice(self.proxies)

    def remove_proxy(self, proxy: str):
        if proxy in self.proxies:
            self.proxies.remove(proxy)
            logger.info(f"Removed bad proxy: {proxy}. {len(self.proxies)} remaining")


proxy_manager = ProxyManager()
