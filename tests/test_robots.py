import aiohttp
import pytest
from aioresponses import aioresponses

from crawler.robots import RobotsParser


ROBOTS_BASIC = """User-agent: *
Disallow: /admin/
Disallow: /private/
Allow: /
Crawl-delay: 2
"""

ROBOTS_BOT_SPECIFIC = """User-agent: GoodBot
Disallow:
Crawl-delay: 1

User-agent: BadBot
Disallow: /

User-agent: *
Disallow: /admin/
"""


@pytest.mark.asyncio
async def test_fetch_robots_basic_allow_disallow():
    parser = RobotsParser()
    with aioresponses() as m:
        m.get("https://example.com/robots.txt", status=200, body=ROBOTS_BASIC)
        async with aiohttp.ClientSession() as session:
            result = await parser.fetch_robots("https://example.com/", session=session)
    assert result is not None
    assert parser.can_fetch("https://example.com/page", "MyBot") is True
    assert parser.can_fetch("https://example.com/admin/index", "MyBot") is False
    assert parser.can_fetch("https://example.com/private/data", "MyBot") is False


@pytest.mark.asyncio
async def test_get_crawl_delay():
    parser = RobotsParser()
    with aioresponses() as m:
        m.get("https://example.com/robots.txt", status=200, body=ROBOTS_BASIC)
        async with aiohttp.ClientSession() as session:
            await parser.fetch_robots("https://example.com/", session=session)
    assert parser.get_crawl_delay("https://example.com/page", "*") == 2.0


@pytest.mark.asyncio
async def test_robots_cache_no_double_fetch():
    parser = RobotsParser()
    with aioresponses() as m:
        m.get("https://example.com/robots.txt", status=200, body=ROBOTS_BASIC)
        async with aiohttp.ClientSession() as session:
            r1 = await parser.fetch_robots("https://example.com/page1", session=session)
            r2 = await parser.fetch_robots("https://example.com/page2", session=session)
    assert r1 is r2
    assert "example.com" in parser.cache


@pytest.mark.asyncio
async def test_robots_user_agent_specific():
    parser = RobotsParser()
    with aioresponses() as m:
        m.get("https://example.com/robots.txt", status=200, body=ROBOTS_BOT_SPECIFIC)
        async with aiohttp.ClientSession() as session:
            await parser.fetch_robots("https://example.com/", session=session)
    assert parser.can_fetch("https://example.com/anything", "GoodBot") is True
    assert parser.can_fetch("https://example.com/anything", "BadBot") is False


@pytest.mark.asyncio
async def test_robots_404_allows_all():
    parser = RobotsParser()
    with aioresponses() as m:
        m.get("https://example.com/robots.txt", status=404)
        async with aiohttp.ClientSession() as session:
            result = await parser.fetch_robots("https://example.com/", session=session)
    assert result is None
    assert parser.can_fetch("https://example.com/anything", "*") is True
    assert parser.get_crawl_delay("https://example.com/anything", "*") == 0.0


@pytest.mark.asyncio
async def test_robots_network_error_allows_all():
    parser = RobotsParser()
    with aioresponses() as m:
        m.get(
            "https://example.com/robots.txt",
            exception=aiohttp.ClientConnectionError(),
        )
        async with aiohttp.ClientSession() as session:
            result = await parser.fetch_robots("https://example.com/", session=session)
    assert result is None
    assert parser.can_fetch("https://example.com/anything", "*") is True


@pytest.mark.asyncio
async def test_robots_uses_correct_scheme():
    parser = RobotsParser()
    with aioresponses() as m:
        m.get("http://example.com/robots.txt", status=200, body=ROBOTS_BASIC)
        async with aiohttp.ClientSession() as session:
            await parser.fetch_robots("http://example.com/", session=session)
    assert "example.com" in parser.cache
    assert parser.cache["example.com"] is not None
