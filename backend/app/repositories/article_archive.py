from datetime import datetime, time
from functools import lru_cache

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from app.db.database import get_connection
from app.services.rss_sources import VIETNAM_TIMEZONE


@lru_cache(maxsize=1)
def initialize_archive():
    with get_connection() as connection:
        connection.execute("SELECT pg_advisory_xact_lock(hashtext('hybrinews.article_archive'))")
        connection.execute("""
            CREATE TABLE IF NOT EXISTS hybrinews_articles (
                url text PRIMARY KEY,
                title text NOT NULL,
                source_id text NOT NULL,
                source text NOT NULL,
                category text NOT NULL,
                category_name text NOT NULL,
                description text NOT NULL DEFAULT '',
                image_url text,
                content text,
                published_at timestamptz,
                crawled_at timestamptz,
                saved_at timestamptz NOT NULL DEFAULT now(),
                summaries jsonb NOT NULL DEFAULT '{}'::jsonb
            )
        """)
        connection.execute("""
            CREATE INDEX IF NOT EXISTS hybrinews_articles_saved_at_idx
            ON hybrinews_articles (saved_at, url)
        """)
        connection.execute("""
            CREATE INDEX IF NOT EXISTS hybrinews_articles_published_at_idx
            ON hybrinews_articles (source_id, published_at DESC)
        """)


def save_articles(articles):
    rows = {article["url"]: article for article in articles if article.get("url")}
    if not rows:
        return 0

    initialize_archive()
    with get_connection() as connection, connection.cursor() as cursor:
        cursor.executemany("""
            INSERT INTO hybrinews_articles AS saved (
                url, title, source_id, source, category, category_name,
                description, image_url, content, published_at, crawled_at
            )
            VALUES (
                %(url)s, %(title)s, %(source_id)s, %(source)s, %(category)s, %(category_name)s,
                %(description)s, %(image_url)s, NULLIF(%(content)s, ''), %(published_at)s, %(crawled_at)s
            )
            ON CONFLICT (url) DO UPDATE SET
                title = CASE
                    WHEN EXCLUDED.crawled_at >= saved.crawled_at
                      OR saved.crawled_at IS NULL
                    THEN COALESCE(NULLIF(EXCLUDED.title, ''), saved.title)
                    ELSE saved.title END,
                description = CASE
                    WHEN EXCLUDED.crawled_at >= saved.crawled_at
                      OR saved.crawled_at IS NULL OR saved.description = ''
                    THEN COALESCE(NULLIF(EXCLUDED.description, ''), saved.description)
                    ELSE saved.description END,
                category = CASE
                    WHEN saved.category IN ('tin-moi-nhat', 'tin-noi-bat', 'home')
                      AND EXCLUDED.category NOT IN ('tin-moi-nhat', 'tin-noi-bat', 'home')
                    THEN EXCLUDED.category ELSE saved.category END,
                category_name = CASE
                    WHEN saved.category IN ('tin-moi-nhat', 'tin-noi-bat', 'home')
                      AND EXCLUDED.category NOT IN ('tin-moi-nhat', 'tin-noi-bat', 'home')
                    THEN EXCLUDED.category_name ELSE saved.category_name END,
                image_url = COALESCE(saved.image_url, EXCLUDED.image_url),
                published_at = COALESCE(saved.published_at, EXCLUDED.published_at),
                crawled_at = GREATEST(saved.crawled_at, EXCLUDED.crawled_at),
                content = CASE
                    WHEN EXCLUDED.crawled_at >= saved.crawled_at OR saved.crawled_at IS NULL
                    THEN COALESCE(EXCLUDED.content, saved.content)
                    ELSE COALESCE(saved.content, EXCLUDED.content) END,
                summaries = CASE
                    WHEN EXCLUDED.content IS NOT NULL AND EXCLUDED.content IS DISTINCT FROM saved.content
                      AND (EXCLUDED.crawled_at >= saved.crawled_at OR saved.crawled_at IS NULL)
                    THEN '{}'::jsonb ELSE saved.summaries END
        """, [rows[url] for url in sorted(rows)])
    return len(rows)


def list_published_articles(source, category, published_date):
    start = datetime.combine(published_date, time.min, tzinfo=VIETNAM_TIMEZONE)
    category_filter = "AND category = %s" if category else ""
    args = (source, start, start, category) if category else (source, start, start)
    initialize_archive()
    with get_connection() as connection, connection.cursor(row_factory=dict_row) as cursor:
        return cursor.execute(f"""
            SELECT url, title, category, category_name, description,
                   image_url, content, published_at, crawled_at
            FROM hybrinews_articles
            WHERE source_id = %s AND published_at >= %s
              AND published_at < %s::timestamptz + interval '24 hours'
              {category_filter}
            ORDER BY published_at DESC, url
        """, args).fetchall()


def list_articles(query, source, category, sort, page, limit):
    filters = []
    args = []
    if query:
        filters.append("""
            strpos(lower(concat_ws(' ', title, url, description,
                summaries->'vi'->>'summary', summaries->'en'->>'summary')), lower(%s)) > 0
        """)
        args.append(query)
    if source is not None:
        filters.append("source_id = %s")
        args.append(source)
    if category:
        filters.append("category_name = %s")
        args.append(category)

    where = "WHERE " + " AND ".join(filters) if filters else ""
    order = "ASC" if sort == "oldest" else "DESC"
    initialize_archive()
    with get_connection() as connection, connection.cursor(row_factory=dict_row) as cursor:
        cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        groups = cursor.execute("""
            SELECT source_id, source, category_name, count(*) AS count
            FROM hybrinews_articles
            GROUP BY source_id, source, category_name
            ORDER BY source, category_name
        """).fetchall()
        all_count = sum(group["count"] for group in groups)
        total = cursor.execute(
            f"SELECT count(*) AS count FROM hybrinews_articles {where}", args,
        ).fetchone()["count"] if filters else all_count
        total_pages = max(1, (total + limit - 1) // limit)
        page = min(page, total_pages)
        articles = cursor.execute(f"""
            SELECT url, title, source, source_id, category_name, saved_at,
                   summaries <> '{{}}'::jsonb AS has_summary
            FROM hybrinews_articles {where}
            ORDER BY saved_at {order}, url {order}
            LIMIT %s OFFSET %s
        """, [*args, limit, (page - 1) * limit]).fetchall()
    return {
        "articles": articles,
        "all_count": all_count,
        "total": total,
        "page": page,
        "total_pages": total_pages,
        "sources": [{"id": key, "name": name} for key, name in {
            group["source_id"]: group["source"] for group in groups
        }.items()],
        "categories": sorted({group["category_name"] for group in groups}),
    }


def get_article(url):
    initialize_archive()
    with get_connection() as connection, connection.cursor(row_factory=dict_row) as cursor:
        return cursor.execute("""
            SELECT url, title, source, source_id, category_name, content, summaries,
                   description, image_url, published_at
            FROM hybrinews_articles WHERE url = %s
        """, (url,)).fetchone()


def save_summary(url, content, language, summary):
    initialize_archive()
    with get_connection() as connection:
        return connection.execute("""
            UPDATE hybrinews_articles
            SET summaries = summaries || %s
            WHERE url = %s AND content = %s
        """, (Jsonb({language: summary}), url, content)).rowcount == 1
