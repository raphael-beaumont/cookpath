PRAGMA foreign_keys = ON;
CREATE TABLE recipe (
 id TEXT PRIMARY KEY, name TEXT NOT NULL, duration TEXT, liquid TEXT,
 target_ml INTEGER NOT NULL CHECK(target_ml > 0)
);
CREATE TABLE ingredients (
 recipe_id TEXT REFERENCES recipe(id), position INTEGER, title TEXT NOT NULL,
 qty REAL NOT NULL CHECK(qty>0), unit TEXT, PRIMARY KEY(recipe_id,position)
);
CREATE TABLE steps (
 recipe_id TEXT REFERENCES recipe(id), position INTEGER, title TEXT NOT NULL,
 body TEXT NOT NULL, PRIMARY KEY(recipe_id,position)
);
CREATE TABLE notes (
 recipe_id TEXT REFERENCES recipe(id), position INTEGER, title TEXT NOT NULL,
 keywords TEXT, body TEXT NOT NULL, PRIMARY KEY(recipe_id,position)
);
CREATE VIRTUAL TABLE search USING fts5(recipe_id UNINDEXED, position UNINDEXED, title, keywords, body, tokenize='porter unicode61');
CREATE TABLE import_event(
  source TEXT NOT NULL, row_ref TEXT NOT NULL, status TEXT NOT NULL,
  before_value TEXT NOT NULL, after_value TEXT NOT NULL
);
CREATE TABLE manifest(source TEXT PRIMARY KEY, sha256 TEXT NOT NULL);
CREATE UNIQUE INDEX unique_ingredient ON ingredients(recipe_id, title COLLATE NOCASE);
CREATE UNIQUE INDEX unique_topic ON notes(recipe_id, title COLLATE NOCASE);
