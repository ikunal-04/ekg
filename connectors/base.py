"""Base connector interface for parsing configuration files."""

from abc import ABC, abstractmethod
from typing import List, Dict, Any


class BaseConnector(ABC):
    """Abstract base class for all connectors."""

    @abstractmethod
    def parse(self, file_path: str) -> Dict[str, List[Dict[str, Any]]]:
        """Parse a configuration file and return nodes and edges.
        
        Args:
            file_path: Path to the configuration file to parse
            
        Returns:
            Dictionary with 'nodes' and 'edges' keys, each containing a list
            of node/edge dictionaries matching the standard format:
            
            Node format:
            {
                "id": "type:name",
                "type": "service|database|cache|team|...",
                "name": "name",
                "properties": {...}
            }
            
            Edge format:
            {
                "id": "edge:source-target",
                "type": "calls|depends_on|uses|owns|...",
                "source": "type:source-name",
                "target": "type:target-name",
                "properties": {...}
            }
        """
        pass

    @abstractmethod
    def get_name(self) -> str:
        """Return the name of this connector."""
        pass

    @abstractmethod
    def get_supported_files(self) -> List[str]:
        """Return list of file patterns this connector supports (e.g., ['*.yaml', '*.yml'])."""
        pass

