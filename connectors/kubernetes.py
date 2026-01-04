"""Kubernetes connector for parsing k8s-deployments.yaml files."""

import yaml
from typing import List, Dict, Any
from urllib.parse import urlparse
from .base import BaseConnector


class KubernetesConnector(BaseConnector):
    """Connector for parsing Kubernetes deployment configuration files."""

    def parse(self, file_path: str) -> Dict[str, List[Dict[str, Any]]]:
        """Parse k8s-deployments.yaml file.
        
        Args:
            file_path: Path to k8s-deployments.yaml file
            
        Returns:
            Dictionary with 'nodes' and 'edges' keys
        """
        with open(file_path, 'r') as f:
            documents = list(yaml.safe_load_all(f))

        nodes = []
        edges = []
        deployments = {}
        services = {}

        for doc in documents:
            if not doc:
                continue

            kind = doc.get('kind', '')
            metadata = doc.get('metadata', {})
            name = metadata.get('name', '')
            namespace = metadata.get('namespace', 'default')

            if kind == 'Deployment':
                deployments[name] = {
                    'name': name,
                    'namespace': namespace,
                    'metadata': metadata,
                    'spec': doc.get('spec', {}),
                    'labels': metadata.get('labels', {})
                }
            elif kind == 'Service':
                services[name] = {
                    'name': name,
                    'namespace': namespace,
                    'metadata': metadata,
                    'spec': doc.get('spec', {})
                }

        # Process deployments
        for name, deployment in deployments.items():
            labels = deployment.get('labels', {})
            team = labels.get('team', '')
            
            # Create service node (merge with existing if exists)
            node_id = f"service:{name}"
            properties = {
                'namespace': deployment['namespace'],
                'replicas': deployment['spec'].get('replicas', 1),
                'team': team
            }
            
            # Extract image
            containers = deployment['spec'].get('template', {}).get('spec', {}).get('containers', [])
            if containers:
                container = containers[0]
                if 'image' in container:
                    properties['image'] = container['image']
                
                # Extract environment variables
                env_vars = {}
                for env in container.get('env', []):
                    if isinstance(env, dict):
                        env_name = env.get('name', '')
                        env_value = env.get('value', '')
                        if env_value:
                            env_vars[env_name] = env_value
                        elif 'valueFrom' in env:
                            # Handle secretKeyRef
                            properties[f'{env_name}_from_secret'] = True
                
                # Extract service dependencies from environment variables
                for env_name, env_value in env_vars.items():
                    if env_name.endswith('_URL') or env_name.endswith('_SERVICE_URL'):
                        target_service = self._extract_service_from_url(env_value)
                        if target_service:
                            target_id = f"service:{target_service}"
                            edges.append({
                                "id": f"edge:{name}-calls-{target_service}",
                                "type": "calls",
                                "source": node_id,
                                "target": target_id,
                                "properties": {
                                    "via": env_name,
                                    "source": "kubernetes"
                                }
                            })
                    
                    # Extract database connections
                    if env_name == 'DATABASE_URL':
                        db_name = self._extract_database_from_url(env_value)
                        if db_name:
                            db_id = f"database:{db_name}"
                            edges.append({
                                "id": f"edge:{name}-uses-{db_name}",
                                "type": "uses",
                                "source": node_id,
                                "target": db_id,
                                "properties": {
                                    "connection_type": "database",
                                    "source": "kubernetes"
                                }
                            })
                
                # Extract resources
                resources = container.get('resources', {})
                if resources:
                    requests = resources.get('requests', {})
                    limits = resources.get('limits', {})
                    for key, value in requests.items():
                        properties[f'resource_requests_{key}'] = value
                    for key, value in limits.items():
                        properties[f'resource_limits_{key}'] = value

            nodes.append({
                "id": node_id,
                "type": "service",
                "name": name,
                "properties": properties
            })

        # Process services (create service nodes if they don't exist as deployments)
        for name, service in services.items():
            node_id = f"service:{name}"
            
            # Check if node already exists
            existing_node = next((n for n in nodes if n['id'] == node_id), None)
            
            if not existing_node:
                # Create new service node
                properties = {
                    'namespace': service['namespace'],
                    'type': 'kubernetes-service'
                }
                
                # Extract port
                ports = service['spec'].get('ports', [])
                if ports:
                    properties['port'] = ports[0].get('port')
                
                nodes.append({
                    "id": node_id,
                    "type": "service",
                    "name": name,
                    "properties": properties
                })

        return {"nodes": nodes, "edges": edges}

    def _extract_service_from_url(self, url: str) -> str:
        """Extract service name from Kubernetes service URL.
        
        Examples:
        - http://payment-service.ecommerce.svc.cluster.local:8083 -> payment-service
        - payment-service.ecommerce.svc.cluster.local -> payment-service
        """
        try:
            # Handle URLs with protocol
            if '://' in url:
                parsed = urlparse(url)
                hostname = parsed.hostname or parsed.netloc.split(':')[0]
            else:
                hostname = url.split(':')[0]
            
            # Kubernetes service names are typically: service-name.namespace.svc.cluster.local
            # Extract just the service name (first part)
            service_name = hostname.split('.')[0]
            return service_name
        except Exception:
            return ""

    def _extract_database_from_url(self, db_url: str) -> str:
        """Extract database name from DATABASE_URL."""
        try:
            parsed = urlparse(db_url)
            path = parsed.path.lstrip('/')
            if path:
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

    def get_name(self) -> str:
        """Return connector name."""
        return "kubernetes"

    def get_supported_files(self) -> List[str]:
        """Return supported file patterns."""
        return ["k8s-deployments.yaml", "k8s-deployments.yml", "deployment.yaml", "deployment.yml"]

