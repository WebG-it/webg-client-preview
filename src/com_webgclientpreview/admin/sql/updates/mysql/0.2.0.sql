-- Can be run again without errors and without touching any data: a statement marked CAN FAIL is allowed by the Joomla installer to fail
-- (the column or index is already there), and CREATE TABLE has IF NOT EXISTS.

ALTER TABLE `#__webgclientpreview_links` ADD COLUMN `csrf_seed` char(32) NOT NULL DEFAULT '' AFTER `uses` /** CAN FAIL **/;

ALTER TABLE `#__webgclientpreview_links` ADD COLUMN `approval_status` varchar(12) NOT NULL DEFAULT 'pending' AFTER `csrf_seed` /** CAN FAIL **/;

ALTER TABLE `#__webgclientpreview_links` ADD COLUMN `approval_comment` text DEFAULT NULL AFTER `approval_status` /** CAN FAIL **/;

ALTER TABLE `#__webgclientpreview_links` ADD COLUMN `approval_at` datetime DEFAULT NULL AFTER `approval_comment` /** CAN FAIL **/;

CREATE TABLE IF NOT EXISTS `#__webgclientpreview_responses` (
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
