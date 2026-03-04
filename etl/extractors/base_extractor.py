"""
Base Extractor
==============
Abstract base class for all data extractors.
To add a new data source (API, S3, database, Excel, etc.),
create a new class that inherits from BaseExtractor and implements extract().

Example:
    class APIExtractor(BaseExtractor):
        def extract(self):
            response = requests.get(self.source_path)
            return pd.DataFrame(response.json())
"""
from abc import ABC, abstractmethod
import os
import pandas as pd
import logging

logger = logging.getLogger(__name__)


class BaseExtractor(ABC):

    def __init__(self, source_path: str):
        self.source_path = source_path
        logger.info(f"[{self.__class__.__name__}] Initialized | source='{source_path}'")

    @abstractmethod
    def extract(self) -> pd.DataFrame:
        """Extract raw data from source. Must return a DataFrame or list."""
        pass

    def validate_source(self) -> bool:
        """Check the source file exists before attempting extraction."""
        if not os.path.exists(self.source_path):
            logger.error(f"[{self.__class__.__name__}] Source not found: '{self.source_path}'")
            return False
        return True
