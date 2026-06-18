import sys
import asyncio
import time
from crawler.client import AsyncCrawler


async def measure(label: str, coro):
    start = time.perf_counter()
    result = await coro
    elapsed = time.perf_counter() - start
    print(f"{label}: {elapsed:.2f} сек")
    return result


async def demo_day1():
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
    async with AsyncCrawler(max_concurrent=5, timeout=20) as crawler:
        await measure("Последовательно", crawler.fetch_urls_sequential(urls))
        await measure("Параллельно", crawler.fetch_urls(urls))


async def demo_day2():
    urls = [
        "https://example.com",
        "https://python.org",
    ]
    async with AsyncCrawler(max_concurrent=5, timeout=15) as crawler:
        for url in urls:
            result = await crawler.fetch_and_parse(url)
            print(f"\nURL: {url}")
            print(f"Title: {result['metadata']['title']}")
            print(f"Ссылок: {len(result['links'])}")
            print(f"Длина текста: {len(result['text'])}")
            print(f"Изображений: {len(result['images'])}")
            print(f"Заголовков: {len(result['headings'])}")
            print(f"Таблиц: {len(result['tables'])}")
            print(f"Первые 3 ссылки: {result['links'][:3]}")
            print(f"Первые 3 заголовка: {result['headings'][:3]}")

async def demo_day3():
    async with AsyncCrawler(max_concurrent=5, timeout=15) as crawler:
        results = await crawler.crawl(
            start_urls=["https://example.com"],
            max_pages=10,
            same_domain_only=False,
            max_depth=2
        )
        print(f"\nОбработано страниц: {len(results)}")
        for url, data in results.items():
            print(f"\nURL: {url}")
            print(f"Title: {data['metadata']['title']}")
            print(f"Ссылок: {len(data['links'])}")


async def demo_day4():
    async with AsyncCrawler(
        max_concurrent=5,
        timeout=15,
        requests_per_second=2.0,
        respect_robots=True,
        min_delay=0.5,
        user_agent="AsyncCrawler/1.0"
    ) as crawler:
        results = await crawler.crawl(
            start_urls=["https://example.com"],
            max_pages=5,
            same_domain_only=False,
            max_depth=1
        )
        print(f"\nОбработано страниц: {len(results)}")
        for url, data in results.items():
            print(f"\nURL: {url}")
            print(f"Title: {data['metadata']['title']}")

async def demo_day5():
    async with AsyncCrawler(
        max_concurrent=5,
        timeout=15,
        requests_per_second=2.0,
        respect_robots=False,
        user_agent="AsyncCrawler/1.0"
    ) as crawler:
        urls = [
            "https://example.com",
            "https://httpbin.org/status/404",
            "https://httpbin.org/status/503",
            "https://httpbin.org/delay/20",
        ]
        results = await crawler.fetch_urls(urls)
        for url, result in results.items():
            status = "OK" if result else "FAILED"
            print(f"{status}: {url}")
        
        stats = crawler.retry_strategy.stats
        print(f"\nСтатистика ошибок:")
        print(f"Временные: {stats['transient']}")
        print(f"Сетевые: {stats['network']}")
        print(f"Постоянные: {stats['permanent']}")
        print(f"Успешных повторов: {stats['retried_success']}")


async def demo_day6():
    import os
    from crawler.storage import JSONStorage, CSVStorage, SQLiteStorage
    
    os.makedirs("data/output", exist_ok=True)
    os.makedirs("data/db", exist_ok=True)
    
    urls = ["https://example.com"]
    
    for storage in [
        JSONStorage("data/output/results.json"),
        CSVStorage("data/output/results.csv"),
        SQLiteStorage("data/db/crawler.db")
    ]:
        async with AsyncCrawler(
            max_concurrent=5,
            timeout=15,
            requests_per_second=2.0,
            respect_robots=False,
            user_agent="AsyncCrawler/1.0",
            storage=storage
        ) as crawler:
            await crawler.crawl(
                start_urls=urls,
                max_pages=5,
                same_domain_only=False,
                max_depth=1
            )
        await storage.close()
        print(f"Сохранено в {type(storage).__name__}")

async def main():
    day = sys.argv[1] if len(sys.argv) > 1 else "6"
    
    if day == "1":
        await demo_day1()
    elif day == "2":
        await demo_day2()
    elif day == "3":
        await demo_day3()
    elif day == "4":
        await demo_day4()
    elif day == "5":
        await demo_day5()
    elif day == "6":
        await demo_day6()
    else:
        print(f"День {day} не найден")


if __name__ == "__main__":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(main())
