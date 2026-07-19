"""OpenAlex data ingestion: domain works + author enrichment.

Two seeds:
  - flagship journals (config.JOURNALS): every paper since FROM_YEAR
  - domain topics (config.TOPICS): papers with >= TOPIC_MIN_CITATIONS citations
    (catches influential papers published elsewhere: arXiv, probability journals...)

Usage:
  python fetch.py                            # default field, all steps
  python fetch.py --field machine-learning   # another field
  python fetch.py authors                    # a single step
"""

import time

import requests

import config
import storage


def _get(url, params):
    params = dict(params)
    if config.OPENALEX_MAILTO:
        params["mailto"] = config.OPENALEX_MAILTO
    for attempt in range(3):
        try:
            r = requests.get(url, params=params, timeout=config.REQUEST_TIMEOUT)
            if r.status_code == 429:  # rate limited: back off and retry
                time.sleep(5 * (attempt + 1))
                continue
            r.raise_for_status()
            return r.json()
        except requests.RequestException as e:
            if attempt == 2:
                raise
            print(f"  ! network error ({e}), retrying...")
            time.sleep(3)
    raise RuntimeError("unreachable")


def _reconstruct_abstract(inv_index):
    """OpenAlex ships abstracts as an inverted index {word: [positions]}."""
    if not inv_index:
        return None
    positions = []
    for word, idxs in inv_index.items():
        for i in idxs:
            positions.append((i, word))
    positions.sort()
    return " ".join(w for _, w in positions)


WORK_FIELDS = (
    "id,title,publication_year,publication_date,primary_location,doi,"
    "cited_by_count,open_access,primary_topic,authorships,abstract_inverted_index"
)


def _iter_works(filter_str):
    """Iterate over every work matching the filter (cursor pagination)."""
    cursor = "*"
    while cursor:
        data = _get(
            f"{config.OPENALEX_BASE}/works",
            {
                "filter": filter_str,
                "per-page": config.PER_PAGE,
                "cursor": cursor,
                "select": WORK_FIELDS,
            },
        )
        for w in data["results"]:
            yield w
        cursor = data["meta"].get("next_cursor")
        time.sleep(config.SLEEP_BETWEEN_CALLS)


def _store_work(conn, w, seed):
    loc = w.get("primary_location") or {}
    src = loc.get("source") or {}
    topic = w.get("primary_topic") or {}
    oa = w.get("open_access") or {}
    work_id = w["id"].rsplit("/", 1)[-1]
    storage.upsert_work(
        conn,
        {
            "id": work_id,
            "title": w.get("title"),
            "year": w.get("publication_year"),
            "pub_date": w.get("publication_date"),
            "venue_id": (src.get("id") or "").rsplit("/", 1)[-1] or None,
            "venue_name": src.get("display_name"),
            "doi": w.get("doi"),
            "cited_by_count": w.get("cited_by_count", 0),
            "oa_url": oa.get("oa_url"),
            "topic_id": (topic.get("id") or "").rsplit("/", 1)[-1] or None,
            "topic_name": topic.get("display_name"),
            "abstract": _reconstruct_abstract(w.get("abstract_inverted_index")),
            "seed": seed,
        },
    )
    for pos, auth in enumerate(w.get("authorships") or []):
        a = auth.get("author") or {}
        if not a.get("id"):
            continue
        author_id = a["id"].rsplit("/", 1)[-1]
        storage.upsert_author_stub(conn, author_id, a.get("display_name"), a.get("orcid"))
        storage.upsert_authorship(conn, work_id, author_id, pos)


def fetch_journal_works(conn, field_cfg):
    journal_filter = "|".join(field_cfg["journals"])
    filter_str = (
        f"primary_location.source.id:{journal_filter},"
        f"from_publication_date:{field_cfg['from_year']}-01-01"
    )
    min_cit = field_cfg.get("journal_min_citations", 0)
    if min_cit > 0:
        filter_str += f",cited_by_count:>{min_cit - 1}"
    n = 0
    for w in _iter_works(filter_str):
        _store_work(conn, w, seed="journal")
        n += 1
        if n % 500 == 0:
            conn.commit()
            print(f"  {n} works (journals)...")
    conn.commit()
    print(f"Journal seed: {n} works.")


def fetch_topic_works(conn, field_cfg):
    topic_filter = "|".join(field_cfg["topics"])
    filter_str = (
        f"primary_topic.id:{topic_filter},"
        f"from_publication_date:{field_cfg['from_year']}-01-01,"
        f"cited_by_count:>{field_cfg['topic_min_citations'] - 1}"
    )
    n = 0
    for w in _iter_works(filter_str):
        _store_work(conn, w, seed="topic")
        n += 1
        if n % 500 == 0:
            conn.commit()
            print(f"  {n} works (topics)...")
    conn.commit()
    print(f"Topic seed: {n} works.")


def enrich_authors(conn):
    """Fetch h-index, institution, etc. for the domain's active authors."""
    ids = storage.authors_to_enrich(conn, config.AUTHOR_MIN_DOMAIN_WORKS)
    print(f"{len(ids)} authors to enrich.")
    for i in range(0, len(ids), 50):
        batch = ids[i : i + 50]
        data = _get(
            f"{config.OPENALEX_BASE}/authors",
            {"filter": "ids.openalex:" + "|".join(batch), "per-page": 50},
        )
        for a in data["results"]:
            inst = (a.get("last_known_institutions") or [{}])
            inst = inst[0] if inst else {}
            storage.enrich_author(
                conn,
                {
                    "id": a["id"].rsplit("/", 1)[-1],
                    "h_index": (a.get("summary_stats") or {}).get("h_index"),
                    "works_count_global": a.get("works_count"),
                    "cited_by_count_global": a.get("cited_by_count"),
                    "institution": inst.get("display_name"),
                    "country": inst.get("country_code"),
                    "orcid": a.get("orcid"),
                },
            )
        conn.commit()
        if (i // 50) % 10 == 0:
            print(f"  {min(i + 50, len(ids))}/{len(ids)} authors enriched...")
        time.sleep(config.SLEEP_BETWEEN_CALLS)
    print("Enrichment done.")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("steps", nargs="*", default=["journals", "topics", "authors"],
                        help="subset of: journals topics authors (default: all)")
    parser.add_argument("--field", default=config.DEFAULT_FIELD,
                        choices=list(config.FIELDS), help="research field to ingest")
    args = parser.parse_args()
    steps = args.steps or ["journals", "topics", "authors"]
    field_cfg = config.FIELDS[args.field]
    print(f"Field: {field_cfg['label']} ({args.field})")

    conn = storage.get_conn(args.field)
    if "journals" in steps:
        fetch_journal_works(conn, field_cfg)
    if "topics" in steps:
        fetch_topic_works(conn, field_cfg)
    if "authors" in steps:
        enrich_authors(conn)
    print("Stats:", dict(storage.stats(conn)))
