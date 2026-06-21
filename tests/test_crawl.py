import asyncio
import time

import pytest
from aioresponses import aioresponses

from crawler.client import AsyncCrawler


def make_html(title: str, links: list[str]) -> str:
    body = "\n".join(f'<a href="{l}">{l}</a>' for l in links)
    return f"<html><head><title>{title}</title></head><body>{body}</body></html>"


@pytest.fixture
def crawler():
    return AsyncCrawler(
        max_concurrent=3,
        timeout=5,
        respect_robots=False,
        requests_per_second=1000.0,
        min_delay=0.0,
    )


@pytest.mark.asyncio
async def test_crawl_max_depth_zero(crawler):
    """Глубина 0: только стартовая страница, ссылки не идут."""
    async with crawler:
        with aioresponses() as m:
            m.get(
                "https://example.com/",
                status=200,
                body=make_html("Root", ["https://example.com/a"]),
            )
            m.get("https://example.com/a", status=200, body=make_html("A", []))
            results = await crawler.crawl(
                ["https://example.com/"],
                max_pages=10,
                max_depth=0,
                same_domain_only=True,
            )
    assert "https://example.com/" in results
    assert "https://example.com/a" not in results


@pytest.mark.asyncio
async def test_crawl_max_depth_one(crawler):
    """Глубина 1: стартовая + её прямые ссылки."""
    async with crawler:
        with aioresponses() as m:
            m.get(
                "https://example.com/",
                status=200,
                body=make_html("Root", ["https://example.com/a"]),
            )
            m.get(
                "https://example.com/a",
                status=200,
                body=make_html("A", ["https://example.com/b"]),
            )
            m.get("https://example.com/b", status=200, body=make_html("B", []))
            results = await crawler.crawl(
                ["https://example.com/"],
                max_pages=10,
                max_depth=1,
                same_domain_only=True,
            )
    assert "https://example.com/" in results
    assert "https://example.com/a" in results
    assert "https://example.com/b" not in results


@pytest.mark.asyncio
async def test_crawl_same_domain_only(crawler):
    """same_domain_only фильтрует ссылки на чужой домен."""
    async with crawler:
        with aioresponses() as m:
            m.get(
                "https://example.com/",
                status=200,
                body=make_html(
                    "Root",
                    ["https://example.com/a", "https://other.com/x"],
                ),
            )
            m.get("https://example.com/a", status=200, body=make_html("A", []))
            results = await crawler.crawl(
                ["https://example.com/"],
                max_pages=10,
                max_depth=2,
                same_domain_only=True,
            )
    assert "https://example.com/" in results
    assert "https://example.com/a" in results
    assert "https://other.com/x" not in results


@pytest.mark.asyncio
async def test_crawl_exclude_patterns(crawler):
    async with crawler:
        with aioresponses() as m:
            m.get(
                "https://example.com/",
                status=200,
                body=make_html(
                    "Root",
                    [
                        "https://example.com/admin/x",
                        "https://example.com/page",
                    ],
                ),
            )
            m.get("https://example.com/page", status=200, body=make_html("P", []))
            results = await crawler.crawl(
                ["https://example.com/"],
                max_pages=10,
                max_depth=2,
                same_domain_only=True,
                exclude_patterns=["/admin/"],
            )
    assert "https://example.com/admin/x" not in results
    assert "https://example.com/page" in results


@pytest.mark.asyncio
async def test_crawl_include_patterns(crawler):
    async with crawler:
        with aioresponses() as m:
            m.get(
                "https://example.com/",
                status=200,
                body=make_html(
                    "Root",
                    [
                        "https://example.com/blog/1",
                        "https://example.com/about",
                    ],
                ),
            )
            m.get("https://example.com/blog/1", status=200, body=make_html("B", []))
            results = await crawler.crawl(
                ["https://example.com/"],
                max_pages=10,
                max_depth=2,
                same_domain_only=True,
                include_patterns=["/blog/"],
            )
    assert "https://example.com/blog/1" in results
    assert "https://example.com/about" not in results


@pytest.mark.asyncio
async def test_crawl_no_duplicate_processing(crawler):
    """Циклические ссылки не приводят к повторной обработке."""
    async with crawler:
        with aioresponses() as m:
            m.get(
                "https://example.com/",
                status=200,
                body=make_html("R", ["https://example.com/a"]),
            )
            m.get(
                "https://example.com/a",
                status=200,
                body=make_html(
                    "A",
                    ["https://example.com/", "https://example.com/b"],
                ),
            )
            m.get(
                "https://example.com/b",
                status=200,
                body=make_html("B", ["https://example.com/a"]),
            )
            results = await crawler.crawl(
                ["https://example.com/"],
                max_pages=10,
                max_depth=5,
                same_domain_only=True,
            )
    assert len(results) == 3
    assert all(
        u in results
        for u in (
            "https://example.com/",
            "https://example.com/a",
            "https://example.com/b",
        )
    )


@pytest.mark.asyncio
async def test_crawl_max_pages_limit(crawler):
    """max_pages ограничивает обработку."""
    async with crawler:
        with aioresponses() as m:
            for i in range(20):
                next_link = (
                    [f"https://example.com/p{i+1}"] if i < 19 else []
                )
                m.get(
                    f"https://example.com/p{i}",
                    status=200,
                    body=make_html(f"P{i}", next_link),
                )
            results = await crawler.crawl(
                ["https://example.com/p0"],
                max_pages=5,
                max_depth=20,
                same_domain_only=True,
            )
    assert len(results) <= 5 + crawler.max_concurrent
    assert len(results) >= 5


@pytest.mark.asyncio
async def test_fetch_urls_parallel_faster_than_sequential():
    """Параллельная загрузка с задержкой быстрее последовательной."""

    async def slow_callback(url, **kwargs):
        await asyncio.sleep(0.1)
        from aiohttp import web

        return web.Response(body=b"ok", status=200)

    async with AsyncCrawler(
        max_concurrent=10,
        timeout=5,
        respect_robots=False,
        requests_per_second=1000.0,
        min_delay=0.0,
    ) as crawler:
        urls = [f"https://example.com/p{i}" for i in range(5)]
        with aioresponses() as m:
            for u in urls:
                m.get(u, callback=slow_callback)
            t0 = time.perf_counter()
            await crawler.fetch_urls(urls)
            parallel_time = time.perf_counter() - t0

        with aioresponses() as m:
            for u in urls:
                m.get(u, callback=slow_callback)
            t0 = time.perf_counter()
            await crawler.fetch_urls_sequential(urls)
            sequential_time = time.perf_counter() - t0

    assert parallel_time < sequential_time
