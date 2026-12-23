CREATE TABLE IF NOT EXISTS `#__webgclientpreview_links` (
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
  `csrf_seed` char(32) NOT NULL DEFAULT '',
  `approval_status` varchar(12) NOT NULL DEFAULT 'pending',
  `approval_comment` text DEFAULT NULL,
  `approval_at` datetime DEFAULT NULL,
  `state` varchar(12) NOT NULL DEFAULT 'active',
  `ended` datetime DEFAULT NULL,
  `article_title` varchar(255) NOT NULL DEFAULT '',
  `creator_name` varchar(190) NOT NULL DEFAULT '',
  PRIMARY KEY (`id`),
  UNIQUE KEY `idx_token_hash` (`token_hash`),
  KEY `idx_article` (`article_id`),
  KEY `idx_expires` (`expires`),
  KEY `idx_state` (`state`, `ended`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 DEFAULT COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `#__webgclientpreview_responses` (
  `id` int unsigned NOT NULL AUTO_INCREMENT,
  `link_id` int unsigned NOT NULL,
  `article_id` int unsigned NOT NULL,
  `status` varchar(12) NOT NULL,
  `comment` text DEFAULT NULL,
  `created` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_link_created` (`link_id`, `created`),
  KEY `idx_link_id` (`link_id`, `id`),
  KEY `idx_article` (`article_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 DEFAULT COLLATE=utf8mb4_unicode_ci;
