import time
from collections import defaultdict
from urllib.parse import urlparse


class CrawlerStats:
    """Статистика обхода: счётчики, скорость, status-коды, топ доменов."""

    def __init__(self):
        self.start_time = time.time()
        self.total_pages = 0
        self.successful = 0
        self.failed = 0
        self.status_codes: defaultdict = defaultdict(int)
        self.domains: defaultdict = defaultdict(int)
        self.response_times: list[float] = []

    def record_success(self, url: str, status_code: int, response_time: float) -> None:
        self.total_pages += 1
        self.successful += 1
        self.status_codes[status_code] += 1
        domain = urlparse(url).netloc or "unknown"
        self.domains[domain] += 1
        self.response_times.append(response_time)

    def record_failure(self, url: str, status_code: int | None = None) -> None:
        self.total_pages += 1
        self.failed += 1
        if status_code:
            self.status_codes[status_code] += 1

    def get_stats(self) -> dict:
        elapsed = time.time() - self.start_time
        return {
            "total_pages": self.total_pages,
            "successful": self.successful,
            "failed": self.failed,
            "elapsed_time": round(elapsed, 2),
            "pages_per_second": round(self.total_pages / elapsed if elapsed > 0 else 0, 2),
            "avg_response_time": round(sum(self.response_times) / len(self.response_times) if self.response_times else 0, 2),
            "status_codes": dict(self.status_codes),
            "top_domains": dict(sorted(self.domains.items(), key=lambda x: x[1], reverse=True)[:10])
        }

    def export_to_json(self, filename: str):
        import json
        with open(filename, "w", encoding="utf-8") as f:
            json.dump(self.get_stats(), f, ensure_ascii=False, indent=2)

    def export_to_html_report(self, filename: str):
        stats = self.get_stats()
        html = f"""
        <html>
        <head><title>Crawler Report</title></head>
        <body>
        <h1>Crawler Report</h1>
        <p>Total pages: {stats['total_pages']}</p>
        <p>Successful: {stats['successful']}</p>
        <p>Failed: {stats['failed']}</p>
        <p>Elapsed time: {stats['elapsed_time']} sec</p>
        <p>Speed: {stats['pages_per_second']} pages/sec</p>
        <h2>Status codes</h2>
        <ul>{"".join(f"<li>{k}: {v}</li>" for k, v in stats['status_codes'].items())}</ul>
        <h2>Top domains</h2>
        <ul>{"".join(f"<li>{k}: {v}</li>" for k, v in stats['top_domains'].items())}</ul>
        </body>
        </html>
        """
        with open(filename, "w", encoding="utf-8") as f:
            f.write(html)