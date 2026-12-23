-- Can be run again without errors and without touching any link: a statement marked CAN FAIL is allowed by the Joomla installer to fail
-- (the column or index is already there); the two UPDATE statements only fill the empty snapshots.

ALTER TABLE `#__webgclientpreview_links` ADD COLUMN `state` varchar(12) NOT NULL DEFAULT 'active' AFTER `approval_at` /** CAN FAIL **/;

ALTER TABLE `#__webgclientpreview_links` ADD COLUMN `ended` datetime DEFAULT NULL AFTER `state` /** CAN FAIL **/;

ALTER TABLE `#__webgclientpreview_links` ADD COLUMN `article_title` varchar(255) NOT NULL DEFAULT '' AFTER `ended` /** CAN FAIL **/;

ALTER TABLE `#__webgclientpreview_links` ADD COLUMN `creator_name` varchar(190) NOT NULL DEFAULT '' AFTER `article_title` /** CAN FAIL **/;

ALTER TABLE `#__webgclientpreview_links` ADD INDEX `idx_state` (`state`, `ended`) /** CAN FAIL **/;

UPDATE `#__webgclientpreview_links` AS l INNER JOIN `#__content` AS c ON c.`id` = l.`article_id` SET l.`article_title` = LEFT(c.`title`, 255) WHERE l.`article_title` = '';

UPDATE `#__webgclientpreview_links` AS l INNER JOIN `#__users` AS u ON u.`id` = l.`created_by` SET l.`creator_name` = LEFT(u.`name`, 190) WHERE l.`creator_name` = '';
