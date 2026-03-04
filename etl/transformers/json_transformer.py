"""
JSON Transformer — Production Ready
=====================================
Handles millions of JSON records efficiently.

PERFORMANCE STRATEGY:
  - Collect raw values in loop, parse entire columns vectorized after
  - Vectorized epoch + ISO + overflowed-seconds timestamp parsing
  - Vectorized date parsing for dob, start, end
  - PII masked with SHA-256 BEFORE date parsing

TABLES PRODUCED:
  users             : one row per user
  telephone_numbers : one row per phone (FK -> users)
  jobs_history      : one row per job   (FK -> users)

PII MASKING STRATEGY:
  users : name, address, username, password, national_id, car_license_plate -> SHA-256
          dob -> year only (e.g. 1990-05-14 -> 1990-01-01) keeps DATE type per spec
  phones: phone_number -> SHA-256
"""
import re
import logging
import pandas as pd
import numpy as np
from typing import List, Dict
from etl.transformers.base_transformer import BaseTransformer
from etl.utils.pii_masker import mask_pii_columns

logger = logging.getLogger(__name__)


def parse_timestamps_vectorized(series: pd.Series) -> pd.Series:
    """
    Vectorized timestamp parsing — handles 3 formats:
      1. Unix epoch integer  : 881885008
      2. Standard ISO string : "2003-09-19T13:43:10"
      3. Overflowed seconds  : "2003-09-19T13:43:1063950217" -> fixed
    """
    result = pd.Series([pd.NaT] * len(series), index=series.index, dtype='datetime64[ns]')

    # Group 1: numeric epoch
    numeric  = pd.to_numeric(series, errors='coerce')
    num_mask = numeric.notna()
    if num_mask.any():
        converted = pd.to_datetime(numeric[num_mask], unit='s', errors='coerce', utc=True)
        result[num_mask] = converted.dt.tz_localize(None).values

    # Group 2: string timestamps
    str_mask = ~num_mask & series.notna() & (series.astype(str).str.strip() != '')
    if str_mask.any():
        str_vals = series[str_mask].astype(str).str.strip()
        # Fix overflowed seconds: "T13:43:1063950217" -> "T13:43:10"
        fixed  = str_vals.str.replace(r'(T\d{2}:\d{2}):(\d{2})\d+', r'\1:\2', regex=True)
        parsed = pd.to_datetime(fixed, errors='coerce', format='mixed')
        result[str_mask] = parsed.values

    return result


def parse_dates_vectorized(series: pd.Series) -> pd.Series:
    """Parse ISO date strings (YYYY-MM-DD) vectorized.
    Returns datetime64[ns] (NaT for nulls) — compatible with PostgreSQL DATE columns.
    Do NOT use .dt.date which creates mixed object dtype that psycopg2 cannot handle.
    """
    return pd.to_datetime(series, errors='coerce', format='%Y-%m-%d')


def mask_dob(series: pd.Series) -> pd.Series:
    """
    Mask date of birth by keeping year only, setting month/day to 01-01.
    e.g. 1990-05-14 -> 1990-01-01

    This satisfies BOTH requirements:
      - dob must be of type DATE (per spec)
      - PII must be masked (exact birthday hidden, year retained for analytics)
    """
    parsed = pd.to_datetime(series, errors='coerce', format='%Y-%m-%d')
    masked = parsed.dt.year.apply(
        lambda y: f"{int(y)}-01-01" if pd.notna(y) else None
    )
    return pd.to_datetime(masked, errors='coerce', format='%Y-%m-%d')


class JSONTransformer(BaseTransformer):
    """Transforms raw JSON records into 3 normalized tables."""

    def transform(self, data: List[Dict]) -> dict:
        logger.info(f"[JSONTransformer] Starting transformation of {len(data):,} records...")

        users_rows = []
        phone_rows = []
        job_rows   = []

        for record in data:
            user_id = record.get('user_id')
            if not user_id:
                logger.warning("[JSONTransformer] Record missing user_id — skipping")
                continue

            details = record.get('user_details', {}) or {}

            # Collect raw values — parsed vectorized after DataFrame creation
            users_rows.append({
                'user_id':           user_id,
                'name':              details.get('name'),
                'dob':               details.get('dob'),
                'address':           details.get('address'),
                'username':          details.get('username'),
                'password':          details.get('password'),
                'national_id':       details.get('national_id'),
                'created_at':        record.get('created_at'),
                'updated_at':        record.get('updated_at'),
                'logged_at':         record.get('logged_at'),
                'is_active':         record.get('is_active'),
                'car_license_plate': record.get('car_license_plate'),
                'car_brand':         record.get('car_brand'),
            })

            for phone in details.get('telephone_numbers', []):
                phone_rows.append({'user_id': user_id, 'phone_number': phone})

            for job in record.get('jobs_history', []):
                job_rows.append({
                    'id':          job.get('id'),
                    'user_id':     user_id,
                    'occupation':  job.get('occupation'),
                    'employer':    job.get('employer'),
                    'is_fulltime': job.get('is_fulltime'),
                    'start':       job.get('start'),
                    'end':         job.get('end'),
                })

        # Build DataFrames
        users_df  = pd.DataFrame(users_rows)
        phones_df = pd.DataFrame(phone_rows)
        jobs_df   = pd.DataFrame(job_rows)

        # ── Step 1: Mask dob — year only, valid DATE (1990-05-14 -> 1990-01-01) ──
        users_df['dob'] = mask_dob(users_df['dob'])

        # ── Step 2: Mask remaining PII columns with SHA-256 ──
        users_df  = mask_pii_columns(users_df, [
            'name', 'address', 'username',
            'password', 'national_id', 'car_license_plate',
        ])
        phones_df = mask_pii_columns(phones_df, ['phone_number'])

        # ── Step 3: Surrogate PK for telephone_numbers ──
        if not phones_df.empty:
            phones_df.insert(0, 'id', range(1, len(phones_df) + 1))

        # ── Step 4: Vectorized timestamp parsing ──
        for col in ['created_at', 'updated_at', 'logged_at']:
            users_df[col] = parse_timestamps_vectorized(users_df[col])

        # ── Step 5: Vectorized date parsing for jobs ──
        # dob already datetime64[ns] from mask_dob — no need to reparse
        for col in ['start', 'end']:
            jobs_df[col] = parse_dates_vectorized(jobs_df[col])

        logger.info(
            f"[JSONTransformer] Done -> "
            f"users={len(users_df):,}, "
            f"telephone_numbers={len(phones_df):,}, "
            f"jobs_history={len(jobs_df):,}"
        )

        return {
            'users':             users_df,
            'telephone_numbers': phones_df,
            'jobs_history':      jobs_df,
        }