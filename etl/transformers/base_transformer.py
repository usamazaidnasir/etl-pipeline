"""
Base Transformer
================
Abstract base class for all data transformers.
To add transformation logic for a new source, inherit from BaseTransformer
and implement transform(). Return a dict of {table_name: DataFrame}.

Example:
    class ExcelTransformer(BaseTransformer):
        def transform(self, data):
            # your logic
            return {"my_table": cleaned_df}
"""
from abc import ABC, abstractmethod
import pandas as pd
import logging

logger = logging.getLogger(__name__)


class BaseTransformer(ABC):

    @abstractmethod
    def transform(self, data) -> dict:
        """
        Transform raw data into clean DataFrames.
        Returns: dict of {table_name: DataFrame}
        """
        pass

    def normalize_nulls(self, df: pd.DataFrame) -> pd.DataFrame:
        """Replace common null-like string representations with pd.NA."""
        null_strings = {"null", "none", "nan", "n/a", "na", ""}
        for col in df.select_dtypes(include="object").columns:
            df[col] = df[col].apply(
                lambda x: pd.NA if isinstance(x, str) and x.strip().lower() in null_strings else x
            )
        return df
