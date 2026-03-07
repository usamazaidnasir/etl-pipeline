import io
import pandas as pd
import logging
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from etl.loaders.base_loader import BaseLoader

logger = logging.getLogger(__name__)

# DDL for each table - enforces correct column types per requirements
DDL = {
    "test": """
        CREATE TABLE IF NOT EXISTS test (
            row_hash     TEXT PRIMARY KEY,
            id           INTEGER,
            name         TEXT,
            address      TEXT,
            color        VARCHAR(50),
            created_at   TIMESTAMP,
            last_login   TIMESTAMP,
            is_claimed   BOOLEAN,
            paid_amount  NUMERIC(12, 2)
        );
    """,

    "users": """
        CREATE TABLE IF NOT EXISTS users (
            user_id           UUID PRIMARY KEY,
            name              TEXT,
            dob               DATE,
            address           TEXT,
            username          TEXT,
            password          TEXT,
            national_id       TEXT,
            created_at        TIMESTAMP,
            updated_at        TIMESTAMP,
            logged_at         TIMESTAMP,
            is_active         BOOLEAN,
            car_license_plate TEXT,
            car_brand         VARCHAR(100)
        );
    """,

    "telephone_numbers": """
        CREATE TABLE IF NOT EXISTS telephone_numbers (
            id           SERIAL PRIMARY KEY,
            user_id      UUID NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
            phone_number TEXT
        );
    """,

    "jobs_history": """
        CREATE TABLE IF NOT EXISTS jobs_history (
            id           UUID PRIMARY KEY,
            user_id      UUID NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
            occupation   TEXT,
            employer     TEXT,
            is_fulltime  BOOLEAN,
            start        DATE,
            "end"        DATE
        );
    """,
}

# Load order respects FK constraints: users must exist before dependent tables
LOAD_ORDER = ["test", "users", "telephone_numbers", "jobs_history"]

# Truncate order is reverse of load (drop dependents first)
TRUNCATE_ORDER = ["jobs_history", "telephone_numbers", "users", "test"]


class PostgreSQLLoader(BaseLoader):
    """Loads transformed DataFrames into PostgreSQL with correct schema."""

    def __init__(self, connection_string: str):
        self.connection_string = connection_string
        self.engine = create_engine(connection_string, pool_pre_ping=True)
        logger.info("[PostgreSQLLoader] Engine created")

    def test_connection(self) -> bool:
        """Test the database connection before starting the pipeline."""
        try:
            with self.engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            logger.info("[PostgreSQLLoader] Connection test: OK")
            return True
        except SQLAlchemyError as e:
            logger.error(f"[PostgreSQLLoader] Connection test failed: {e}")
            return False

    def _create_tables(self, table_names: list):
        """Create tables if they don't exist, in FK-safe order."""
        with self.engine.connect() as conn:
            for table in LOAD_ORDER:
                if table in table_names and table in DDL:
                    conn.execute(text(DDL[table]))
                    logger.info(f"[PostgreSQLLoader] Ensured table exists: '{table}'")
            conn.commit()

    def _truncate_tables(self, table_names: list):
        """Truncate existing tables before reload (prevents duplicate data on re-run)."""
        with self.engine.connect() as conn:
            for table in TRUNCATE_ORDER:
                if table in table_names:
                    try:
                        conn.execute(text(f'TRUNCATE TABLE "{table}" RESTART IDENTITY CASCADE'))
                        logger.info(f"[PostgreSQLLoader] Truncated table: '{table}'")
                    except SQLAlchemyError:
                        pass  # Table may not exist yet on first run
            conn.commit()

    def _load_table(self, df: pd.DataFrame, table_name: str):
        """
        Load DataFrame into PostgreSQL.
        Uses COPY command for large tables (>100k rows) — much faster than INSERT.
        Uses standard to_sql INSERT for small tables.
        Truncate and COPY run in same transaction to avoid duplicate key errors.
        """
        if len(df) > 100000:
            # COPY command — streams CSV buffer directly into PostgreSQL
            buffer = io.StringIO()
            df.to_csv(buffer, index=False, header=False, na_rep='')
            buffer.seek(0)

            columns = ', '.join(f'"{col}"' for col in df.columns)

            with self.engine.begin() as conn:
                raw_conn = conn.connection
                cursor = raw_conn.cursor()
                # Truncate inside same transaction to avoid duplicate key errors
                cursor.execute(f'TRUNCATE TABLE "{table_name}" RESTART IDENTITY CASCADE')
                cursor.copy_expert(
                    f'COPY "{table_name}" ({columns}) FROM STDIN WITH CSV NULL \'\'',
                    buffer
                )
            logger.info(f"[PostgreSQLLoader] COPY loaded {len(df):,} rows -> '{table_name}'")

        else:
            # Standard INSERT for small tables
            df.to_sql(
                table_name,
                self.engine,
                if_exists="append",
                index=False,
                method="multi",
                chunksize=10000,
            )
            logger.info(f"[PostgreSQLLoader] INSERT loaded {len(df):,} rows -> '{table_name}'")

    def load(self, tables: dict) -> None:
        """Load all tables into PostgreSQL in FK-safe order."""
        self._create_tables(list(tables.keys()))
        self._truncate_tables(list(tables.keys()))

        for table_name in LOAD_ORDER:
            if table_name not in tables:
                continue

            df = tables[table_name]

            if df.empty:
                logger.warning(f"[PostgreSQLLoader] Skipping empty table: '{table_name}'")
                continue

            try:
                df_clean = df.where(pd.notna(df), other=None)
                self._load_table(df_clean, table_name)

            except SQLAlchemyError as e:
                logger.error(f"[PostgreSQLLoader] Failed loading '{table_name}': {e}")
                raise
            except Exception as e:
                logger.error(f"[PostgreSQLLoader] Unexpected error loading '{table_name}': {e}")
                raise