USE trend_radar;

INSERT INTO trend_keywords (keyword, category, city, weight, is_active, notes)
SELECT '台北 展覽', '展覽', '台北', 1.00, 1, '公開活動驗證關鍵字'
WHERE NOT EXISTS (SELECT 1 FROM trend_keywords WHERE keyword = '台北 展覽');

INSERT INTO trend_keywords (keyword, category, city, weight, is_active, notes)
SELECT '台北 市集', '市集', '台北', 1.00, 1, '公開活動驗證關鍵字'
WHERE NOT EXISTS (SELECT 1 FROM trend_keywords WHERE keyword = '台北 市集');

INSERT INTO trend_keywords (keyword, category, city, weight, is_active, notes)
SELECT '台北 快閃', '快閃活動', '台北', 1.00, 1, '公開活動驗證關鍵字'
WHERE NOT EXISTS (SELECT 1 FROM trend_keywords WHERE keyword = '台北 快閃');

INSERT INTO trend_keywords (keyword, category, city, weight, is_active, notes)
SELECT '台中 市集', '市集', '台中', 1.00, 1, '公開活動驗證關鍵字'
WHERE NOT EXISTS (SELECT 1 FROM trend_keywords WHERE keyword = '台中 市集');

INSERT INTO trend_keywords (keyword, category, city, weight, is_active, notes)
SELECT '高雄 展覽', '展覽', '高雄', 1.00, 1, '公開活動驗證關鍵字'
WHERE NOT EXISTS (SELECT 1 FROM trend_keywords WHERE keyword = '高雄 展覽');

INSERT INTO trend_keywords (keyword, category, city, weight, is_active, notes)
SELECT '全台 期間限定', '期間限定活動', '全台', 1.00, 1, '公開活動驗證關鍵字'
WHERE NOT EXISTS (SELECT 1 FROM trend_keywords WHERE keyword = '全台 期間限定');

INSERT INTO trend_keywords (keyword, category, city, weight, is_active, notes)
SELECT '親子 活動', '親子活動', '全台', 1.00, 1, '公開活動驗證關鍵字'
WHERE NOT EXISTS (SELECT 1 FROM trend_keywords WHERE keyword = '親子 活動');

INSERT INTO trend_keywords (keyword, category, city, weight, is_active, notes)
SELECT '演唱會', '演唱會', '全台', 1.00, 1, '公開活動驗證關鍵字'
WHERE NOT EXISTS (SELECT 1 FROM trend_keywords WHERE keyword = '演唱會');
