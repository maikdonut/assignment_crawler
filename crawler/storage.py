import csv
import json
import logging
import aiofiles
import aiosqlite
from abc import ABC, abstractmethod
from datetime import datetime

logger = logging.getLogger(__name__)


class DataStorage(ABC):
    @abstractmethod
    async def save(self, data: dict):
        pass

    @abstractmethod
    async def close(self):
        pass


class JSONStorage(DataStorage):
    def __init__(self, filepath: str):
        self.filepath = filepath
        self.data = []

    async def save(self, data: dict):
        try:
            data["crawled_at"] = datetime.now().isoformat()
            self.data.append(data)
            async with aiofiles.open(self.filepath, "w", encoding="utf-8") as f:
                await f.write(json.dumps(self.data, ensure_ascii=False, indent=2))
            logger.info(f"Сохранено в JSON: {data.get('url')}")
        except Exception as e:
            logger.error(f"Ошибка сохранения в JSON: {e}")

    async def close(self):
        pass


class CSVStorage(DataStorage):
    def __init__(self, filepath: str):
        self.filepath = filepath
        self.headers_written = False

    async def save(self, data: dict):
        try:
            data["crawled_at"] = datetime.now().isoformat()
            mode = "a" if self.headers_written else "w"
            async with aiofiles.open(self.filepath, mode, encoding="utf-8", newline="") as f:
                content = ""
                if not self.headers_written:
                    content += ",".join(data.keys()) + "\n"
                    self.headers_written = True
                content += ",".join(str(v) for v in data.values()) + "\n"
                await f.write(content)
            logger.info(f"Сохранено в CSV: {data.get('url')}")
        except Exception as e:
            logger.error(f"Ошибка сохранения в CSV: {e}")

    async def close(self):
        pass


class SQLiteStorage(DataStorage):
    def __init__(self, filepath: str):
        self.filepath = filepath
        self.db = None

    async def init_db(self):
        self.db = await aiosqlite.connect(self.filepath)
        await self.db.execute("""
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
        """)
        await self.db.execute("CREATE INDEX IF NOT EXISTS idx_url ON pages(url)")
        await self.db.commit()

    async def save(self, data: dict):
        try:
            if not self.db:
                await self.init_db()
            await self.db.execute("""
                INSERT OR REPLACE INTO pages (url, title, text, links, metadata, status_code, content_type, crawled_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                data.get("url"),
                data.get("title"),
                data.get("text"),
                json.dumps(data.get("links", [])),
                json.dumps(data.get("metadata", {})),
                data.get("status_code"),
                data.get("content_type"),
                datetime.now().isoformat()
            ))
            await self.db.commit()
            logger.info(f"Сохранено в SQLite: {data.get('url')}")
        except Exception as e:
            logger.error(f"Ошибка сохранения в SQLite: {e}")
    async def close(self):
        if self.db:
            await self.db.close()
