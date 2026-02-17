import csv
import time
from pathlib import Path

from pytest_httpserver import HTTPServer

from crawly.config import (
    CrawlyConfig,
    load_config,
    log_level_for_status,
    should_ignore_url,
)
from crawly.crawler import (
    crawl,
    detect_language,
    extract_links,
    is_internal,
    normalize_url,
)
from crawly.db import add_url, get_all_rows, get_pending_internal, init_db, mark_crawled
from crawly.export import PeriodicDump, dump_output

# --- config tests ---


def test_load_config_defaults(tmp_path: Path) -> None:
    config = load_config(tmp_path / "nonexistent")
    assert config.keep_query is False
    assert should_ignore_url(config, "mailto:test@example.com")


def test_load_config_from_file(tmp_path: Path) -> None:
    config_file = tmp_path / ".crawly"
    config_file.write_text(
        """
urls = ["http://localhost/nl", "http://localhost/fr"]

[options]
keep_query = true
save_log = true
verbosity = 2
output = "custom.csv"

[status_codes]
"301" = "info"
"4xx" = "warning"

[ignore]
urls = ["^mailto:"]
divs = ["trp-language-switcher"]

[languages]
prefixes = ["nl", "de"]
""",
        encoding="utf-8",
    )
    config = load_config(config_file)
    assert config.urls == ["http://localhost/nl", "http://localhost/fr"]
    assert config.keep_query is True
    assert config.save_log is True
    assert config.verbosity == 2
    assert config.output == Path("custom.csv")
    assert config.status_codes["301"] == "info"
    assert config.ignore_divs == ["trp-language-switcher"]
    assert config.language_prefixes == ["nl", "de"]


def test_load_config_minimal_file(tmp_path: Path) -> None:
    config_file = tmp_path / ".crawly"
    config_file.write_text("[options]\nkeep_query = true\n", encoding="utf-8")
    config = load_config(config_file)
    assert config.keep_query is True
    assert config.save_log is False
    assert config.verbosity == 0


def test_log_level_for_status_unknown() -> None:
    import logging

    config = CrawlyConfig(status_codes={})
    assert log_level_for_status(config, 999) == logging.INFO


def test_log_level_for_status_exact_override() -> None:
    config = CrawlyConfig(status_codes={"301": "info", "3xx": "warning"})
    import logging

    assert log_level_for_status(config, 301) == logging.INFO
    assert log_level_for_status(config, 302) == logging.WARNING


def test_log_level_for_status_pattern() -> None:
    config = CrawlyConfig()
    import logging

    assert log_level_for_status(config, 200) == logging.INFO
    assert log_level_for_status(config, 404) == logging.ERROR


def test_should_ignore_url() -> None:
    import re

    config = CrawlyConfig(
        ignore_urls=[re.compile(r"^mailto:"), re.compile(r"fonts\.googleapis")]
    )
    assert should_ignore_url(config, "mailto:user@example.com")
    assert should_ignore_url(config, "https://fonts.googleapis.com/css")
    assert not should_ignore_url(config, "https://example.com")


# --- db tests ---


def test_db_lifecycle(tmp_path: Path) -> None:
    conn = init_db()

    assert add_url(conn, "http://example.com", is_internal=True, found_on="(start)")
    assert not add_url(conn, "http://example.com", is_internal=True, found_on="(start)")

    pending = get_pending_internal(conn)
    assert pending == "http://example.com"

    mark_crawled(conn, "http://example.com", 200, "2024-01-01T00:00:00")

    assert get_pending_internal(conn) is None

    rows = get_all_rows(conn)
    assert len(rows) == 1
    assert rows[0].status_code == 200
    conn.close()


def test_db_pending_skips_external(tmp_path: Path) -> None:
    conn = init_db()
    add_url(
        conn, "http://external.com", is_internal=False, found_on="http://example.com"
    )
    assert get_pending_internal(conn) is None
    conn.close()


# --- export tests ---


def test_dump_output(tmp_path: Path) -> None:
    conn = init_db()
    add_url(conn, "http://example.com", is_internal=True, found_on="(start)")
    mark_crawled(conn, "http://example.com", 200, "2024-01-01T00:00:00")

    csv_path = tmp_path / "out.csv"
    dump_output(conn, csv_path)

    with csv_path.open(encoding="utf-8") as f:
        reader = csv.reader(f)
        rows = list(reader)
    assert rows[0] == [
        "url",
        "status_code",
        "is_internal",
        "found_on",
        "language",
        "crawled_at",
    ]
    assert rows[1][0] == "http://example.com"
    conn.close()


def test_dump_output_xlsx(tmp_path: Path) -> None:
    from openpyxl import load_workbook

    conn = init_db()
    add_url(conn, "http://example.com", is_internal=True, found_on="(start)")
    mark_crawled(conn, "http://example.com", 200, "2024-01-01T00:00:00")

    xlsx_path = tmp_path / "out.xlsx"
    dump_output(conn, xlsx_path)

    wb = load_workbook(xlsx_path)
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    assert rows[0] == (
        "url",
        "status_code",
        "is_internal",
        "found_on",
        "language",
        "crawled_at",
    )
    assert rows[1][0] == "http://example.com"
    conn.close()


def test_dump_output_xlsx_empty(tmp_path: Path) -> None:
    conn = init_db()
    xlsx_path = tmp_path / "empty.xlsx"
    dump_output(conn, xlsx_path)
    assert xlsx_path.exists()
    conn.close()


def test_periodic_csv_dump_stop_before_start(tmp_path: Path) -> None:
    conn = init_db()
    periodic = PeriodicDump(conn, tmp_path / "out.csv")
    periodic.stop()  # stop without starting
    conn.close()


def test_periodic_csv_dump_schedule_after_stop(tmp_path: Path) -> None:
    conn = init_db()
    periodic = PeriodicDump(conn, tmp_path / "out.csv")
    periodic._stop_event.set()
    periodic._schedule()  # should return immediately
    assert periodic._timer is None
    conn.close()


def test_periodic_csv_dump(tmp_path: Path) -> None:
    conn = init_db()
    add_url(conn, "http://example.com", is_internal=True, found_on="(start)")

    csv_path = tmp_path / "out.csv"
    periodic = PeriodicDump(conn, csv_path, interval=0.05)
    periodic.start()
    time.sleep(0.2)  # let tick fire a few times
    periodic.stop()
    time.sleep(
        0.1
    )  # let any in-flight tick attempt to reschedule (hits _schedule -> stop_event)

    assert csv_path.exists()
    conn.close()


# --- crawler tests ---


def test_normalize_url() -> None:
    assert (
        normalize_url("http://example.com/page?q=1#frag", keep_query=False)
        == "http://example.com/page"
    )
    assert (
        normalize_url("http://example.com/page?q=1#frag", keep_query=True)
        == "http://example.com/page?q=1"
    )
    assert (
        normalize_url("http://example.com/", keep_query=False) == "http://example.com/"
    )
    assert (
        normalize_url("http://example.com", keep_query=False) == "http://example.com/"
    )


def test_is_internal() -> None:
    assert is_internal("http://example.com/page", "example.com")
    assert not is_internal("http://other.com/page", "example.com")


def test_detect_language() -> None:
    assert detect_language("http://example.com/nl/page", ["nl", "de"]) == "nl"
    assert detect_language("http://example.com/page", ["nl", "de"]) is None


def test_extract_links() -> None:
    html = '<html><body><a href="/page">Link</a><a href="https://ext.com">Ext</a><a href="mailto:x@y.com">Mail</a></body></html>'
    links = extract_links(html, "http://example.com/")
    assert "http://example.com/page" in links
    assert "https://ext.com" in links
    assert not any("mailto" in link for link in links)


def test_extract_links_ignore_divs() -> None:
    html = """<html><body>
        <a href="/keep">Keep</a>
        <div class="trp-language-switcher"><a href="/skip">Skip</a></div>
        <a href="/also-keep">Also</a>
    </body></html>"""
    links = extract_links(
        html, "http://example.com/", ignore_divs=["trp-language-switcher"]
    )
    assert "http://example.com/keep" in links
    assert "http://example.com/also-keep" in links
    assert "http://example.com/skip" not in links


def test_crawl_basic(httpserver: HTTPServer, tmp_path: Path) -> None:
    httpserver.expect_request("/").respond_with_data(
        '<html><body><a href="/about">About</a></body></html>',
        content_type="text/html",
    )
    httpserver.expect_request("/about").respond_with_data(
        "<html><body>About page</body></html>",
        content_type="text/html",
    )

    config = CrawlyConfig()
    conn = init_db()
    crawl(config, conn, [httpserver.url_for("/")])

    rows = get_all_rows(conn)
    urls = {r.url for r in rows}
    assert any("/about" in u for u in urls)
    assert all(r.status_code is not None for r in rows)
    conn.close()


def test_crawl_external_links_unreachable(
    httpserver: HTTPServer, tmp_path: Path
) -> None:
    httpserver.expect_request("/").respond_with_data(
        '<html><body><a href="http://external-site.test/page">Ext</a></body></html>',
        content_type="text/html",
    )

    config = CrawlyConfig()
    conn = init_db()
    crawl(config, conn, [httpserver.url_for("/")])

    rows = get_all_rows(conn)
    external = [r for r in rows if not r.is_internal]
    assert len(external) == 1
    assert external[0].status_code == 0
    conn.close()


def test_crawl_external_links_reachable(httpserver: HTTPServer, tmp_path: Path) -> None:
    # Use a second HTTP server as "external" site
    ext_server = HTTPServer(host="127.0.0.1")
    ext_server.expect_request("/page").respond_with_data("External page")
    ext_server.start()

    ext_url = ext_server.url_for("/page")
    httpserver.expect_request("/").respond_with_data(
        f'<html><body><a href="{ext_url}">Ext</a></body></html>',
        content_type="text/html",
    )

    config = CrawlyConfig()
    conn = init_db()
    crawl(config, conn, [httpserver.url_for("/")])

    rows = get_all_rows(conn)
    external = [r for r in rows if not r.is_internal]
    assert len(external) == 1
    assert external[0].status_code == 200
    conn.close()
    ext_server.clear()
    if ext_server.is_running():
        ext_server.stop()


def test_crawl_internal_connection_error(
    httpserver: HTTPServer, tmp_path: Path
) -> None:
    httpserver.expect_request("/").respond_with_data(
        '<html><body><a href="/broken-internal">Link</a></body></html>',
        content_type="text/html",
    )
    # Don't register /broken-internal handler - httpserver will return 500

    config = CrawlyConfig()
    conn = init_db()
    crawl(config, conn, [httpserver.url_for("/")])

    rows = get_all_rows(conn)
    broken = next(r for r in rows if "/broken-internal" in r.url)
    assert broken.status_code == 500
    conn.close()


def test_crawl_unreachable_start_url(tmp_path: Path) -> None:
    config = CrawlyConfig()
    conn = init_db()
    crawl(config, conn, ["http://127.0.0.1:1"])  # port 1, should fail to connect

    rows = get_all_rows(conn)
    assert len(rows) == 1
    assert rows[0].status_code == 0
    conn.close()


def test_crawl_redirect(httpserver: HTTPServer, tmp_path: Path) -> None:
    httpserver.expect_request("/old").respond_with_data(
        "", status=301, headers={"Location": "/new"}
    )
    httpserver.expect_request("/new").respond_with_data(
        "<html><body>New</body></html>", content_type="text/html"
    )
    httpserver.expect_request("/").respond_with_data(
        '<html><body><a href="/old">Old</a></body></html>',
        content_type="text/html",
    )

    config = CrawlyConfig()
    conn = init_db()
    crawl(config, conn, [httpserver.url_for("/")])

    rows = get_all_rows(conn)
    urls = {r.url for r in rows}
    assert any("/new" in u for u in urls)
    old_row = next(r for r in rows if "/old" in r.url)
    assert old_row.status_code == 301
    conn.close()


def test_crawl_redirect_no_location(httpserver: HTTPServer, tmp_path: Path) -> None:
    httpserver.expect_request("/").respond_with_data(
        '<html><body><a href="/redir">Link</a></body></html>',
        content_type="text/html",
    )
    httpserver.expect_request("/redir").respond_with_data(
        "", status=301
    )  # no Location header

    config = CrawlyConfig()
    conn = init_db()
    crawl(config, conn, [httpserver.url_for("/")])

    rows = get_all_rows(conn)
    redir = next(r for r in rows if "/redir" in r.url)
    assert redir.status_code == 301
    conn.close()


def test_crawl_redirect_to_external(httpserver: HTTPServer, tmp_path: Path) -> None:
    ext_server = HTTPServer(host="127.0.0.1")
    ext_server.expect_request("/target").respond_with_data("External")
    ext_server.start()

    httpserver.expect_request("/").respond_with_data(
        '<html><body><a href="/redir">Link</a></body></html>',
        content_type="text/html",
    )
    httpserver.expect_request("/redir").respond_with_data(
        "", status=301, headers={"Location": ext_server.url_for("/target")}
    )

    config = CrawlyConfig()
    conn = init_db()
    crawl(config, conn, [httpserver.url_for("/")])

    rows = get_all_rows(conn)
    external = [r for r in rows if not r.is_internal]
    assert len(external) == 1
    conn.close()
    ext_server.clear()
    if ext_server.is_running():
        ext_server.stop()


def test_crawl_redirect_to_ignored(httpserver: HTTPServer, tmp_path: Path) -> None:
    import re

    httpserver.expect_request("/").respond_with_data(
        '<html><body><a href="/redir">Link</a></body></html>',
        content_type="text/html",
    )
    httpserver.expect_request("/redir").respond_with_data(
        "", status=301, headers={"Location": "https://fonts.googleapis.com/css"}
    )

    config = CrawlyConfig(ignore_urls=[re.compile(r"fonts\.googleapis")])
    conn = init_db()
    crawl(config, conn, [httpserver.url_for("/")])

    rows = get_all_rows(conn)
    assert not any("googleapis" in r.url for r in rows)
    conn.close()


def test_crawl_ignore_urls(httpserver: HTTPServer, tmp_path: Path) -> None:
    import re

    httpserver.expect_request("/").respond_with_data(
        '<html><body><a href="/ok">OK</a><a href="https://fonts.googleapis.com/css">Font</a></body></html>',
        content_type="text/html",
    )
    httpserver.expect_request("/ok").respond_with_data(
        "<html><body>OK</body></html>", content_type="text/html"
    )

    config = CrawlyConfig(ignore_urls=[re.compile(r"fonts\.googleapis\.com")])
    conn = init_db()
    crawl(config, conn, [httpserver.url_for("/")])

    rows = get_all_rows(conn)
    assert not any("googleapis" in r.url for r in rows)
    conn.close()


def test_crawl_cross_language_warning(
    httpserver: HTTPServer, tmp_path: Path, caplog
) -> None:
    import logging

    httpserver.expect_request("/nl/page").respond_with_data(
        '<html><body><a href="/de/page">German</a></body></html>',
        content_type="text/html",
    )
    httpserver.expect_request("/de/page").respond_with_data(
        "<html><body>German</body></html>",
        content_type="text/html",
    )
    httpserver.expect_request("/").respond_with_data(
        '<html><body><a href="/nl/page">NL</a></body></html>',
        content_type="text/html",
    )

    config = CrawlyConfig(language_prefixes=["nl", "de"])
    conn = init_db()

    with caplog.at_level(logging.WARNING):
        crawl(config, conn, [httpserver.url_for("/")])

    assert any("Cross-language" in msg for msg in caplog.messages)
    conn.close()


def test_crawl_keep_query(httpserver: HTTPServer, tmp_path: Path) -> None:
    httpserver.expect_request("/").respond_with_data(
        '<html><body><a href="/page?q=1">Link</a></body></html>',
        content_type="text/html",
    )
    httpserver.expect_request("/page").respond_with_data(
        "<html><body>P</body></html>", content_type="text/html"
    )

    config = CrawlyConfig(keep_query=True)
    conn = init_db()
    crawl(config, conn, [httpserver.url_for("/")])

    rows = get_all_rows(conn)
    assert any("q=1" in r.url for r in rows)
    conn.close()


def test_crawl_strip_query(httpserver: HTTPServer, tmp_path: Path) -> None:
    httpserver.expect_request("/").respond_with_data(
        '<html><body><a href="/page?q=1">Link</a></body></html>',
        content_type="text/html",
    )
    httpserver.expect_request("/page").respond_with_data(
        "<html><body>P</body></html>", content_type="text/html"
    )

    config = CrawlyConfig(keep_query=False)
    conn = init_db()
    crawl(config, conn, [httpserver.url_for("/")])

    rows = get_all_rows(conn)
    assert not any("q=1" in r.url for r in rows)
    conn.close()


def test_crawl_duplicate_links(httpserver: HTTPServer, tmp_path: Path) -> None:
    httpserver.expect_request("/").respond_with_data(
        '<html><body><a href="/page">A</a><a href="/page">B</a></body></html>',
        content_type="text/html",
    )
    httpserver.expect_request("/page").respond_with_data(
        "<html><body>Page</body></html>", content_type="text/html"
    )

    config = CrawlyConfig()
    conn = init_db()
    crawl(config, conn, [httpserver.url_for("/")])

    rows = get_all_rows(conn)
    page_rows = [r for r in rows if "/page" in r.url]
    assert len(page_rows) == 1  # deduplication
    conn.close()


def test_crawl_non_html_page(httpserver: HTTPServer, tmp_path: Path) -> None:
    httpserver.expect_request("/").respond_with_data(
        '<html><body><a href="/data.json">JSON</a></body></html>',
        content_type="text/html",
    )
    httpserver.expect_request("/data.json").respond_with_data(
        '{"key": "value"}', content_type="application/json"
    )

    config = CrawlyConfig()
    conn = init_db()
    crawl(config, conn, [httpserver.url_for("/")])

    rows = get_all_rows(conn)
    json_row = next(r for r in rows if "data.json" in r.url)
    assert json_row.status_code == 200
    conn.close()


def test_crawl_http_error(httpserver: HTTPServer, tmp_path: Path) -> None:
    httpserver.expect_request("/").respond_with_data(
        '<html><body><a href="/broken">Broken</a></body></html>',
        content_type="text/html",
    )
    httpserver.expect_request("/broken").respond_with_data("Not Found", status=404)

    config = CrawlyConfig()
    conn = init_db()
    crawl(config, conn, [httpserver.url_for("/")])

    rows = get_all_rows(conn)
    broken_row = next(r for r in rows if "/broken" in r.url)
    assert broken_row.status_code == 404
    conn.close()
