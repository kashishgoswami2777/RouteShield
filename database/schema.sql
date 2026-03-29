-- database/schema.sql

CREATE TABLE Weather_Data (
    id INTEGER PRIMARY KEY,
    location TEXT,
    temperature REAL,
    condition TEXT
);

CREATE TABLE News_Political_Events (
    id INTEGER PRIMARY KEY,
    title TEXT,
    description TEXT
);

CREATE TABLE Risk_Output (
    id INTEGER PRIMARY KEY,
    location TEXT,
    risk_score REAL
);