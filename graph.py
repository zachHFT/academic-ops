"""Co-authorship graph construction and influence scoring.

For each author in the domain:
  - citations_recent: sum of citations of their domain papers,
    recency-weighted (half-life config.RECENCY_HALF_LIFE years)
  - pagerank / degree: centrality in the co-authorship graph
  - community: co-authorship cluster (greedy modularity)
  - influence_score: weighted sum of percentile ranks (config.INFLUENCE_WEIGHTS)
"""

import datetime
import math
from collections import defaultdict
from itertools import combinations

import networkx as nx

import config
import storage


def _percentile_ranks(values):
    """dict {key: value} -> dict {key: percentile rank [0,1]}."""
    items = sorted(values.items(), key=lambda kv: kv[1])
    n = len(items)
    return {k: (i + 1) / n for i, (k, _) in enumerate(items)}


def build_and_score(conn):
    current_year = datetime.date.today().year

    works = {
        r["id"]: r
        for r in conn.execute("SELECT id, year, cited_by_count FROM works").fetchall()
    }
    authorships = conn.execute("SELECT work_id, author_id FROM authorships").fetchall()

    work_authors = defaultdict(list)
    for r in authorships:
        work_authors[r["work_id"]].append(r["author_id"])

    # --- Per-author production metrics ---
    n_works = defaultdict(int)
    citations = defaultdict(int)
    citations_recent = defaultdict(float)
    for wid, authors in work_authors.items():
        w = works.get(wid)
        if w is None:
            continue
        age = max(0, current_year - (w["year"] or current_year))
        decay = math.pow(0.5, age / config.RECENCY_HALF_LIFE)
        for a in authors:
            n_works[a] += 1
            citations[a] += w["cited_by_count"] or 0
            citations_recent[a] += (w["cited_by_count"] or 0) * decay

    # --- Co-authorship graph (edge weight = number of shared papers) ---
    G = nx.Graph()
    G.add_nodes_from(n_works)
    for wid, authors in work_authors.items():
        if len(authors) > 25:  # large consortia: co-authorship means little
            continue
        for a, b in combinations(sorted(set(authors)), 2):
            if G.has_edge(a, b):
                G[a][b]["weight"] += 1
            else:
                G.add_edge(a, b, weight=1)

    print(f"Graph: {G.number_of_nodes()} authors, {G.number_of_edges()} edges.")

    pagerank = nx.pagerank(G, weight="weight")
    degree = dict(G.degree())

    # Communities on the giant component (more stable)
    community = {}
    if G.number_of_edges() > 0:
        giant = G.subgraph(max(nx.connected_components(G), key=len))
        comms = nx.community.greedy_modularity_communities(giant, weight="weight")
        for i, members in enumerate(comms):
            for a in members:
                community[a] = i

    # h-index of enriched authors
    h_index = {
        r["id"]: r["h_index"] or 0
        for r in conn.execute(
            "SELECT id, h_index FROM authors WHERE enriched_at IS NOT NULL"
        ).fetchall()
    }

    # --- Composite score: weighted percentile ranks ---
    ranks = {
        "citations_recent": _percentile_ranks(citations_recent),
        "n_works_domain": _percentile_ranks(n_works),
        "pagerank": _percentile_ranks(pagerank),
        "h_index": _percentile_ranks(h_index) if h_index else {},
    }
    rows = []
    for a in n_works:
        score = sum(
            w * ranks[comp].get(a, 0.0) for comp, w in config.INFLUENCE_WEIGHTS.items()
        )
        rows.append(
            {
                "author_id": a,
                "n_works_domain": n_works[a],
                "citations_domain": citations[a],
                "citations_recent": round(citations_recent[a], 2),
                "degree": degree.get(a, 0),
                "pagerank": pagerank.get(a, 0.0),
                "community": community.get(a),
                "influence_score": round(score, 4),
            }
        )
    storage.save_metrics(conn, rows)
    conn.commit()
    print(f"Metrics computed for {len(rows)} authors.")

    top = conn.execute(
        """SELECT a.name, a.institution, m.influence_score, m.n_works_domain,
                  m.citations_domain, a.h_index
           FROM author_metrics m JOIN authors a ON a.id = m.author_id
           ORDER BY m.influence_score DESC LIMIT 15"""
    ).fetchall()
    print("\nTop 15 by influence:")
    for r in top:
        print(
            f"  {r['influence_score']:.3f}  {r['name']}  [{r['institution'] or '?'}]"
            f"  ({r['n_works_domain']} domain papers, {r['citations_domain']} cit., h={r['h_index']})"
        )


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--field", default=config.DEFAULT_FIELD,
                        choices=list(config.FIELDS), help="research field to score")
    args = parser.parse_args()
    print(f"Field: {config.FIELDS[args.field]['label']} ({args.field})")
    conn = storage.get_conn(args.field)
    build_and_score(conn)
