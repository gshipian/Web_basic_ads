-- Upgrade an initialized database. Back up data and stop the four apps first.
-- Map any non-demo platform accounts in platform.account_phone_migration before rerunning.
DROP PROCEDURE IF EXISTS platform.upgrade_local_accounts;
DELIMITER $$
CREATE PROCEDURE platform.upgrade_local_accounts()
BEGIN
 IF NOT EXISTS (
  SELECT 1 FROM information_schema.KEY_COLUMN_USAGE
  WHERE TABLE_SCHEMA='platform' AND TABLE_NAME='users'
    AND CONSTRAINT_NAME='PRIMARY' AND COLUMN_NAME='phone'
 ) THEN
  CREATE TABLE IF NOT EXISTS platform.account_phone_migration(
   username VARCHAR(60) PRIMARY KEY,
   phone VARCHAR(11) CHARACTER SET ascii NOT NULL UNIQUE
  );
  INSERT IGNORE INTO platform.account_phone_migration(username,phone) VALUES
 ('admin','19000000001'),
 ('merchant','19000000002'),
 ('news','19000000003'),
 ('feed','19000000004'),
 ('user1','19000000005'),
 ('user2','19000000006');
  IF EXISTS (
   SELECT 1 FROM platform.users u
   LEFT JOIN platform.account_phone_migration m ON m.username=u.username
   WHERE m.phone IS NULL OR m.phone NOT REGEXP '^1[3-9][0-9]{9}$'
  ) THEN
   SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT =
    'Map every existing platform username to a valid unique phone in platform.account_phone_migration and retry.';
  END IF;
  IF NOT EXISTS (
   SELECT 1 FROM information_schema.COLUMNS
   WHERE TABLE_SCHEMA='platform' AND TABLE_NAME='users' AND COLUMN_NAME='phone'
  ) THEN
   ALTER TABLE platform.users ADD COLUMN phone VARCHAR(11) CHARACTER SET ascii NULL;
  END IF;
  UPDATE platform.users u JOIN platform.account_phone_migration m ON m.username=u.username
   SET u.phone=m.phone;
  ALTER TABLE platform.users
   DROP PRIMARY KEY, MODIFY phone VARCHAR(11) CHARACTER SET ascii NOT NULL,
   ADD PRIMARY KEY(phone), ADD UNIQUE KEY uq_platform_username(username),
   MODIFY password_hash VARCHAR(97) NOT NULL;
  DROP TABLE platform.account_phone_migration;
 END IF;
END$$
DELIMITER ;
CALL platform.upgrade_local_accounts();
DROP PROCEDURE platform.upgrade_local_accounts;

CREATE TABLE IF NOT EXISTS shop.users(
 phone VARCHAR(11) CHARACTER SET ascii PRIMARY KEY,
 username VARCHAR(60) NOT NULL UNIQUE,
 password_hash VARCHAR(97) NOT NULL,
 role VARCHAR(20) NOT NULL,
 enabled INT NOT NULL DEFAULT 1
);
INSERT IGNORE INTO shop.users(phone,username,password_hash,role) VALUES
 ('19000000002','merchant','c9aac2077675ea18e5d6c6861b242d1dd853bbdb786d5b46fab1bca3c190f158','merchant'),
 ('19000000005','user1','c9aac2077675ea18e5d6c6861b242d1dd853bbdb786d5b46fab1bca3c190f158','user'),
 ('19000000006','user2','c9aac2077675ea18e5d6c6861b242d1dd853bbdb786d5b46fab1bca3c190f158','user');

CREATE TABLE IF NOT EXISTS news.users(
 phone VARCHAR(11) CHARACTER SET ascii PRIMARY KEY,
 username VARCHAR(60) NOT NULL UNIQUE,
 password_hash VARCHAR(97) NOT NULL,
 role VARCHAR(20) NOT NULL,
 enabled INT NOT NULL DEFAULT 1
);
INSERT IGNORE INTO news.users(phone,username,password_hash,role) VALUES
 ('19000000003','news','c9aac2077675ea18e5d6c6861b242d1dd853bbdb786d5b46fab1bca3c190f158','publisher'),
 ('19000000005','news-user1','c9aac2077675ea18e5d6c6861b242d1dd853bbdb786d5b46fab1bca3c190f158','user'),
 ('19000000006','news-user2','c9aac2077675ea18e5d6c6861b242d1dd853bbdb786d5b46fab1bca3c190f158','user');

CREATE TABLE IF NOT EXISTS feed.users(
 phone VARCHAR(11) CHARACTER SET ascii PRIMARY KEY,
 username VARCHAR(60) NOT NULL UNIQUE,
 password_hash VARCHAR(97) NOT NULL,
 role VARCHAR(20) NOT NULL,
 enabled INT NOT NULL DEFAULT 1
);
INSERT IGNORE INTO feed.users(phone,username,password_hash,role) VALUES
 ('19000000004','feed','c9aac2077675ea18e5d6c6861b242d1dd853bbdb786d5b46fab1bca3c190f158','publisher'),
 ('19000000005','feed-user1','c9aac2077675ea18e5d6c6861b242d1dd853bbdb786d5b46fab1bca3c190f158','user'),
 ('19000000006','feed-user2','c9aac2077675ea18e5d6c6861b242d1dd853bbdb786d5b46fab1bca3c190f158','user');
