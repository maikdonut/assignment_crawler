import asyncio
import logging
import time
from urllib.parse import urlparse

import aiohttp

from crawler.parser import HTMLParser
from crawler.queue import CrawlerQueue
from crawler.rate_limiter import RateLimiter
from crawler.retry import (
    NetworkError,
    PermanentError,
    RetryStrategy,
    TransientError,
)
from crawler.robots import RobotsParser
from crawler.semaphore import SemaphoreManager
from crawler.storage import DataStorage


logger = logging.getLogger(__name__)


class AsyncCrawler:
    """Асинхронный краулер: rate limiting, robots.txt, retry, параллельный обход."""

    def __init__(
        self,
        max_concurrent: int = 10,
        timeout: int | float | None = None,
        connect_timeout: float | None = None,
        read_timeout: float | None = None,
        total_timeout: float | None = None,
        requests_per_second: float = 1.0,
        respect_robots: bool = True,
        min_delay: float = 0.5,
        jitter: float = 0.0,
        max_retries: int = 3,
        backoff_factor: float = 2.0,
        user_agent: str = "AsyncCrawler/1.0",
        storage: DataStorage | None = None,
    ):
        self.session: aiohttp.ClientSession | None = None
        self.max_concurrent = max_concurrent
        self.user_agent = user_agent
        self.respect_robots = respect_robots

        if total_timeout is None:
            total_timeout = float(timeout) if timeout is not None else 30.0
        self.timeout = aiohttp.ClientTimeout(
            total=total_timeout,
            connect=connect_timeout,
            sock_read=read_timeout,
        )

        self.parser = HTMLParser()
        self.queue = CrawlerQueue()
        self.semaphore = SemaphoreManager(max_concurrent)
        self.rate_limiter = RateLimiter(
            requests_per_second=requests_per_second,
            min_delay=min_delay,
            jitter=jitter,
        )
        self.robots_parser = RobotsParser()
        self.retry_strategy = RetryStrategy(
            max_retries=max_retries,
            backoff_factor=backoff_factor,
        )
        self.storage = storage

        self.visited_urls: set[str] = set()
        self.failed_urls: dict[str, str] = {}
        self.processed_urls: dict[str, dict] = {}
        self.url_depths: dict[str, int] = {}
        self._state_lock = asyncio.Lock()

        self._blocked_by_robots = 0
        self._start_time: float | None = None

    async def __aenter__(self):
        await self._open()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.close()

    async def _open(self) -> None:
        if self.session is None or self.session.closed:
            self.session = aiohttp.ClientSession(
                timeout=self.timeout,
                headers={"User-Agent": self.user_agent},
            )

    async def close(self) -> None:
        """Корректно закрыть HTTP-сессию и хранилище."""
        if self.session is not None and not self.session.closed:
            await self.session.close()
        self.session = None
        if self.storage is not None:
            await self.storage.close()

    async def _do_request(self, url: str) -> dict:
        """Один HTTP-запрос. Сетевые/HTTP ошибки маппятся в NetworkError/Transient/Permanent."""
        async with self.semaphore.acquire(url):
            logger.info(f"Загрузка: {url}")
            try:
                async with self.session.get(url) as response:
                    status = response.status
                    if status in (429, 503):
                        raise TransientError(f"HTTP {status}")
                    if status in (401, 403, 404):
                        raise PermanentError(f"HTTP {status}")
                    if status >= 500:
                        raise TransientError(f"HTTP {status}")
                    if status >= 400:
                        raise PermanentError(f"HTTP {status}")
                    text = await response.text()
                    logger.info(f"OK: {url} ({status})")
                    return {
                        "text": text,
                        "status_code": status,
                        "content_type": response.content_type,
                    }
            except (TransientError, PermanentError, NetworkError):
                raise
            except asyncio.TimeoutError as e:
                raise TransientError(f"Timeout: {e}") from e
            except aiohttp.ClientResponseError as e:
                if e.status in (429, 503) or e.status >= 500:
                    raise TransientError(f"HTTP {e.status}") from e
                raise PermanentError(f"HTTP {e.status}") from e
            except aiohttp.ClientConnectionError as e:
                raise NetworkError(f"Connection error: {e}") from e
            except aiohttp.ClientError as e:
                raise NetworkError(f"Client error: {e}") from e

    async def _fetch_response(self, url: str) -> dict | None:
        """Загрузить одну страницу с rate limiting, robots.txt и retry."""
        if self.session is None:
            await self._open()

        domain = urlparse(url).netloc

        if self.respect_robots:
            await self.robots_parser.fetch_robots(url, session=self.session)
            if not self.robots_parser.can_fetch(url, self.user_agent):
                logger.info(f"Заблокировано robots.txt: {url}")
                async with self._state_lock:
                    self._blocked_by_robots += 1
                return None
            crawl_delay = self.robots_parser.get_crawl_delay(url, self.user_agent)
            if crawl_delay > 0:
                self.rate_limiter.set_crawl_delay(domain, crawl_delay)

        await self.rate_limiter.acquire(domain)

        return await self.retry_strategy.execute_with_retry(
            self._do_request, url, _retry_url=url
        )

    async def fetch_url(self, url: str) -> str:
        """Загрузить одну страницу. Возвращает HTML-текст или пустую строку при ошибке."""
        response = await self._fetch_response(url)
        return response["text"] if response else ""

    async def fetch_urls(self, urls: list[str]) -> dict[str, str]:
        """Параллельная загрузка списка URL."""
        logger.info(f"Параллельная загрузка {len(urls)} URL")
        responses = await asyncio.gather(
            *[self.fetch_url(url) for url in urls]
        )
        success = sum(1 for r in responses if r)
        logger.info(f"Успешно: {success}, ошибок: {len(responses) - success}")
        return {url: resp for url, resp in zip(urls, responses)}

    async def fetch_urls_sequential(self, urls: list[str]) -> dict[str, str]:
        """Последовательная загрузка (для сравнения с параллельной)."""
        results: dict[str, str] = {}
        for url in urls:
            results[url] = await self.fetch_url(url)
        return results

    async def fetch_and_parse(self, url: str) -> dict | None:
        """Загрузить и распарсить страницу. Результат содержит url, title, links, text, metadata, etc."""
        response = await self._fetch_response(url)
        if response is None:
            return None
        result = await self.parser.parse_html(response["text"], url)
        result["url"] = url
        result["status_code"] = response["status_code"]
        result["content_type"] = response["content_type"]
        return result

    def get_failed_count(self) -> int:
        return len(self.failed_urls)

    def get_rate_stats(self) -> dict:
        """Статистика по rate limiting и robots.txt."""
        rl = self.rate_limiter.get_stats()
        return {
            **rl,
            "blocked_by_robots": self._blocked_by_robots,
            "active_tasks": self.semaphore.task_counter,
        }

    def _should_crawl(
        self,
        url: str,
        base_domains: set[str],
        same_domain_only: bool,
        exclude_patterns: list[str] | None,
        include_patterns: list[str] | None,
    ) -> bool:
        try:
            parsed = urlparse(url)
        except Exception:
            return False
        if parsed.scheme not in ("http", "https"):
            return False
        if not parsed.netloc:
            return False
        if same_domain_only and parsed.netloc not in base_domains:
            return False
        if exclude_patterns and any(p and p in url for p in exclude_patterns):
            return False
        if include_patterns and not any(p and p in url for p in include_patterns):
            return False
        return True

    async def crawl(
        self,
        start_urls: list[str],
        max_pages: int = 100,
        same_domain_only: bool = True,
        max_depth: int = 3,
        exclude_patterns: list[str] | None = None,
        include_patterns: list[str] | None = None,
    ) -> dict:
        """Параллельный обход с пулом воркеров.

        Воркеры читают URL из общей очереди, обрабатывают параллельно,
        добавляют новые ссылки обратно в очередь до достижения max_pages/max_depth.
        """
        if self.session is None:
            await self._open()

        base_domains = {urlparse(u).netloc for u in start_urls if urlparse(u).netloc}
        self._start_time = time.time()

        async with self._state_lock:
            for url in start_urls:
                if url in self.visited_urls:
                    continue
                self.visited_urls.add(url)
                self.url_depths[url] = 0
                self.queue.add_url(url)

        active = [0]

        async def worker(worker_id: int):
            while True:
                if len(self.processed_urls) >= max_pages:
                    return
                url = await self.queue.get_next()
                if url is None:
                    if active[0] == 0:
                        return
                    await asyncio.sleep(0.05)
                    continue

                active[0] += 1
                try:
                    if len(self.processed_urls) >= max_pages:
                        continue
                    current_depth = self.url_depths.get(url, 0)
                    try:
                        result = await self.fetch_and_parse(url)
                    except Exception as e:
                        logger.error(f"Ошибка обработки {url}: {e}")
                        result = None

                    if result is not None:
                        async with self._state_lock:
                            if len(self.processed_urls) >= max_pages:
                                continue
                            self.queue.mark_processed(url)
                            self.processed_urls[url] = result
                        if self.storage is not None:
                            try:
                                await self.storage.save({
                                    "url": url,
                                    "title": result.get("title"),
                                    "text": result.get("text", ""),
                                    "links": result.get("links", []),
                                    "metadata": result.get("metadata", {}),
                                    "status_code": result.get("status_code"),
                                    "content_type": result.get("content_type"),
                                })
                            except Exception as e:
                                logger.error(f"Ошибка сохранения {url}: {e}")
                        if current_depth < max_depth:
                            async with self._state_lock:
                                for link in result.get("links", []):
                                    if link in self.visited_urls:
                                        continue
                                    if not self._should_crawl(
                                        link,
                                        base_domains,
                                        same_domain_only,
                                        exclude_patterns,
                                        include_patterns,
                                    ):
                                        continue
                                    self.visited_urls.add(link)
                                    self.url_depths[link] = current_depth + 1
                                    self.queue.add_url(link)
                    else:
                        async with self._state_lock:
                            self.queue.mark_failed(url, "fetch failed")
                            self.failed_urls[url] = "fetch failed"

                    self._log_progress(worker_id, current_depth)
                finally:
                    active[0] -= 1

        workers = [
            asyncio.create_task(worker(i)) for i in range(self.max_concurrent)
        ]
        try:
            await asyncio.gather(*workers, return_exceptions=True)
        finally:
            print()
        return self.processed_urls

    def _log_progress(self, worker_id: int, depth: int) -> None:
        if self._start_time is None:
            return
        elapsed = max(time.time() - self._start_time, 1e-6)
        stats = self.queue.get_stats()
        speed = stats["processed"] / elapsed
        logger.info(
            f"[w{worker_id}] processed={stats['processed']} "
            f"queued={stats['queue_len']} errors={stats['errors']} "
            f"depth={depth} speed={speed:.2f} стр/сек"
        )
        try:
            print(
                f"\rОбработано: {stats['processed']} | Очередь: {stats['queue_len']} | "
                f"Ошибок: {stats['errors']} | Активных: {self.semaphore.task_counter} | "
                f"{speed:.1f} стр/с",
                end="",
                flush=True,
            )
        except Exception:
            pass
