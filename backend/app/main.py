
import logging
from datetime import date
from typing import Literal

import psycopg
import requests
from fastapi import Body, FastAPI, HTTPException, Query

from app.repositories import article_archive
from app.schemas.article_archive import CachedArticleBatch, SavedSummaryRequest
from app.schemas.summary import SummaryRequest, SummaryResponse
from app.services.hybrid_summary_service import (
    ArticleTooLongError, ModelUnavailableError, SummaryGenerationError, hybrid_summary_service,
)
from app.services.rss_service import crawl_rss
from app.services.rss_sources import NewsSource, SOURCES
from app.services.vietnamese_summary_service import vietnamese_summary_service

app = FastAPI(title="HybriNews API")
logger = logging.getLogger(__name__)


@app.post("/api/articles/summarize", response_model=SummaryResponse, response_model_exclude_none=True)
def summarize_article(article: SummaryRequest = Body(openapi_examples={
    "en": {"summary": "English", "value": {"language": "en", "content": "The full English article."}},
    "vn": {"summary": "Tiếng Việt", "value": {"language": "vn", "content": "Nội dung đầy đủ của bài báo."}},
})):
    try:
        if article.language == "en":
            return SummaryResponse(**hybrid_summary_service.summarize(article.content))
        return SummaryResponse(language=article.language, **vietnamese_summary_service.summarize(article.content))
    except ModelUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ArticleTooLongError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except SummaryGenerationError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


def source_details(source: NewsSource):
    config = SOURCES[source]
    return {
        "id": source.value,
        "name": config["name"],
        "default_category": config["default_category"],
        "categories": [{"id": key, "name": name}
                       for key, name in config["categories"].items()],
    }


@app.get("/api/sources")
def list_sources():
    return {"sources": [source_details(source) for source in SOURCES]}


@app.get("/api/sources/{source_id}")
def get_source(source_id: str):
    try:
        source = NewsSource(source_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="News source not found")
    return source_details(source)


@app.get("/api/articles/crawl")
def crawl_articles(
    limit: int = Query(default=5, ge=1, le=20),
    page: int = Query(default=1, ge=1),
    source: NewsSource = Query(default=NewsSource.vnexpress),
    category: str | None = Query(default=None, description="Category ID from /api/sources"),
    published_date: date | None = Query(default=None, alias="date", description="Publication date (YYYY-MM-DD), Vietnam time"),
):
    return crawl_feed(source, category, limit, page, published_date)


def crawl_feed(source, category, limit, page=1, published_date=None):
    config = SOURCES[source]
    category = category if category is not None else config["default_category"]
    if category not in config["categories"]:
        raise HTTPException(status_code=422, detail={
            "message": "Invalid category for this source",
            "allowed_categories": list(config["categories"]),
        })
    if "rss_urls" in config:
        rss_url = config["rss_urls"][category]
    else:
        rss_url = f"{config['base_url']}{category}.rss"
    try:
        if published_date is not None:
            archive_category = None if category == config["default_category"] else category
            try:
                archived = article_archive.list_published_articles(source.value, archive_category, published_date)
            except (psycopg.Error, ValueError):
                logger.warning("Could not load archived articles for %s", source.value, exc_info=True)
                archived = []
            result = crawl_rss(rss_url, limit, page, published_date=published_date, archived_articles=archived)
        else:
            result = crawl_rss(rss_url, limit, page)
    except requests.Timeout as exc:
        raise HTTPException(status_code=504, detail="RSS source timed out") from exc
    except (requests.RequestException, ValueError) as exc:
        raise HTTPException(status_code=502, detail="Cannot read RSS source") from exc
    for article in result["articles"]:
        article.update(source=config["name"], source_id=source.value)
        article.setdefault("category", category)
        article.setdefault("category_name", config["categories"][category])
    return {**result, "source": source.value, "source_name": config["name"],
            "category": category, "category_name": config["categories"][category],
            "rss_url": rss_url}


def archive_operation(operation, *args):
    try:
        return operation(*args)
    except (psycopg.Error, ValueError) as exc:
        logger.warning("Article archive operation failed", exc_info=True)
        raise HTTPException(status_code=503, detail="Article archive is unavailable") from exc


@app.get("/api/articles/saved")
def list_saved_articles(
    q: str = Query(default="", max_length=200),
    source: NewsSource | None = None,
    category: str = Query(default="", max_length=100),
    sort: Literal["newest", "oldest"] = "newest",
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=6, ge=1, le=50),
):
    return archive_operation(article_archive.list_articles, q.strip(),
                             source.value if source else None, category, sort, page, limit)


@app.post("/api/articles/saved/scan")
def scan_and_save_articles(source: NewsSource = NewsSource.vnexpress, category: str | None = None):
    result = crawl_feed(source, category, limit=None)
    saved = archive_operation(article_archive.save_articles, result["articles"])
    extracted = sum(bool((article["content"] or "").strip()) for article in result["articles"])
    return {"scanned": result["count"], "saved": saved, "extracted": extracted}


@app.post("/api/articles/saved/import")
def import_cached_articles(batch: CachedArticleBatch):
    sources_by_name = {config["name"]: source for source, config in SOURCES.items()}
    articles = []
    for item in batch.articles:
        source = sources_by_name.get(item.source)
        if source is None:
            continue
        config = SOURCES[source]
        category = next((key for key, name in config["categories"].items() if name == item.category),
                        config["default_category"])
        articles.append({
            **item.model_dump(),
            "source_id": source.value,
            "category": category,
            "category_name": config["categories"][category],
            "crawled_at": None,
        })
    return {"saved": archive_operation(article_archive.save_articles, articles),
            "skipped": len(batch.articles) - len(articles)}


@app.get("/api/articles/saved/article")
def get_saved_article(url: str = Query(min_length=1, max_length=2048)):
    article = archive_operation(article_archive.get_article, url)
    if article is None:
        raise HTTPException(status_code=404, detail="Saved article not found")
    source = SOURCES.get(article.get("source_id"))
    return {**article, "summary_language": source["summary_language"] if source else None}


@app.post("/api/articles/saved/summary", response_model=SummaryResponse, response_model_exclude_none=True)
def summarize_saved_article(
    request: SavedSummaryRequest = Body(default_factory=SavedSummaryRequest),
    url: str = Query(min_length=1, max_length=2048),
):
    article = get_saved_article(url)
    content = article["content"]
    if not content or not content.strip():
        raise HTTPException(status_code=422, detail="Saved article has no extractable content")
    language = article["summary_language"] or request.language
    result = summarize_article(SummaryRequest(
        title=article["title"][:1000], content=content.strip()[:60000], language=language,
    ))
    stored_language = "vi" if language == "vn" else language
    stored_summary = result.model_dump(exclude_none=True)
    stored_summary["language"] = stored_language
    if not archive_operation(article_archive.save_summary, url, content, stored_language, stored_summary):
        raise HTTPException(status_code=409, detail="Article content changed during summarization")
    return result
