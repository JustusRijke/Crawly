# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

```bash
uv run pytest                          # run all tests (coverage enabled by default via pyproject.toml)
uv run pytest tests/test_crawly.py::test_crawl_basic  # run a single test
uv run ruff check --fix                # lint
uv run ruff format                     # format
uv run ty check                        # type check
uv sync                                # sync dependencies after pyproject.toml changes
```

Pre-commit hooks run: ruff lint+format, ty type check, uv lock check.

## Architecture

Crawly is a sync BFS website link crawler. Entry point: `crawly:invoke` (`__init__.py`) -> `cli.py`.

**Data flow:** CLI parses args -> loads TOML config -> inits SQLite DB (dropped+recreated each run) -> starts periodic CSV dump thread -> runs BFS crawl loop -> final CSV dump on exit.

**Key modules:**
- `config.py` - `CrawlyConfig` dataclass, TOML loading (`.crawly` file), status code -> log level mapping, URL ignore regex matching
- `db.py` - SQLite with WAL mode, `check_same_thread=False`. Single `urls` table; pending queue = `WHERE crawled_at IS NULL AND is_internal = 1`. Uses `INSERT OR IGNORE` for dedup.
- `crawler.py` - BFS loop using `httpx.Client(follow_redirects=False)`. Internal links are crawled recursively; external links get a single GET. Redirects record the target as a new URL without extracting links. Cross-language detection warns when e.g. `/nl/page` links to `/de/page`.
- `export.py` - `PeriodicDump` runs a daemon timer thread (1s interval) doing SELECT-only reads. Output format determined by file extension: `.csv` (default) or `.xlsx` (via openpyxl).

**Threading:** Main thread writes to SQLite; timer thread only reads (for output dump). WAL journal mode ensures safe concurrent access.

**URL normalization:** Preserves trailing slashes (servers treat `/path` and `/path/` differently). Strips fragments always; strips query params by default (`--keep-query` to preserve).

## Testing

Tests use `pytest-httpserver` for real HTTP server fixtures. The `httpserver` fixture is provided automatically. For testing external links, create a second `HTTPServer(host="127.0.0.1")` manually.

Version is dynamic via `hatch-vcs` (git tags). Pre-release (<1.0.0) so interface changes are permitted.

## Maintenance

When adding or changing config options, keep `example.crawly` in sync — it documents all available options with defaults and comments.
