import pytest
from aioresponses import aioresponses

from crawler.sitemap import SitemapParser

URLSET_XML = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url><loc>https://a.com/1</loc></url>
  <url><loc>https://a.com/2</loc></url>
</urlset>"""

SITEMAP_INDEX_XML = """<?xml version="1.0" encoding="UTF-8"?>
<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <sitemap><loc>https://a.com/sitemap-pages.xml</loc></sitemap>
</sitemapindex>"""

NESTED_URLSET_XML = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url><loc>https://a.com/page-a</loc></url>
  <url><loc>https://a.com/page-b</loc></url>
</urlset>"""


@pytest.mark.asyncio
async def test_fetch_sitemap_urlset():
    parser = SitemapParser()
    with aioresponses() as m:
        m.get("https://a.com/sitemap.xml", status=200, body=URLSET_XML)
        urls = await parser.fetch_sitemap("https://a.com/sitemap.xml")
    assert urls == ["https://a.com/1", "https://a.com/2"]


@pytest.mark.asyncio
async def test_fetch_sitemap_index_recursive():
    parser = SitemapParser()
    with aioresponses() as m:
        m.get("https://a.com/sitemap.xml", status=200, body=SITEMAP_INDEX_XML)
        m.get("https://a.com/sitemap-pages.xml", status=200, body=NESTED_URLSET_XML)
        urls = await parser.fetch_sitemap("https://a.com/sitemap.xml")
    assert urls == ["https://a.com/page-a", "https://a.com/page-b"]


@pytest.mark.asyncio
async def test_get_all_urls_alias():
    parser = SitemapParser()
    with aioresponses() as m:
        m.get("https://a.com/sitemap.xml", status=200, body=URLSET_XML)
        urls = await parser.get_all_urls("https://a.com/sitemap.xml")
    assert urls == ["https://a.com/1", "https://a.com/2"]
