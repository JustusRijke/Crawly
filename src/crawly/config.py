import logging
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_STATUS_CODES: dict[str, str] = {
    "2xx": "info",
    "3xx": "warning",
    "4xx": "error",
    "5xx": "error",
}

DEFAULT_IGNORE_URLS: list[str] = [
    r"^mailto:",
]


@dataclass
class CrawlyConfig:
    urls: list[str] = field(default_factory=list)
    keep_query: bool = False
    save_log: bool = False
    verbosity: int = 0
    output: Path = Path("crawly.csv")
    status_codes: dict[str, str] = field(
        default_factory=lambda: dict(DEFAULT_STATUS_CODES)
    )
    ignore_urls: list[re.Pattern[str]] = field(default_factory=list)
    ignore_divs: list[str] = field(default_factory=list)
    language_prefixes: list[str] = field(default_factory=list)


def load_config(path: Path) -> CrawlyConfig:
    config = CrawlyConfig()
    if not path.exists():
        config.ignore_urls = [re.compile(p) for p in DEFAULT_IGNORE_URLS]
        return config

    with path.open("rb") as f:
        data = tomllib.load(f)

    config.urls = data.get("urls", [])

    opts = data.get("options", {})
    if "keep_query" in opts:
        config.keep_query = opts["keep_query"]
    if "save_log" in opts:
        config.save_log = opts["save_log"]
    if "verbosity" in opts:
        config.verbosity = opts["verbosity"]
    if "output" in opts:
        config.output = Path(opts["output"])

    if "status_codes" in data:
        config.status_codes = {k: v for k, v in data["status_codes"].items()}

    ignore_section = data.get("ignore", {})
    ignore_patterns = ignore_section.get("urls", DEFAULT_IGNORE_URLS)
    config.ignore_urls = [re.compile(p) for p in ignore_patterns]
    config.ignore_divs = ignore_section.get("divs", [])

    config.language_prefixes = data.get("languages", {}).get("prefixes", [])

    return config


def log_level_for_status(config: CrawlyConfig, status_code: int) -> int:
    code_str = str(status_code)
    # Exact match first
    if code_str in config.status_codes:
        return _level_from_name(config.status_codes[code_str])
    # Pattern match (e.g. "2xx")
    pattern = f"{code_str[0]}xx"
    if pattern in config.status_codes:
        return _level_from_name(config.status_codes[pattern])
    return logging.INFO


def _level_from_name(name: str) -> int:
    return getattr(logging, name.upper())


def should_ignore_url(config: CrawlyConfig, url: str) -> bool:
    return any(p.search(url) for p in config.ignore_urls)
