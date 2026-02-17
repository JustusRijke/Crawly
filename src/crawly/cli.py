import sys
from pathlib import Path

import click

from .config import load_config
from .crawler import crawl
from .db import init_db
from .export import PeriodicDump, dump_output
from .logger import setup_logging


@click.command()
@click.argument("urls", nargs=-1, required=False, type=str)
@click.option(
    "-v",
    "--verbose",
    "verbosity",
    count=True,
    help="Increase verbosity (-v for INFO, -vv for DEBUG)",
)
@click.option("--save-log", is_flag=True, help="Write log output to log.txt")
@click.option(
    "--keep-query", is_flag=True, help="Keep URL query parameters (default: strip)"
)
@click.option(
    "--config",
    "config_path",
    type=click.Path(),
    default=".crawly",
    help="Config file path",
)
@click.option(
    "--output",
    "output_path",
    type=click.Path(),
    default=None,
    help="Output file path (.csv or .xlsx)",
)
@click.version_option(package_name="crawly")
def cli(
    urls: tuple[str, ...],
    verbosity: int,
    save_log: bool,
    keep_query: bool,
    config_path: str,
    output_path: str | None,
) -> None:
    """Crawl a website and check for broken links.

    URLS are the starting URLs to crawl (e.g. http://localhost/nl http://localhost/fr).
    """
    config = load_config(Path(config_path))

    # CLI args override config
    if verbosity:
        config.verbosity = verbosity
    if save_log:
        config.save_log = True
    if keep_query:
        config.keep_query = True
    if output_path:
        config.output = Path(output_path)

    # Merge URLs: CLI args take precedence, fall back to config
    all_urls = list(urls) if urls else config.urls
    if not all_urls:
        raise click.UsageError("No URLs provided. Pass URLs as arguments or define them in the config file.")

    logger = setup_logging(config.verbosity, config.save_log)
    conn = init_db()
    periodic = PeriodicDump(conn, config.output)
    periodic.start()

    try:
        crawl(config, conn, all_urls)
    except KeyboardInterrupt:  # pragma: no cover
        logger.info("Interrupted by user")
    except Exception as e:  # pragma: no cover
        logger.critical("Error: %s", e, exc_info=True)
        sys.exit(2)
    finally:
        periodic.stop()
        dump_output(conn, config.output)
        conn.close()

    logger.info("Crawl complete")
