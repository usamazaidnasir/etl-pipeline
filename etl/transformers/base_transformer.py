from abc import ABC, abstractmethod
import pandas as pd
import logging

logger = logging.getLogger(__name__)

NULL_STRINGS = {"null", "none", "nan", "n/a", "na", "nil", ""}


class BaseTransformer(ABC):

    @abstractmethod
    def transform(self, data) -> dict:
        """
        Transform raw data into clean DataFrames.
        Returns: dict of {table_name: DataFrame}
        """
        pass

    def normalize_nulls(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Vectorized null normalization — replaces null-like strings with None.
        Fast on millions of rows — no row-by-row loops.
        """
        for col in df.select_dtypes(include="object").columns:
            mask = df[col].str.strip().str.lower().isin(NULL_STRINGS)
            df.loc[mask, col] = None
        return df