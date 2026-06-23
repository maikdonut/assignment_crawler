import pytest
from bs4 import BeautifulSoup
from crawler.parser import HTMLParser

VALID_HTML = """
<html>
<head>
    <title>Test Page</title>
    <meta name="description" content="Test description">
    <meta name="keywords" content="test, python">
</head>
<body>
    <h1>Main heading</h1>
    <h2>Sub heading</h2>
    <p>Some text content</p>
    <a href="/page1">Internal link</a>
    <a href="https://external.com">External link</a>
    <a>No href link</a>
    <img src="/image.jpg" alt="Test image">
    <table>
        <tr><th>Name</th><th>Age</th></tr>
        <tr><td>Alice</td><td>30</td></tr>
    </table>
</body>
</html>
"""

BROKEN_HTML = "<html><head><title>Broken</head><p>No closing tags"


@pytest.fixture
def parser():
    return HTMLParser()


@pytest.mark.asyncio
async def test_parse_valid_html(parser):
    result = await parser.parse_html(VALID_HTML, "https://example.com")
    assert result["title"] == "Test Page"
    assert result["metadata"]["title"] == "Test Page"
    assert result["metadata"]["description"] == "Test description"
    assert result["metadata"]["keywords"] == "test, python"


@pytest.mark.asyncio
async def test_extract_links(parser):
    result = await parser.parse_html(VALID_HTML, "https://example.com")
    assert "https://example.com/page1" in result["links"]
    assert "https://external.com" in result["links"]


@pytest.mark.asyncio
async def test_relative_links_converted(parser):
    result = await parser.parse_html(VALID_HTML, "https://example.com")
    assert "https://example.com/page1" in result["links"]
    assert "/page1" not in result["links"]


@pytest.mark.asyncio
async def test_no_href_links_excluded(parser):
    result = await parser.parse_html(VALID_HTML, "https://example.com")
    assert None not in result["links"]


@pytest.mark.asyncio
async def test_extract_images(parser):
    result = await parser.parse_html(VALID_HTML, "https://example.com")
    assert len(result["images"]) == 1
    assert result["images"][0]["src"] == "https://example.com/image.jpg"
    assert result["images"][0]["alt"] == "Test image"


@pytest.mark.asyncio
async def test_extract_headings(parser):
    result = await parser.parse_html(VALID_HTML, "https://example.com")
    levels = [h["level"] for h in result["headings"]]
    assert "h1" in levels
    assert "h2" in levels


@pytest.mark.asyncio
async def test_extract_tables(parser):
    result = await parser.parse_html(VALID_HTML, "https://example.com")
    assert len(result["tables"]) == 1
    assert result["tables"][0][0] == ["Name", "Age"]
    assert result["tables"][0][1] == ["Alice", "30"]


@pytest.mark.asyncio
async def test_broken_html(parser):
    result = await parser.parse_html(BROKEN_HTML, "https://example.com")
    assert result is not None
    assert result["metadata"]["title"] == "Broken"


@pytest.mark.asyncio
async def test_url_in_result(parser):
    result = await parser.parse_html("<html></html>", "https://example.com/page")
    assert result["url"] == "https://example.com/page"


@pytest.mark.asyncio
async def test_extract_lists(parser):
    html = """
<html><body>
<ul><li>A</li><li>B</li></ul>
<ol><li>1</li><li>2</li><li>3</li></ol>
</body></html>
"""
    result = await parser.parse_html(html, "https://example.com")
    types = [l["type"] for l in result["lists"]]
    assert "ul" in types
    assert "ol" in types
    ul = next(l for l in result["lists"] if l["type"] == "ul")
    assert ul["items"] == ["A", "B"]


@pytest.mark.asyncio
async def test_links_filter_non_http_schemes(parser):
    html = """
<html><body>
<a href="javascript:void(0)">js</a>
<a href="mailto:a@b.com">mail</a>
<a href="tel:+123">tel</a>
<a href="#section">anchor</a>
<a href="ftp://example.com">ftp</a>
<a href="https://example.com/ok">ok</a>
</body></html>
"""
    result = await parser.parse_html(html, "https://example.com")
    for link in result["links"]:
        assert link.startswith(("http://", "https://"))
    assert "https://example.com/ok" in result["links"]
    for link in result["links"]:
        assert "javascript:" not in link
        assert "mailto:" not in link
        assert "tel:" not in link


@pytest.mark.asyncio
async def test_links_deduplicated(parser):
    html = """
<html><body>
<a href="https://example.com/a">A1</a>
<a href="https://example.com/a">A2</a>
<a href="/a">A3</a>
</body></html>
"""
    result = await parser.parse_html(html, "https://example.com")
    assert result["links"].count("https://example.com/a") == 1


@pytest.mark.asyncio
async def test_completely_broken_returns_partial(parser):
    """Даже при полном крахе парсер возвращает структуру с пустыми значениями."""
    result = await parser.parse_html("\x00\x01garbage", "https://example.com")
    assert result["url"] == "https://example.com"
    assert isinstance(result["links"], list)
    assert isinstance(result["metadata"], dict)