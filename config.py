"""academic-ops configuration — field definitions and scoring parameters.

Data source: the OpenAlex API (free, no key required). https://docs.openalex.org

Each entry in FIELDS is a self-contained research-field definition; every other
module takes a `--field` argument (default: DEFAULT_FIELD). Add your own field
by copying a block and swapping the OpenAlex ids (see README, "Changing the field").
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

# --- Field definitions ---
#
# journals: flagship venues — every paper since from_year with at least
#           journal_min_citations citations (0 = take everything).
# topics:   OpenAlex topic ids — papers with at least topic_min_citations,
#           catches influential work published outside the flagship venues.
FIELDS = {
    "quant-finance": {
        "label": "Quantitative Finance",
        "journals": {
            "S133335107": "Mathematical Finance",
            "S172526255": "Finance and Stochastics",
            "S182689569": "Quantitative Finance",
            "S75627377": "SIAM Journal on Financial Mathematics",
            "S126012839": "Applied Mathematical Finance",
            "S207154782": "Journal of Financial Econometrics",
        },
        "topics": {
            "T10067": "Stochastic processes and financial applications",
            "T11413": "Risk and Portfolio Optimization",
            "T10047": "Financial Markets and Investment Strategies",
            "T12276": "Risk Management in Financial Firms",
        },
        "from_year": 2015,
        "journal_min_citations": 0,
        "topic_min_citations": 50,
    },
    "machine-learning": {
        "label": "Machine Learning",
        # OpenAlex's conference coverage (NeurIPS/ICML/ICLR) is incomplete, so
        # citation floors + topic seeds do the heavy lifting for this field.
        "journals": {
            "S4306420609": "NeurIPS",
            "S4306419644": "ICML",
            "S4306419637": "ICLR",
            "S118988714": "Journal of Machine Learning Research",
            "S199944782": "IEEE TPAMI",
        },
        "topics": {
            "T10320": "Neural Networks and Applications",
            "T10036": "Advanced Neural Network Applications",
            "T10181": "Natural Language Processing Techniques",
            "T10462": "Reinforcement Learning in Robotics",
            "T11714": "Multimodal Machine Learning Applications",
            "T12072": "Machine Learning and Algorithms",
        },
        "from_year": 2018,
        "journal_min_citations": 25,
        "topic_min_citations": 200,
    },
}

DEFAULT_FIELD = "quant-finance"

_BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def db_path(field):
    if field not in FIELDS:
        raise SystemExit(f"Unknown field '{field}'. Available: {', '.join(FIELDS)}")
    return os.path.join(_BASE_DIR, f"academic_{field}.db")


# --- Author enrichment ---
# Only authors with at least this many papers in the field get enriched
# (h-index, institution...) — drastically reduces API calls.
AUTHOR_MIN_DOMAIN_WORKS = 2

# --- Influence score (weights, sum = 1) ---
# Each component is a percentile rank [0,1] among the field's authors.
INFLUENCE_WEIGHTS = {
    "citations_recent": 0.35,  # citations of field papers, recency-weighted
    "n_works_domain": 0.15,    # publication volume within the field
    "pagerank": 0.30,          # centrality in the co-authorship graph
    "h_index": 0.20,           # global reputation (may extend beyond the field)
}

# Half-life (years) of the citation recency weighting:
# a 2025 paper counts ~2x as much as a 2020 one.
RECENCY_HALF_LIFE = 5.0

# --- Network ---
REQUEST_TIMEOUT = 30
PER_PAGE = 200
SLEEP_BETWEEN_CALLS = 0.15  # seconds, stay polite with the API
