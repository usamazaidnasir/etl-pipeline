
import hashlib
import logging
import pandas as pd

logger = logging.getLogger(__name__)


def mask_value(value) -> str | None:
    """
    Hash a single value using SHA-256.
    Returns 64-char hex string, or None for null/empty values.
    """
    if value is None:
        return None
    if isinstance(value, float):
        return None
    str_value = str(value).strip()
    if str_value.lower() in ("", "null", "none", "nan", "nat"):
        return None
    return hashlib.sha256(str_value.encode("utf-8")).hexdigest()


def mask_pii_columns(df: pd.DataFrame, columns: list) -> pd.DataFrame:
    """
    Apply SHA-256 masking to a list of columns in a DataFrame.
    Non-existent columns are silently skipped.
    """
    for col in columns:
        if col in df.columns:
            df[col] = df[col].apply(lambda x: mask_value(x) if pd.notna(x) else None)
            logger.info(f"[PII] Masked column: '{col}'")
        else:
            logger.debug(f"[PII] Column not found, skipping: '{col}'")
    return df
