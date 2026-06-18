import asyncio
import time
import random


class RateLimiter:
    def __init__(self, requests_per_second: float = 1.0, per_domain: bool = True, jitter: float = 0.0):
        self.requests_per_second = requests_per_second
        self.per_domain = per_domain
        self.last_request = {}   # domain -> timestamp
        self.min_delay = 1.0 / requests_per_second
        self.jitter = jitter

    async def acquire(self, domain: str = None):
        """
        Ожидание разрешения на запрос
        """
        key = domain if self.per_domain else "global"
        now_time = time.time()
        if key not in self.last_request:
            self.last_request[key] = time.time()
        request_time = self.last_request[key]
        time_diff = now_time - request_time
        if time_diff < self.min_delay:
            sleep_time = self.min_delay - time_diff + random.uniform(0, self.jitter)
            await asyncio.sleep(sleep_time)
        self.last_request[key] = time.time()