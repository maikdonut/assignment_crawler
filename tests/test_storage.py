import csv
import json
import os
from unittest.mock import patch

import aiosqlite
import pytest

from crawler.storage import (
    CSVStorage,
    JSONStorage,
    MultiStorage,
    SQLiteStorage,
)

TEST_DATA = {
    "url": "https://example.com",
    "title": "Test Page",
    "text": "Some text content",
    "links": ["https://example.com/page1"],
    "metadata": {"title": "Test Page", "description": None, "keywords": None},
    "status_code": 200,
    "content_type": "text/html"
}


@pytest.fixture
def json_file(tmp_path):
    return str(tmp_path / "test.json")


@pytest.fixture
def csv_file(tmp_path):
    return str(tmp_path / "test.csv")


@pytest.fixture
def sqlite_file(tmp_path):
    return str(tmp_path / "test.db")


@pytest.mark.asyncio
async def test_json_save(json_file):
    storage = JSONStorage(json_file)
    await storage.save(TEST_DATA.copy())
    
    with open(json_file, encoding="utf-8") as f:
        data = json.load(f)
    
    assert len(data) == 1
    assert data[0]["url"] == "https://example.com"
    assert data[0]["title"] == "Test Page"


@pytest.mark.asyncio
async def test_json_save_multiple(json_file):
    storage = JSONStorage(json_file)
    await storage.save(TEST_DATA.copy())
    await storage.save({**TEST_DATA, "url": "https://example.com/page2"})
    
    with open(json_file, encoding="utf-8") as f:
        data = json.load(f)
    
    assert len(data) == 2


@pytest.mark.asyncio
async def test_csv_save(csv_file):
    storage = CSVStorage(csv_file)
    await storage.save(TEST_DATA.copy())
    
    with open(csv_file, encoding="utf-8") as f:
        content = f.read()
    
    assert "https://example.com" in content
    assert "Test Page" in content


@pytest.mark.asyncio
async def test_csv_headers_written_once(csv_file):
    storage = CSVStorage(csv_file)
    await storage.save(TEST_DATA.copy())
    await storage.save({**TEST_DATA, "url": "https://example.com/page2"})
    
    with open(csv_file, encoding="utf-8") as f:
        lines = f.readlines()
    
    headers = [l for l in lines if "url" in l and "title" in l]
    assert len(headers) == 1


@pytest.mark.asyncio
async def test_sqlite_save(sqlite_file):
    storage = SQLiteStorage(sqlite_file)
    await storage.save(TEST_DATA.copy())
    
    async with aiosqlite.connect(sqlite_file) as db:
        async with db.execute("SELECT url, title FROM pages") as cursor:
            rows = await cursor.fetchall()
    
    assert len(rows) == 1
    assert rows[0][0] == "https://example.com"
    assert rows[0][1] == "Test Page"
    
    await storage.close()


@pytest.mark.asyncio
async def test_sqlite_duplicate_url(sqlite_file):
    storage = SQLiteStorage(sqlite_file)
    await storage.save(TEST_DATA.copy())
    await storage.save(TEST_DATA.copy())
    
    async with aiosqlite.connect(sqlite_file) as db:
        async with db.execute("SELECT COUNT(*) FROM pages") as cursor:
            count = await cursor.fetchone()
    
    assert count[0] == 1
    await storage.close()


@pytest.mark.asyncio
async def test_csv_special_characters(csv_file):
    """csv.writer должен корректно экранировать запятые, кавычки и переводы строк."""
    storage = CSVStorage(csv_file)
    data = {
        "url": "https://example.com",
        "title": 'Title, with "quotes" and, comma',
        "text": "line1\nline2\nline3",
        "links": ["https://a.com", "https://b.com"],
    }
    await storage.save(data)

    with open(csv_file, encoding="utf-8") as f:
        reader = csv.reader(f)
        rows = list(reader)
    assert len(rows) == 2
    header_idx = rows[0].index("title")
    assert rows[1][header_idx] == 'Title, with "quotes" and, comma'
    text_idx = rows[0].index("text")
    assert rows[1][text_idx] == "line1\nline2\nline3"


@pytest.mark.asyncio
async def test_sqlite_save_batch(sqlite_file):
    storage = SQLiteStorage(sqlite_file)
    items = [{**TEST_DATA, "url": f"https://example.com/p{i}"} for i in range(10)]
    await storage.save_batch(items)

    async with aiosqlite.connect(sqlite_file) as db:
        async with db.execute("SELECT COUNT(*) FROM pages") as cursor:
            count = await cursor.fetchone()
    assert count[0] == 10
    await storage.close()


@pytest.mark.asyncio
async def test_json_lines_mode(tmp_path):
    fp = str(tmp_path / "results.jsonl")
    storage = JSONStorage(fp, lines=True)
    await storage.save({"url": "https://a.com", "title": "A"})
    await storage.save({"url": "https://b.com", "title": "B"})

    with open(fp, encoding="utf-8") as f:
        lines = [json.loads(l) for l in f if l.strip()]
    assert len(lines) == 2
    assert lines[0]["url"] == "https://a.com"
    assert lines[1]["url"] == "https://b.com"


@pytest.mark.asyncio
async def test_save_retry_on_error(json_file):
    """При ошибке записи storage пытается ещё раз и в итоге успешен."""
    storage = JSONStorage(json_file)
    call_count = {"n": 0}

    original_open = __import__("aiofiles").open

    def flaky_open(*args, **kwargs):
        call_count["n"] += 1
        if call_count["n"] == 1:
            raise OSError("Disk full (simulated)")
        return original_open(*args, **kwargs)

    with patch("aiofiles.open", side_effect=flaky_open):
        await storage.save(TEST_DATA.copy())

    assert call_count["n"] >= 2
    with open(json_file, encoding="utf-8") as f:
        data = json.load(f)
    assert len(data) == 1


@pytest.mark.asyncio
async def test_multistorage_saves_to_all(tmp_path):
    json_path = str(tmp_path / "out.json")
    csv_path = str(tmp_path / "out.csv")
    sqlite_path = str(tmp_path / "out.db")
    multi = MultiStorage([
        JSONStorage(json_path),
        CSVStorage(csv_path),
        SQLiteStorage(sqlite_path),
    ])
    await multi.save(TEST_DATA.copy())
    await multi.close()

    assert os.path.exists(json_path)
    assert os.path.exists(csv_path)
    assert os.path.exists(sqlite_path)

    with open(json_path, encoding="utf-8") as f:
        data = json.load(f)
    assert len(data) == 1
    async with aiosqlite.connect(sqlite_path) as db:
        async with db.execute("SELECT COUNT(*) FROM pages") as cursor:
            count = await cursor.fetchone()
    assert count[0] == 1
