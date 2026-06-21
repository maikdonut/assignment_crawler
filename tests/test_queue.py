import pytest
import asyncio
from crawler.queue import CrawlerQueue


@pytest.fixture
def queue():
    return CrawlerQueue()


def test_add_url(queue):
    queue.add_url("https://example.com")
    assert not queue.is_empty()


def test_add_url_with_priority(queue):
    queue.add_url("https://low.com", priority=10)
    queue.add_url("https://high.com", priority=0)
    assert not queue.is_empty()


@pytest.mark.asyncio
async def test_get_next(queue):
    queue.add_url("https://example.com")
    url = await queue.get_next()
    assert url == "https://example.com"


@pytest.mark.asyncio
async def test_priority_order(queue):
    queue.add_url("https://low.com", priority=10)
    queue.add_url("https://high.com", priority=0)
    url = await queue.get_next()
    assert url == "https://high.com"


@pytest.mark.asyncio
async def test_get_next_empty(queue):
    url = await queue.get_next()
    assert url is None


def test_mark_processed(queue):
    queue.add_url("https://example.com")
    queue.mark_processed("https://example.com")
    assert "https://example.com" in queue.processed_urls


def test_mark_failed(queue):
    queue.mark_failed("https://example.com", "timeout")
    assert queue.url_errors["https://example.com"] == "timeout"


def test_get_stats(queue):
    queue.add_url("https://example.com")
    queue.mark_processed("https://p1.com")
    queue.mark_failed("https://f1.com", "error")
    stats = queue.get_stats()
    assert stats["queue_len"] == 1
    assert stats["processed"] == 1
    assert stats["errors"] == 1


def test_is_empty(queue):
    assert queue.is_empty()
    queue.add_url("https://example.com")
    assert not queue.is_empty()