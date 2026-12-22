ALTER TABLE `#__webganteprima_links` ADD COLUMN `csrf_seed` char(32) NOT NULL DEFAULT '' AFTER `uses`;
ALTER TABLE `#__webganteprima_links` ADD COLUMN `approval_status` varchar(12) NOT NULL DEFAULT 'pending' AFTER `csrf_seed`;
ALTER TABLE `#__webganteprima_links` ADD COLUMN `approval_comment` text DEFAULT NULL AFTER `approval_status`;
ALTER TABLE `#__webganteprima_links` ADD COLUMN `approval_at` datetime DEFAULT NULL AFTER `approval_comment`;

CREATE TABLE IF NOT EXISTS `#__webganteprima_responses` (
  `id` int unsigned NOT NULL AUTO_INCREMENT,
  `link_id` int unsigned NOT NULL,
  `article_id` int unsigned NOT NULL,
  `status` varchar(12) NOT NULL,
  `comment` text DEFAULT NULL,
  `created` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_link_created` (`link_id`, `created`),
  KEY `idx_article` (`article_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 DEFAULT COLLATE=utf8mb4_unicode_ci;
