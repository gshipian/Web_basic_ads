-- MySQL entrypoint creates the database and scoped user from environment.
-- Schema and seed data copied from ad-deploy/init.sql (only this site).
-- The Docker entrypoint may start mysql with a non-UTF-8 client locale.
SET NAMES utf8mb4;
USE shop;
CREATE TABLE shop.users(
 phone VARCHAR(11) CHARACTER SET ascii PRIMARY KEY,
 username VARCHAR(60) NOT NULL UNIQUE,
 password_hash VARCHAR(97) NOT NULL,
 role VARCHAR(20) NOT NULL,
 enabled INT NOT NULL DEFAULT 1,
 deleted INT NOT NULL DEFAULT 0,
 session_version BIGINT NOT NULL DEFAULT 0,
 created_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP
);
INSERT INTO shop.users(phone,username,password_hash,role) VALUES
 ('19000000002','merchant','c9aac2077675ea18e5d6c6861b242d1dd853bbdb786d5b46fab1bca3c190f158','merchant'),
 ('19000000005','user1','c9aac2077675ea18e5d6c6861b242d1dd853bbdb786d5b46fab1bca3c190f158','user'),
 ('19000000006','user2','c9aac2077675ea18e5d6c6861b242d1dd853bbdb786d5b46fab1bca3c190f158','user'),
 ('19000000007','shop-admin','c9aac2077675ea18e5d6c6861b242d1dd853bbdb786d5b46fab1bca3c190f158','admin');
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
CREATE TABLE content(id INT AUTO_INCREMENT PRIMARY KEY,title VARCHAR(200),category VARCHAR(30),body TEXT,active INT DEFAULT 1,
 price_cents INT NULL,image_jpeg MEDIUMBLOB NULL,owner VARCHAR(60) NOT NULL DEFAULT 'merchant');
INSERT INTO content(title,category,body,price_cents) VALUES
 ('轻巧无线耳机','数码','课堂演示内容，点击了解详情。',19900),
 ('轻跑运动鞋','运动','课堂演示内容，点击了解详情。',26900),
 ('每日坚果','食品','课堂演示内容，点击了解详情。',3990);
