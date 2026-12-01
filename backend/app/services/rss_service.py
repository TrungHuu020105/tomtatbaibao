
import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

import feedparser
import requests
import trafilatura
from trafilatura.settings import use_config

from app.services.rss_sources import VIETNAM_TIMEZONE


logger = logging.getLogger(__name__)


class _ImageParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.urls = []

    def handle_starttag(self, tag, attrs):
        if tag == "img":
            attrs = dict(attrs)
            if attrs.get("src"):
                self.urls.append(attrs["src"])


def extract_image_url(entry):
    def valid_url(value):
        if not isinstance(value, str) or not value.strip():
            return None
        url = urljoin(entry.get("link", ""), value.strip())
        parts = urlsplit(url)
        return url if parts.scheme in ("http", "https") and parts.netloc else None

    def width(item):
        try:
            return int(item.get("width", 0))
        except (ValueError, TypeError):
            return 0

    media = [item for item in entry.get("media_content", [])
             if item.get("medium", "image") == "image"
             and (not item.get("type") or item["type"].startswith("image/"))]
    media += entry.get("media_thumbnail", [])
    for item in sorted(media, key=width, reverse=True):
        url = valid_url(item.get("url"))
        if url:
            return url
    for item in entry.get("enclosures", []):
        if item.get("type", "").startswith("image/"):
            url = valid_url(item.get("href"))
            if url:
                return url
    parser = _ImageParser()
    parser.feed(entry.get("summary", ""))
    for value in parser.urls:
        url = valid_url(value)
        if url:
            return url
    return None


SCAN_DOWNLOAD_CONFIG = use_config()
SCAN_DOWNLOAD_CONFIG.set("DEFAULT", "DOWNLOAD_TIMEOUT", "8")


def publication_datetime(entry):
    # feedparser normalizes both RSS dates and Atom timestamps to UTC tuples.
    for field in ("published_parsed", "updated_parsed"):
        value = entry.get(field)
        if value:
            try:
                return datetime(*value[:6], tzinfo=timezone.utc)
            except (ValueError, TypeError, OverflowError):
                pass
    for field in ("published", "updated"):
        value = entry.get(field)
        if value:
            try:
                parsed = parsedate_to_datetime(value)
                if parsed.tzinfo is None:
                    parsed = parsed.replace(tzinfo=timezone.utc)
                return parsed.astimezone(timezone.utc)
            except (ValueError, TypeError, OverflowError):
                pass
    return None


def fetch_feed(rss_url: str):
    response = requests.get(
        rss_url,
        timeout=15,
        headers={"User-Agent": "HybriNews/1.0"}
    )
    response.raise_for_status()

    feed = feedparser.parse(response.content)
    if not feed.version:
        raise ValueError("Response is not an RSS or Atom feed")
    return feed


def crawl_rss(rss_url: str, limit: int | None = 5, page: int = 1,
              published_date: date | None = None, archived_articles=()):
    if (limit is not None and limit < 1) or page < 1:
        raise ValueError("limit and page must be positive")
    try:
        feed = fetch_feed(rss_url)
        entries = [entry for entry in feed.entries if entry.get("link")]
        source = feed.feed.get("title", "")
    except (requests.RequestException, ValueError):
        if not archived_articles:
            raise
        logger.warning("Could not fetch %s; using archived articles for %s", rss_url, published_date)
        entries = []
        source = ""

    if published_date is not None:
        filtered = []
        for entry in entries:
            published = publication_datetime(entry)
            if published is None:
                continue
            local_date = published.astimezone(VIETNAM_TIMEZONE).date()
            if local_date != published_date:
                continue
            filtered.append(entry)
        entries = filtered

    archived_by_url = {article["url"]: article for article in archived_articles}
    entries_by_url = {entry["link"]: entry for entry in entries}
    urls = list(dict.fromkeys([*entries_by_url, *archived_by_url]))
    total = len(urls)
    scan_entire_feed = limit is None
    limit = limit if limit is not None else max(1, total)
    start = (page - 1) * limit
    page_urls = urls[start:start + limit]
    use_bounded_download = scan_entire_feed or published_date is not None
    download_options = {"config": SCAN_DOWNLOAD_CONFIG} if use_bounded_download else {}

    def load_article(url):
        archived = archived_by_url.get(url)
        if archived and (url not in entries_by_url or (archived["content"] or "").strip()):
            return archived
        return crawl_entry(entries_by_url[url], source, **download_options)

    if use_bounded_download and len(page_urls) > 1:
        with ThreadPoolExecutor(max_workers=6) as pool:
            articles = list(pool.map(load_article, page_urls))
    else:
        articles = [load_article(url) for url in page_urls]
    return {"total": total, "count": len(articles), "page": page, "limit": limit,
            "total_pages": (total + limit - 1) // limit,
            "has_next": start + limit < total, "articles": articles}


def crawl_entry(entry, source, **download_options):
    url = entry["link"]
    published = publication_datetime(entry)
    try:
        html = trafilatura.fetch_url(url, **download_options)
        content = trafilatura.extract(html, include_comments=False) if html else None
    except Exception as error:
        print(f"Error crawling {url}: {error}")
        content = None
    return {
        "title": entry.get("title", ""),
        "url": url,
        "image_url": extract_image_url(entry),
        "description": entry.get("summary", ""),
        "content": content,
        "published_at": published.isoformat() if published else None,
        "source": source,
        "crawled_at": datetime.now(timezone.utc).isoformat(),
    }
