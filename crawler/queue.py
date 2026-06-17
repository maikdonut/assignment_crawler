from typing import Any


import asyncio
import logging


class CrawlerQueue:
    def __init__(self):
        self.queue = asyncio.PriorityQueue()
        self.processed_urls = set()
        self.url_errors = {}

    def add_url(self, url: str, priority: int = 0) -> None:
        """
        Добавление URL с приоритетом
        """
        self.queue.put_nowait((priority, url)) # т.к. очередь без лимита используем put_nowait вместо корутины + put

    async def get_next(self) -> str | None:
        """
        Получение следующего URL
        """
        if self.queue.empty():
            return None
        priority, url = await self.queue.get()
        return url

    def mark_processed(self, url: str) -> None:
        """
        Пометка URL как обработанного
        """
        self.processed_urls.add(url)

    def mark_failed(self, url: str, error: str) -> None:
        """
        Пометка URL как неудачного
        """
        self.url_errors[url] = error

    def get_stats(self) -> dict:
        """
        Статистика очереди
        """
        return {
            "queue_len": self.queue.qsize(),
            "processed": len(self.processed_urls),
            "errors": len(self.url_errors)
        }

    def is_empty(self) -> bool:
        return self.queue.empty()