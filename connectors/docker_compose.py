"""Docker Compose connector for parsing docker-compose.yml files."""

import yaml
import re
from typing import List, Dict, Any
from urllib.parse import urlparse
from .base import BaseConnector


class DockerComposeConnector(BaseConnector):
    """Connector for parsing Docker Compose configuration files."""

    def parse(self, file_path: str) -> Dict[str, List[Dict[str, Any]]]:
        """Parse docker-compose.yml file.
        
        Args:
            file_path: Path to docker-compose.yml file
            
        Returns:
            Dictionary with 'nodes' and 'edges' keys
        """
        with open(file_path, 'r') as f:
            data = yaml.safe_load(f)

        if not data or 'services' not in data:
            return {"nodes": [], "edges": []}

        nodes = []
        edges = []
        services = data.get('services', {})

        for service_name, service_config in services.items():
            # Determine node type
            node_type = self._determine_node_type(service_config, service_name)
            
            # Extract properties
            properties = self._extract_properties(service_config, service_name)
            
            # Create node
            node_id = f"{node_type}:{service_name}"
            nodes.append({
                "id": node_id,
                "type": node_type,
                "name": service_name,
                "properties": properties
            })

            # Extract dependencies from depends_on
            depends_on = service_config.get('depends_on', [])
            if isinstance(depends_on, list):
                for dep in depends_on:
                    dep_type = self._get_node_type_for_service(dep, services)
                    dep_id = f"{dep_type}:{dep}"
                    edges.append({
                        "id": f"edge:{service_name}-depends_on-{dep}",
                        "type": "depends_on",
                        "source": node_id,
                        "target": dep_id,
                        "properties": {}
                    })

            # Extract service calls from environment variables
            env_vars = service_config.get('environment', [])
            if isinstance(env_vars, list):
                env_dict = {}
                for env in env_vars:
                    if isinstance(env, str) and '=' in env:
                        key, value = env.split('=', 1)
                        env_dict[key] = value
                env_vars = env_dict
            elif not isinstance(env_vars, dict):
                env_vars = {}

            # Parse environment variables for service URLs
            for env_key, env_value in env_vars.items():
                if env_key.endswith('_URL') or env_key.endswith('_SERVICE_URL'):
                    target_service = self._extract_service_from_url(env_value)
                    if target_service:
                        # Check if target exists in services
                        if target_service in services:
                            target_type = self._get_node_type_for_service(target_service, services)
                            target_id = f"{target_type}:{target_service}"
                            edges.append({
                                "id": f"edge:{service_name}-calls-{target_service}",
                                "type": "calls",
                                "source": node_id,
                                "target": target_id,
                                "properties": {"via": env_key}
                            })

            # Extract database connections from DATABASE_URL
            db_url = env_vars.get('DATABASE_URL')
            if db_url:
                db_name = self._extract_database_from_url(db_url)
                if db_name:
                    db_id = f"database:{db_name}"
                    edges.append({
                        "id": f"edge:{service_name}-uses-{db_name}",
                        "type": "uses",
                        "source": node_id,
                        "target": db_id,
                        "properties": {"connection_type": "database"}
                    })

            # Extract cache connections from REDIS_URL
            redis_url = env_vars.get('REDIS_URL')
            if redis_url:
                cache_name = self._extract_cache_from_url(redis_url)
                if cache_name:
                    cache_id = f"cache:{cache_name}"
                    edges.append({
                        "id": f"edge:{service_name}-uses-{cache_name}",
                        "type": "uses",
                        "source": node_id,
                        "target": cache_id,
                        "properties": {"connection_type": "cache"}
                    })

        return {"nodes": nodes, "edges": edges}

    def _determine_node_type(self, service_config: Dict, service_name: str) -> str:
        """Determine the node type from service configuration."""
        labels = service_config.get('labels', {})
        if isinstance(labels, list):
            labels = {label.split('=')[0]: label.split('=')[1] if '=' in label else True 
                     for label in labels if isinstance(label, str)}
        
        if labels.get('type') == 'database':
            return 'database'
        elif labels.get('type') == 'cache':
            return 'cache'
        else:
            return 'service'

    def _get_node_type_for_service(self, service_name: str, services: Dict) -> str:
        """Get node type for a service name."""
        if service_name in services:
            return self._determine_node_type(services[service_name], service_name)
        # Default assumption
        if 'db' in service_name.lower() or 'database' in service_name.lower():
            return 'database'
        elif 'redis' in service_name.lower() or 'cache' in service_name.lower():
            return 'cache'
        return 'service'

    def _extract_properties(self, service_config: Dict, service_name: str) -> Dict[str, Any]:
        """Extract properties from service configuration."""
        properties = {}
        
        # Extract labels
        labels = service_config.get('labels', {})
        if isinstance(labels, list):
            # Handle list format: ["key=value", "key2=value2"]
            label_dict = {}
            for label in labels:
                if isinstance(label, str) and '=' in label:
                    key, value = label.split('=', 1)
                    label_dict[key] = value
                elif isinstance(label, str):
                    label_dict[label] = True
            labels = label_dict
        elif not isinstance(labels, dict):
            labels = {}

        # Add label properties
        for key, value in labels.items():
            properties[key] = value

        # Extract ports
        ports = service_config.get('ports', [])
        if ports:
            # Extract first port mapping
            if isinstance(ports[0], str) and ':' in ports[0]:
                host_port = ports[0].split(':')[0]
                properties['port'] = int(host_port) if host_port.isdigit() else host_port
            elif isinstance(ports[0], dict):
                properties['port'] = ports[0].get('published', ports[0].get('target'))

        # Extract image
        if 'image' in service_config:
            properties['image'] = service_config['image']

        # Extract build context
        if 'build' in service_config:
            properties['build'] = service_config['build']

        return properties

    def _extract_service_from_url(self, url: str) -> str:
        """Extract service name from URL (e.g., http://auth-service:8081 -> auth-service)."""
        try:
            parsed = urlparse(url)
            hostname = parsed.hostname or parsed.netloc.split(':')[0]
            # Remove port if present
            service_name = hostname.split(':')[0]
            # Remove common prefixes/suffixes
            service_name = service_name.replace('http://', '').replace('https://', '')
            return service_name
        except Exception:
            return ""

    def _extract_database_from_url(self, db_url: str) -> str:
        """Extract database name from DATABASE_URL."""
        try:
            parsed = urlparse(db_url)
            # Database name is usually in the path
            path = parsed.path.lstrip('/')
            if path:
                # Remove query params if any
                db_name = path.split('?')[0]
                # Try to match known database service names
                if 'users' in db_name.lower():
                    return 'users-db'
                elif 'orders' in db_name.lower():
                    return 'orders-db'
                elif 'payments' in db_name.lower():
                    return 'payments-db'
                elif 'inventory' in db_name.lower():
                    return 'inventory-db'
                return db_name
        except Exception:
            pass
        return ""

    def _extract_cache_from_url(self, redis_url: str) -> str:
        """Extract cache name from REDIS_URL."""
        try:
            parsed = urlparse(redis_url)
            hostname = parsed.hostname or parsed.netloc.split(':')[0]
            # Match known cache names
            if 'redis-main' in hostname or 'redis' in hostname.lower():
                return 'redis-main'
            return hostname
        except Exception:
            return ""

    def get_name(self) -> str:
        """Return connector name."""
        return "docker-compose"

    def get_supported_files(self) -> List[str]:
        """Return supported file patterns."""
        return ["docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml"]

