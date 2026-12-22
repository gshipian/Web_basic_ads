-- MySQL entrypoint creates the database and scoped user from environment.
-- Schema and seed data copied from ad-deploy/init.sql (only this site).
-- The Docker entrypoint may start mysql with a non-UTF-8 client locale.
SET NAMES utf8mb4;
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

USE platform;
CREATE TABLE slots(id INT AUTO_INCREMENT PRIMARY KEY,site VARCHAR(40) UNIQUE,name VARCHAR(80),active INT DEFAULT 1);
INSERT INTO slots(site,name) VALUES('news','新闻推荐位'),('feed','信息流推荐位');
INSERT INTO ads(owner,title,category,product,landing,budget,approved) VALUES('merchant','无线耳机限时好价','数码','1','SHOP_URL/?product=1',10000,1);
INSERT INTO ads(owner,title,category,product,landing,budget,approved) VALUES('merchant','轻跑运动鞋','运动','2','SHOP_URL/?product=2',10000,1);
INSERT INTO ads(owner,title,category,product,landing,budget,approved) VALUES('merchant','每日坚果','食品','3','SHOP_URL/?product=3',10000,1);
