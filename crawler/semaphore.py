import asyncio
from contextlib import asynccontextmanager
from urllib.parse import urlparse


class SemaphoreManager:
    """Двухуровневый семафор: глобальный max_concurrent + per-domain max_per_domain.

    Используется как async context manager:

        async with manager.acquire(url):
            ...
    """

    def __init__(self, max_concurrent: int = 10, max_per_domain: int = 3):
        self.max_per_domain = max_per_domain
        self.max_concurrent = max_concurrent
        self.task_counter = 0
        self.domain_semaphores: dict[str, asyncio.Semaphore] = {}
        self.semaphore = asyncio.Semaphore(max_concurrent)

    def get_domain_semaphore(self, url: str) -> asyncio.Semaphore:
        """Семафор для домена URL. Без netloc — глобальный."""
        domain = urlparse(url).netloc
        if not domain:
            return self.semaphore
        if domain not in self.domain_semaphores:
            self.domain_semaphores[domain] = asyncio.Semaphore(self.max_per_domain)
        return self.domain_semaphores[domain]

    @asynccontextmanager
    async def acquire(self, url: str):
        """Захват глобального и domain-семафора с инкрементом active_tasks."""
        async with self.semaphore:
            async with self.get_domain_semaphore(url):
                self.task_counter += 1
                try:
                    yield
                finally:
                    self.task_counter -= 1
