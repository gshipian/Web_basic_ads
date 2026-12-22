-- Idempotent incremental migration; existing accounts/products/ads retained.
USE shop;
DROP PROCEDURE IF EXISTS shop.upgrade_shop_members;
DELIMITER $$
CREATE PROCEDURE shop.upgrade_shop_members()
BEGIN
 IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='shop' AND table_name='users' AND column_name='deleted') THEN
  ALTER TABLE shop.users ADD COLUMN deleted INT NOT NULL DEFAULT 0;
 END IF;
 IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='shop' AND table_name='users' AND column_name='session_version') THEN
  ALTER TABLE shop.users ADD COLUMN session_version BIGINT NOT NULL DEFAULT 0;
 END IF;
 IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='shop' AND table_name='users' AND column_name='created_at') THEN
  ALTER TABLE shop.users ADD COLUMN created_at TIMESTAMP NULL DEFAULT NULL;
  ALTER TABLE shop.users MODIFY COLUMN created_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP;
 END IF;
 IF EXISTS(SELECT 1 FROM shop.users WHERE (phone='19000000007' OR username='shop-admin') AND NOT (phone='19000000007' AND username='shop-admin' AND role='admin')) THEN
  SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Shop admin seed conflicts with an existing account; preserve it and resolve manually.';
 END IF;
 INSERT IGNORE INTO shop.users(phone,username,password_hash,role) VALUES
 ('19000000007','shop-admin','c9aac2077675ea18e5d6c6861b242d1dd853bbdb786d5b46fab1bca3c190f158','admin');
END$$
DELIMITER ;
CALL shop.upgrade_shop_members();
DROP PROCEDURE shop.upgrade_shop_members;
CREATE TABLE IF NOT EXISTS shop.merchant_applications(
 id BIGINT AUTO_INCREMENT PRIMARY KEY,
 phone VARCHAR(11) CHARACTER SET ascii NOT NULL,
 status VARCHAR(20) NOT NULL,
 applied_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
 reviewed_at TIMESTAMP NULL,
 reviewer VARCHAR(60) NULL,
 reason VARCHAR(500) NULL,
 INDEX idx_application_phone(phone,id),
 FOREIGN KEY(phone) REFERENCES shop.users(phone)
);
