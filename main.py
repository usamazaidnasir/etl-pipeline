"""
ETL Pipeline - Main Orchestrator
=================================
Scenario 1: CSV  -> clean/transform -> PostgreSQL (table: test)
Scenario 2: JSON -> clean/transform -> PostgreSQL (tables: users, telephone_numbers, jobs_history)

Usage:
  python main.py                  # Run both scenarios
  python main.py --scenario csv   # CSV only
  python main.py --scenario json  # JSON only
  python main.py --csv-path data/test.csv --json-path data/test.json
"""

import os
import sys
import time
import argparse
import logging
from dotenv import load_dotenv

from etl.utils.logger import setup_logging
from etl.extractors.csv_extractor import CSVExtractor
from etl.extractors.json_extractor import JSONExtractor
from etl.transformers.csv_transformer import CSVTransformer
from etl.transformers.json_transformer import JSONTransformer
from etl.loaders.postgres_loader import PostgreSQLLoader

load_dotenv()
logger = logging.getLogger(__name__)


def get_connection_string() -> str:
    """Build PostgreSQL connection string from environment variables."""
    return (
        f"postgresql+psycopg2://"
        f"{os.getenv('DB_USER', 'etl_user')}:"
        f"{os.getenv('DB_PASSWORD', 'etl_password')}@"
        f"{os.getenv('DB_HOST', 'localhost')}:"
        f"{os.getenv('DB_PORT', '5432')}/"
        f"{os.getenv('DB_NAME', 'etl_db')}"
    )


def run_csv_pipeline(loader: PostgreSQLLoader, csv_path: str) -> dict:
    """Scenario 1 — CSV -> PostgreSQL (test table)."""
    logger.info("=" * 60)
    logger.info("SCENARIO 1: CSV Pipeline starting...")
    logger.info("=" * 60)
    start = time.time()

    raw_df = CSVExtractor(csv_path).extract()
    logger.info(f"Extracted {len(raw_df)} raw rows from: {csv_path}")

    tables = CSVTransformer().transform(raw_df)
    logger.info(f"Transformed -> {len(tables['test'])} clean rows ready")

    loader.load(tables)
    elapsed = round(time.time() - start, 2)
    logger.info(f"Scenario 1 complete in {elapsed}s")
    return {"rows_loaded": len(tables["test"]), "elapsed_s": elapsed}


def run_json_pipeline(loader: PostgreSQLLoader, json_path: str) -> dict:
    """Scenario 2 — JSON -> PostgreSQL (users, telephone_numbers, jobs_history)."""
    logger.info("=" * 60)
    logger.info("SCENARIO 2: JSON Pipeline starting...")
    logger.info("=" * 60)
    start = time.time()

    raw_records = JSONExtractor(json_path).extract()
    logger.info(f"Extracted {len(raw_records)} raw records from: {json_path}")

    tables = JSONTransformer().transform(raw_records)
    for name, df in tables.items():
        logger.info(f"Transformed -> '{name}': {len(df)} rows ready")

    loader.load(tables)
    elapsed = round(time.time() - start, 2)
    logger.info(f"Scenario 2 complete in {elapsed}s")
    return {"tables": {n: len(df) for n, df in tables.items()}, "elapsed_s": elapsed}


def print_summary(csv_result=None, json_result=None):
    """Print final pipeline summary."""
    logger.info("")
    logger.info("=" * 60)
    logger.info("           PIPELINE SUMMARY REPORT")
    logger.info("=" * 60)
    if csv_result:
        logger.info(f"  [CSV]  table='test'            rows={csv_result['rows_loaded']}  ({csv_result['elapsed_s']}s)")
    if json_result:
        for tbl, cnt in json_result["tables"].items():
            logger.info(f"  [JSON] table='{tbl:<22}' rows={cnt}")
        logger.info(f"  [JSON] total time={json_result['elapsed_s']}s")
    logger.info("=" * 60)
    logger.info("  STATUS: SUCCESS - All data loaded into PostgreSQL")
    logger.info("=" * 60)


def main():
    setup_logging()

    parser = argparse.ArgumentParser(description="ETL Pipeline - CSV & JSON to PostgreSQL")
    parser.add_argument("--scenario", choices=["csv", "json", "all"], default="all")
    parser.add_argument("--csv-path", default="data/test.csv")
    parser.add_argument("--json-path", default="data/test.json")
    args = parser.parse_args()

    loader = PostgreSQLLoader(get_connection_string())

    if not loader.test_connection():
        logger.error("Cannot connect to PostgreSQL. Is the database running?")
        sys.exit(1)

    csv_result = json_result = None

    try:
        if args.scenario in ("csv", "all"):
            csv_result = run_csv_pipeline(loader, args.csv_path)

        if args.scenario in ("json", "all"):
            json_result = run_json_pipeline(loader, args.json_path)

        print_summary(csv_result, json_result)

    except FileNotFoundError as e:
        logger.error(f"Source file not found: {e}")
        sys.exit(1)
    except Exception as e:
        logger.error(f"Pipeline failed unexpectedly: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
