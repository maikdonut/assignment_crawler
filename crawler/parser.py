import logging
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse

logger = logging.getLogger(__name__)


_INVALID_LINK_PREFIXES = ("javascript:", "mailto:", "tel:", "#")


class HTMLParser:
    """Парсер HTML с извлечением ссылок, текста, метаданных и структурных элементов."""

    def __init__(self, parser_lib: str = "html.parser"):
        self.parser_lib = parser_lib

    async def parse_html(self, html: str, url: str) -> dict:
        """Распарсить HTML. Возвращает структурированные данные.

        Не падает на битом HTML — возвращает частичный результат.
        """
        result: dict = {
            "url": url,
            "title": None,
            "links": [],
            "text": "",
            "metadata": {"title": None, "description": None, "keywords": None},
            "images": [],
            "headings": [],
            "tables": [],
            "lists": [],
        }
        try:
            soup = BeautifulSoup(html, self.parser_lib)
        except Exception as e:
            logger.warning(f"Не удалось распарсить HTML {url}: {e}")
            return result

        for key, fn in (
            ("links", lambda: self.extract_links(soup, url)),
            ("text", lambda: self.extract_text(soup)),
            ("metadata", lambda: self.extract_metadata(soup)),
            ("images", lambda: self.extract_images(soup, url)),
            ("headings", lambda: self.extract_headings(soup)),
            ("tables", lambda: self.extract_tables(soup)),
            ("lists", lambda: self.extract_lists(soup)),
        ):
            try:
                result[key] = fn()
            except Exception as e:
                logger.warning(f"Ошибка извлечения '{key}' из {url}: {e}")
        result["title"] = result["metadata"].get("title")
        return result

    @staticmethod
    def _is_valid_href(href) -> bool:
        if not href or not isinstance(href, str):
            return False
        href = href.strip()
        if not href:
            return False
        lower = href.lower()
        return not any(lower.startswith(p) for p in _INVALID_LINK_PREFIXES)

    def extract_links(self, soup: BeautifulSoup, base_url: str) -> list[str]:
        """Извлечь все валидные http/https ссылки, преобразуя в абсолютные."""
        links: list[str] = []
        seen: set[str] = set()
        for tag in soup.find_all("a"):
            href = tag.get("href")
            if not self._is_valid_href(href):
                continue
            try:
                absolute = urljoin(base_url, href.strip())
                parsed = urlparse(absolute)
            except Exception:
                continue
            if parsed.scheme not in ("http", "https") or not parsed.netloc:
                continue
            if absolute in seen:
                continue
            seen.add(absolute)
            links.append(absolute)
        return links

    def extract_text(self, soup: BeautifulSoup, selector: str | None = None) -> str:
        """Извлечь основной текст. С selector — текст конкретного элемента."""
        if selector:
            element = soup.select_one(selector)
            return element.get_text(separator=" ", strip=True) if element else ""
        return soup.get_text(separator=" ", strip=True)

    def extract_metadata(self, soup: BeautifulSoup) -> dict:
        """Извлечь title, description, keywords."""
        title = None
        if soup.title and soup.title.string:
            title = soup.title.string.strip()
        description = soup.find("meta", {"name": "description"})
        keywords = soup.find("meta", {"name": "keywords"})
        return {
            "title": title,
            "description": description["content"] if description and description.get("content") else None,
            "keywords": keywords["content"] if keywords and keywords.get("content") else None,
        }

    def extract_images(self, soup: BeautifulSoup, base_url: str) -> list[dict]:
        """Извлечь изображения с абсолютными src и alt-текстом."""
        images = []
        for tag in soup.find_all("img"):
            src = tag.get("src")
            if not src:
                continue
            images.append({"src": urljoin(base_url, src), "alt": tag.get("alt")})
        return images

    def extract_headings(self, soup: BeautifulSoup) -> list[dict]:
        """Извлечь заголовки h1/h2/h3."""
        return [
            {"level": tag.name, "text": tag.get_text(strip=True)}
            for tag in soup.find_all(["h1", "h2", "h3"])
        ]

    def extract_tables(self, soup: BeautifulSoup) -> list[list[list[str]]]:
        """Извлечь таблицы как списки списков ячеек."""
        tables = []
        for table in soup.find_all("table"):
            table_data = []
            for row in table.find_all("tr"):
                cells = row.find_all(["td", "th"])
                if cells:
                    table_data.append([cell.get_text(strip=True) for cell in cells])
            tables.append(table_data)
        return tables

    def extract_lists(self, soup: BeautifulSoup) -> list[dict]:
        """Извлечь списки ul/ol с пунктами."""
        lists = []
        for tag in soup.find_all(["ul", "ol"]):
            items = [li.get_text(strip=True) for li in tag.find_all("li", recursive=False)]
            if items:
                lists.append({"type": tag.name, "items": items})
        return lists
