import asyncio
import os
import sys
import time

from crawler.client import AsyncCrawler


async def measure(label: str, coro):
    start = time.perf_counter()
    result = await coro
    elapsed = time.perf_counter() - start
    print(f"{label}: {elapsed:.2f} сек")
    return result


async def demo_performance():
    import psutil
    import requests

    urls = [
        "https://example.com",
        "https://iana.org/domains/example",
        "https://iana.org/",
        "https://iana.org/about",
        "https://iana.org/abuse",
    ]

    print("\n=== Синхронный краулер ===")
    process = psutil.Process(os.getpid())
    mem_before = process.memory_info().rss / 1024 / 1024
    start = time.perf_counter()
    for url in urls:
        try:
            requests.get(url, timeout=15)
        except Exception:
            pass
    sync_time = time.perf_counter() - start
    mem_after = process.memory_info().rss / 1024 / 1024
    print(f"Время: {sync_time:.2f} сек")
    print(f"Память: {mem_after - mem_before:.1f} MB")

    print("\n=== Асинхронный краулер ===")
    mem_before = process.memory_info().rss / 1024 / 1024
    start = time.perf_counter()
    async with AsyncCrawler(max_concurrent=5, timeout=15, respect_robots=False) as crawler:
        await crawler.fetch_urls(urls)
    async_time = time.perf_counter() - start
    mem_after = process.memory_info().rss / 1024 / 1024
    print(f"Время: {async_time:.2f} сек")
    print(f"Память: {mem_after - mem_before:.1f} MB")
    if async_time > 0:
        print(f"\nАсинхронный быстрее в {sync_time / async_time:.1f}x раз")


async def demo_day1():
    urls = [
        "https://example.com",
        "https://python.org",
        "https://httpbin.org/delay/1",
        "https://httpbin.org/delay/2",
        "https://httpbin.org/delay/3",
        "https://httpbin.org/status/404",
        "https://httpbin.org/status/500",
        "https://nonexistent.url.xyz",
    ]
    async with AsyncCrawler(max_concurrent=5, timeout=20, respect_robots=False) as crawler:
        await measure("Последовательно", crawler.fetch_urls_sequential(urls))
        await measure("Параллельно", crawler.fetch_urls(urls))


async def demo_day2():
    urls = [
        "https://example.com",
        "https://python.org",
    ]
    async with AsyncCrawler(max_concurrent=5, timeout=15, respect_robots=False) as crawler:
        for url in urls:
            result = await crawler.fetch_and_parse(url)
            if result is None:
                print(f"\n{url}: не удалось загрузить")
                continue
            print(f"\nURL: {result['url']}")
            print(f"Title: {result['metadata']['title']}")
            print(f"Ссылок: {len(result['links'])}")
            print(f"Длина текста: {len(result['text'])}")
            print(f"Изображений: {len(result['images'])}")
            print(f"Заголовков: {len(result['headings'])}")
            print(f"Таблиц: {len(result['tables'])}")
            print(f"Списков: {len(result['lists'])}")
            print(f"Первые 3 ссылки: {result['links'][:3]}")


async def demo_day3():
    async with AsyncCrawler(
        max_concurrent=5, timeout=15, respect_robots=False
    ) as crawler:
        results = await crawler.crawl(
            start_urls=["https://example.com"],
            max_pages=10,
            same_domain_only=False,
            max_depth=2,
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
        user_agent="AsyncCrawler/1.0",
    ) as crawler:
        results = await crawler.crawl(
            start_urls=["https://example.com"],
            max_pages=5,
            same_domain_only=False,
            max_depth=1,
        )
        print(f"\nОбработано страниц: {len(results)}")
        rate = crawler.get_rate_stats()
        print(f"Запросов: {rate['requests']}")
        print(f"Средняя задержка: {rate['avg_delay']}с")
        print(f"Заблокировано robots.txt: {rate['blocked_by_robots']}")


async def demo_day5():
    async with AsyncCrawler(
        max_concurrent=5,
        timeout=15,
        requests_per_second=2.0,
        respect_robots=False,
        user_agent="AsyncCrawler/1.0",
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
        print("\nСтатистика retry:")
        print(f"  Transient: {stats['transient']}")
        print(f"  Network: {stats['network']}")
        print(f"  Permanent: {stats['permanent']}")
        print(f"  Retried success: {stats['retried_success']}")
        print(f"  Permanent URLs: {stats['permanent_urls']}")


async def demo_day6():
    from crawler.storage import CSVStorage, JSONStorage, MultiStorage, SQLiteStorage

    os.makedirs("data/output", exist_ok=True)
    os.makedirs("data/db", exist_ok=True)

    storage = MultiStorage([
        JSONStorage("data/output/results.json"),
        CSVStorage("data/output/results.csv"),
        SQLiteStorage("data/db/crawler.db"),
    ])

    async with AsyncCrawler(
        max_concurrent=5,
        timeout=15,
        requests_per_second=2.0,
        respect_robots=False,
        user_agent="AsyncCrawler/1.0",
        storage=storage,
    ) as crawler:
        await crawler.crawl(
            start_urls=["https://example.com"],
            max_pages=5,
            same_domain_only=False,
            max_depth=1,
        )
    await storage.close()
    print("Сохранено в JSON, CSV и SQLite одновременно")


async def demo_day7():
    from crawler.advanced import AdvancedCrawler

    crawler = AdvancedCrawler.from_config("config.yaml")
    try:
        results = await crawler.crawl()
        stats = crawler.get_stats()
        print("\n=== Статистика ===")
        print(f"Обработано страниц: {stats['total_pages']}")
        print(f"Успешно: {stats['successful']}")
        print(f"Ошибок: {stats['failed']}")
        print(f"Время: {stats['elapsed_time']} сек")
        print(f"Скорость: {stats['pages_per_second']} стр/сек")
        print(f"Status codes: {stats['status_codes']}")
        print(f"Top domains: {stats['top_domains']}")
        print(f"Rate: {stats.get('rate', {})}")
        print(f"Retry: {stats.get('retry', {})}")

        crawler.export_to_html_report("data/output/report.html")
        print("\nОтчёт сохранён в data/output/report.html")
    finally:
        await crawler.close()


async def main():
    day = sys.argv[1] if len(sys.argv) > 1 else "1"
    demos = {
        "1": demo_day1,
        "2": demo_day2,
        "3": demo_day3,
        "4": demo_day4,
        "5": demo_day5,
        "6": demo_day6,
        "7": demo_day7,
        "perf": demo_performance,
    }
    fn = demos.get(day)
    if fn is None:
        print(f"День {day} не найден. Доступно: {sorted(demos)}")
        return
    await fn()


if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(main())
