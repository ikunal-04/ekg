"""Query engine for graph traversal and analysis."""

from typing import List, Dict, Any, Optional, Set
from .storage import GraphStorage


class QueryEngine:
    """Query engine for traversing and querying the knowledge graph."""

    def __init__(self, storage: GraphStorage):
        """Initialize query engine with graph storage.
        
        Args:
            storage: GraphStorage instance
        """
        self.storage = storage

    def get_node(self, node_id: str) -> Optional[Dict[str, Any]]:
        """Retrieve a single node by ID.
        
        Args:
            node_id: Node ID to retrieve
            
        Returns:
            Node dictionary or None if not found
        """
        return self.storage.get_node(node_id)

    def get_nodes(self, node_type: Optional[str] = None, 
                  filters: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        """Retrieve nodes by type and optional filters.
        
        Args:
            node_type: Filter by node type
            filters: Additional property filters
            
        Returns:
            List of node dictionaries
        """
        return self.storage.get_nodes(node_type, filters)

    def downstream(self, node_id: str, edge_types: Optional[List[str]] = None) -> List[Dict[str, Any]]:
        """Get all transitive dependencies (downstream) of a node.
        
        Traverses outgoing edges to find all nodes that the given node depends on.
        
        Args:
            node_id: Starting node ID
            edge_types: Optional list of edge types to follow (None = all types)
            
        Returns:
            List of downstream node dictionaries
        """
        if not self.storage.driver:
            raise RuntimeError("Storage not connected")

        # Build relationship pattern
        if edge_types:
            rel_pattern = "|".join([self._sanitize_rel_type(et) for et in edge_types])
            rel_clause = f"-[r:{rel_pattern}*]->"
        else:
            rel_clause = "-[*]->"

        query = f"""
        MATCH (start:Node {{id: $node_id}})
        MATCH path = (start){rel_clause}(end:Node)
        WHERE start <> end
        RETURN DISTINCT end
        """

        with self.storage.driver.session() as session:
            result = session.run(query, node_id=node_id)
            nodes = []
            for record in result:
                node = dict(record["end"])
                nodes.append({
                    "id": node.get("id"),
                    "type": node.get("type"),
                    "name": node.get("name"),
                    "properties": {k: v for k, v in node.items() 
                                 if k not in ["id", "type", "name"]}
                })
            return nodes

    def upstream(self, node_id: str, edge_types: Optional[List[str]] = None) -> List[Dict[str, Any]]:
        """Get all transitive dependents (upstream) of a node.
        
        Traverses incoming edges to find all nodes that depend on the given node.
        
        Args:
            node_id: Starting node ID
            edge_types: Optional list of edge types to follow (None = all types)
            
        Returns:
            List of upstream node dictionaries
        """
        if not self.storage.driver:
            raise RuntimeError("Storage not connected")

        # Build relationship pattern (reverse direction)
        if edge_types:
            rel_pattern = "|".join([self._sanitize_rel_type(et) for et in edge_types])
            rel_clause = f"<-[r:{rel_pattern}*]-"
        else:
            rel_clause = "<-[*]-"

        query = f"""
        MATCH (start:Node {{id: $node_id}})
        MATCH path = (start){rel_clause}(end:Node)
        WHERE start <> end
        RETURN DISTINCT end
        """

        with self.storage.driver.session() as session:
            result = session.run(query, node_id=node_id)
            nodes = []
            for record in result:
                node = dict(record["end"])
                nodes.append({
                    "id": node.get("id"),
                    "type": node.get("type"),
                    "name": node.get("name"),
                    "properties": {k: v for k, v in node.items() 
                                 if k not in ["id", "type", "name"]}
                })
            return nodes

    def blast_radius(self, node_id: str) -> Dict[str, Any]:
        """Calculate full blast radius (impact analysis) of a node.
        
        Combines upstream (what breaks), downstream (what it depends on), 
        and affected teams.
        
        Args:
            node_id: Node ID to analyze
            
        Returns:
            Dictionary with 'upstream', 'downstream', 'affected_teams', and 'node' keys
        """
        node = self.get_node(node_id)
        if not node:
            return {
                "node": None,
                "upstream": [],
                "downstream": [],
                "affected_teams": []
            }

        upstream_nodes = self.upstream(node_id)
        downstream_nodes = self.downstream(node_id)

        # Find affected teams
        affected_teams = set()
        
        # Add team from the node itself
        node_team = node.get("properties", {}).get("team")
        if node_team:
            affected_teams.add(node_team)

        # Add teams from upstream nodes
        for up_node in upstream_nodes:
            team = up_node.get("properties", {}).get("team")
            if team:
                affected_teams.add(team)
            # Also check if it's a team node
            if up_node.get("type") == "team":
                affected_teams.add(up_node.get("name"))

        # Add teams from downstream nodes
        for down_node in downstream_nodes:
            team = down_node.get("properties", {}).get("team")
            if team:
                affected_teams.add(team)
            # Also check if it's a team node
            if down_node.get("type") == "team":
                affected_teams.add(down_node.get("name"))

        # Get full team information
        team_nodes = []
        for team_name in affected_teams:
            team_id = f"team:{team_name}"
            team_node = self.get_node(team_id)
            if team_node:
                team_nodes.append(team_node)

        return {
            "node": node,
            "upstream": upstream_nodes,
            "downstream": downstream_nodes,
            "affected_teams": team_nodes
        }

    def path(self, from_id: str, to_id: str, 
             edge_types: Optional[List[str]] = None) -> Optional[List[Dict[str, Any]]]:
        """Find shortest path between two nodes.
        
        Args:
            from_id: Source node ID
            to_id: Target node ID
            edge_types: Optional list of edge types to follow
            
        Returns:
            List of nodes in the path, or None if no path exists
        """
        if not self.storage.driver:
            raise RuntimeError("Storage not connected")

        # Build relationship pattern
        if edge_types:
            rel_pattern = "|".join([self._sanitize_rel_type(et) for et in edge_types])
            rel_clause = f"-[r:{rel_pattern}*]->"
        else:
            rel_clause = "-[*]->"

        query = f"""
        MATCH (start:Node {{id: $from_id}}), (end:Node {{id: $to_id}})
        MATCH path = shortestPath((start){rel_clause}(end))
        RETURN path
        LIMIT 1
        """

        with self.storage.driver.session() as session:
            result = session.run(query, from_id=from_id, to_id=to_id)
            record = result.single()
            
            if not record:
                return None

            path = record["path"]
            nodes = []
            
            # Extract nodes from path
            for node in path.nodes:
                node_dict = dict(node)
                nodes.append({
                    "id": node_dict.get("id"),
                    "type": node_dict.get("type"),
                    "name": node_dict.get("name"),
                    "properties": {k: v for k, v in node_dict.items() 
                                 if k not in ["id", "type", "name"]}
                })
            
            return nodes

    def get_owner(self, node_id: str) -> Optional[Dict[str, Any]]:
        """Find the owning team for a node.
        
        Args:
            node_id: Node ID to find owner for
            
        Returns:
            Team node dictionary or None if not found
        """
        if not self.storage.driver:
            raise RuntimeError("Storage not connected")

        # First check if node has team property
        node = self.get_node(node_id)
        if node:
            team_name = node.get("properties", {}).get("team")
            if team_name:
                team_id = f"team:{team_name}"
                team_node = self.get_node(team_id)
                if team_node:
                    return team_node

        # Otherwise, look for ownership relationship
        query = """
        MATCH (team:Node {type: 'team'})-[r:OWNS]->(node:Node {id: $node_id})
        RETURN team
        LIMIT 1
        """

        with self.storage.driver.session() as session:
            result = session.run(query, node_id=node_id)
            record = result.single()
            
            if record:
                team = dict(record["team"])
                return {
                    "id": team.get("id"),
                    "type": team.get("type"),
                    "name": team.get("name"),
                    "properties": {k: v for k, v in team.items() 
                                 if k not in ["id", "type", "name"]}
                }

        return None

    def _sanitize_rel_type(self, edge_type: str) -> str:
        """Sanitize edge type for Neo4j relationship type.
        
        Neo4j relationship types must be uppercase and use underscores.
        """
        return edge_type.upper().replace("-", "_").replace(" ", "_")

