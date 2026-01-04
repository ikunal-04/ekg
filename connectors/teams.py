"""Teams connector for parsing teams.yaml files."""

import yaml
from typing import List, Dict, Any
from .base import BaseConnector


class TeamsConnector(BaseConnector):
    """Connector for parsing teams.yaml configuration files."""

    def parse(self, file_path: str) -> Dict[str, List[Dict[str, Any]]]:
        """Parse teams.yaml file.
        
        Args:
            file_path: Path to teams.yaml file
            
        Returns:
            Dictionary with 'nodes' and 'edges' keys
        """
        with open(file_path, 'r') as f:
            data = yaml.safe_load(f)

        if not data or 'teams' not in data:
            return {"nodes": [], "edges": []}

        nodes = []
        edges = []
        teams = data.get('teams', [])

        for team in teams:
            team_name = team.get('name', '')
            if not team_name:
                continue

            # Create team node
            team_id = f"team:{team_name}"
            nodes.append({
                "id": team_id,
                "type": "team",
                "name": team_name,
                "properties": {
                    "lead": team.get('lead', ''),
                    "slack_channel": team.get('slack_channel', ''),
                    "pagerduty_schedule": team.get('pagerduty_schedule', '')
                }
            })

            # Create ownership relationships
            owns = team.get('owns', [])
            for owned_item in owns:
                # Try to determine the type of the owned item based on naming patterns
                # This is a heuristic - the actual node might be created by docker-compose connector
                node_id = None
                
                # Common patterns: service names, database names (ending in -db), cache names
                if owned_item.endswith('-db') or 'database' in owned_item.lower():
                    node_id = f"database:{owned_item}"
                elif owned_item.endswith('-main') or 'redis' in owned_item.lower() or 'cache' in owned_item.lower():
                    node_id = f"cache:{owned_item}"
                else:
                    # Default to service
                    node_id = f"service:{owned_item}"
                
                # Create edge (will only be created if target node exists in graph)
                edges.append({
                    "id": f"edge:{team_name}-owns-{owned_item}",
                    "type": "owns",
                    "source": team_id,
                    "target": node_id,
                    "properties": {}
                })

        return {"nodes": nodes, "edges": edges}

    def get_name(self) -> str:
        """Return connector name."""
        return "teams"

    def get_supported_files(self) -> List[str]:
        """Return supported file patterns."""
        return ["teams.yaml", "teams.yml"]

