DROP TABLE IF EXISTS `#__webgclientpreview_links`;
DROP TABLE IF EXISTS `#__webgclientpreview_responses`;
DELETE FROM `#__action_logs_extensions` WHERE `extension` = 'com_webgclientpreview';
DELETE FROM `#__action_log_config` WHERE `type_alias` = 'com_webgclientpreview.link';
