import logging
from bs4 import BeautifulSoup
from urllib.parse import urljoin


class HTMLParser:
    def __init__(self):
        pass

    async def parse_html(self, html: str, url: str) -> dict:
        soup = BeautifulSoup(html, 'html.parser')
        links = self.extract_links(soup, url)
        text = self.extract_text(soup, selector=None)
        metadata = self.extract_metadata(soup)
        images = self.extract_images(soup, url)
        headings = self.extract_headings(soup)
        tables = self.extract_tables(soup)
        return {
            "links": links,
            "text": text, 
            "metadata": metadata,
            "images": images,
            "headings": headings, 
            "tables": tables
        }

    def extract_links(self, soup: BeautifulSoup, base_url: str) -> list[str]:
        links = []
        for tag in soup.find_all("a"):
            link = tag.get("href")
            if link:
                links.append(urljoin(base_url, link))
        return links

    def extract_text(self, soup: BeautifulSoup, selector: str = None) -> str:
        if selector:
            element = soup.select_one(selector)
            return element.get_text() if element else ""
        return soup.get_text()
    def extract_metadata(self, soup: BeautifulSoup) -> dict:
        title = soup.title.string if soup.title else None
        description = soup.find('meta', {'name': 'description'})
        keywords = soup.find('meta', {'name': 'keywords'})
        
        return {
          "title": title,
          "description": description['content'] if description else None, 
          "keywords": keywords['content'] if keywords else None
        }

    def extract_images(self, soup: BeautifulSoup, base_url: str) -> list[dict]:
        images = []
        for tag in soup.find_all("img"):
            src = tag.get("src")
            alt = tag.get("alt")
            if src:
                src = urljoin(base_url, src)
                images.append({"src": src, "alt": alt})
        return images

    def extract_headings(self, soup: BeautifulSoup) -> list[dict]:
        headings = []
        for tag in soup.find_all(["h1", "h2", "h3"]):
            level = tag.name
            text = tag.get_text()
            headings.append({"level": level, "text": text})
        return headings

    def extract_tables(self, soup: BeautifulSoup) -> list[dict]:
        tables = []
        for table in soup.find_all("table"):
            rows = table.find_all("tr")
            table_data  = []
            if rows:
                for row in rows:
                    cells = row.find_all(["td", "th"])
                    if cells:
                        row_data = [cell.get_text(strip=True) for cell in cells]
                        table_data.append(row_data)
            tables.append(table_data)
        return tables
