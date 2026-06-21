import argparse
import asyncio
import logging
import os
import sys
from logging.handlers import RotatingFileHandler

from crawler.client import AsyncCrawler
from crawler.config import CrawlerConfig
from crawler.storage import (
    CSVStorage,
    DataStorage,
    JSONStorage,
    MultiStorage,
    SQLiteStorage,
)


def setup_logging(level: str, log_file: str | None = None) -> None:
    formatter = logging.Formatter(
        "%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    handlers: list[logging.Handler] = []
    console = logging.StreamHandler()
    console.setFormatter(formatter)
    handlers.append(console)
    if log_file:
        directory = os.path.dirname(log_file)
        if directory:
            os.makedirs(directory, exist_ok=True)
        file_handler = RotatingFileHandler(
            log_file,
            maxBytes=10 * 1024 * 1024,
            backupCount=5,
            encoding="utf-8",
        )
        file_handler.setFormatter(formatter)
        handlers.append(file_handler)
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        handlers=handlers,
        force=True,
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Async Web Crawler")
    parser.add_argument("--urls", nargs="+", help="Стартовые URL")
    parser.add_argument("--max-pages", type=int, default=50, help="Максимальное число страниц")
    parser.add_argument("--max-depth", type=int, default=2, help="Максимальная глубина")
    parser.add_argument("--max-concurrent", type=int, default=5, help="Параллельные запросы")
    parser.add_argument("--output", help="Файл JSON для результатов")
    parser.add_argument("--json-lines", action="store_true", help="Сохранять JSON в формате JSON Lines")
    parser.add_argument("--csv-output", help="Файл CSV для результатов")
    parser.add_argument("--sqlite-output", help="Файл SQLite для результатов")
    parser.add_argument("--config", help="YAML-конфигурация (имеет приоритет над флагами)")
    parser.add_argument("--respect-robots", action="store_true", help="Соблюдать robots.txt")
    parser.add_argument("--rate-limit", type=float, default=2.0, help="Запросов в секунду")
    parser.add_argument("--user-agent", default="AsyncCrawler/1.0")
    parser.add_argument("--min-delay", type=float, default=0.5, help="Минимальная задержка между запросами (с)")
    parser.add_argument("--max-retries", type=int, default=3)
    parser.add_argument("--exclude", nargs="*", default=[], help="Исключающие паттерны URL")
    parser.add_argument("--include", nargs="*", default=[], help="Включающие паттерны URL")
    parser.add_argument(
        "--log-level", default="INFO", choices=["DEBUG", "INFO", "WARNING", "ERROR"]
    )
    parser.add_argument("--log-file", help="Файл логов")
    parser.add_argument("--same-domain-only", action="store_true", default=False)
    return parser.parse_args()


def build_storage(config: CrawlerConfig) -> DataStorage | None:
    storages: list[DataStorage] = []
    if config.json_output:
        storages.append(JSONStorage(config.json_output, lines=config.json_lines))
    if config.csv_output:
        storages.append(CSVStorage(config.csv_output))
    if config.sqlite_output:
        storages.append(SQLiteStorage(config.sqlite_output))
    if not storages:
        return None
    if len(storages) == 1:
        return storages[0]
    return MultiStorage(storages)


def _ensure_dirs(config: CrawlerConfig) -> None:
    for path in (config.json_output, config.csv_output, config.sqlite_output, config.log_file):
        if not path:
            continue
        directory = os.path.dirname(path)
        if directory:
            os.makedirs(directory, exist_ok=True)


async def run(config: CrawlerConfig) -> None:
    _ensure_dirs(config)
    storage = build_storage(config)

    async with AsyncCrawler(
        max_concurrent=config.max_concurrent,
        timeout=config.timeout,
        connect_timeout=config.connect_timeout,
        read_timeout=config.read_timeout,
        requests_per_second=config.requests_per_second,
        respect_robots=config.respect_robots,
        min_delay=config.min_delay,
        jitter=config.jitter,
        max_retries=config.max_retries,
        backoff_factor=config.backoff_factor,
        user_agent=config.user_agent,
        storage=storage,
    ) as crawler:
        results = await crawler.crawl(
            start_urls=config.start_urls,
            max_pages=config.max_pages,
            max_depth=config.max_depth,
            same_domain_only=config.same_domain_only,
            exclude_patterns=config.exclude_patterns,
            include_patterns=config.include_patterns,
        )
        rate = crawler.get_rate_stats()
        retry_stats = crawler.retry_strategy.stats
        print(f"\nОбработано страниц: {len(results)}")
        print(
            f"Запросов: {rate['requests']} | средняя задержка: {rate['avg_delay']}с | "
            f"заблокировано robots: {rate['blocked_by_robots']}"
        )
        print(
            f"Retry: transient={retry_stats['transient']}, network={retry_stats['network']}, "
            f"permanent={retry_stats['permanent']}, retried_success={retry_stats['retried_success']}"
        )

    if storage is not None:
        await storage.close()


def main() -> None:
    args = parse_args()

    if args.config:
        config = CrawlerConfig.from_yaml(args.config)
    else:
        config = CrawlerConfig(
            start_urls=args.urls or ["https://example.com"],
            max_pages=args.max_pages,
            max_depth=args.max_depth,
            max_concurrent=args.max_concurrent,
            respect_robots=args.respect_robots,
            requests_per_second=args.rate_limit,
            min_delay=args.min_delay,
            max_retries=args.max_retries,
            user_agent=args.user_agent,
            json_output=args.output,
            json_lines=args.json_lines,
            csv_output=args.csv_output,
            sqlite_output=args.sqlite_output,
            exclude_patterns=args.exclude,
            include_patterns=args.include,
            log_level=args.log_level,
            log_file=args.log_file,
            same_domain_only=args.same_domain_only,
        )

    setup_logging(config.log_level, config.log_file)
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(run(config))


if __name__ == "__main__":
    main()
