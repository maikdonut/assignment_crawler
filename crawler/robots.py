import aiohttp
import logging
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

logger = logging.getLogger(__name__)


class RobotsParser:
    """Парсер robots.txt с кэшированием по домену."""

    def __init__(self):
        self.cache: dict[str, RobotFileParser | None] = {}

    async def fetch_robots(
        self,
        url: str,
        session: aiohttp.ClientSession | None = None,
    ) -> RobotFileParser | None:
        """Загрузить robots.txt для домена URL. Использует переданную сессию или создаёт временную."""
        parsed = urlparse(url)
        domain = parsed.netloc
        if not domain:
            return None
        if domain in self.cache:
            return self.cache[domain]

        scheme = parsed.scheme or "https"
        robots_url = f"{scheme}://{domain}/robots.txt"
        own_session = session is None
        if own_session:
            session = aiohttp.ClientSession()
        try:
            async with session.get(robots_url) as response:
                if response.status == 200:
                    content = await response.text()
                    parser = RobotFileParser()
                    parser.parse(content.splitlines())
                    self.cache[domain] = parser
                    logger.info(f"robots.txt загружен: {domain}")
                    return parser
                logger.info(
                    f"Не удалось загрузить robots.txt: {robots_url} (status={response.status})"
                )
                self.cache[domain] = None
                return None
        except Exception as e:
            logger.warning(f"Ошибка загрузки robots.txt {robots_url}: {e}")
            self.cache[domain] = None
            return None
        finally:
            if own_session:
                await session.close()

    def can_fetch(self, url: str, user_agent: str = "*") -> bool:
        """Проверка, разрешена ли загрузка URL согласно robots.txt."""
        domain = urlparse(url).netloc
        parser = self.cache.get(domain)
        if parser is None:
            return True
        return parser.can_fetch(user_agent, url)

    def get_crawl_delay(self, url: str, user_agent: str = "*") -> float:
        """Получить Crawl-delay (сек) для URL. 0.0 если не задано."""
        domain = urlparse(url).netloc
        parser = self.cache.get(domain)
        if parser is None:
            return 0.0
        try:
            delay = parser.crawl_delay(user_agent)
        except Exception:
            return 0.0
        return float(delay) if delay else 0.0
