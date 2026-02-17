import subprocess
from pathlib import Path

from click.testing import CliRunner
from pytest_httpserver import HTTPServer

from crawly.cli import _format_elapsed, cli


def test_cli_crawls_site(httpserver: HTTPServer) -> None:
    httpserver.expect_request("/").respond_with_data(
        '<html><body><a href="/about">About</a></body></html>',
        content_type="text/html",
    )
    httpserver.expect_request("/about").respond_with_data(
        "<html><body>About page</body></html>",
        content_type="text/html",
    )

    runner = CliRunner()
    with runner.isolated_filesystem():
        result = runner.invoke(cli, [httpserver.url_for("/"), "--output", "test.csv"])
        assert result.exit_code == 0
        assert Path("test.csv").exists()


def test_cli_save_log(httpserver: HTTPServer) -> None:
    httpserver.expect_request("/").respond_with_data(
        "<html><body></body></html>", content_type="text/html"
    )

    runner = CliRunner()
    with runner.isolated_filesystem():
        result = runner.invoke(
            cli, [httpserver.url_for("/"), "--save-log", "--output", "t.csv"]
        )
        assert result.exit_code == 0
        assert Path("log.txt").exists()


def test_cli_verbose(httpserver: HTTPServer) -> None:
    httpserver.expect_request("/").respond_with_data(
        "<html><body></body></html>", content_type="text/html"
    )

    runner = CliRunner()
    with runner.isolated_filesystem():
        result = runner.invoke(
            cli, [httpserver.url_for("/"), "-v", "--output", "t.csv"]
        )
        assert result.exit_code == 0


def test_cli_with_config_file(httpserver: HTTPServer) -> None:
    httpserver.expect_request("/").respond_with_data(
        "<html><body></body></html>", content_type="text/html"
    )

    runner = CliRunner()
    with runner.isolated_filesystem():
        Path(".crawly").write_text(
            "[options]\nsave_log = true\nverbosity = 2\n",
            encoding="utf-8",
        )
        result = runner.invoke(cli, [httpserver.url_for("/"), "--output", "t.csv"])
        assert result.exit_code == 0
        assert Path("log.txt").exists()


def test_cli_keep_query_flag(httpserver: HTTPServer) -> None:
    httpserver.expect_request("/").respond_with_data(
        "<html><body></body></html>", content_type="text/html"
    )

    runner = CliRunner()
    with runner.isolated_filesystem():
        result = runner.invoke(
            cli, [httpserver.url_for("/"), "--keep-query", "--output", "t.csv"]
        )
        assert result.exit_code == 0


def test_cli_default_output(httpserver: HTTPServer) -> None:
    httpserver.expect_request("/").respond_with_data(
        "<html><body></body></html>", content_type="text/html"
    )

    runner = CliRunner()
    with runner.isolated_filesystem():
        result = runner.invoke(cli, [httpserver.url_for("/")])
        assert result.exit_code == 0
        assert Path("crawly.csv").exists()


def test_cli_urls_from_config(httpserver: HTTPServer) -> None:
    httpserver.expect_request("/").respond_with_data(
        "<html><body></body></html>", content_type="text/html"
    )

    runner = CliRunner()
    with runner.isolated_filesystem():
        Path(".crawly").write_text(
            f'urls = ["{httpserver.url_for("/")}"]',
            encoding="utf-8",
        )
        result = runner.invoke(cli, ["--output", "t.csv"])
        assert result.exit_code == 0
        assert Path("t.csv").exists()


def test_cli_no_urls_error() -> None:
    runner = CliRunner()
    with runner.isolated_filesystem():
        result = runner.invoke(cli, ["--output", "t.csv"])
        assert result.exit_code != 0
        assert "No URLs provided" in result.output


def test_cli_version() -> None:
    runner = CliRunner()
    result = runner.invoke(cli, ["--version"])
    assert result.exit_code == 0
    assert "version" in result.output


def test_format_elapsed() -> None:
    assert _format_elapsed(5.123) == "5.1s"
    assert _format_elapsed(125.0) == "2m5s"


def test_cli_shows_config_file(httpserver: HTTPServer) -> None:
    httpserver.expect_request("/").respond_with_data(
        "<html><body></body></html>", content_type="text/html"
    )

    runner = CliRunner()
    with runner.isolated_filesystem():
        Path(".crawly").write_text(
            f'urls = ["{httpserver.url_for("/")}"]', encoding="utf-8"
        )
        result = runner.invoke(cli, ["--output", "t.csv"])
        assert "Config:" in result.output
        assert ".crawly" in result.output


def test_cli_recap_with_errors(httpserver: HTTPServer) -> None:
    httpserver.expect_request("/").respond_with_data(
        '<html><body><a href="/broken">B</a><a href="/redir">R</a></body></html>',
        content_type="text/html",
    )
    httpserver.expect_request("/broken").respond_with_data("Not Found", status=404)
    httpserver.expect_request("/redir").respond_with_data(
        "", status=301, headers={"Location": "/dest"}
    )
    httpserver.expect_request("/dest").respond_with_data(
        "<html><body>OK</body></html>", content_type="text/html"
    )

    runner = CliRunner()
    with runner.isolated_filesystem():
        result = runner.invoke(cli, [httpserver.url_for("/"), "--output", "t.csv"])
        assert result.exit_code == 0
        assert "Crawled" in result.output
        assert "errors" in result.output
        assert "warnings" in result.output


def test_cli_via_subprocess(httpserver: HTTPServer) -> None:
    httpserver.expect_request("/").respond_with_data(
        "<html><body></body></html>", content_type="text/html"
    )
    result = subprocess.run(
        [
            "crawly",
            httpserver.url_for("/"),
            "--output",
            "/tmp/test_crawly.csv",
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
