USE shop;

DROP PROCEDURE IF EXISTS upgrade_catalog;
DELIMITER $$
CREATE PROCEDURE upgrade_catalog()
BEGIN
 IF NOT EXISTS (
  SELECT 1 FROM information_schema.COLUMNS
  WHERE TABLE_SCHEMA='shop' AND TABLE_NAME='content' AND COLUMN_NAME='owner'
 ) THEN
  ALTER TABLE shop.content ADD COLUMN owner VARCHAR(60) NOT NULL DEFAULT 'merchant';
 END IF;
 IF NOT EXISTS (
  SELECT 1 FROM information_schema.COLUMNS
  WHERE TABLE_SCHEMA='shop' AND TABLE_NAME='content' AND COLUMN_NAME='price_cents'
 ) THEN
  ALTER TABLE shop.content ADD COLUMN price_cents INT NULL;
 END IF;
 IF NOT EXISTS (
  SELECT 1 FROM information_schema.COLUMNS
  WHERE TABLE_SCHEMA='shop' AND TABLE_NAME='content' AND COLUMN_NAME='image_jpeg'
 ) THEN
  ALTER TABLE shop.content ADD COLUMN image_jpeg MEDIUMBLOB NULL;
 END IF;
 UPDATE shop.content
 SET price_cents=CASE id WHEN 1 THEN 19900 WHEN 2 THEN 26900 WHEN 3 THEN 3990 END
 WHERE price_cents IS NULL
   AND ((id=1 AND title='轻巧无线耳机') OR (id=2 AND title='轻跑运动鞋') OR (id=3 AND title='每日坚果'));
END$$
DELIMITER ;

CALL upgrade_catalog();
DROP PROCEDURE upgrade_catalog;

CREATE TABLE IF NOT EXISTS platform.shop_advertisers(
 shop_user VARCHAR(60) PRIMARY KEY,
 platform_user VARCHAR(60) NOT NULL UNIQUE
);
INSERT IGNORE INTO platform.shop_advertisers(shop_user,platform_user)
SELECT s.username,p.username
FROM shop.users s JOIN platform.users p ON s.phone=p.phone
WHERE s.username='merchant' AND p.username='merchant' AND s.phone='19000000002'
  AND s.role='merchant' AND p.role='merchant';
