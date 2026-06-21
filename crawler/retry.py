import asyncio
import logging

logger = logging.getLogger(__name__)


class TransientError(Exception):
    """Временная ошибка: таймаут, 429, 503, 5xx — стоит ретраить."""


class PermanentError(Exception):
    """Постоянная ошибка: 401, 403, 404 — ретраить не нужно."""


class NetworkError(Exception):
    """Сетевая ошибка: connection refused, DNS failure — ретраить."""


class ParseError(Exception):
    """Ошибка парсинга HTML/XML."""


class RetryStrategy:
    """Стратегия повторных попыток с экспоненциальным backoff и классификацией ошибок."""

    def __init__(
        self,
        max_retries: int = 3,
        backoff_factor: float = 2.0,
        retry_on: list | None = None,
        network_max_retries: int | None = None,
    ):
        self.max_retries = max_retries
        self.backoff_factor = backoff_factor
        self.retry_on = retry_on or [TransientError, NetworkError]
        # Сетевые ошибки можем ретраить дольше, чем транзиентные
        self.network_max_retries = network_max_retries or max_retries
        self.stats: dict = {
            "transient": 0,
            "network": 0,
            "permanent": 0,
            "retried_success": 0,
            "permanent_urls": [],
        }

    def _max_retries_for(self, exc: Exception) -> int:
        if isinstance(exc, NetworkError):
            return self.network_max_retries
        return self.max_retries

    async def execute_with_retry(self, coro, *args, **kwargs):
        """Выполнить корутину с повторами при transient/network ошибках."""
        url = kwargs.pop("_retry_url", args[0] if args else None)
        last_exc: Exception | None = None
        attempt = 0
        while True:
            try:
                result = await coro(*args, **kwargs)
                if attempt > 0:
                    self.stats["retried_success"] += 1
                    logger.info(
                        f"Успех на попытке {attempt + 1} для {url}"
                    )
                return result
            except Exception as e:
                last_exc = e
                if isinstance(e, tuple(self.retry_on)):
                    if isinstance(e, NetworkError):
                        self.stats["network"] += 1
                    else:
                        self.stats["transient"] += 1
                    max_for_this = self._max_retries_for(e)
                    if attempt + 1 >= max_for_this:
                        logger.error(
                            f"Все {max_for_this} попыток исчерпаны для {url}: "
                            f"{type(e).__name__}: {e}"
                        )
                        return None
                    delay = self.backoff_factor ** attempt
                    logger.warning(
                        f"Попытка {attempt + 1}/{max_for_this} для {url}: "
                        f"{type(e).__name__}: {e}. Повтор через {delay:.2f} сек."
                    )
                    await asyncio.sleep(delay)
                    attempt += 1
                    continue
                self.stats["permanent"] += 1
                if url and url not in self.stats["permanent_urls"]:
                    self.stats["permanent_urls"].append(url)
                logger.error(
                    f"Постоянная ошибка для {url}: {type(e).__name__}: {e}"
                )
                return None
