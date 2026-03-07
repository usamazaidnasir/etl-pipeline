import re
import hashlib
import logging
import pandas as pd
import numpy as np
from dateutil import parser as dateutil_parser
from etl.transformers.base_transformer import BaseTransformer
from etl.utils.pii_masker import mask_pii_columns

logger = logging.getLogger(__name__)


def _dateutil_safe(v):
    """Parse a single value with dateutil. Returns pd.NaT on failure."""
    try:
        return pd.Timestamp(dateutil_parser.parse(str(v), fuzzy=False))
    except Exception:
        return pd.NaT


def parse_dates_vectorized(series: pd.Series) -> pd.Series:
    """
    Dynamic universal date parser.
    Millions of rows but only DOZENS of unique formats —
    so we parse unique formats once, map results back to all rows.
    """
    # Clean input
    clean = series.astype(str).str.strip()
    clean = clean.replace({'nan': None, 'None': None, 'NaT': None, '': None})

    # Pass 1 — vectorized, handles ISO, US, T-separator, ordinals instantly
    result = pd.to_datetime(clean, errors='coerce', format='mixed', dayfirst=False)

    # Pass 2 — unique-value strategy for remaining failures
    failed_mask = result.isna() & clean.notna()
    if failed_mask.any():
        unique_vals = clean[failed_mask].dropna().unique()

        unique_map = {}
        for v in unique_vals:
            v_str = str(v).strip()

            # Try stripping junk suffix first: "1986-06-23TEST" -> "1986-06-23"
            cleaned = re.sub(r'[A-Za-z]+$', '', v_str).strip()
            cleaned = re.sub(r'(\d+)(st|nd|rd|th)\b', r'\1', cleaned).strip()
            if cleaned and cleaned != v_str:
                try:
                    unique_map[v] = pd.Timestamp(
                        pd.to_datetime(cleaned, format='mixed', dayfirst=False)
                    )
                    continue
                except Exception:
                    pass

            # Final fallback: dateutil handles virtually ANY format
            unique_map[v] = _dateutil_safe(v_str)

        # Map unique results back to all rows (O(1) per row)
        result[failed_mask] = clean[failed_mask].map(unique_map)

    # ONE summary log line — not one line per row
    still_null = result.isna() & clean.notna()
    null_count = still_null.sum()
    if null_count > 0:
        bad_unique = [
            v for v in clean[still_null].dropna().unique()
            if str(v).strip().lower() not in ('', 'null', 'none', 'nat', 'nan')
        ]
        logger.warning(
            f"[CSVTransformer] {null_count:,} dates -> NULL "
            f"(genuinely unparseable: {bad_unique[:5]}"
            f"{'...' if len(bad_unique) > 5 else ''})"
        )

    return result


def epochs_to_timestamps(series: pd.Series) -> pd.Series:
    """Unix epoch integer -> UTC datetime. Verified: 1202190735 -> 2008-02-05 05:52:15"""
    numeric = pd.to_numeric(series, errors='coerce')
    result  = pd.to_datetime(numeric, unit='s', errors='coerce', utc=True)
    return result.dt.tz_localize(None)


def parse_booleans(series: pd.Series) -> pd.Series:
    """TRUE/truee/True -> True | FALSE/fal_se/False -> False | empty -> None"""
    cleaned = series.astype(str).str.replace(r'[^a-zA-Z]', '', regex=True).str.lower()
    result  = pd.Series([None] * len(series), index=series.index, dtype=object)
    result[cleaned.str.contains('true',  na=False)] = True
    result[cleaned.str.contains('false', na=False)] = False
    result[series.isna() | (series.astype(str).str.strip() == '')] = None
    return result


def parse_numeric(series: pd.Series) -> pd.Series:
    """Null-like strings -> NaN | valid floats -> rounded to 2dp"""
    NULL_STRINGS = {'', 'null', 'none', 'nan', 'n/a', 'na', 'nil'}
    mask    = series.astype(str).str.strip().str.lower().isin(NULL_STRINGS)
    cleaned = series.copy().astype(object)
    cleaned[mask] = np.nan
    return pd.to_numeric(cleaned, errors='coerce').round(2)


def add_row_hash(df: pd.DataFrame) -> pd.DataFrame:
    """
    Generate SHA-256 hash of entire row content.
    - Two identical rows produce the same hash -> duplicate detected -> one dropped
    - Two different rows produce different hashes -> both kept
    - Hash becomes PRIMARY KEY in database (row_hash TEXT PRIMARY KEY)
    - PII masking must run BEFORE this so hash is based on masked values
    """
    cols = ['id', 'name', 'address', 'color',
            'created_at', 'last_login', 'is_claimed', 'paid_amount']

    df['row_hash'] = df[cols].astype(str).apply(
        lambda row: hashlib.sha256(
            '|'.join(row.values).encode('utf-8')
        ).hexdigest(),
        axis=1
    )

    # Move row_hash to first column to match DDL definition
    col_order = ['row_hash'] + [c for c in df.columns if c != 'row_hash']
    return df[col_order]


class CSVTransformer(BaseTransformer):

    def transform(self, data: pd.DataFrame) -> dict:
        logger.info(f"[CSVTransformer] Starting transformation of {len(data):,} rows...")
        df = data.copy()

        # Step 1 — normalize null-like strings across all columns
        df = self.normalize_nulls(df)

        # Step 2 — strip whitespace from all string columns
        str_cols = df.select_dtypes(include='object').columns
        df[str_cols] = df[str_cols].apply(lambda col: col.str.strip())

        # Step 3 — type conversion per column
        df['created_at'] = parse_dates_vectorized(df['created_at'])
        df['last_login']  = epochs_to_timestamps(df['last_login'])
        df['is_claimed']  = parse_booleans(df['is_claimed'])
        df['paid_amount'] = parse_numeric(df['paid_amount'])
        df['id']          = pd.to_numeric(df['id'], errors='coerce').astype('Int64')

        # Step 4 — drop rows where id is null
        before = len(df)
        df = df.dropna(subset=['id'])
        if len(df) < before:
            logger.warning(f"[CSVTransformer] Dropped {before-len(df):,} rows with null id")

        # Step 5 — PII masking must happen BEFORE row hash
        # so hash is computed on masked values not original PII
        df = mask_pii_columns(df, ['name', 'address'])

        # Step 6 — generate SHA-256 hash of entire row content
        df = add_row_hash(df)

        # Step 7 — drop fully identical rows based on hash
        before = len(df)
        df = df.drop_duplicates(subset=['row_hash'])
        if len(df) < before:
            logger.warning(f"[CSVTransformer] Dropped {before-len(df):,} fully duplicate rows")

        logger.info(f"[CSVTransformer] Complete -> {len(df):,} clean rows")
        return {'test': df}