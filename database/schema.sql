CREATE DATABASE IF NOT EXISTS research_paper_system;

USE research_paper_system;

CREATE TABLE IF NOT EXISTS papers (
    id INT AUTO_INCREMENT PRIMARY KEY,
    source VARCHAR(50) DEFAULT 'arXiv',
    external_id VARCHAR(100) NULL,
    title TEXT NOT NULL,
    authors TEXT,
    abstract TEXT,
    publication_year INT,
    venue VARCHAR(255),
    doi VARCHAR(255),
    url TEXT,
    keywords TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uq_source_external_id (source, external_id)
);

CREATE TABLE IF NOT EXISTS search_history (
    id INT AUTO_INCREMENT PRIMARY KEY,
    query VARCHAR(500) NOT NULL,
    searched_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
