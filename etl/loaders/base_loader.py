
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
