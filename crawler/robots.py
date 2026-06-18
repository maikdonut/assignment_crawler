import aiohttp
import logging
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

logger = logging.getLogger(__name__)


class RobotsParser:
    def __init__(self):
        self.cache = {}
        self.current_domain = None

    async def fetch_robots(self, base_url: str):
        """
        Загрузка robots.txt
        """
        parser = RobotFileParser()
        domain = urlparse(base_url).netloc
        self.current_domain = domain
        if domain in self.cache:
            return self.cache[domain]
        async with aiohttp.ClientSession() as session:
            async with session.get(base_url + "/robots.txt") as response:
                if response.status == 200:
                    robots_content = await response.text()
                    parser.parse(robots_content.splitlines())
                    self.cache[domain] = parser
                    logger.info("robots.txt загружен успешно.")
                    return self.cache[domain]
                else:
                    logger.info(f"Не удалось загрузить. Статус: {response.status}")
                    return None

    def can_fetch(self, url: str, user_agent: str = "*") -> bool:
        """
        Проверка разрешения
        """
        domain = urlparse(url).netloc
        if domain not in self.cache:
            return True
        parser = self.cache[domain]
        return parser.can_fetch(user_agent, url)

    def get_crawl_delay(self, user_agent: str = "*") -> float:
        """
        Получение задержки из robots.txt
        """
        if self.current_domain not in self.cache:
            return 0.0
        parser = self.cache[self.current_domain]
        delay = parser.crawl_delay(user_agent)
        return delay if delay else 0.0

