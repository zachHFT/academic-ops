"""SQLite storage for the academic graph (works, authors, co-authorships, metrics)."""

import sqlite3

import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS works (
    id TEXT PRIMARY KEY,            -- e.g. W2036291218
    title TEXT,
    year INTEGER,
    pub_date TEXT,
    venue_id TEXT,
    venue_name TEXT,
    doi TEXT,
    cited_by_count INTEGER,
    oa_url TEXT,                    -- open access link (pdf) when available
    topic_id TEXT,
    topic_name TEXT,
    abstract TEXT,                  -- reconstructed from the inverted index
    seed TEXT,                      -- 'journal' or 'topic' (fetch origin)
    fetched_at TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS authors (
    id TEXT PRIMARY KEY,            -- e.g. A5023888391
    name TEXT,
    orcid TEXT,
    h_index INTEGER,
    works_count_global INTEGER,
    cited_by_count_global INTEGER,
    institution TEXT,
    country TEXT,
    enriched_at TEXT                -- NULL until enriched via /authors
);

CREATE TABLE IF NOT EXISTS authorships (
    work_id TEXT,
    author_id TEXT,
    position INTEGER,               -- order in the author list
    PRIMARY KEY (work_id, author_id)
);

CREATE TABLE IF NOT EXISTS author_metrics (
    author_id TEXT PRIMARY KEY,
    n_works_domain INTEGER,
    citations_domain INTEGER,
    citations_recent REAL,          -- recency-weighted
    degree INTEGER,                 -- number of distinct co-authors
    pagerank REAL,
    community INTEGER,              -- co-authorship cluster
    influence_score REAL,           -- composite score [0,1]
    computed_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_authorships_author ON authorships(author_id);
CREATE INDEX IF NOT EXISTS idx_works_year ON works(year);
"""


def get_conn(field):
    conn = sqlite3.connect(config.db_path(field))
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def upsert_work(conn, w):
    conn.execute(
        """INSERT INTO works (id, title, year, pub_date, venue_id, venue_name, doi,
                              cited_by_count, oa_url, topic_id, topic_name, abstract, seed)
           VALUES (:id, :title, :year, :pub_date, :venue_id, :venue_name, :doi,
                   :cited_by_count, :oa_url, :topic_id, :topic_name, :abstract, :seed)
           ON CONFLICT(id) DO UPDATE SET
               cited_by_count = excluded.cited_by_count,
               oa_url = COALESCE(excluded.oa_url, works.oa_url)""",
        w,
    )


def upsert_author_stub(conn, author_id, name, orcid):
    """Insert the author if unknown (details come later from enrichment)."""
    conn.execute(
        """INSERT INTO authors (id, name, orcid) VALUES (?, ?, ?)
           ON CONFLICT(id) DO UPDATE SET name = excluded.name""",
        (author_id, name, orcid),
    )


def upsert_authorship(conn, work_id, author_id, position):
    conn.execute(
        "INSERT OR IGNORE INTO authorships (work_id, author_id, position) VALUES (?, ?, ?)",
        (work_id, author_id, position),
    )


def enrich_author(conn, a):
    conn.execute(
        """UPDATE authors SET h_index = :h_index,
               works_count_global = :works_count_global,
               cited_by_count_global = :cited_by_count_global,
               institution = :institution, country = :country,
               orcid = COALESCE(:orcid, orcid),
               enriched_at = datetime('now')
           WHERE id = :id""",
        a,
    )


def authors_to_enrich(conn, min_domain_works):
    """Authors not yet enriched with enough papers in the domain."""
    rows = conn.execute(
        """SELECT a.id, COUNT(s.work_id) AS n
           FROM authors a JOIN authorships s ON s.author_id = a.id
           WHERE a.enriched_at IS NULL
           GROUP BY a.id HAVING n >= ?""",
        (min_domain_works,),
    ).fetchall()
    return [r["id"] for r in rows]


def save_metrics(conn, rows):
    conn.executemany(
        """INSERT INTO author_metrics (author_id, n_works_domain, citations_domain,
               citations_recent, degree, pagerank, community, influence_score, computed_at)
           VALUES (:author_id, :n_works_domain, :citations_domain, :citations_recent,
                   :degree, :pagerank, :community, :influence_score, datetime('now'))
           ON CONFLICT(author_id) DO UPDATE SET
               n_works_domain = excluded.n_works_domain,
               citations_domain = excluded.citations_domain,
               citations_recent = excluded.citations_recent,
               degree = excluded.degree,
               pagerank = excluded.pagerank,
               community = excluded.community,
               influence_score = excluded.influence_score,
               computed_at = excluded.computed_at""",
        rows,
    )


def stats(conn):
    s = {}
    for table in ("works", "authors", "authorships", "author_metrics"):
        s[table] = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    s["authors_enriched"] = conn.execute(
        "SELECT COUNT(*) FROM authors WHERE enriched_at IS NOT NULL"
    ).fetchone()[0]
    return s
