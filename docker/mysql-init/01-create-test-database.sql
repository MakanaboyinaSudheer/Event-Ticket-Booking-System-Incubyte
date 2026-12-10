-- Creates the test database used by integration and API tests (document 4, section 4.4).
-- Runs once, when the MySQL data volume is first created.
CREATE DATABASE IF NOT EXISTS tickets_test
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_0900_ai_ci;

GRANT ALL PRIVILEGES ON tickets_test.* TO 'app'@'%';
FLUSH PRIVILEGES;
