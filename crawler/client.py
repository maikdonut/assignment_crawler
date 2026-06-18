import aiohttp
import asyncio
import logging
import time
from urllib.parse import urlparse
from aiohttp.web_fileresponse import NOSENDFILE
from crawler.parser import HTMLParser
from crawler.queue import CrawlerQueue
from crawler.semaphore import SemaphoreManager
from crawler.rate_limiter import RateLimiter
from crawler.robots import RobotsParser

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class AsyncCrawler:
    def __init__(self, max_concurrent: int = 10, timeout: int = 5,
             requests_per_second: float = 1.0, respect_robots: bool = True,
             min_delay: float = 0.5, max_retries:int = 3, user_agent: str = "AsyncCrawler/1.0"):
        self.session = None
        self.max_concurrent = max_concurrent
        self.visited_urls = set()
        self.failed_urls = {}
        self.processed_urls = {}
        self.url_depths = {}
        self.queue = CrawlerQueue()
        self.semaphore = SemaphoreManager(max_concurrent)
        self.timeout = aiohttp.ClientTimeout(total=timeout)
        self.parser = HTMLParser()
        self.rate_limiter = RateLimiter(requests_per_second=requests_per_second)
        self.robots_parser = RobotsParser()
        self.respect_robots = respect_robots
        self.user_agent = user_agent
        self.max_retries = max_retries

    async def __aenter__(self):
        self.session = aiohttp.ClientSession(
            timeout=self.timeout,
            headers={"User-Agent": self.user_agent}
        )
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.session.close()

    async def fetch_url(self, url: str) -> str | None:
        domain = urlparse(url).netloc

        if self.respect_robots:
            await self.robots_parser.fetch_robots(f"https://{domain}")
            if not self.robots_parser.can_fetch(url, self.user_agent):
                logger.info(f"Заблокировано robots.txt: {url}")
                return None

        await self.rate_limiter.acquire(domain)

        retries = self.max_retries
        while retries > 0:
            retries -= 1
            async with self.semaphore.acquire(url):
                try:
                    logger.info(f"Обработка url: {url}")
                    async with self.session.get(url) as response:
                        logger.info(f"url: {url} успешно обработан")
                        return await response.text()
                except aiohttp.ClientResponseError as e:
                    logger.error(f"Ошибка при ответе сервера ({e}) на url: {url}")
                    delay = 2 ** (self.max_retries - retries)
                    logger.info(f"Повтор через {delay} сек...")
                    await asyncio.sleep(delay)
                except aiohttp.ClientError as e:
                    logger.error(f"Сетевая ошибка при загрузке ({e}) url: {url}")
                    delay = 2 ** (self.max_retries - retries)
                    logger.info(f"Повтор через {delay} сек...")
                    await asyncio.sleep(delay)
                except asyncio.TimeoutError:
                    logger.error(f"Превышено время ожидания выполнения url: {url}")
                    delay = 2 ** (self.max_retries - retries)
                    logger.info(f"Повтор через {delay} сек...")
                    await asyncio.sleep(delay)

        logger.error(f"Все попытки исчерпаны для url: {url}")
        return None

    async def fetch_urls(self, urls: list[str]) -> dict[str, str]:
        logger.info("Обработка url страниц")
        responses = await asyncio.gather(
            *[self.fetch_url(url) for url in urls]
        )
        success = sum(1 for r in responses if r is not None)
        failed = len(responses) - success
        logger.info(f"Успешно: {success}, ошибок: {failed}")
        return {url: resp for url, resp in zip(urls, responses)}

    async def fetch_urls_sequential(self, urls: list[str]) -> dict[str, str]:
        results = {}
        for url in urls:
            result = await self.fetch_url(url)
            results[url] = result
        return results

    async def fetch_and_parse(self, url: str) -> dict | None:
        html = await self.fetch_url(url)
        if html is None:
            return None
        return await self.parser.parse_html(html, url)


    async def crawl(self, start_urls: list[str], max_pages: int = 100, 
                    same_domain_only: bool = True, max_depth: int = 3,
                    exclude_patterns: list[str] = None, 
                    include_patterns: list[str] = None) -> dict:
        base_domain = urlparse(start_urls[0]).netloc
        start_time = time.time()
        for url in start_urls:
            self.visited_urls.add(url)
            self.url_depths[url] = 0
            self.queue.add_url(url)
        while not self.queue.is_empty() and len(self.processed_urls) < max_pages:
            url = await self.queue.get_next()
            current_depth = self.url_depths.get(url, 0)
            result = await self.fetch_and_parse(url)
            if result is not None:
                self.queue.mark_processed(url)
                self.visited_urls.add(url)
                self.processed_urls[url] = result
                if current_depth < max_depth:
                    for link in result['links']:
                        if link not in self.visited_urls and self._should_crawl(
                            link, base_domain, same_domain_only, exclude_patterns, include_patterns
                        ):
                            self.visited_urls.add(link)
                            self.url_depths[link] = current_depth + 1
                            self.queue.add_url(link)
            else:
                self.queue.mark_failed(url, "None")
            stats = self.queue.get_stats()
            elapsed = time.time() - start_time
            speed = len(self.processed_urls) / elapsed if elapsed > 0 else 0
            logger.info(f"Обработано: {stats['processed']} | В очереди: {stats['queue_len']} | Ошибок: {stats['errors']} | Глубина: {current_depth} | Скорость: {speed:.2f} стр/сек")

        return self.processed_urls

    def _should_crawl(self, url: str, base_domain: str, same_domain_only: bool, 
                  exclude_patterns: list[str] = None, include_patterns: list[str] = None) -> bool:
        if same_domain_only and urlparse(url).netloc != base_domain:
            return False
        if exclude_patterns:
            if any(pattern in url for pattern in exclude_patterns):
                return False
        if include_patterns:
            if not any(pattern in url for pattern in include_patterns):
                return False
        return True
            
        