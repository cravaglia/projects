"""
Keyword-based retriever for the crawled NiCE Feedback Management knowledgebase.

Loads knowledge_base.json (produced by crawl.py) and scores articles against
a query using a simple TF-IDF-inspired word-overlap metric.  Returns the
top-N most relevant articles so their content can be injected into the model
context, giving the agent accurate, grounded answers.
"""

import json
import re
from pathlib import Path
from typing import Optional

KB_PATH = Path(__file__).parent / "knowledge_base.json"

_cached_articles: Optional[list[dict]] = None  # lazy-loaded cache


# ── Loading ───────────────────────────────────────────────────────────────────


def _load() -> list[dict]:
    """Load the knowledge base from disk (cached after first load)."""
    global _cached_articles  # pylint: disable=global-statement
    if _cached_articles is None:
        if not KB_PATH.exists():
            _cached_articles = []
        else:
            try:
                _cached_articles = json.loads(KB_PATH.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                _cached_articles = []
    return _cached_articles


def knowledge_base_loaded() -> bool:
    """Return True if the knowledge base has been crawled and is non-empty."""
    return bool(_load())


def article_count() -> int:
    """Return the number of articles in the knowledge base."""
    return len(_load())


# ── Scoring ───────────────────────────────────────────────────────────────────


def _tokenize(text: str) -> list[str]:
    """Lower-case word tokenizer; ignores punctuation."""
    return re.findall(r"[a-z]+", text.lower())


# Common English stop-words to ignore when scoring
_STOP_WORDS = {
    "a", "an", "the", "and", "or", "but", "in", "on", "at", "to", "for",
    "of", "with", "by", "from", "is", "it", "as", "be", "was", "are",
    "how", "what", "when", "where", "who", "which", "do", "does", "i",
    "can", "this", "that", "my", "me", "you", "we", "they",
}


def _score(query_tokens: set[str], article: dict) -> float:
    """
    Score an article against the query.

    Combines:
    - Title match: title words matching the query get a 3× boost.
    - Content match: fraction of query words found in the article content.
    """
    if not query_tokens:
        return 0.0

    title_tokens = set(_tokenize(article.get("title", "")))
    content_tokens = set(_tokenize(article.get("content", "")))

    title_hits = len(query_tokens & title_tokens)
    content_hits = len(query_tokens & content_tokens)

    # Weighted score: title matches count triple
    return (title_hits * 3 + content_hits) / len(query_tokens)


# ── Public API ────────────────────────────────────────────────────────────────


def find_relevant_articles(query: str, top_n: int = 4) -> list[dict]:
    """
    Return up to *top_n* articles most relevant to *query*.

    Each returned dict has keys: ``url``, ``title``, ``content``.
    Articles with a zero relevance score are excluded.
    If the knowledge base is empty, returns an empty list.
    """
    articles = _load()
    if not articles:
        return []

    query_tokens = set(_tokenize(query)) - _STOP_WORDS
    if not query_tokens:
        return []

    scored = sorted(articles, key=lambda a: _score(query_tokens, a), reverse=True)
    return [a for a in scored[:top_n] if _score(query_tokens, a) > 0]


def format_context_block(articles: list[dict]) -> str:
    """
    Format a list of retrieved articles into a context block for the model.

    The block is injected as an additional system message so the model can
    ground its answer in actual help-article content.
    """
    if not articles:
        return ""

    sections = []
    for art in articles:
        sections.append(
            f"## {art['title']}\n"
            f"URL: {art['url']}\n\n"
            f"{art['content']}"
        )

    return (
        "The following NiCE Feedback Management help articles are relevant to "
        "the user's question. Base your answer on this content.\n\n"
        + "\n\n---\n\n".join(sections)
    )
