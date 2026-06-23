import asyncio
import time
import random
import logging
from collections import deque

logger = logging.getLogger(__name__)


class RateLimiter:
    """Ограничение скорости запросов с поддержкой per-domain лимитов и jitter."""

    def __init__(
        self,
        requests_per_second: float = 1.0,
        per_domain: bool = True,
        jitter: float = 0.0,
        min_delay: float = 0.0,
    ):
        self.requests_per_second = requests_per_second
        self.per_domain = per_domain
        self.last_request: dict[str, float] = {}
        self.base_delay = 1.0 / requests_per_second if requests_per_second > 0 else 0.0
        self.min_delay = min_delay
        self.jitter = jitter
        self.crawl_delays: dict[str, float] = {}
        self._delays_history: deque = deque(maxlen=100)
        self._request_count = 0
        self._locks: dict[str, asyncio.Lock] = {}
        self._locks_guard = asyncio.Lock()

    def set_crawl_delay(self, domain: str, delay: float) -> None:
        """Установить задержку из robots.txt для конкретного домена."""
        if delay > 0:
            self.crawl_delays[domain] = delay

    def _required_delay(self, domain: str | None) -> float:
        crawl_delay = self.crawl_delays.get(domain or "", 0.0)
        return max(self.base_delay, self.min_delay, crawl_delay)

    async def _lock_for(self, key: str) -> asyncio.Lock:
        async with self._locks_guard:
            if key not in self._locks:
                self._locks[key] = asyncio.Lock()
            return self._locks[key]

    async def acquire(self, domain: str | None = None) -> None:
        """Ожидание разрешения на запрос. Учитывает rps, min_delay и crawl-delay."""
        key = domain if self.per_domain else "global"
        lock = await self._lock_for(key)
        async with lock:
            now = time.time()
            required = self._required_delay(domain)
            sleep_time = 0.0

            if key in self.last_request:
                time_diff = now - self.last_request[key]
                if time_diff < required:
                    sleep_time = required - time_diff
                    if self.jitter:
                        sleep_time += random.uniform(0, self.jitter)
                    await asyncio.sleep(sleep_time)

            self.last_request[key] = time.time()
            self._delays_history.append(sleep_time)
            self._request_count += 1

    def get_stats(self) -> dict:
        """Статистика по rate limiter: число запросов, средняя задержка, домены."""
        avg_delay = (
            sum(self._delays_history) / len(self._delays_history)
            if self._delays_history
            else 0.0
        )
        return {
            "requests": self._request_count,
            "avg_delay": round(avg_delay, 3),
            "tracked_domains": len(self.last_request),
        }
