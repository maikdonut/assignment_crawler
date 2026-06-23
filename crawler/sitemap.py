import aiohttp
import logging
from xml.etree import ElementTree

logger = logging.getLogger(__name__)


class SitemapParser:
    """Парсер sitemap.xml. Поддерживает sitemapindex (вложенные карты)."""

    def __init__(self):
        self.session = None

    async def fetch_sitemap(self, sitemap_url: str) -> list[str]:
        """Загрузить sitemap и вернуть плоский список URL (с рекурсией для sitemapindex)."""
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(sitemap_url) as response:
                    if response.status != 200:
                        logger.warning(f"Не удалось загрузить sitemap: {sitemap_url}")
                        return []
                    content = await response.text()
        except Exception as e:
            logger.error(f"Ошибка загрузки sitemap: {e}")
            return []

        page_urls, nested_sitemaps = self._parse_sitemap(content)
        result = list(page_urls)
        for nested_url in nested_sitemaps:
            result.extend(await self.fetch_sitemap(nested_url))
        return result

    def _parse_sitemap(self, content: str) -> tuple[list[str], list[str]]:
        """Распарсить XML sitemap. Возвращает (page_urls, nested_sitemap_urls)."""
        page_urls: list[str] = []
        nested_sitemaps: list[str] = []
        try:
            root = ElementTree.fromstring(content)
            ns = root.tag.split("}")[0] + "}" if "}" in root.tag else ""

            if "sitemapindex" in root.tag:
                for sitemap in root.findall(f"{ns}sitemap"):
                    loc = sitemap.find(f"{ns}loc")
                    if loc is not None and loc.text:
                        nested_sitemaps.append(loc.text.strip())
            else:
                for url in root.findall(f"{ns}url"):
                    loc = url.find(f"{ns}loc")
                    if loc is not None and loc.text:
                        page_urls.append(loc.text.strip())
        except Exception as e:
            logger.error(f"Ошибка парсинга sitemap: {e}")
        return page_urls, nested_sitemaps

    async def get_all_urls(self, sitemap_url: str) -> list[str]:
        return await self.fetch_sitemap(sitemap_url)
