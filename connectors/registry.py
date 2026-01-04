"""Connector registry for auto-discovery and registration."""

import os
import importlib
from typing import List, Dict, Optional
from .base import BaseConnector


class ConnectorRegistry:
    """Registry for managing connectors."""

    def __init__(self):
        """Initialize empty registry."""
        self._connectors: Dict[str, BaseConnector] = {}

    def register(self, connector: BaseConnector) -> None:
        """Register a connector.
        
        Args:
            connector: Connector instance to register
        """
        name = connector.get_name()
        self._connectors[name] = connector

    def get_connector(self, name: str) -> Optional[BaseConnector]:
        """Get a connector by name.
        
        Args:
            name: Connector name
            
        Returns:
            Connector instance or None if not found
        """
        return self._connectors.get(name)

    def get_all_connectors(self) -> List[BaseConnector]:
        """Get all registered connectors.
        
        Returns:
            List of all connector instances
        """
        return list(self._connectors.values())

    def find_connector_for_file(self, file_path: str) -> Optional[BaseConnector]:
        """Find a connector that can handle the given file.
        
        Args:
            file_path: Path to the file
            
        Returns:
            Connector instance or None if no connector supports this file
        """
        file_name = os.path.basename(file_path)
        file_ext = os.path.splitext(file_name)[1]
        
        for connector in self._connectors.values():
            supported = connector.get_supported_files()
            for pattern in supported:
                # Simple pattern matching (supports *.ext and exact matches)
                if pattern.startswith("*."):
                    ext = pattern[1:]  # Remove *
                    if file_ext == ext or file_name.endswith(ext):
                        return connector
                elif file_name == pattern:
                    return connector
        
        return None

    def auto_discover(self, module_path: str = "connectors") -> None:
        """Auto-discover and register connectors from a module.
        
        Args:
            module_path: Python module path to search for connectors
        """
        try:
            module = importlib.import_module(module_path)
            for attr_name in dir(module):
                attr = getattr(module, attr_name)
                if (isinstance(attr, type) and 
                    issubclass(attr, BaseConnector) and 
                    attr != BaseConnector):
                    # Instantiate and register
                    connector = attr()
                    self.register(connector)
        except ImportError:
            # Module not found, skip auto-discovery
            pass


# Global registry instance
_registry = ConnectorRegistry()


def get_registry() -> ConnectorRegistry:
    """Get the global connector registry."""
    return _registry

