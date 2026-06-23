import asyncio

import pytest
import time
from crawler.rate_limiter import RateLimiter


@pytest.fixture
def limiter():
    return RateLimiter(requests_per_second=10.0)


@pytest.fixture
def slow_limiter():
    return RateLimiter(requests_per_second=2.0)


@pytest.mark.asyncio
async def test_first_request_no_delay(limiter):
    start = time.perf_counter()
    await limiter.acquire("example.com")
    elapsed = time.perf_counter() - start
    assert elapsed < 0.1


@pytest.mark.asyncio
async def test_rate_limiting_applied(slow_limiter):
    await slow_limiter.acquire("example.com")
    start = time.perf_counter()
    await slow_limiter.acquire("example.com")
    elapsed = time.perf_counter() - start
    assert elapsed >= 0.4


@pytest.mark.asyncio
async def test_per_domain_separate_limits(slow_limiter):
    await slow_limiter.acquire("domain1.com")
    start = time.perf_counter()
    await slow_limiter.acquire("domain2.com")
    elapsed = time.perf_counter() - start
    assert elapsed < 0.2


@pytest.mark.asyncio
async def test_global_limit(slow_limiter):
    slow_limiter.per_domain = False
    await slow_limiter.acquire("domain1.com")
    start = time.perf_counter()
    await slow_limiter.acquire("domain2.com")
    elapsed = time.perf_counter() - start
    assert elapsed >= 0.4


@pytest.mark.asyncio
async def test_jitter_added():
    limiter = RateLimiter(requests_per_second=2.0, jitter=0.2)
    await limiter.acquire("example.com")
    start = time.perf_counter()
    await limiter.acquire("example.com")
    elapsed = time.perf_counter() - start
    assert elapsed >= 0.4


@pytest.mark.asyncio
async def test_concurrent_acquire_same_domain():
    """Параллельные acquire одного домена сериализуются и соблюдают задержку."""
    limiter = RateLimiter(requests_per_second=5.0)
    start = time.perf_counter()
    await asyncio.gather(*[limiter.acquire("example.com") for _ in range(10)])
    elapsed = time.perf_counter() - start
    assert elapsed >= 9 * 0.2 * 0.9