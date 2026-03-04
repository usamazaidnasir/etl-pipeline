"""
CSV Extractor
=============
Extracts raw data from a CSV or TSV file into a pandas DataFrame.
All values are read as strings to preserve raw dirty data for the transformer.
"""
import pandas as pd
import logging
from etl.extractors.base_extractor import BaseExtractor

logger = logging.getLogger(__name__)


class CSVExtractor(BaseExtractor):
    """Extracts data from a delimiter-separated file (CSV or TSV)."""

    def __init__(self, source_path: str, delimiter: str = "\t"):
        super().__init__(source_path)
        self.delimiter = delimiter

    def extract(self) -> pd.DataFrame:
        if not self.validate_source():
            raise FileNotFoundError(f"CSV file not found: '{self.source_path}'")
        try:
            df = pd.read_csv(
                self.source_path,
                delimiter=self.delimiter,
                dtype=str,          # Read everything as string - transformer handles types
                keep_default_na=False,  # Don't auto-convert 'NA' etc
            )
            logger.info(f"[CSVExtractor] Extracted {len(df)} rows, {len(df.columns)} columns")
            return df
        except Exception as e:
            logger.error(f"[CSVExtractor] Extraction failed: {e}")
            raise
