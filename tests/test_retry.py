import pytest
from crawler.retry import RetryStrategy, TransientError, PermanentError, NetworkError


@pytest.fixture
def strategy():
    return RetryStrategy(max_retries=3, backoff_factor=0.01)


@pytest.mark.asyncio
async def test_success_on_first_attempt(strategy):
    async def success():
        return "ok"
    result = await strategy.execute_with_retry(success)
    assert result == "ok"


@pytest.mark.asyncio
async def test_retry_on_transient_error(strategy):
    attempts = []

    async def flaky():
        attempts.append(1)
        if len(attempts) < 3:
            raise TransientError("temporary")
        return "ok"

    result = await strategy.execute_with_retry(flaky)
    assert result == "ok"
    assert len(attempts) == 3


@pytest.mark.asyncio
async def test_no_retry_on_permanent_error(strategy):
    attempts = []

    async def permanent():
        attempts.append(1)
        raise PermanentError("not found")

    result = await strategy.execute_with_retry(permanent)
    assert result is None
    assert len(attempts) == 1


@pytest.mark.asyncio
async def test_retry_on_network_error(strategy):
    attempts = []

    async def network():
        attempts.append(1)
        if len(attempts) < 2:
            raise NetworkError("connection refused")
        return "ok"

    result = await strategy.execute_with_retry(network)
    assert result == "ok"
    assert len(attempts) == 2


@pytest.mark.asyncio
async def test_all_retries_exhausted(strategy):
    async def always_fails():
        raise TransientError("always fails")

    result = await strategy.execute_with_retry(always_fails)
    assert result is None


@pytest.mark.asyncio
async def test_stats_updated(strategy):
    async def transient():
        raise TransientError("error")

    await strategy.execute_with_retry(transient)
    assert strategy.stats["transient"] > 0


@pytest.mark.asyncio
async def test_retried_success_counted(strategy):
    attempts = []

    async def flaky():
        attempts.append(1)
        if len(attempts) < 2:
            raise TransientError("temporary")
        return "ok"

    await strategy.execute_with_retry(flaky)
    assert strategy.stats["retried_success"] == 1