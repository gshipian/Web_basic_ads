-- MySQL entrypoint creates the database and scoped user from environment.
-- Schema and seed data copied from ad-deploy/init.sql (only this site).
-- The Docker entrypoint may start mysql with a non-UTF-8 client locale.
SET NAMES utf8mb4;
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
