CREATE DATABASE IF NOT EXISTS shop CHARACTER SET utf8mb4;
CREATE USER IF NOT EXISTS 'shop'@'%' IDENTIFIED BY 'demo-local-password';
GRANT ALL ON shop.* TO 'shop'@'%';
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
CREATE DATABASE IF NOT EXISTS platform CHARACTER SET utf8mb4;
CREATE USER IF NOT EXISTS 'platform'@'%' IDENTIFIED BY 'demo-local-password';
GRANT ALL ON platform.* TO 'platform'@'%';
USE platform;
CREATE TABLE platform.users(
 phone VARCHAR(11) CHARACTER SET ascii PRIMARY KEY,
 username VARCHAR(60) NOT NULL UNIQUE,
 password_hash VARCHAR(97) NOT NULL,
 role VARCHAR(20) NOT NULL,
 enabled INT NOT NULL DEFAULT 1
);
INSERT INTO platform.users(phone,username,password_hash,role) VALUES
 ('19000000001','admin','c9aac2077675ea18e5d6c6861b242d1dd853bbdb786d5b46fab1bca3c190f158','admin'),
 ('19000000002','merchant','c9aac2077675ea18e5d6c6861b242d1dd853bbdb786d5b46fab1bca3c190f158','merchant'),
 ('19000000003','news','c9aac2077675ea18e5d6c6861b242d1dd853bbdb786d5b46fab1bca3c190f158','publisher'),
 ('19000000004','feed','c9aac2077675ea18e5d6c6861b242d1dd853bbdb786d5b46fab1bca3c190f158','publisher'),
 ('19000000005','user1','c9aac2077675ea18e5d6c6861b242d1dd853bbdb786d5b46fab1bca3c190f158','user'),
 ('19000000006','user2','c9aac2077675ea18e5d6c6861b242d1dd853bbdb786d5b46fab1bca3c190f158','user');
CREATE TABLE content(id INT AUTO_INCREMENT PRIMARY KEY,title VARCHAR(200),category VARCHAR(30),body TEXT,active INT DEFAULT 1);
INSERT INTO content(title,category,body) VALUES('数码生活新发现','数码','课堂演示内容，点击了解详情。');
INSERT INTO content(title,category,body) VALUES('运动生活新发现','运动','课堂演示内容，点击了解详情。');
INSERT INTO content(title,category,body) VALUES('食品生活新发现','食品','课堂演示内容，点击了解详情。');
CREATE TABLE events(id BIGINT AUTO_INCREMENT PRIMARY KEY,who VARCHAR(100),product VARCHAR(50),category VARCHAR(30));
CREATE TABLE ads(id INT AUTO_INCREMENT PRIMARY KEY,owner VARCHAR(60),title VARCHAR(200),category VARCHAR(30),product VARCHAR(50),landing VARCHAR(500),budget INT,spent INT DEFAULT 0,approved INT DEFAULT 0,active INT DEFAULT 1,reason VARCHAR(500),starts TIMESTAMP DEFAULT CURRENT_TIMESTAMP,ends TIMESTAMP DEFAULT '2030-12-31 00:00:00');
CREATE TABLE shop_advertisers(shop_user VARCHAR(60) PRIMARY KEY,platform_user VARCHAR(60) NOT NULL UNIQUE);
INSERT INTO shop_advertisers(shop_user,platform_user) VALUES('merchant','merchant');
CREATE TABLE deliveries(id VARCHAR(40) PRIMARY KEY,ad_id INT,site VARCHAR(40),who VARCHAR(100),reason VARCHAR(80),seen INT DEFAULT 0,clicked INT DEFAULT 0,charge INT DEFAULT 0,FOREIGN KEY(ad_id) REFERENCES ads(id));
CREATE DATABASE IF NOT EXISTS news CHARACTER SET utf8mb4;
CREATE USER IF NOT EXISTS 'news'@'%' IDENTIFIED BY 'demo-local-password';
GRANT ALL ON news.* TO 'news'@'%';
USE news;
CREATE TABLE news.users(
 phone VARCHAR(11) CHARACTER SET ascii PRIMARY KEY,
 username VARCHAR(60) NOT NULL UNIQUE,
 password_hash VARCHAR(97) NOT NULL,
 role VARCHAR(20) NOT NULL,
 enabled INT NOT NULL DEFAULT 1
);
INSERT INTO news.users(phone,username,password_hash,role) VALUES
 ('19000000003','news','c9aac2077675ea18e5d6c6861b242d1dd853bbdb786d5b46fab1bca3c190f158','publisher'),
 ('19000000005','news-user1','c9aac2077675ea18e5d6c6861b242d1dd853bbdb786d5b46fab1bca3c190f158','user'),
 ('19000000006','news-user2','c9aac2077675ea18e5d6c6861b242d1dd853bbdb786d5b46fab1bca3c190f158','user');
CREATE TABLE content(id INT AUTO_INCREMENT PRIMARY KEY,title VARCHAR(200),category VARCHAR(30),body TEXT,active INT DEFAULT 1);
INSERT INTO content(title,category,body) VALUES('数码生活新发现','数码','课堂演示内容，点击了解详情。');
INSERT INTO content(title,category,body) VALUES('运动生活新发现','运动','课堂演示内容，点击了解详情。');
INSERT INTO content(title,category,body) VALUES('食品生活新发现','食品','课堂演示内容，点击了解详情。');
CREATE DATABASE IF NOT EXISTS feed CHARACTER SET utf8mb4;
CREATE USER IF NOT EXISTS 'feed'@'%' IDENTIFIED BY 'demo-local-password';
GRANT ALL ON feed.* TO 'feed'@'%';
USE feed;
CREATE TABLE feed.users(
 phone VARCHAR(11) CHARACTER SET ascii PRIMARY KEY,
 username VARCHAR(60) NOT NULL UNIQUE,
 password_hash VARCHAR(97) NOT NULL,
 role VARCHAR(20) NOT NULL,
 enabled INT NOT NULL DEFAULT 1
);
INSERT INTO feed.users(phone,username,password_hash,role) VALUES
 ('19000000004','feed','c9aac2077675ea18e5d6c6861b242d1dd853bbdb786d5b46fab1bca3c190f158','publisher'),
 ('19000000005','feed-user1','c9aac2077675ea18e5d6c6861b242d1dd853bbdb786d5b46fab1bca3c190f158','user'),
 ('19000000006','feed-user2','c9aac2077675ea18e5d6c6861b242d1dd853bbdb786d5b46fab1bca3c190f158','user');
CREATE TABLE content(id INT AUTO_INCREMENT PRIMARY KEY,title VARCHAR(200),category VARCHAR(30),body TEXT,active INT DEFAULT 1);
INSERT INTO content(title,category,body) VALUES('数码生活新发现','数码','课堂演示内容，点击了解详情。');
INSERT INTO content(title,category,body) VALUES('运动生活新发现','运动','课堂演示内容，点击了解详情。');
INSERT INTO content(title,category,body) VALUES('食品生活新发现','食品','课堂演示内容，点击了解详情。');

USE platform;
CREATE TABLE slots(id INT AUTO_INCREMENT PRIMARY KEY,site VARCHAR(40) UNIQUE,name VARCHAR(80),active INT DEFAULT 1);
INSERT INTO slots(site,name) VALUES('news','新闻推荐位'),('feed','信息流推荐位');
INSERT INTO ads(owner,title,category,product,landing,budget,approved) VALUES('merchant','无线耳机限时好价','数码','1','SHOP_URL/?product=1',10000,1);
INSERT INTO ads(owner,title,category,product,landing,budget,approved) VALUES('merchant','轻跑运动鞋','运动','2','SHOP_URL/?product=2',10000,1);
INSERT INTO ads(owner,title,category,product,landing,budget,approved) VALUES('merchant','每日坚果','食品','3','SHOP_URL/?product=3',10000,1);
