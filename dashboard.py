"""Streamlit dashboard: field overview, influence ranking, network map, profiles.

Run: streamlit run dashboard.py
"""

import os
import sqlite3
import tempfile

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import streamlit.components.v1 as components
from pyvis.network import Network

import config

# --- Design tokens (dark mode, validated palette) ---
SURFACE = "#1a1a19"
PAGE = "#0d0d0d"
INK = "#ffffff"
INK_2 = "#c3c2b7"
MUTED = "#898781"
GRID = "#2c2c2a"
BORDER = "rgba(255,255,255,0.10)"
# Categorical slots (dark surface) — fixed order, never cycled.
SERIES = ["#3987e5", "#008300", "#d55181", "#c98500",
          "#199e70", "#d95926", "#9085e9", "#e66767"]
OTHER = "#52514e"  # everything past 8 communities folds into "Other"

st.set_page_config(page_title="academic-ops", layout="wide")

st.markdown(
    f"""<style>
    .stat-row {{ display:flex; gap:12px; margin: 4px 0 12px 0; flex-wrap:wrap; }}
    .stat-tile {{
        flex:1; min-width:150px; background:{SURFACE};
        border:1px solid {BORDER}; border-radius:10px; padding:14px 18px;
    }}
    .stat-tile .label {{ color:{MUTED}; font-size:0.78rem; letter-spacing:.02em;
                         text-transform:uppercase; margin-bottom:2px; }}
    .stat-tile .value {{ color:{INK}; font-size:1.7rem; font-weight:650; line-height:1.1; }}
    .stat-tile .sub {{ color:{INK_2}; font-size:0.78rem; margin-top:2px; }}
    </style>""",
    unsafe_allow_html=True,
)


def available_fields():
    return [f for f in config.FIELDS if os.path.exists(config.db_path(f))]


@st.cache_data(ttl=600)
def load_authors(field):
    conn = sqlite3.connect(config.db_path(field))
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
def load_overview(field):
    conn = sqlite3.connect(config.db_path(field))
    per_year = pd.read_sql_query(
        "SELECT year, COUNT(*) AS n FROM works WHERE year IS NOT NULL GROUP BY year ORDER BY year",
        conn,
    )
    venues = pd.read_sql_query(
        """SELECT venue_name, COUNT(*) AS n FROM works
           WHERE venue_name IS NOT NULL GROUP BY venue_name ORDER BY n DESC LIMIT 10""",
        conn,
    )
    counts = {
        "works": conn.execute("SELECT COUNT(*) FROM works").fetchone()[0],
        "authors": conn.execute("SELECT COUNT(*) FROM authors").fetchone()[0],
        "links": conn.execute(
            """SELECT COUNT(*) FROM (
                 SELECT 1 FROM authorships s1 JOIN authorships s2
                 ON s1.work_id = s2.work_id AND s1.author_id < s2.author_id
                 GROUP BY s1.author_id, s2.author_id)"""
        ).fetchone()[0],
        "communities": conn.execute(
            "SELECT COUNT(DISTINCT community) FROM author_metrics WHERE community IS NOT NULL"
        ).fetchone()[0],
    }
    conn.close()
    return per_year, venues, counts


@st.cache_data(ttl=600)
def load_edges(field, author_ids):
    conn = sqlite3.connect(config.db_path(field))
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
def load_author_works(field, author_id):
    conn = sqlite3.connect(config.db_path(field))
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


def bar_chart(df, x, y, title, height=260, horizontal=False):
    """Single-series bar chart: one hue, thin marks, recessive chrome."""
    fig = go.Figure(
        go.Bar(
            x=df[y] if horizontal else df[x],
            y=df[x] if horizontal else df[y],
            orientation="h" if horizontal else "v",
            marker=dict(color=SERIES[0], cornerradius=4),
            hovertemplate="%{x}: %{y}<extra></extra>" if not horizontal
            else "%{y}: %{x}<extra></extra>",
        )
    )
    fig.update_layout(
        title=dict(text=title, font=dict(size=13, color=INK_2)),
        height=height,
        margin=dict(l=8, r=8, t=36, b=8),
        paper_bgcolor=SURFACE,
        plot_bgcolor=SURFACE,
        font=dict(color=MUTED, size=11),
        bargap=0.35,
        xaxis=dict(showgrid=False, zeroline=False, color=MUTED),
        yaxis=dict(gridcolor=GRID, zeroline=False, color=MUTED, automargin=True),
    )
    if horizontal:
        fig.update_yaxes(autorange="reversed", showgrid=False)
        fig.update_xaxes(gridcolor=GRID)
    return fig


# --- Sidebar ---
fields = available_fields()
if not fields:
    st.warning("No field database found — run `fetch.py` then `graph.py` first.")
    st.stop()

with st.sidebar:
    st.markdown("## academic-ops")
    field = st.selectbox(
        "Research field", fields,
        format_func=lambda f: config.FIELDS[f]["label"],
    )
    st.divider()
    st.header("Filters")
    search = st.text_input("Search name / institution")
    df_all = load_authors(field)
    countries = sorted(df_all["country"].dropna().unique())
    sel_countries = st.multiselect("Country", countries)
    min_works = st.slider("Min. field papers", 1, 30, 3)
    top_n_graph = st.slider("Network size (top N)", 20, 300, 100, step=20)

df = df_all
if df.empty:
    st.warning("Empty database — run `fetch.py` then `graph.py` first.")
    st.stop()

f = df[df["n_works_domain"] >= min_works]
if search:
    mask = f["name"].str.contains(search, case=False, na=False) | f[
        "institution"
    ].str.contains(search, case=False, na=False)
    f = f[mask]
if sel_countries:
    f = f[f["country"].isin(sel_countries)]

label = config.FIELDS[field]["label"]
st.title(f"{label} — field map")

per_year, venues, counts = load_overview(field)
st.markdown(
    f"""<div class="stat-row">
    <div class="stat-tile"><div class="label">Papers</div>
      <div class="value">{counts['works']:,}</div>
      <div class="sub">since {config.FIELDS[field]['from_year']}</div></div>
    <div class="stat-tile"><div class="label">Researchers</div>
      <div class="value">{counts['authors']:,}</div>
      <div class="sub">{len(df):,} scored</div></div>
    <div class="stat-tile"><div class="label">Co-authorship links</div>
      <div class="value">{counts['links']:,}</div>
      <div class="sub">shared-paper pairs</div></div>
    <div class="stat-tile"><div class="label">Communities</div>
      <div class="value">{counts['communities']:,}</div>
      <div class="sub">modularity clusters</div></div>
    </div>""",
    unsafe_allow_html=True,
)

tab_rank, tab_net, tab_profile, tab_pulse = st.tabs(
    ["Ranking", "Network map", "Researcher profile", "Field pulse"]
)

with tab_rank:
    st.caption(f"{len(f):,} researchers match the filters")
    st.dataframe(
        f[
            [
                "name", "institution", "country", "influence_score",
                "n_works_domain", "citations_domain", "h_index", "degree",
            ]
        ],
        column_config={
            "name": "Name",
            "institution": "Institution",
            "country": st.column_config.TextColumn("Country", width="small"),
            "influence_score": st.column_config.ProgressColumn(
                "Influence", min_value=0.0, max_value=1.0, format="%.3f"
            ),
            "n_works_domain": st.column_config.NumberColumn("Field papers"),
            "citations_domain": st.column_config.NumberColumn("Field citations"),
            "h_index": st.column_config.NumberColumn("h-index"),
            "degree": st.column_config.NumberColumn("Co-authors"),
        },
        use_container_width=True,
        height=560,
        hide_index=True,
    )

with tab_net:
    top = f.head(top_n_graph)
    ids = list(top["id"])
    edges = load_edges(field, tuple(ids)) if ids else pd.DataFrame()
    # The 8 largest communities in view get a fixed palette slot; the rest are "Other".
    comm_sizes = top["community"].value_counts()
    slot = {c: i for i, c in enumerate(comm_sizes.index[:8])}
    st.caption(
        f"Top {len(top)} by influence — node size = influence, color = "
        f"co-authorship community (8 largest; gray = other), edge width = shared papers"
    )
    net = Network(height="680px", width="100%", bgcolor=SURFACE, font_color=INK_2)
    by_id = top.set_index("id")
    for aid, r in by_id.iterrows():
        c = r["community"]
        color = SERIES[slot[c]] if pd.notna(c) and c in slot else OTHER
        net.add_node(
            aid,
            label=r["name"],
            size=8 + 40 * float(r["influence_score"]) ** 2,
            color=color,
            borderWidth=0,
            title=(
                f"{r['name']} — {r['institution'] or '?'}\n"
                f"influence {r['influence_score']:.3f} | "
                f"{int(r['n_works_domain'])} papers | h={r['h_index']}"
            ),
        )
    for _, e in edges.iterrows():
        net.add_edge(e["a"], e["b"], value=int(e["w"]), color=GRID)
    net.repulsion(node_distance=160, spring_length=180)
    with tempfile.NamedTemporaryFile("r+", suffix=".html", delete=False) as tmp:
        net.save_graph(tmp.name)
        tmp.seek(0)
        components.html(tmp.read(), height=700)

with tab_profile:
    names = f["name"] + " — " + f["institution"].fillna("?")
    choice = st.selectbox("Researcher", options=f.index, format_func=lambda i: names[i])
    if choice is not None:
        r = f.loc[choice]
        st.markdown(
            f"""<div class="stat-row">
            <div class="stat-tile"><div class="label">Influence</div>
              <div class="value">{r['influence_score']:.3f}</div></div>
            <div class="stat-tile"><div class="label">Field papers</div>
              <div class="value">{int(r['n_works_domain'])}</div></div>
            <div class="stat-tile"><div class="label">Field citations</div>
              <div class="value">{int(r['citations_domain']):,}</div></div>
            <div class="stat-tile"><div class="label">h-index</div>
              <div class="value">{int(r['h_index']) if pd.notna(r['h_index']) else '—'}</div></div>
            </div>""",
            unsafe_allow_html=True,
        )
        links = [f"[OpenAlex](https://openalex.org/{r['id']})"]
        if r["orcid"]:
            links.append(f"[ORCID]({r['orcid']})")
        st.markdown(" · ".join(links))
        works = load_author_works(field, r["id"])
        st.subheader(f"Field publications ({len(works)})")
        st.dataframe(
            works,
            column_config={
                "year": st.column_config.NumberColumn("Year", format="%d", width="small"),
                "title": "Title",
                "venue_name": "Venue",
                "cited_by_count": st.column_config.NumberColumn("Citations"),
                "doi": st.column_config.LinkColumn("DOI", display_text="doi"),
                "oa_url": st.column_config.LinkColumn("PDF", display_text="pdf"),
            },
            use_container_width=True,
            hide_index=True,
        )

with tab_pulse:
    c1, c2 = st.columns(2)
    with c1:
        st.plotly_chart(
            bar_chart(per_year, "year", "n", "Papers per year"),
            use_container_width=True,
        )
    with c2:
        venues_short = venues.copy()
        venues_short["venue_name"] = venues_short["venue_name"].str.slice(0, 42)
        st.plotly_chart(
            bar_chart(venues_short, "venue_name", "n", "Top venues", height=260,
                      horizontal=True),
            use_container_width=True,
        )
    st.caption(
        "Ingestion: flagship venues + highly-cited topic papers "
        "(see config.py for this field's definition). Note: with citation floors, "
        "recent years look thinner simply because new papers haven't had time "
        "to accumulate citations yet."
    )
