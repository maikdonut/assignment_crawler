import aiohttp
import asyncio
import logging


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class AsyncCrawler:
    def __init__(self, max_concurrent: int = 10, timeout: int = 5):
        self.session = None
        self.max_concurrent = max_concurrent
        self.semaphore = asyncio.Semaphore(max_concurrent)
        self.timeout = aiohttp.ClientTimeout(total=timeout)

    async def fetch_url(self, url: str) -> str | None:
        async with self.semaphore:
            try:
                logger.info(f"Обработка url: {url}")
                async with self.session.get(url) as response:
                    logger.info(f"url: {url} успешно обработан")
                    return await response.text()
            except aiohttp.ClientResponseError as e:
                logger.error(f"Ошибка при ответе сервера ({e}) на url: {url}")
                return None
            except aiohttp.ClientError as e:
                logger.error(f"Сетевая ошибка при загрузке ({e}) url: {url}")
                return None
            except asyncio.TimeoutError as e:
                logger.error(f"Превышено время ожидания выполнения url: {url}")
                return None
            

    async def fetch_urls(self, urls: list[str]) -> dict[str, str]:
        async with aiohttp.ClientSession(timeout=self.timeout) as self.session:
            logger.info("Обработка url страниц")
            responses = await asyncio.gather(
                *[self.fetch_url(url) for url in urls]
            )
            success = sum(1 for r in responses if r is not None)
            failed = len(responses) - success
            logger.info(f"Успешно: {success}, ошибок: {failed}")
            return {url: resp for url, resp in zip(urls, responses)}

    async def fetch_urls_sequential(self, urls: list[str]) -> dict[str, str]:
        async with aiohttp.ClientSession(timeout=self.timeout) as self.session:
            results = {}
            for url in urls:
                result = await self.fetch_url(url)
                results[url] = result
            return results

    async def close(self) -> None:
        if self.session:
            await self.session.close()