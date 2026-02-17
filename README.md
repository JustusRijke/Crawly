# Crawly

A website link checker that crawls from a given URL, stores results in SQLite, and reports broken/redirect links.

Inspired by [LinkChecker](https://linkchecker.github.io/linkchecker/man/linkchecker.html) but much simpler.

## Installation

```bash
uv sync
```

## Usage

```bash
crawly http://localhost
```

### Options

```
crawly [URL...] [OPTIONS]
  -v/--verbose          Increase verbosity (repeatable: -v for INFO, -vv for DEBUG)
  --save-log            Write log output to log.txt
  --keep-query          Keep URL query parameters (default: strip)
  --config PATH         Config file path (default: .crawly)
  --output PATH         Output file path, .csv or .xlsx (default: crawly.csv)
  --version             Show version
```

URLs can be passed as arguments or defined in the config file. CLI arguments take precedence.

### How it works

1. Starts at the given URL and extracts all `<a href>` links from the HTML
2. Internal links (same domain) are crawled recursively
3. External links are fetched once to check the status code
4. Results are tracked in an in-memory SQLite database
5. Every second, the database is dumped to the output file (so data is preserved on crash/abort)
6. On completion (or CTRL-C), a final output dump is written
7. A recap is printed showing URLs crawled, warnings/errors, and elapsed time

### Cross-language detection

For multilingual sites, Crawly detects language prefixes in URL paths (e.g. `/nl/`, `/de/`). If a page links to a different language (e.g. `/nl/page` links to `/de/page`), a warning is logged.

## Configuration

Crawly reads a `.crawly` TOML config file. CLI arguments override config values.

```toml
# Starting URLs (can also be passed as CLI arguments)
urls = ["http://localhost/nl", "http://localhost/fr"]

[options]
keep_query = false
save_log = false
verbosity = 0
output = "crawly.csv"    # or "crawly.xlsx" for Excel

[status_codes]
# Log level per status code pattern. Exact codes override patterns.
"2xx" = "info"
"3xx" = "warning"
"301" = "info"        # override: 301 is just info
"4xx" = "error"
"5xx" = "error"

[ignore]
# URLs matching any regex are skipped entirely (not fetched, not stored)
urls = [
    "^https?://fonts\\.googleapis\\.com",
    "^mailto:",
]

[languages]
# Language prefixes to detect in URL paths
prefixes = ["nl", "de", "en", "fr", "es"]
```

## Development

```bash
uv run pytest              # run tests
uv run ruff check --fix    # lint
uv run ruff format         # format
```
