USE trend_radar;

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
  );

CREATE TEMPORARY TABLE cleanup_pure_fake_items AS
SELECT ti.id AS item_id
FROM trend_items ti
JOIN cleanup_fake_sources cfs ON cfs.item_id = ti.id
JOIN trend_item_sources item_source
  ON item_source.item_id = ti.id
LEFT JOIN cleanup_fake_sources cfs2 ON cfs2.id = item_source.id
GROUP BY ti.id
HAVING COUNT(item_source.id) = SUM(CASE WHEN cfs2.id IS NOT NULL THEN 1 ELSE 0 END);

DELETE tm
FROM trend_metrics_daily tm
JOIN cleanup_pure_fake_items cpfi ON cpfi.item_id = tm.item_id;

DELETE ts
FROM trend_scores ts
JOIN cleanup_pure_fake_items cpfi ON cpfi.item_id = ts.item_id;

DELETE tis
FROM trend_item_sources tis
JOIN cleanup_fake_sources cfs ON cfs.id = tis.id;

DELETE ti
FROM trend_items ti
JOIN cleanup_pure_fake_items cpfi ON cpfi.item_id = ti.id;
