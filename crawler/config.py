import yaml
from dataclasses import dataclass, field


@dataclass
class CrawlerConfig:
    """Конфигурация краулера. Загружается из YAML или создаётся напрямую."""

    max_concurrent: int = 5
    timeout: int = 15
    connect_timeout: float | None = None
    read_timeout: float | None = None
    requests_per_second: float = 2.0
    respect_robots: bool = True
    min_delay: float = 0.5
    jitter: float = 0.0
    max_retries: int = 3
    backoff_factor: float = 2.0
    user_agent: str = "AsyncCrawler/1.0"
    start_urls: list = field(default_factory=list)
    max_pages: int = 50
    max_depth: int = 2
    same_domain_only: bool = True
    exclude_patterns: list = field(default_factory=list)
    include_patterns: list = field(default_factory=list)
    json_output: str | None = None
    json_lines: bool = False
    csv_output: str | None = None
    sqlite_output: str | None = None
    log_level: str = "INFO"
    log_file: str | None = None

    @classmethod
    def from_yaml(cls, filepath: str) -> "CrawlerConfig":
        with open(filepath, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}

        crawler = data.get("crawler", {}) or {}
        crawl = data.get("crawl", {}) or {}
        storage = data.get("storage", {}) or {}
        logging_cfg = data.get("logging", {}) or {}

        return cls(
            max_concurrent=crawler.get("max_concurrent", 5),
            timeout=crawler.get("timeout", 15),
            connect_timeout=crawler.get("connect_timeout"),
            read_timeout=crawler.get("read_timeout"),
            requests_per_second=crawler.get("requests_per_second", 2.0),
            respect_robots=crawler.get("respect_robots", True),
            min_delay=crawler.get("min_delay", 0.5),
            jitter=crawler.get("jitter", 0.0),
            max_retries=crawler.get("max_retries", 3),
            backoff_factor=crawler.get("backoff_factor", 2.0),
            user_agent=crawler.get("user_agent", "AsyncCrawler/1.0"),
            start_urls=crawl.get("start_urls", []) or [],
            max_pages=crawl.get("max_pages", 50),
            max_depth=crawl.get("max_depth", 2),
            same_domain_only=crawl.get("same_domain_only", True),
            exclude_patterns=crawl.get("exclude_patterns", []) or [],
            include_patterns=crawl.get("include_patterns", []) or [],
            json_output=storage.get("json"),
            json_lines=storage.get("json_lines", False),
            csv_output=storage.get("csv"),
            sqlite_output=storage.get("sqlite"),
            log_level=logging_cfg.get("level", "INFO"),
            log_file=logging_cfg.get("file"),
        )
