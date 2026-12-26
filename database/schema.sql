CREATE DATABASE IF NOT EXISTS village_management
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE village_management;

CREATE TABLE IF NOT EXISTS users (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  username VARCHAR(80) NOT NULL UNIQUE,
  password_hash VARCHAR(255) NOT NULL,
  role ENUM('admin', 'village_officer', 'resident') NOT NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS problems (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  title VARCHAR(180) NOT NULL,
  description TEXT NOT NULL,
  category ENUM(
    'water', 'roads', 'sanitation', 'health',
    'electricity', 'education', 'other'
  ) NOT NULL DEFAULT 'other',
  village VARCHAR(120) NOT NULL,
  urgency TINYINT UNSIGNED NOT NULL,
  public_impact TINYINT UNSIGNED NOT NULL,
  affected_residents INT UNSIGNED NOT NULL DEFAULT 0,
  created_by BIGINT UNSIGNED NOT NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT chk_problem_urgency CHECK (urgency BETWEEN 1 AND 5),
  CONSTRAINT chk_problem_impact CHECK (public_impact BETWEEN 1 AND 5),
  CONSTRAINT fk_problem_creator FOREIGN KEY (created_by)
    REFERENCES users(id)
);
