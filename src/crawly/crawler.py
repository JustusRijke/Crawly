import logging
import sqlite3
from datetime import UTC, datetime
from urllib.parse import urljoin, urlparse, urlunparse

import httpx
from bs4 import BeautifulSoup

from .config import CrawlyConfig, log_level_for_status, should_ignore_url
from .db import add_url, get_pending_internal, mark_crawled

logger = logging.getLogger(__name__)


def normalize_url(url: str, keep_query: bool) -> str:
    parsed = urlparse(url)
    return urlunparse(
        (
            parsed.scheme,
            parsed.netloc,
            parsed.path or "/",
            parsed.params,
            parsed.query if keep_query else "",
            "",  # strip fragment
        )
    )


def is_internal(url: str, base_netloc: str) -> bool:
    return urlparse(url).netloc == base_netloc


def detect_language(url: str, prefixes: list[str]) -> str | None:
    path = urlparse(url).path
    parts = path.strip("/").split("/")
    if parts and parts[0] in prefixes:
        return parts[0]
    return None


def check_cross_language(source_url: str, target_url: str, prefixes: list[str]) -> None:
    src_lang = detect_language(source_url, prefixes)
    tgt_lang = detect_language(target_url, prefixes)
    if src_lang and tgt_lang and src_lang != tgt_lang:
        logger.warning(
            "Cross-language link: %s -> %s (%s -> %s)",
            source_url,
            target_url,
            src_lang,
            tgt_lang,
        )


def extract_links(
    html: str, base_url: str, ignore_divs: list[str] | None = None
) -> list[str]:
    soup = BeautifulSoup(html, "html.parser")
    if ignore_divs:
        for cls in ignore_divs:
            for div in soup.find_all("div", class_=cls):
                div.decompose()
    links = []
    for tag in soup.find_all("a", href=True):
        href = str(tag["href"])
        absolute = urljoin(base_url, href)
        if urlparse(absolute).scheme in ("http", "https"):
            links.append(absolute)
    return links


def crawl(
    config: CrawlyConfig, conn: sqlite3.Connection, start_urls: list[str]
) -> None:
    base_netloc = urlparse(start_urls[0]).netloc

    for start_url in start_urls:
        normalized = normalize_url(start_url, config.keep_query)
        add_url(conn, normalized, is_internal=True, found_on="(start)")

    headers = {"User-Agent": "Mozilla/5.0 (compatible; Crawly/1.0)"}
    with httpx.Client(follow_redirects=False, timeout=30, headers=headers) as client:
        while True:
            pending = get_pending_internal(conn)
            if pending is None:
                break

            _crawl_page(config, conn, client, pending, base_netloc)


def _crawl_page(
    config: CrawlyConfig,
    conn: sqlite3.Connection,
    client: httpx.Client,
    url: str,
    base_netloc: str,
) -> None:
    now = datetime.now(UTC).isoformat()
    try:
        response = client.get(url)
    except httpx.HTTPError as e:
        logger.error("Failed to fetch %s: %s", url, e)
        mark_crawled(conn, url, 0, now)
        return

    status = response.status_code
    mark_crawled(conn, url, status, now)

    level = log_level_for_status(config, status)
    logger.log(level, "%s %s (found on %s)", status, url, _found_on(conn, url))

    # Handle redirect: record the target as a new URL
    if response.is_redirect:
        location = response.headers.get("location")
        if location:
            target = urljoin(url, location)
            target = normalize_url(target, config.keep_query)
            if not should_ignore_url(config, target):
                internal = is_internal(target, base_netloc)
                lang = (
                    detect_language(target, config.language_prefixes)
                    if internal
                    else None
                )
                add_url(conn, target, is_internal=internal, found_on=url, language=lang)
                if internal:
                    check_cross_language(url, target, config.language_prefixes)
        return

    # Only extract links from HTML responses
    content_type = response.headers.get("content-type", "")
    if "text/html" not in content_type:
        return

    links = extract_links(response.text, url, config.ignore_divs)
    for link in links:
        if should_ignore_url(config, link):
            continue
        normalized = normalize_url(link, config.keep_query)
        internal = is_internal(normalized, base_netloc)
        lang = (
            detect_language(normalized, config.language_prefixes) if internal else None
        )

        if add_url(conn, normalized, is_internal=internal, found_on=url, language=lang):
            kind = "internal" if internal else "external"
            logger.info("Found new %s URL: %s (on %s)", kind, normalized, url)
            if internal:
                check_cross_language(url, normalized, config.language_prefixes)
            if not internal:
                _fetch_external(config, conn, client, normalized)


def _fetch_external(
    config: CrawlyConfig,
    conn: sqlite3.Connection,
    client: httpx.Client,
    url: str,
) -> None:
    now = datetime.now(UTC).isoformat()
    try:
        response = client.get(url)
    except httpx.HTTPError as e:
        logger.error("Failed to fetch external %s: %s", url, e)
        mark_crawled(conn, url, 0, now)
        return

    status = response.status_code
    mark_crawled(conn, url, status, now)

    level = log_level_for_status(config, status)
    logger.log(
        level, "%s %s (external, found on %s)", status, url, _found_on(conn, url)
    )


def _found_on(conn: sqlite3.Connection, url: str) -> str:
    row = conn.execute("SELECT found_on FROM urls WHERE url = ?", (url,)).fetchone()
    return row[0] if row else "?"
