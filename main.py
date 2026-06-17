import asyncio
import time
from crawler.client import AsyncCrawler 


async def measure(label: str, coro):
    start = time.perf_counter()
    result = await coro
    elapsed = time.perf_counter() - start
    print(f"{label}: {elapsed:.2f} сек")
    return result


async def main():
    crawler = AsyncCrawler(max_concurrent=5, timeout=15)
    urls = [
        "https://example.com",
        "https://python.org",
        "https://httpbin.org/delay/1",
        "https://httpbin.org/delay/2",
        "https://httpbin.org/delay/3",
        "https://httpbin.org/delay/10",
        "https://httpbin.org/status/404",
        "https://httpbin.org/status/500",
        "https://nonexistent.url.xyz",
    ]
    results = await measure("Последовательно", crawler.fetch_urls_sequential(urls))
    results = await measure("Параллельно", crawler.fetch_urls(urls))
    await crawler.close()


if __name__ == "__main__":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(main())


