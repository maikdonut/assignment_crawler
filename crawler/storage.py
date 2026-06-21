import asyncio
import csv
import io
import json
import logging
import aiofiles
import aiosqlite
from abc import ABC, abstractmethod
from datetime import datetime

logger = logging.getLogger(__name__)


async def _retry_save(coro_factory, max_retries: int = 3, base_delay: float = 0.5):
    """Простая обёртка retry для операций сохранения."""
    for attempt in range(max_retries):
        try:
            return await coro_factory()
        except Exception as e:
            if attempt + 1 >= max_retries:
                logger.error(
                    f"Сохранение не удалось после {max_retries} попыток: {e}"
                )
                return None
            delay = base_delay * (2 ** attempt)
            logger.warning(
                f"Попытка сохранения {attempt + 1}/{max_retries} не удалась: {e}. "
                f"Повтор через {delay:.2f}с."
            )
            await asyncio.sleep(delay)
    return None


class DataStorage(ABC):
    """Базовый интерфейс хранилища."""

    @abstractmethod
    async def save(self, data: dict):
        ...

    async def save_batch(self, items: list[dict]):
        """По умолчанию — последовательный save. Подклассы могут переопределить."""
        for item in items:
            await self.save(item)

    @abstractmethod
    async def close(self):
        ...


class JSONStorage(DataStorage):
    """Сохранение в JSON.

    По умолчанию — JSON-массив (перезаписывает файл при каждом save).
    С `lines=True` — JSON Lines (по строке на запись, append-only, пригодно для больших объёмов).
    """

    def __init__(self, filepath: str, lines: bool = False, encoding: str = "utf-8"):
        self.filepath = filepath
        self.lines = lines
        self.encoding = encoding
        self._buffer: list[dict] = []
        self._lock = asyncio.Lock()

    async def save(self, data: dict):
        await _retry_save(lambda: self._save_one(data))

    async def _save_one(self, data: dict):
        item = {**data, "crawled_at": data.get("crawled_at") or datetime.now().isoformat()}
        async with self._lock:
            if self.lines:
                async with aiofiles.open(self.filepath, "a", encoding=self.encoding) as f:
                    await f.write(json.dumps(item, ensure_ascii=False, default=str) + "\n")
            else:
                new_buffer = self._buffer + [item]
                async with aiofiles.open(self.filepath, "w", encoding=self.encoding) as f:
                    await f.write(
                        json.dumps(new_buffer, ensure_ascii=False, indent=2, default=str)
                    )
                self._buffer = new_buffer
        logger.info(f"Сохранено в JSON: {item.get('url')}")

    async def close(self):
        pass


class CSVStorage(DataStorage):
    """Асинхронное сохранение в CSV. Использует csv.writer для корректного экранирования."""

    def __init__(self, filepath: str, encoding: str = "utf-8"):
        self.filepath = filepath
        self.encoding = encoding
        self.headers: list[str] | None = None
        self._lock = asyncio.Lock()

    @staticmethod
    def _serialize(value) -> str:
        if value is None:
            return ""
        if isinstance(value, (list, dict)):
            return json.dumps(value, ensure_ascii=False, default=str)
        return str(value)

    def _format_row(self, values: list[str]) -> str:
        buf = io.StringIO()
        writer = csv.writer(buf, quoting=csv.QUOTE_MINIMAL, lineterminator="\n")
        writer.writerow(values)
        return buf.getvalue()

    async def save(self, data: dict):
        await _retry_save(lambda: self._save_one(data))

    async def _save_one(self, data: dict):
        item = {**data, "crawled_at": data.get("crawled_at") or datetime.now().isoformat()}
        async with self._lock:
            new_file = self.headers is None
            if new_file:
                headers = list(item.keys())
                async with aiofiles.open(
                    self.filepath, "w", encoding=self.encoding, newline=""
                ) as f:
                    await f.write(self._format_row(headers))
                self.headers = headers
            row = [self._serialize(item.get(h, "")) for h in self.headers]
            async with aiofiles.open(
                self.filepath, "a", encoding=self.encoding, newline=""
            ) as f:
                await f.write(self._format_row(row))
        logger.info(f"Сохранено в CSV: {item.get('url')}")

    async def close(self):
        pass


class SQLiteStorage(DataStorage):
    """Сохранение в SQLite через aiosqlite. Поддерживает batch-вставки."""

    def __init__(self, filepath: str):
        self.filepath = filepath
        self.db: aiosqlite.Connection | None = None
        self._lock = asyncio.Lock()

    async def init_db(self):
        if self.db is not None:
            return
        self.db = await aiosqlite.connect(self.filepath)
        await self.db.execute(
            """
            CREATE TABLE IF NOT EXISTS pages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                url TEXT UNIQUE,
                title TEXT,
                text TEXT,
                links TEXT,
                metadata TEXT,
                status_code INTEGER,
                content_type TEXT,
                crawled_at TEXT
            )
            """
        )
        await self.db.execute("CREATE INDEX IF NOT EXISTS idx_url ON pages(url)")
        await self.db.commit()

    @staticmethod
    def _row(data: dict) -> tuple:
        return (
            data.get("url"),
            data.get("title"),
            data.get("text"),
            json.dumps(data.get("links", []), ensure_ascii=False, default=str),
            json.dumps(data.get("metadata", {}), ensure_ascii=False, default=str),
            data.get("status_code"),
            data.get("content_type"),
            data.get("crawled_at") or datetime.now().isoformat(),
        )

    async def save(self, data: dict):
        await _retry_save(lambda: self._save_one(data))

    async def _save_one(self, data: dict):
        async with self._lock:
            if self.db is None:
                await self.init_db()
            await self.db.execute(
                """
                INSERT OR REPLACE INTO pages
                    (url, title, text, links, metadata, status_code, content_type, crawled_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                self._row(data),
            )
            await self.db.commit()
        logger.info(f"Сохранено в SQLite: {data.get('url')}")

    async def save_batch(self, items: list[dict]):
        if not items:
            return
        async with self._lock:
            if self.db is None:
                await self.init_db()
            await self.db.executemany(
                """
                INSERT OR REPLACE INTO pages
                    (url, title, text, links, metadata, status_code, content_type, crawled_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [self._row(item) for item in items],
            )
            await self.db.commit()
        logger.info(f"Batch-сохранение SQLite: {len(items)} записей")

    async def close(self):
        async with self._lock:
            if self.db is not None:
                await self.db.close()
                self.db = None


class MultiStorage(DataStorage):
    """Сохраняет данные параллельно в несколько хранилищ."""

    def __init__(self, storages: list[DataStorage]):
        self.storages = list(storages)

    async def save(self, data: dict):
        if not self.storages:
            return
        await asyncio.gather(*[s.save(data) for s in self.storages])

    async def save_batch(self, items: list[dict]):
        if not self.storages or not items:
            return
        await asyncio.gather(*[s.save_batch(items) for s in self.storages])

    async def close(self):
        if not self.storages:
            return
        await asyncio.gather(
            *[s.close() for s in self.storages], return_exceptions=True
        )
