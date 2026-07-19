# academic-ops

**Map the researchers who matter in your field — and reach out with something worth saying.**

Inspired by [career-ops](https://github.com/santifer/career-ops) (AI ops for job search), academic-ops applies the same idea to **academic careers**: instead of cold-emailing professors and hoping, you build a data-driven map of your research field — who's influential, who works with whom, what they publish — so every contact you make is targeted and informed.

No scraping, no API keys: everything comes from [OpenAlex](https://openalex.org), the open catalog of the world's research (works, authors, citations, institutions), for free.

![Co-authorship network](docs/network.png)

## Why

Academic recognition doesn't come from mass-mailing your CV to departments. It comes from **being known by the right people**: publishing, collaborating, and showing up in conversations with something relevant to say. That requires knowing:

1. **Who actually matters** in your (sub)field — not just the biggest names, but the central, active, connected people, and the communities they form.
2. **What they're working on right now** — and where the open problems are.

academic-ops v1 answers the first question. The roadmap (below) goes after the second.

## What it does

- **Ingests a whole research field** from OpenAlex: every paper published in the field's flagship journals since 2015, plus highly-cited papers from the field's topics published anywhere else (arXiv, neighboring journals).
- **Builds the co-authorship graph**: authors as nodes, shared papers as weighted edges, communities detected by modularity.
- **Scores influence** with a composite of percentile ranks: recency-weighted citations (35%), PageRank centrality in the co-authorship graph (30%), h-index (20%), publication volume in the field (15%). All weights configurable.
- **Serves a dashboard** (Streamlit): filterable ranking, interactive network graph colored by community, and per-researcher profiles with their papers, citation counts, and open-access PDF links.

Two field configurations ship out of the box — **quantitative finance** (Mathematical Finance, Finance and Stochastics, Quantitative Finance, SIAM J. Financial Mathematics…) and **machine learning** (NeurIPS, ICML, ICLR, JMLR, TPAMI + high-citation topic papers). The dashboard switches between ingested fields with a dropdown. Adding your own field is one config block — see below.

![Machine learning network](docs/network-ml.png)

## Quickstart

```bash
git clone https://github.com/zachHFT/academic-ops
cd academic-ops
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env        # optional: add your email for OpenAlex's polite pool

.venv/bin/python fetch.py   # ingest the default field (~10 min for ~6,000 papers)
.venv/bin/python graph.py   # build graph + influence scores, prints top 15
.venv/bin/streamlit run dashboard.py

# optional: ingest the second bundled field too
.venv/bin/python fetch.py --field machine-learning
.venv/bin/python graph.py --field machine-learning
```

No API key needed. The only (optional) configuration is your email in `.env`, which enrolls you in OpenAlex's [polite pool](https://docs.openalex.org/how-to-use-the-api/rate-limits-and-authentication) for faster rate limits.

## Architecture

| File | Role |
|---|---|
| `config.py` | Field definition (journals, topics), influence weights — the only file to edit |
| `storage.py` | SQLite: works, authors, authorships, metrics |
| `fetch.py` | OpenAlex ingestion: journal seed + topic seed + author enrichment |
| `graph.py` | NetworkX: PageRank, community detection, composite influence score |
| `dashboard.py` | Streamlit: ranking, network graph (pyvis), researcher profiles |

Everything is plain Python + SQLite: no framework, no external services, runs on a laptop or a $5 VPS. Re-running `fetch.py` is incremental (upserts), so a weekly cron keeps the map fresh.

## Adding a field

1. Find your field's flagship journals and topics:
   - `https://api.openalex.org/sources?filter=display_name.search:YOUR+JOURNAL`
   - `https://api.openalex.org/topics?filter=display_name.search:YOUR+TOPIC`
2. Copy a block in `FIELDS` in `config.py` and swap in the ids. For huge fields,
   raise `journal_min_citations` / `topic_min_citations` to keep the graph focused
   (that's what the machine-learning config does).
3. Run `fetch.py --field your-field` then `graph.py --field your-field`. Each field
   gets its own SQLite database; the dashboard picks up every ingested field
   automatically.

## Roadmap

- [x] **v1 — Field map**: co-authorship graph, influence ranking, dashboard
- [x] **v1.1 — Multi-field + dashboard redesign**: per-field databases, field switcher, stat tiles, colorblind-safe palette
- [ ] **v2 — Publication watch**: cron + notifications when your target researchers publish
- [ ] **v3 — Paper analysis**: LLM pass extracting each paper's limitations and open problems — the raw material for a relevant first contact
- [ ] **v4 — Hypothesis engine**: candidate approaches to those open problems, so you show up with ideas, not just compliments

## A note on the influence score

It's a heuristic, not a truth. Percentile ranks keep any single metric from dominating, and the recency half-life (5 years) favors currently-active researchers over emeritus giants. But no score substitutes for reading the papers: use the map to decide *where to look*, not *what to think*. Topic seeds also shape the ranking — the default config includes an empirical-finance topic that pulls asset-pricing stars up the list; drop it in `config.py` if you want a purer mathematical-finance map.

## License

MIT — see [LICENSE](LICENSE). Cite with [CITATION.cff](CITATION.cff) if this helped your research.

Data: [OpenAlex](https://openalex.org) (CC0). Please respect their [rate limits](https://docs.openalex.org/how-to-use-the-api/rate-limits-and-authentication) — the defaults in `config.py` do.
