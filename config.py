"""academic-ops configuration — mapping the world of quantitative finance research.

Domain v1: quantitative finance / mathematical finance.
Data source: the OpenAlex API (free, no key required). https://docs.openalex.org

Everything domain-specific lives here: swap JOURNALS and TOPICS to map
another field (see README, "Changing domain").
"""

import os

# --- Load .env if present (no dependency needed) ---
_env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
if os.path.exists(_env_path):
    with open(_env_path) as _f:
        for _line in _f:
            _line = _line.strip()
            if _line and not _line.startswith("#") and "=" in _line:
                _k, _v = _line.split("=", 1)
                os.environ.setdefault(_k.strip(), _v.strip())

# --- OpenAlex "polite pool" identity (optional but recommended: faster,
#     more reliable rate limits). Set OPENALEX_MAILTO in .env or your shell. ---
OPENALEX_MAILTO = os.environ.get("OPENALEX_MAILTO", "")
OPENALEX_BASE = "https://api.openalex.org"

# --- Domain definition ---

# Flagship journals of the field (primary graph seed).
# OpenAlex source id -> human-readable name
JOURNALS = {
    "S133335107": "Mathematical Finance",
    "S172526255": "Finance and Stochastics",
    "S182689569": "Quantitative Finance",
    "S75627377": "SIAM Journal on Financial Mathematics",
    "S126012839": "Applied Mathematical Finance",
    "S207154782": "Journal of Financial Econometrics",
}

# OpenAlex topics of the field (complementary seed: catches influential papers
# published outside the flagship journals — arXiv q-fin, probability journals...).
TOPICS = {
    "T10067": "Stochastic processes and financial applications",
    "T11413": "Risk and Portfolio Optimization",
    "T10047": "Financial Markets and Investment Strategies",
    "T12276": "Risk Management in Financial Firms",
}

# Citation floor for the topic seed (keeps noise out: outside the flagship
# journals we only take papers that are already established).
TOPIC_MIN_CITATIONS = 50

# Publication window.
FROM_YEAR = 2015

# --- Author enrichment ---
# Only authors with at least this many papers in the domain get enriched
# (h-index, institution...) — drastically reduces API calls.
AUTHOR_MIN_DOMAIN_WORKS = 2

# --- Influence score (weights, sum = 1) ---
# Each component is a percentile rank [0,1] among the domain's authors.
INFLUENCE_WEIGHTS = {
    "citations_recent": 0.35,  # citations of domain papers, recency-weighted
    "n_works_domain": 0.15,    # publication volume within the domain
    "pagerank": 0.30,          # centrality in the co-authorship graph
    "h_index": 0.20,           # global reputation (may extend beyond the domain)
}

# Half-life (years) of the citation recency weighting:
# a 2025 paper counts ~2x as much as a 2020 one.
RECENCY_HALF_LIFE = 5.0

# --- Storage ---
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "academic.db")

# --- Network ---
REQUEST_TIMEOUT = 30
PER_PAGE = 200
SLEEP_BETWEEN_CALLS = 0.15  # seconds, stay polite with the API
