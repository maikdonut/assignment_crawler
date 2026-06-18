import asyncio
import logging

logger = logging.getLogger(__name__)

class TransientError(Exception):
    pass

class PermanentError(Exception):
    pass

class NetworkError(Exception):
    pass

class ParseError(Exception):
    pass

class RetryStrategy:
    def __init__(self, max_retries: int = 3, backoff_factor: float = 2.0, retry_on: list = None):
        self.max_retries = max_retries
        self.backoff_factor = backoff_factor
        self.retry_on = retry_on or [TransientError, NetworkError]
        self.stats = {
            "transient": 0,
            "network": 0,
            "permanent": 0,
            "retried_success": 0
        }
    async def execute_with_retry(self, coro, *args, **kwargs):
        for attempt in range(self.max_retries):
            try:
                result = await coro(*args, **kwargs)
                if attempt > 0:
                    self.stats["retried_success"] += 1
                return result
            except Exception as e:
                if isinstance(e, tuple(self.retry_on)):
                    if isinstance(e, NetworkError):
                        self.stats["network"] += 1
                    else:
                        self.stats["transient"] += 1
                    delay = self.backoff_factor ** attempt
                    logger.warning(f"Попытка {attempt + 1}/{self.max_retries} не удалась: {e}. Повтор через {delay:.1f} сек.")
                    await asyncio.sleep(delay)
                else:
                    self.stats["permanent"] += 1
                    logger.error(f"Постоянная ошибка: {e}")
                    return None
        logger.error(f"Все {self.max_retries} попытки исчерпаны.")
        return None
