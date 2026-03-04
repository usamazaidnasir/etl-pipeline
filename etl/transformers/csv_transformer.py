"""
CSV Transformer
===============
Cleans and transforms raw CSV data into the 'test' table schema.

Data quality issues handled:
  - created_at : mixed formats (Monday June 30th / ISO / US / epoch suffix TEST)
  - last_login : Unix epoch integer -> timestamp
  - is_claimed : messy booleans (TRUE / truee / fal_se / empty) -> True/False/None
  - paid_amount: null / None / empty -> None, values rounded to 2dp
  - address    : "Null" / "None" strings -> None
  - id         : enforced as unique integer primary key

PII masked (SHA-256): name, address
"""
import re
import logging
import pandas as pd
from datetime import datetime, timezone
from etl.transformers.base_transformer import BaseTransformer
from etl.utils.pii_masker import mask_pii_columns

logger = logging.getLogger(__name__)

# All date formats observed in the dataset
DATE_FORMATS = [
    "%A, %B %d, %Y",   # Monday, June 30, 2013  (after ordinal strip)
    "%B %d, %Y",        # June 30, 2013           (after ordinal strip)
    "%m/%d/%Y %H:%M",   # 5/9/2006 13:29
    "%m/%d/%Y",         # 5/9/2006
    "%Y-%m-%d",         # 1986-06-23
]


def parse_date(value: str) -> datetime | None:
    """
    Parse a date string into a datetime using multiple known formats.
    Handles ordinal suffixes (30th, 1st) and junk suffixes (TEST).
    Returns None if the value cannot be parsed.
    """
    if not isinstance(value, str) or not value.strip():
        return None

    cleaned = value.strip()
    cleaned = re.sub(r"[A-Za-z]+$", "", cleaned).strip()          # strip trailing TEST etc
    cleaned = re.sub(r"(\d+)(st|nd|rd|th)\b", r"\1", cleaned)     # 30th -> 30

    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(cleaned, fmt)
        except ValueError:
            continue

    logger.warning(f"[CSVTransformer] Unparseable date: '{value}' -> NULL")
    return None


def parse_boolean(value: str) -> bool | None:
    """
    Normalize messy boolean strings to Python True/False/None.
    Strips non-alpha characters and checks for true/false substrings.
    """
    if not isinstance(value, str) or not value.strip():
        return None
    cleaned = re.sub(r"[^a-zA-Z]", "", value.strip()).lower()
    if "true" in cleaned:
        return True
    if "false" in cleaned:
        return False
    logger.warning(f"[CSVTransformer] Unparseable boolean: '{value}' -> NULL")
    return None


def parse_numeric(value: str) -> float | None:
    """
    Convert string to float rounded to 2 decimal places.
    Returns None for null-like strings or unconvertable values.
    """
    if not isinstance(value, str) or value.strip().lower() in ("", "null", "none", "nan"):
        return None
    try:
        return round(float(value.strip()), 2)
    except ValueError:
        logger.warning(f"[CSVTransformer] Unparseable numeric: '{value}' -> NULL")
        return None


def epoch_to_timestamp(value: str) -> datetime | None:
    """Convert a Unix epoch integer string to a UTC datetime."""
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        return datetime.fromtimestamp(int(value.strip()), tz=timezone.utc).replace(tzinfo=None)
    except (ValueError, OSError, OverflowError):
        logger.warning(f"[CSVTransformer] Unparseable epoch: '{value}' -> NULL")
        return None


class CSVTransformer(BaseTransformer):
    """Transforms raw CSV DataFrame into clean 'test' table."""

    def transform(self, data: pd.DataFrame) -> dict:
        logger.info("[CSVTransformer] Starting transformation...")
        df = data.copy()

        # Step 1: Normalize null-like strings
        df = self.normalize_nulls(df)

        # Step 2: Strip whitespace from all string columns
        for col in df.select_dtypes(include="object").columns:
            df[col] = df[col].apply(lambda x: x.strip() if isinstance(x, str) else x)

        # Step 3: Parse created_at (mixed formats -> timestamp)
        df["created_at"] = df["created_at"].apply(parse_date)

        # Step 4: Parse last_login (Unix epoch -> timestamp)
        df["last_login"] = df["last_login"].apply(epoch_to_timestamp)

        # Step 5: Normalize is_claimed -> boolean
        df["is_claimed"] = df["is_claimed"].apply(parse_boolean)

        # Step 6: Normalize paid_amount -> numeric (2dp)
        df["paid_amount"] = df["paid_amount"].apply(parse_numeric)

        # Step 7: Enforce id as integer
        df["id"] = pd.to_numeric(df["id"], errors="coerce").astype("Int64")

        # Step 8: Drop rows with null id (cannot satisfy PK constraint)
        before = len(df)
        df = df.dropna(subset=["id"])
        if len(df) < before:
            logger.warning(f"[CSVTransformer] Dropped {before - len(df)} rows with null id")

        # Step 9: Enforce uniqueness on id
        before = len(df)
        df = df.drop_duplicates(subset=["id"])
        if len(df) < before:
            logger.warning(f"[CSVTransformer] Dropped {before - len(df)} duplicate id rows")

        # Step 10: Mask PII columns with SHA-256
        df = mask_pii_columns(df, ["name", "address"])

        logger.info(f"[CSVTransformer] Transformation complete -> {len(df)} rows")
        return {"test": df}
