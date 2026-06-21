import logging
import os
from logging.handlers import RotatingFileHandler

from crawler.client import AsyncCrawler
from crawler.config import CrawlerConfig
from crawler.sitemap import SitemapParser
from crawler.stats import CrawlerStats
from crawler.storage import (
    CSVStorage,
    DataStorage,
    JSONStorage,
    MultiStorage,
    SQLiteStorage,
)

logger = logging.getLogger(__name__)


def _setup_logging(level: str, log_file: str | None = None) -> None:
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


class AdvancedCrawler:
    """Высокоуровневый краулер с конфигурацией, sitemap и несколькими хранилищами."""

    def __init__(self, config: CrawlerConfig):
        self.config = config
        _setup_logging(config.log_level, config.log_file)
        logger.info(
            f"AdvancedCrawler started: pages={config.max_pages}, "
            f"depth={config.max_depth}, urls={len(config.start_urls or [])}, "
            f"user_agent={config.user_agent!r}"
        )
        self.stats = CrawlerStats()
        self.sitemap_parser = SitemapParser()
        self.storage = self._init_storage()
        self._rate_stats: dict = {}

    def _init_storage(self) -> DataStorage | None:
        storages: list[DataStorage] = []
        if self.config.json_output:
            storages.append(
                JSONStorage(self.config.json_output, lines=self.config.json_lines)
            )
        if self.config.csv_output:
            storages.append(CSVStorage(self.config.csv_output))
        if self.config.sqlite_output:
            storages.append(SQLiteStorage(self.config.sqlite_output))
        if not storages:
            return None
        if len(storages) == 1:
            return storages[0]
        return MultiStorage(storages)

    @classmethod
    def from_config(cls, filepath: str) -> "AdvancedCrawler":
        return cls(CrawlerConfig.from_yaml(filepath))

    async def crawl(self) -> dict:
        start_urls = list(self.config.start_urls or [])
        for url in list(start_urls):
            sitemap_url = url.rstrip("/") + "/sitemap.xml"
            try:
                sitemap_urls = await self.sitemap_parser.get_all_urls(sitemap_url)
            except Exception as e:
                logger.warning(f"Sitemap не удалось загрузить {sitemap_url}: {e}")
                sitemap_urls = []
            if sitemap_urls:
                logger.info(f"Найдено {len(sitemap_urls)} URL в sitemap")
                start_urls.extend(sitemap_urls[: self.config.max_pages])

        async with AsyncCrawler(
            max_concurrent=self.config.max_concurrent,
            timeout=self.config.timeout,
            connect_timeout=self.config.connect_timeout,
            read_timeout=self.config.read_timeout,
            requests_per_second=self.config.requests_per_second,
            respect_robots=self.config.respect_robots,
            min_delay=self.config.min_delay,
            jitter=self.config.jitter,
            max_retries=self.config.max_retries,
            backoff_factor=self.config.backoff_factor,
            user_agent=self.config.user_agent,
            storage=self.storage,
        ) as crawler:
            results = await crawler.crawl(
                start_urls=start_urls,
                max_pages=self.config.max_pages,
                max_depth=self.config.max_depth,
                same_domain_only=self.config.same_domain_only,
                exclude_patterns=self.config.exclude_patterns,
                include_patterns=self.config.include_patterns,
            )
            failed_urls = dict(crawler.failed_urls)
            self._rate_stats = crawler.get_rate_stats()
            retry_stats = dict(crawler.retry_strategy.stats)

        for url, data in results.items():
            self.stats.record_success(url, data.get("status_code", 200), 0)
        for url in failed_urls:
            self.stats.record_failure(url)
        self.stats.retry_stats = retry_stats
        return results

    def get_stats(self) -> dict:
        stats = self.stats.get_stats()
        stats["rate"] = self._rate_stats
        stats["retry"] = getattr(self.stats, "retry_stats", {})
        return stats

    def export_to_html_report(self, filename: str) -> None:
        directory = os.path.dirname(filename)
        if directory:
            os.makedirs(directory, exist_ok=True)
        self.stats.export_to_html_report(filename)

    async def close(self) -> None:
        if self.storage is not None:
            await self.storage.close()
