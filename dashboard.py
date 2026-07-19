"""Streamlit dashboard: influential researcher ranking + interactive network graph.

Run: streamlit run dashboard.py
"""

import sqlite3
import tempfile

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components
from pyvis.network import Network

import config

st.set_page_config(page_title="academic-ops", layout="wide")
st.title("academic-ops — research field map")


@st.cache_data(ttl=600)
def load_authors():
    conn = sqlite3.connect(config.DB_PATH)
    df = pd.read_sql_query(
        """SELECT a.id, a.name, a.institution, a.country, a.h_index, a.orcid,
                  m.influence_score, m.n_works_domain, m.citations_domain,
                  m.citations_recent, m.degree, m.pagerank, m.community
           FROM author_metrics m JOIN authors a ON a.id = m.author_id
           ORDER BY m.influence_score DESC""",
        conn,
    )
    conn.close()
    return df


@st.cache_data(ttl=600)
def load_edges(author_ids):
    """Co-authorship edges among the given authors (weight = shared papers)."""
    conn = sqlite3.connect(config.DB_PATH)
    placeholders = ",".join("?" * len(author_ids))
    df = pd.read_sql_query(
        f"""SELECT s1.author_id AS a, s2.author_id AS b, COUNT(*) AS w
            FROM authorships s1 JOIN authorships s2
                 ON s1.work_id = s2.work_id AND s1.author_id < s2.author_id
            WHERE s1.author_id IN ({placeholders})
              AND s2.author_id IN ({placeholders})
            GROUP BY s1.author_id, s2.author_id""",
        conn,
        params=list(author_ids) * 2,
    )
    conn.close()
    return df


@st.cache_data(ttl=600)
def load_author_works(author_id):
    conn = sqlite3.connect(config.DB_PATH)
    df = pd.read_sql_query(
        """SELECT w.year, w.title, w.venue_name, w.cited_by_count, w.doi, w.oa_url
           FROM works w JOIN authorships s ON s.work_id = w.id
           WHERE s.author_id = ?
           ORDER BY w.cited_by_count DESC""",
        conn,
        params=(author_id,),
    )
    conn.close()
    return df


df = load_authors()
if df.empty:
    st.warning("Empty database — run `fetch.py` then `graph.py` first.")
    st.stop()

# --- Filters ---
with st.sidebar:
    st.header("Filters")
    search = st.text_input("Search name / institution")
    countries = sorted(df["country"].dropna().unique())
    sel_countries = st.multiselect("Country", countries)
    min_works = st.slider("Min. domain papers", 1, 30, 3)
    top_n_graph = st.slider("Graph size (top N)", 20, 300, 100, step=20)

f = df[df["n_works_domain"] >= min_works]
if search:
    mask = f["name"].str.contains(search, case=False, na=False) | f[
        "institution"
    ].str.contains(search, case=False, na=False)
    f = f[mask]
if sel_countries:
    f = f[f["country"].isin(sel_countries)]

tab_table, tab_graph, tab_author = st.tabs(
    ["Ranking", "Network graph", "Researcher profile"]
)

with tab_table:
    st.caption(f"{len(f)} researchers (of {len(df)} scored)")
    st.dataframe(
        f[
            [
                "name", "institution", "country", "influence_score",
                "n_works_domain", "citations_domain", "h_index", "degree", "community",
            ]
        ].rename(
            columns={
                "name": "Name", "institution": "Institution", "country": "Country",
                "influence_score": "Influence", "n_works_domain": "Domain papers",
                "citations_domain": "Domain citations", "h_index": "h-index",
                "degree": "Co-authors", "community": "Community",
            }
        ),
        use_container_width=True,
        height=600,
        hide_index=True,
    )

with tab_graph:
    top = f.head(top_n_graph)
    ids = list(top["id"])
    edges = load_edges(tuple(ids)) if ids else pd.DataFrame()
    st.caption(
        f"Top {len(top)} by influence — node size = influence, "
        f"color = co-authorship community, edge width = shared papers"
    )
    net = Network(height="700px", width="100%", bgcolor="#111", font_color="#eee")
    palette = [
        "#e6194b", "#3cb44b", "#ffe119", "#4363d8", "#f58231", "#911eb4",
        "#42d4f4", "#f032e6", "#bfef45", "#fabed4", "#469990", "#dcbeff",
    ]
    by_id = top.set_index("id")
    for aid, r in by_id.iterrows():
        comm = r["community"]
        color = palette[int(comm) % len(palette)] if pd.notna(comm) else "#888"
        net.add_node(
            aid,
            label=r["name"],
            size=8 + 40 * float(r["influence_score"]) ** 2,
            color=color,
            title=(
                f"{r['name']} — {r['institution'] or '?'}\n"
                f"influence {r['influence_score']:.3f} | "
                f"{int(r['n_works_domain'])} papers | h={r['h_index']}"
            ),
        )
    for _, e in edges.iterrows():
        net.add_edge(e["a"], e["b"], value=int(e["w"]))
    net.repulsion(node_distance=160, spring_length=180)
    with tempfile.NamedTemporaryFile("r+", suffix=".html", delete=False) as tmp:
        net.save_graph(tmp.name)
        tmp.seek(0)
        components.html(tmp.read(), height=720)

with tab_author:
    names = f["name"] + " — " + f["institution"].fillna("?")
    choice = st.selectbox("Researcher", options=f.index, format_func=lambda i: names[i])
    if choice is not None:
        r = f.loc[choice]
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Influence", f"{r['influence_score']:.3f}")
        c2.metric("Domain papers", int(r["n_works_domain"]))
        c3.metric("Domain citations", int(r["citations_domain"]))
        c4.metric("h-index", int(r["h_index"]) if pd.notna(r["h_index"]) else "?")
        if r["orcid"]:
            st.markdown(f"[ORCID]({r['orcid']}) — https://openalex.org/{r['id']}")
        works = load_author_works(r["id"])
        st.subheader(f"Domain publications ({len(works)})")
        st.dataframe(
            works.rename(
                columns={
                    "year": "Year", "title": "Title", "venue_name": "Venue",
                    "cited_by_count": "Citations", "doi": "DOI", "oa_url": "PDF",
                }
            ),
            use_container_width=True,
            hide_index=True,
        )
