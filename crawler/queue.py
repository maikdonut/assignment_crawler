import asyncio


class CrawlerQueue:
    """Приоритетная очередь URL с трекингом обработанных и неудачных.

    Меньшее значение priority — выше приоритет (стандарт PriorityQueue).
    """

    def __init__(self):
        self.queue: asyncio.PriorityQueue = asyncio.PriorityQueue()
        self.processed_urls: set[str] = set()
        self.url_errors: dict[str, str] = {}

    def add_url(self, url: str, priority: int = 0) -> None:
        """Добавить URL с приоритетом (меньше = важнее)."""
        self.queue.put_nowait((priority, url))

    async def get_next(self) -> str | None:
        """Получить следующий URL. Возвращает None, если очередь пуста."""
        if self.queue.empty():
            return None
        _priority, url = await self.queue.get()
        return url

    def mark_processed(self, url: str) -> None:
        """Отметить URL как успешно обработанный."""
        self.processed_urls.add(url)

    def mark_failed(self, url: str, error: str) -> None:
        """Отметить URL как неудачный с описанием ошибки."""
        self.url_errors[url] = error

    def get_stats(self) -> dict:
        """Снимок состояния очереди."""
        return {
            "queue_len": self.queue.qsize(),
            "processed": len(self.processed_urls),
            "errors": len(self.url_errors),
        }

    def is_empty(self) -> bool:
        return self.queue.empty()
