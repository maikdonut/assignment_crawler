import aiohttp
import logging
from xml.etree import ElementTree

logger = logging.getLogger(__name__)


class SitemapParser:
    """Парсер sitemap.xml. Поддерживает sitemapindex (вложенные карты)."""

    def __init__(self):
        self.session = None

    async def fetch_sitemap(self, sitemap_url: str) -> list[str]:
        urls = []
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(sitemap_url) as response:
                    if response.status != 200:
                        logger.warning(f"Не удалось загрузить sitemap: {sitemap_url}")
                        return []
                    content = await response.text()
                    urls = self._parse_sitemap(content, sitemap_url)
        except Exception as e:
            logger.error(f"Ошибка загрузки sitemap: {e}")
        return urls

    def _parse_sitemap(self, content: str, base_url: str) -> list[str]:
        urls = []
        try:
            root = ElementTree.fromstring(content)
            ns = root.tag.split("}")[0] + "}" if "}" in root.tag else ""
            
            if "sitemapindex" in root.tag:
                for sitemap in root.findall(f"{ns}sitemap"):
                    loc = sitemap.find(f"{ns}loc")
                    if loc is not None:
                        urls.append(("sitemap", loc.text.strip()))
            else:
                for url in root.findall(f"{ns}url"):
                    loc = url.find(f"{ns}loc")
                    if loc is not None:
                        urls.append(("url", loc.text.strip()))
        except Exception as e:
            logger.error(f"Ошибка парсинга sitemap: {e}")
        return urls

    async def get_all_urls(self, sitemap_url: str) -> list[str]:
        result = []
        items = await self.fetch_sitemap(sitemap_url)
        for item_type, url in items:
            if item_type == "sitemap":
                nested = await self.get_all_urls(url)
                result.extend(nested)
            else:
                result.append(url)
        return result