"""Command line entry point for collecting job postings.

Usage:
    python main.py
    python main.py --sites 사람인 원티드
    python main.py --csv
    python main.py --schedule --hour 2
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta
from typing import Dict, List, Type

from scrapers.base import BaseScraper
from scrapers.registry import ALL_SCRAPERS
from utils import deduplicate, print_summary, save_csv, setup_logging


PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(PROJECT_ROOT, "output", "job_database.db")

logger = logging.getLogger(__name__)


def configure_runtime() -> None:
    """Normalize runtime assumptions for local runs and CI."""
    os.chdir(PROJECT_ROOT)

    is_ci = os.getenv("CI") == "true" or os.getenv("GITHUB_ACTIONS") == "true"
    if is_ci:
        os.environ.setdefault(
            "CHROME_OPTIONS",
            "--headless=new,--no-sandbox,--disable-dev-shm-usage,--disable-gpu",
        )
        logger.info("CI environment detected; Chrome headless options configured")


def run_scraper(name: str, scraper_cls: Type[BaseScraper]) -> List[Dict]:
    """Run one scraper and isolate its failure from the whole batch."""
    try:
        logger.info("[%s] scrape started", name)
        jobs = scraper_cls().scrape()
        logger.info("[%s] scrape completed: %d jobs", name, len(jobs))
        return jobs
    except Exception as exc:
        logger.error("[%s] scrape failed: %s", name, exc, exc_info=True)
        return []


def select_scrapers(site_names: List[str]) -> Dict[str, Type[BaseScraper]]:
    return {
        name: scraper_cls
        for name, scraper_cls in ALL_SCRAPERS.items()
        if name in site_names
    }


def collect_jobs(args: argparse.Namespace) -> List[Dict]:
    """Collect raw postings from selected sites and apply fast exact dedup."""
    selected = select_scrapers(args.sites)
    logger.info("selected sites: %s", ", ".join(selected.keys()))

    jobs: List[Dict] = []
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = {
            executor.submit(run_scraper, name, scraper_cls): name
            for name, scraper_cls in selected.items()
        }
        for future in as_completed(futures):
            jobs.extend(future.result())

    logger.info("raw collection completed: %d jobs including duplicates", len(jobs))

    if not args.no_dedup:
        before = len(jobs)
        jobs = deduplicate(jobs)
        logger.info("fast dedup completed: %d -> %d jobs", before, len(jobs))

    if not jobs:
        logger.warning("no jobs collected")

    return jobs


def persist_jobs(jobs: List[Dict], args: argparse.Namespace) -> None:
    """Persist collected jobs to CSV or to the normalized SQLite pipeline."""
    print_summary(jobs)

    if args.csv:
        csv_path = save_csv(jobs, args.output)
        logger.info("CSV saved: %s", csv_path)
        print(f"  저장 위치: {csv_path}\n")
        return

    from pipeline import run_pipeline_from_jobs

    logger.info("pipeline started for %d jobs", len(jobs))
    run_pipeline_from_jobs(jobs)
    logger.info("pipeline completed; DB: %s", DB_PATH)


def run_once(args: argparse.Namespace) -> None:
    jobs = collect_jobs(args)
    if jobs:
        persist_jobs(jobs, args)


def run_scheduled(args: argparse.Namespace) -> None:
    setup_logging()
    logger.info("schedule mode started; daily run at %02d:00", args.hour)

    while True:
        now = datetime.now()
        next_run = now.replace(hour=args.hour, minute=0, second=0, microsecond=0)
        if next_run <= now:
            next_run += timedelta(days=1)

        wait_seconds = (next_run - now).total_seconds()
        logger.info(
            "next run: %s (%.0f seconds)",
            next_run.strftime("%Y-%m-%d %H:%M"),
            wait_seconds,
        )

        try:
            time.sleep(wait_seconds)
        except KeyboardInterrupt:
            logger.info("schedule mode stopped")
            sys.exit(0)

        try:
            run_once(args)
        except Exception as exc:
            logger.error("scheduled run failed: %s", exc, exc_info=True)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="IT/security job scraper")
    parser.add_argument(
        "--sites",
        nargs="+",
        choices=list(ALL_SCRAPERS.keys()),
        default=list(ALL_SCRAPERS.keys()),
        help="sites to collect; defaults to all supported sites",
    )
    parser.add_argument(
        "--no-dedup",
        action="store_true",
        help="disable fast raw dedup before persistence",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=3,
        help="number of scrapers to run concurrently",
    )
    parser.add_argument(
        "--schedule",
        action="store_true",
        help="run once per day at --hour",
    )
    parser.add_argument(
        "--hour",
        type=int,
        default=2,
        choices=range(24),
        metavar="0-23",
        help="schedule hour in local time",
    )
    parser.add_argument(
        "--csv",
        action="store_true",
        help="save raw results to CSV instead of SQLite",
    )
    parser.add_argument(
        "--output",
        default=None,
        help="CSV filename when --csv is used",
    )
    return parser


def main() -> None:
    configure_runtime()
    args = build_parser().parse_args()

    if args.schedule:
        run_scheduled(args)
    else:
        setup_logging()
        run_once(args)


if __name__ == "__main__":
    main()

