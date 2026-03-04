"""
JSON Extractor
==============
Extracts records from a newline-delimited JSON file (NDJSON).
Each line is one JSON object. Invalid lines are skipped with a warning.
"""
import json
import logging
from typing import List, Dict
from etl.extractors.base_extractor import BaseExtractor

logger = logging.getLogger(__name__)


class JSONExtractor(BaseExtractor):
    """Extracts data from a newline-delimited JSON (NDJSON) file."""

    def extract(self) -> List[Dict]:
        if not self.validate_source():
            raise FileNotFoundError(f"JSON file not found: '{self.source_path}'")

        records = []
        skipped = 0

        try:
            with open(self.source_path, "r", encoding="utf-8") as f:
                for line_num, line in enumerate(f, 1):
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        records.append(json.loads(line))
                    except json.JSONDecodeError as e:
                        skipped += 1
                        logger.warning(f"[JSONExtractor] Skipping line {line_num} (invalid JSON): {e}")

            logger.info(
                f"[JSONExtractor] Extracted {len(records)} records "
                f"({skipped} skipped) from '{self.source_path}'"
            )
            return records

        except Exception as e:
            logger.error(f"[JSONExtractor] Extraction failed: {e}")
            raise
