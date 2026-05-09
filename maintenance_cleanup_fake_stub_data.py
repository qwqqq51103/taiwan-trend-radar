"""Remove historical fake/stub collector data from the database.

Usage:
    python maintenance_cleanup_fake_stub_data.py --dry-run
    python maintenance_cleanup_fake_stub_data.py --apply
"""

from __future__ import annotations

import argparse

from sqlalchemy import text

from config import AppConfig
from database import create_db_engine


CREATE_FAKE_SOURCES_SQL = """
CREATE TEMPORARY TABLE cleanup_fake_sources AS
SELECT id, item_id, source
FROM trend_item_sources
WHERE
  source = 'event_platform'
  OR JSON_EXTRACT(raw_json, '$.raw_provider') IS NOT NULL
  OR JSON_EXTRACT(raw_json, '$.raw_reason') IS NOT NULL
  OR url LIKE 'https://example.com/%'
  OR (
    source IN ('youtube', 'google_trends', 'google_places', 'news')
    AND external_id REGEXP CONCAT('^', source, '-[0-9a-f]{16}$')
  )
"""

CREATE_PURE_FAKE_ITEMS_SQL = """
CREATE TEMPORARY TABLE cleanup_pure_fake_items AS
SELECT ti.id AS item_id
FROM trend_items ti
JOIN cleanup_fake_sources cfs ON cfs.item_id = ti.id
JOIN trend_item_sources item_source
  ON item_source.item_id = ti.id
LEFT JOIN cleanup_fake_sources cfs2 ON cfs2.id = item_source.id
GROUP BY ti.id
HAVING COUNT(item_source.id) = SUM(CASE WHEN cfs2.id IS NOT NULL THEN 1 ELSE 0 END)
"""

COUNT_SQL = {
    "fake_sources": "SELECT COUNT(*) FROM cleanup_fake_sources",
    "pure_fake_items": "SELECT COUNT(*) FROM cleanup_pure_fake_items",
    "metrics_for_fake_sources": """
        SELECT COUNT(*)
        FROM trend_metrics_daily tm
        JOIN cleanup_pure_fake_items cpfi ON cpfi.item_id = tm.item_id
    """,
    "scores_for_pure_fake_items": """
        SELECT COUNT(*)
        FROM trend_scores ts
        JOIN cleanup_pure_fake_items cpfi ON cpfi.item_id = ts.item_id
    """,
}

DELETE_SQL = [
    """
    DELETE tm
    FROM trend_metrics_daily tm
    JOIN cleanup_pure_fake_items cpfi ON cpfi.item_id = tm.item_id
    """,
    """
    DELETE ts
    FROM trend_scores ts
    JOIN cleanup_pure_fake_items cpfi ON cpfi.item_id = ts.item_id
    """,
    """
    DELETE tis
    FROM trend_item_sources tis
    JOIN cleanup_fake_sources cfs ON cfs.id = tis.id
    """,
    """
    DELETE ti
    FROM trend_items ti
    JOIN cleanup_pure_fake_items cpfi ON cpfi.item_id = ti.id
    """,
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Clean fake/stub historical Trend Radar data.")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true", help="Only print how many rows would be deleted.")
    mode.add_argument("--apply", action="store_true", help="Delete fake/stub rows.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    config = AppConfig.from_env()
    engine = create_db_engine(config)

    with engine.begin() as connection:
        connection.execute(text(CREATE_FAKE_SOURCES_SQL))
        connection.execute(text(CREATE_PURE_FAKE_ITEMS_SQL))
        counts = {
            name: connection.execute(text(sql)).scalar_one()
            for name, sql in COUNT_SQL.items()
        }

        print("Fake/stub cleanup candidates:")
        for name, count in counts.items():
            print(f"- {name}: {count}")

        if args.dry_run:
            print("Dry run only. No rows deleted.")
            return

        for sql in DELETE_SQL:
            connection.execute(text(sql))
        print("Cleanup applied.")


if __name__ == "__main__":
    main()
