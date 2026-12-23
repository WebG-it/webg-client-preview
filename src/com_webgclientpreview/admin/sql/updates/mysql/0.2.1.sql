-- Can be run again without errors and without touching any data: a statement marked CAN FAIL is allowed by the Joomla installer to fail
-- (the index is already there), and CREATE TABLE has IF NOT EXISTS.

ALTER TABLE `#__webgclientpreview_responses` ADD INDEX `idx_link_id` (`link_id`, `id`) /** CAN FAIL **/;
