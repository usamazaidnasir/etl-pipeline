"""
JSON Transformer
================
Flattens nested JSON records into 3 normalized relational tables:
  - users             (one row per user)
  - telephone_numbers (one row per phone number, FK -> users)
  - jobs_history      (one row per job, FK -> users)

Data quality issues handled:
  - created_at / updated_at : malformed ISO timestamps with overflowed seconds
  - logged_at               : Unix epoch integer -> timestamp
  - dob / start / end       : ISO date strings -> Python date objects
  - Missing optional fields : address, dob, is_active, car fields -> None
  - telephone_numbers array : exploded into individual rows
  - jobs_history array      : exploded into individual rows

PII masked (SHA-256): name, dob, address, username, password, national_id,
                      car_license_plate, phone_number
"""
import re
import logging
from datetime import datetime, timezone, date
from typing import List, Dict, Optional
import pandas as pd
from etl.transformers.base_transformer import BaseTransformer
from etl.utils.pii_masker import mask_pii_columns

logger = logging.getLogger(__name__)


def parse_malformed_timestamp(value) -> Optional[datetime]:
    """
    Parse timestamps that may be:
      - Unix epoch integers (e.g. 881885008)
      - Valid ISO strings (e.g. "2020-01-15T10:30:00")
      - Malformed ISO with overflowed seconds (e.g. "2003-09-19T13:43:1063950217")

    Strategy for overflow: truncate seconds string to first 2 chars mod 60.
    """
    if value is None:
        return None

    # Unix epoch integer
    if isinstance(value, (int, float)):
        try:
            return datetime.fromtimestamp(int(value), tz=timezone.utc).replace(tzinfo=None)
        except (OSError, OverflowError, ValueError):
            return None

    if not isinstance(value, str):
        return None

    value = value.strip()

    # Try standard ISO parse first
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        pass

    # Fix overflowed seconds: "2003-09-19T13:43:1063950217" -> "2003-09-19T13:43:10"
    match = re.match(r"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}):(\d+)", value)
    if match:
        base = match.group(1)
        seconds = int(match.group(2)[:2]) % 60
        try:
            return datetime.strptime(f"{base}:{seconds:02d}", "%Y-%m-%dT%H:%M:%S")
        except ValueError:
            pass

    logger.warning(f"[JSONTransformer] Unparseable timestamp: '{value}' -> NULL")
    return None


def parse_date_field(value: str) -> Optional[date]:
    """Parse an ISO date string (YYYY-MM-DD) to a Python date object."""
    if not value or not isinstance(value, str):
        return None
    try:
        return datetime.strptime(value.strip(), "%Y-%m-%d").date()
    except ValueError:
        logger.warning(f"[JSONTransformer] Unparseable date: '{value}' -> NULL")
        return None


class JSONTransformer(BaseTransformer):
    """Transforms raw JSON records into 3 normalized tables."""

    def transform(self, data: List[Dict]) -> dict:
        logger.info(f"[JSONTransformer] Starting transformation of {len(data)} records...")

        users_rows  = []
        phone_rows  = []
        job_rows    = []

        for record in data:
            user_id = record.get("user_id")
            if not user_id:
                logger.warning("[JSONTransformer] Record missing user_id — skipping")
                continue

            details = record.get("user_details", {})

            # ── users ─────────────────────────────────────────────────
            users_rows.append({
                "user_id":           user_id,
                "name":              details.get("name"),
                "dob":               parse_date_field(details.get("dob")),
                "address":           details.get("address"),
                "username":          details.get("username"),
                "password":          details.get("password"),
                "national_id":       details.get("national_id"),
                "created_at":        parse_malformed_timestamp(record.get("created_at")),
                "updated_at":        parse_malformed_timestamp(record.get("updated_at")),
                "logged_at":         parse_malformed_timestamp(record.get("logged_at")),
                "is_active":         record.get("is_active"),
                "car_license_plate": record.get("car_license_plate"),
                "car_brand":         record.get("car_brand"),
            })

            # ── telephone_numbers ──────────────────────────────────────
            for phone in details.get("telephone_numbers", []):
                phone_rows.append({
                    "user_id":      user_id,
                    "phone_number": phone,
                })

            # ── jobs_history ───────────────────────────────────────────
            for job in record.get("jobs_history", []):
                job_rows.append({
                    "id":          job.get("id"),
                    "user_id":     user_id,
                    "occupation":  job.get("occupation"),
                    "employer":    job.get("employer"),
                    "is_fulltime": job.get("is_fulltime"),
                    "start":       parse_date_field(job.get("start")),
                    "end":         parse_date_field(job.get("end")),
                })

        # Build DataFrames
        users_df  = pd.DataFrame(users_rows)
        phones_df = pd.DataFrame(phone_rows)
        jobs_df   = pd.DataFrame(job_rows)

        # Add surrogate PK for telephone_numbers
        phones_df.insert(0, "id", range(1, len(phones_df) + 1))

        # Mask PII
        users_df  = mask_pii_columns(users_df, [
            "name", "dob", "address", "username",
            "password", "national_id", "car_license_plate",
        ])
        phones_df = mask_pii_columns(phones_df, ["phone_number"])

        logger.info(
            f"[JSONTransformer] Done -> "
            f"users={len(users_df)}, "
            f"telephone_numbers={len(phones_df)}, "
            f"jobs_history={len(jobs_df)}"
        )
        return {
            "users":             users_df,
            "telephone_numbers": phones_df,
            "jobs_history":      jobs_df,
        }
