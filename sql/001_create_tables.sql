CREATE DATABASE IF NOT EXISTS trend_radar
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE trend_radar;

CREATE TABLE IF NOT EXISTS trend_keywords (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  keyword VARCHAR(255) NOT NULL,
  category VARCHAR(100) NOT NULL,
  city VARCHAR(100) NOT NULL DEFAULT '全台',
  weight DECIMAL(8,2) NOT NULL DEFAULT 1.00,
  is_active TINYINT(1) NOT NULL DEFAULT 1,
  notes TEXT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  KEY idx_keywords_active (is_active),
  KEY idx_keywords_category_city (category, city)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS trend_items (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  normalized_name VARCHAR(255) NOT NULL,
  display_name VARCHAR(255) NOT NULL,
  category VARCHAR(100) NOT NULL,
  city VARCHAR(100) NOT NULL DEFAULT '全台',
  canonical_url VARCHAR(500) NULL,
  primary_source VARCHAR(100) NULL,
  first_seen_at DATETIME NOT NULL,
  last_seen_at DATETIME NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  KEY idx_items_lookup (normalized_name, category, city),
  KEY idx_items_last_seen (last_seen_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS trend_item_sources (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  item_id BIGINT UNSIGNED NOT NULL,
  source VARCHAR(100) NOT NULL,
  source_keyword VARCHAR(255) NOT NULL,
  external_id VARCHAR(255) NOT NULL,
  name VARCHAR(255) NOT NULL,
  url VARCHAR(500) NULL,
  published_at DATETIME NULL,
  raw_json JSON NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  CONSTRAINT fk_item_sources_item
    FOREIGN KEY (item_id) REFERENCES trend_items(id)
    ON DELETE CASCADE,
  UNIQUE KEY uq_source_external (source, external_id),
  KEY idx_source_item (item_id, source)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS trend_metrics_daily (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  item_id BIGINT UNSIGNED NOT NULL,
  source VARCHAR(100) NOT NULL,
  metric_date DATE NOT NULL,
  mention_count INT NOT NULL DEFAULT 0,
  post_count INT NOT NULL DEFAULT 0,
  view_count BIGINT NOT NULL DEFAULT 0,
  like_count BIGINT NOT NULL DEFAULT 0,
  comment_count BIGINT NOT NULL DEFAULT 0,
  share_count BIGINT NOT NULL DEFAULT 0,
  favorite_count BIGINT NOT NULL DEFAULT 0,
  review_count BIGINT NOT NULL DEFAULT 0,
  rating DECIMAL(4,2) NOT NULL DEFAULT 0.00,
  search_score DECIMAL(8,2) NOT NULL DEFAULT 0.00,
  published_at DATETIME NULL,
  raw_json JSON NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  CONSTRAINT fk_metrics_item
    FOREIGN KEY (item_id) REFERENCES trend_items(id)
    ON DELETE CASCADE,
  UNIQUE KEY uq_metrics_daily (item_id, source, metric_date),
  KEY idx_metrics_date (metric_date),
  KEY idx_metrics_item_date (item_id, metric_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS trend_scores (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  item_id BIGINT UNSIGNED NOT NULL,
  score_date DATE NOT NULL,
  growth_score DECIMAL(8,2) NOT NULL DEFAULT 0.00,
  platform_score DECIMAL(8,2) NOT NULL DEFAULT 0.00,
  engagement_score DECIMAL(8,2) NOT NULL DEFAULT 0.00,
  freshness_score DECIMAL(8,2) NOT NULL DEFAULT 0.00,
  shooting_score DECIMAL(8,2) NOT NULL DEFAULT 0.00,
  final_score DECIMAL(8,2) NOT NULL DEFAULT 0.00,
  trend_stage VARCHAR(50) NOT NULL,
  confidence VARCHAR(20) NOT NULL,
  platform_count INT NOT NULL DEFAULT 0,
  summary JSON NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  CONSTRAINT fk_scores_item
    FOREIGN KEY (item_id) REFERENCES trend_items(id)
    ON DELETE CASCADE,
  UNIQUE KEY uq_scores_daily (item_id, score_date),
  KEY idx_scores_date_final (score_date, final_score)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS trend_reports (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  report_date DATE NOT NULL,
  report_type VARCHAR(50) NOT NULL DEFAULT 'daily',
  title VARCHAR(255) NOT NULL,
  content LONGTEXT NOT NULL,
  source_items JSON NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  UNIQUE KEY uq_report_daily (report_date, report_type)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS trend_email_logs (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  log_date DATE NOT NULL,
  receiver_email VARCHAR(255) NOT NULL,
  subject VARCHAR(255) NOT NULL,
  status VARCHAR(30) NOT NULL,
  error_message TEXT NULL,
  sent_at DATETIME NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  KEY idx_email_date (log_date),
  KEY idx_email_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
