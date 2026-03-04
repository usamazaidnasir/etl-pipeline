"""
Base Loader
===========
Abstract base class for all data loaders.
To add a new destination (S3, BigQuery, Snowflake, Azure Blob, etc.),
create a new class that inherits from BaseLoader and implements load().

Example:
    class S3Loader(BaseLoader):
        def load(self, tables: dict):
            for name, df in tables.items():
                df.to_parquet(f"s3://my-bucket/{name}.parquet")
"""
from abc import ABC, abstractmethod
import logging

logger = logging.getLogger(__name__)


class BaseLoader(ABC):

    @abstractmethod
    def load(self, tables: dict) -> None:
        """
        Load a dict of {table_name: DataFrame} into the destination.
        Args:
            tables: dict mapping table name -> pandas DataFrame
        """
        pass
