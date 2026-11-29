"""PostgreSQL connections configured through environment variables or .env.

Run ``python -m app.db.database`` to verify connectivity with a read-only query.
Use ``with get_connection() as connection:`` to close connections after use.
Existing environment variables take precedence over values in .env.
"""

import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv


def get_connection():
    """Return a connection; use as a context manager to close it after use."""
    load_dotenv(Path(__file__).resolve().parents[2] / ".env", encoding="utf-8-sig")
    required = ("DB_HOST", "DB_DATABASE", "DB_USERNAME", "DB_PASSWORD")
    missing = [name for name in required if not os.getenv(name)]
    if missing:
        raise ValueError("Missing database configuration: " + ", ".join(missing))
    return psycopg.connect(
        host=os.environ["DB_HOST"],
        port=int(os.getenv("DB_PORT", "5432")),
        dbname=os.environ["DB_DATABASE"],
        user=os.environ["DB_USERNAME"],
        password=os.environ["DB_PASSWORD"],
        connect_timeout=10,
        sslmode=os.getenv("DB_SSLMODE", "prefer"),
    )


if __name__ == "__main__":
    with get_connection() as connection:
        row = connection.execute("SELECT current_database(), current_user").fetchone()
        print(f"Connected to database {row[0]} as {row[1]}")
