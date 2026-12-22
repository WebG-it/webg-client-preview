CREATE TABLE IF NOT EXISTS `#__webganteprima_links` (
  `id` int unsigned NOT NULL AUTO_INCREMENT,
  `article_id` int unsigned NOT NULL,
  `token_hash` char(64) NOT NULL,
  `token_enc` varchar(255) DEFAULT NULL,
  `label` varchar(190) NOT NULL DEFAULT '',
  `created` datetime NOT NULL,
  `created_by` int unsigned NOT NULL DEFAULT 0,
  `expires` datetime NOT NULL,
  `last_used` datetime DEFAULT NULL,
  `uses` int unsigned NOT NULL DEFAULT 0,
  PRIMARY KEY (`id`),
  UNIQUE KEY `idx_token_hash` (`token_hash`),
  KEY `idx_article` (`article_id`),
  KEY `idx_expires` (`expires`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 DEFAULT COLLATE=utf8mb4_unicode_ci;
