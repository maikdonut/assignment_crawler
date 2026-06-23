import pytest
from aioresponses import aioresponses
from crawler.client import AsyncCrawler
from crawler.storage import SQLiteStorage


@pytest.fixture
def crawler():
    return AsyncCrawler(max_concurrent=5, timeout=5, respect_robots=False)


@pytest.mark.asyncio
async def test_fetch_url_success(crawler):
    async with crawler:
        with aioresponses() as m:
            m.get("https://example.com", status=200, body="<html><body>Hello</body></html>")
            result = await crawler.fetch_url("https://example.com")
    assert "Hello" in result


@pytest.mark.asyncio
async def test_fetch_url_404(crawler):
    async with crawler:
        with aioresponses() as m:
            m.get("https://example.com/notfound", status=404)
            result = await crawler.fetch_url("https://example.com/notfound")
    assert result == ""


@pytest.mark.asyncio
async def test_fetch_url_503_retries(crawler):
    async with crawler:
        with aioresponses() as m:
            m.get("https://example.com", status=503)
            m.get("https://example.com", status=503)
            m.get("https://example.com", status=200, body="<html><body>OK</body></html>")
            result = await crawler.fetch_url("https://example.com")
    assert "OK" in result


@pytest.mark.asyncio
async def test_fetch_urls_parallel(crawler):
    async with crawler:
        with aioresponses() as m:
            m.get("https://example.com", status=200, body="<html><title>Page 1</title></html>")
            m.get("https://example.org", status=200, body="<html><title>Page 2</title></html>")
            results = await crawler.fetch_urls(["https://example.com", "https://example.org"])
    assert len(results) == 2
    assert "Page 1" in results["https://example.com"]
    assert "Page 2" in results["https://example.org"]


@pytest.mark.asyncio
async def test_fetch_url_network_error(crawler):
    from aiohttp import ClientConnectionError
    async with crawler:
        with aioresponses() as m:
            m.get("https://example.com", exception=ClientConnectionError())
            m.get("https://example.com", exception=ClientConnectionError())
            m.get("https://example.com", exception=ClientConnectionError())
            result = await crawler.fetch_url("https://example.com")
    assert result == ""


@pytest.mark.asyncio
async def test_fetch_url_timeout_retried():
    """asyncio.TimeoutError маппится в TransientError и ретраится."""
    import asyncio
    crawler = AsyncCrawler(
        max_concurrent=2,
        timeout=5,
        respect_robots=False,
        backoff_factor=0.01,
    )
    async with crawler:
        with aioresponses() as m:
            m.get("https://example.com", exception=asyncio.TimeoutError())
            m.get("https://example.com", exception=asyncio.TimeoutError())
            m.get("https://example.com", status=200, body="<html><title>OK</title></html>")
            result = await crawler.fetch_url("https://example.com")
    assert "OK" in result
    assert crawler.retry_strategy.stats["transient"] >= 2


@pytest.mark.asyncio
async def test_fetch_url_network_error_classified():
    """ClientConnectionError маппится в NetworkError и попадает в network stats."""
    from aiohttp import ClientConnectionError
    crawler = AsyncCrawler(
        max_concurrent=2,
        timeout=5,
        respect_robots=False,
        backoff_factor=0.01,
    )
    async with crawler:
        with aioresponses() as m:
            m.get("https://example.com", exception=ClientConnectionError())
            m.get("https://example.com", status=200, body="<html><title>OK</title></html>")
            result = await crawler.fetch_url("https://example.com")
    assert "OK" in result
    assert crawler.retry_strategy.stats["network"] >= 1


@pytest.mark.asyncio
async def test_close_sets_session_to_none():
    """close() корректно закрывает сессию."""
    async with AsyncCrawler(max_concurrent=2, respect_robots=False) as crawler:
        assert crawler.session is not None
        assert not crawler.session.closed
    assert crawler.session is None


@pytest.mark.asyncio
async def test_close_closes_storage(tmp_path):
    """close() закрывает подключённое хранилище."""
    db_path = str(tmp_path / "test.db")
    storage = SQLiteStorage(db_path)
    crawler = AsyncCrawler(max_concurrent=2, respect_robots=False, storage=storage)
    await crawler._open()
    await storage.init_db()
    assert storage.db is not None
    await crawler.close()
    assert storage.db is None


@pytest.mark.asyncio
async def test_fetch_url_404_in_permanent_urls():
    """404 регистрируется в permanent_urls."""
    crawler = AsyncCrawler(max_concurrent=2, timeout=5, respect_robots=False)
    async with crawler:
        with aioresponses() as m:
            m.get("https://example.com/missing", status=404)
            await crawler.fetch_url("https://example.com/missing")
    assert "https://example.com/missing" in crawler.retry_strategy.stats["permanent_urls"]
