"""
Crawler for the NiCE Feedback Management online help knowledgebase.

Starting from the Feedback Management overview page, crawls all linked pages
up to depth 2, staying strictly within the /content/feedback/ path so that
articles about other NICE products are never included.

Output is saved to knowledge_base.json in the same directory.

Usage:
    python crawl.py
    python crawl.py --start-url https://help.nice-incontact.com/content/feedback/feedbackmanagement.htm
    python crawl.py --output /path/to/knowledge_base.json
    python crawl.py --delay 1.0   # seconds between HTTP requests
"""

import argparse
import json
import logging
import time
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

# ── Defaults ──────────────────────────────────────────────────────────────────

START_URL = (
    "https://help.nice-incontact.com/content/feedback/feedbackmanagement.htm"
)
ALLOWED_HOST = "help.nice-incontact.com"
CONTENT_PATH_PREFIX = "/content/feedback/"
DEFAULT_OUTPUT = Path(__file__).parent / "knowledge_base.json"
DEFAULT_DELAY = 0.5  # seconds between requests (be polite)
MAX_CONTENT_CHARS = 8000  # ~2 000 tokens at 4 chars/token; keeps per-article budget
                          # small enough to fit top-4 articles within context limits

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logger = logging.getLogger(__name__)


# ── URL helpers ───────────────────────────────────────────────────────────────


def is_feedback_url(url: str) -> bool:
    """Return True if the URL is a Feedback Management help article."""
    parsed = urlparse(url)
    return (
        parsed.netloc == ALLOWED_HOST
        and parsed.path.startswith(CONTENT_PATH_PREFIX)
        and parsed.path.lower().endswith(".htm")
    )


def normalize_url(url: str) -> str:
    """Strip fragment and trailing whitespace; return canonical form."""
    parsed = urlparse(url)
    return parsed._replace(fragment="").geturl().rstrip()


# ── Page fetching ─────────────────────────────────────────────────────────────


def fetch_page(
    session: requests.Session, url: str
) -> tuple[str | None, str | None, list[str]]:
    """
    Fetch *url* and return ``(title, content_text, child_feedback_urls)``.
    Returns ``(None, None, [])`` if the request fails or returns non-HTML.
    """
    try:
        resp = session.get(url, timeout=20)
        resp.raise_for_status()
    except requests.RequestException as exc:
        logger.warning("Failed to fetch %s: %s", url, exc)
        return None, None, []

    content_type = resp.headers.get("Content-Type", "")
    if "html" not in content_type:
        logger.debug("Skipping non-HTML response at %s (%s)", url, content_type)
        return None, None, []

    soup = BeautifulSoup(resp.text, "html.parser")

    # ── Title ──────────────────────────────────────────────────────────
    title_tag = soup.find("h1") or soup.find("title")
    title = title_tag.get_text(separator=" ", strip=True) if title_tag else url

    # ── Main content — try common containers before falling back to <body> ──
    content_el = (
        soup.find("div", class_="body")
        or soup.find("main")
        or soup.find("article")
        or soup.find("div", id="content")
        or soup.body
    )
    content_text = (
        content_el.get_text(separator="\n", strip=True) if content_el else ""
    )
    # Collapse excessive blank lines
    lines = [ln for ln in content_text.splitlines() if ln.strip()]
    content_text = "\n".join(lines)[:MAX_CONTENT_CHARS]

    # ── Collect child links within Feedback Management ─────────────────
    child_urls: list[str] = []
    for tag in soup.find_all("a", href=True):
        href = tag["href"].strip()
        if not href or href.startswith("#"):
            continue
        absolute = normalize_url(urljoin(url, href))
        if is_feedback_url(absolute):
            child_urls.append(absolute)

    return title, content_text, child_urls


# ── Crawler ───────────────────────────────────────────────────────────────────


def crawl(start_url: str = START_URL, delay: float = DEFAULT_DELAY) -> list[dict]:
    """
    Crawl the Feedback Management knowledgebase to depth 2.

    Only pages whose URL path starts with ``/content/feedback/`` are followed,
    which prevents drifting into other NICE product areas.

    Returns a list of article dicts::

        [{"url": "...", "title": "...", "content": "..."}, ...]
    """
    session = requests.Session()
    session.headers.update(
        {"User-Agent": "NiCE-FM-HelpAgent-Crawler/1.0 (knowledgebase builder)"}
    )

    visited: set[str] = set()
    articles: list[dict] = []

    def _visit(url: str) -> list[str]:
        """Fetch a page, record it, and return child URLs."""
        if url in visited:
            return []
        visited.add(url)
        logger.info("Fetching: %s", url)
        title, content, children = fetch_page(session, url)
        if content is not None:
            articles.append({"url": url, "title": title, "content": content})
        return children

    # Depth 0 — start page
    depth1_links = _visit(start_url)

    # Depth 1 — pages linked from the start page
    depth2_links: list[str] = []
    for url in dict.fromkeys(depth1_links):  # deduplicate, preserve order
        time.sleep(delay)
        depth2_links.extend(_visit(url))

    # Depth 2 — pages linked from depth-1 pages
    for url in dict.fromkeys(depth2_links):
        if url in visited:
            continue
        time.sleep(delay)
        _visit(url)

    logger.info("Crawl complete. %d pages collected.", len(articles))
    return articles


# ── Entry point ───────────────────────────────────────────────────────────────


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Crawl the NiCE Feedback Management help knowledgebase."
    )
    parser.add_argument(
        "--start-url",
        default=START_URL,
        help="Starting URL (default: Feedback Management overview page)",
    )
    parser.add_argument(
        "--output",
        default=str(DEFAULT_OUTPUT),
        help="Path to write knowledge_base.json (default: ./knowledge_base.json)",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=DEFAULT_DELAY,
        help="Seconds to wait between requests (default: 0.5)",
    )
    args = parser.parse_args()

    articles = crawl(start_url=args.start_url, delay=args.delay)

    output_path = Path(args.output)
    output_path.write_text(json.dumps(articles, indent=2, ensure_ascii=False))
    logger.info("Knowledge base saved to %s (%d articles)", output_path, len(articles))


if __name__ == "__main__":
    main()
