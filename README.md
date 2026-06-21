# Async Web Crawler

Полнофункциональный асинхронный веб-краулер на `aiohttp` с rate limiting, robots.txt, retry-стратегией, параллельным обходом и хранением результатов в JSON / CSV / SQLite.

## Возможности

- Параллельная загрузка через пул воркеров (`max_concurrent`)
- Rate limiting per-domain + поддержка `Crawl-delay` из robots.txt
- Соблюдение `robots.txt` (Allow/Disallow + специфичный User-Agent)
- Retry с экспоненциальным backoff и классификацией ошибок:
  - `TransientError` (429, 503, 5xx, таймаут) — ретраится
  - `NetworkError` (connection refused, DNS) — ретраится
  - `PermanentError` (401, 403, 404) — не ретраится
- HTML-парсинг: ссылки, текст, метаданные, изображения, заголовки, таблицы, списки
- Фильтрация URL: `same_domain_only`, `exclude_patterns`, `include_patterns`
- Контроль глубины обхода (`max_depth`) и числа страниц (`max_pages`)
- Хранилища: `JSONStorage` (массив или JSON Lines), `CSVStorage` (csv.writer), `SQLiteStorage` (с batch-вставками), `MultiStorage` для одновременного сохранения
- Sitemap.xml парсер
- HTML-отчёт со статистикой
- CLI и YAML-конфиг

## Установка

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows
# source .venv/bin/activate       # Linux/macOS
pip install -r requirements.txt
```

## Структура

```
assignment_crawler/
├── crawler/
│   ├── client.py          # AsyncCrawler — основной класс
│   ├── parser.py          # HTMLParser
│   ├── queue.py           # CrawlerQueue (PriorityQueue)
│   ├── semaphore.py       # SemaphoreManager (global + per-domain)
│   ├── rate_limiter.py    # RateLimiter с min_delay, jitter, crawl-delay
│   ├── robots.py          # RobotsParser с кэшем
│   ├── retry.py           # RetryStrategy + классы ошибок
│   ├── storage.py         # JSON/CSV/SQLite/Multi-storage
│   ├── sitemap.py         # SitemapParser
│   ├── stats.py           # CrawlerStats + HTML-отчёт
│   ├── config.py          # CrawlerConfig (YAML)
│   └── advanced.py        # AdvancedCrawler — обёртка над AsyncCrawler
├── tests/                 # 69 тестов (pytest + pytest-asyncio + aioresponses)
├── cli.py                 # Запуск из командной строки
├── main.py                # Демо для каждого "дня"
├── config.yaml            # Пример конфигурации
└── requirements.txt
```

## Быстрый старт (CLI)

```bash
python cli.py --urls https://example.com --max-pages 20 --max-depth 2 \
    --output data/output/results.json --rate-limit 2.0 --respect-robots
```

Сохранение одновременно в JSON, CSV и SQLite:

```bash
python cli.py --urls https://example.com \
    --output data/output/results.json \
    --csv-output data/output/results.csv \
    --sqlite-output data/db/crawler.db
```

С YAML-конфигом:

```bash
python cli.py --config config.yaml
```


## Демо по дням

```bash
python main.py 1   # Базовый асинхронный HTTP-клиент
python main.py 2   # Парсинг HTML
python main.py 3   # Очередь + конкурентность
python main.py 4   # Rate limiting + robots.txt
python main.py 5   # Retry + классификация ошибок
python main.py 6   # Сохранение в JSON/CSV/SQLite
python main.py 7   # Полная конфигурация через YAML + HTML-отчёт
python main.py perf  # Async vs sync benchmark
```

## Тестирование

```bash
pytest tests/ -v
```

Покрытие:

- `test_client.py` — fetch_url, ретраи, таймауты, маппинг сетевых ошибок, close
- `test_crawl.py` — depth, filters, дубликаты, параллельность
- `test_parser.py` — HTML, ссылки, метаданные, фильтрация схем, списки, битый HTML
- `test_queue.py` — приоритетная очередь
- `test_rate_limiter.py` — per-domain, global, jitter
- `test_retry.py` — классификация ошибок, backoff, статистика
- `test_robots.py` — Allow/Disallow, Crawl-delay, кэш, специфичные User-Agent
- `test_storage.py` — JSON/JSON Lines/CSV/SQLite/MultiStorage + retry записи
