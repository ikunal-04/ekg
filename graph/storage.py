"""Graph storage layer using Neo4j."""

import os
from typing import Dict, List, Optional, Any
from neo4j import GraphDatabase, Driver
from dotenv import load_dotenv

load_dotenv()


class GraphStorage:
    """Neo4j-based graph storage for EKG nodes and edges."""

    def __init__(self, uri: Optional[str] = None, user: Optional[str] = None, 
                 password: Optional[str] = None):
        """Initialize Neo4j connection.
        
        Args:
            uri: Neo4j connection URI (defaults to env var or bolt://localhost:7687)
            user: Neo4j username (defaults to env var or 'neo4j')
            password: Neo4j password (defaults to env var or 'password')
        """
        self.uri = uri or os.getenv("NEO4J_URI", "bolt://localhost:7687")
        self.user = user or os.getenv("NEO4J_USER", "neo4j")
        self.password = password or os.getenv("NEO4J_PASSWORD", "password")
        self.driver: Optional[Driver] = None

    def connect(self) -> None:
        """Establish connection to Neo4j."""
        try:
            self.driver = GraphDatabase.driver(self.uri, auth=(self.user, self.password))
            # Verify connection
            with self.driver.session() as session:
                session.run("RETURN 1")
            print(f"Connected to Neo4j at {self.uri}")
        except Exception as e:
            raise ConnectionError(f"Failed to connect to Neo4j: {e}")

    def close(self) -> None:
        """Close Neo4j connection."""
        if self.driver:
            self.driver.close()
            self.driver = None

    def upsert_node(self, node_dict: Dict[str, Any]) -> None:
        """Create or update a node in the graph.
        
        Args:
            node_dict: Node dictionary with keys: id, type, name, properties
        """
        if not self.driver:
            raise RuntimeError("Not connected to Neo4j. Call connect() first.")

        node_id = node_dict.get("id")
        node_type = node_dict.get("type", "Node")
        name = node_dict.get("name", "")
        properties = node_dict.get("properties", {})

        # Add id and name to properties for querying
        full_properties = {
            **properties,
            "id": node_id,
            "name": name,
        }

        query = f"""
        MERGE (n:Node {{id: $id}})
        SET n.type = $type,
            n.name = $name,
            n += $properties
        """
        
        with self.driver.session() as session:
            session.run(
                query,
                id=node_id,
                type=node_type,
                name=name,
                properties=full_properties
            )

    def upsert_edge(self, edge_dict: Dict[str, Any]) -> None:
        """Create or update an edge (relationship) in the graph.
        
        Args:
            edge_dict: Edge dictionary with keys: id, type, source, target, properties
        """
        if not self.driver:
            raise RuntimeError("Not connected to Neo4j. Call connect() first.")

        edge_id = edge_dict.get("id")
        edge_type = edge_dict.get("type", "RELATES_TO")
        source = edge_dict.get("source")
        target = edge_dict.get("target")
        properties = edge_dict.get("properties", {})

        # Add id to properties
        full_properties = {
            **properties,
            "id": edge_id,
        }

        # Use edge type as relationship type in Neo4j
        # Sanitize edge type for Neo4j (uppercase, no special chars)
        rel_type = edge_type.upper().replace("-", "_").replace(" ", "_")

        query = f"""
        MATCH (source:Node {{id: $source_id}})
        MATCH (target:Node {{id: $target_id}})
        MERGE (source)-[r:{rel_type} {{id: $edge_id}}]->(target)
        SET r += $properties
        """
        
        with self.driver.session() as session:
            # This will silently fail if source or target nodes don't exist
            # That's expected behavior for connectors that reference nodes from other connectors
            session.run(
                query,
                source_id=source,
                target_id=target,
                edge_id=edge_id,
                properties=full_properties
            )

    def get_node(self, node_id: str) -> Optional[Dict[str, Any]]:
        """Retrieve a node by ID.
        
        Args:
            node_id: Node ID to retrieve
            
        Returns:
            Node dictionary or None if not found
        """
        if not self.driver:
            raise RuntimeError("Not connected to Neo4j. Call connect() first.")

        query = """
        MATCH (n:Node {id: $node_id})
        RETURN n
        """
        
        with self.driver.session() as session:
            result = session.run(query, node_id=node_id)
            record = result.single()
            
            if record:
                node = dict(record["n"])
                return {
                    "id": node.get("id"),
                    "type": node.get("type"),
                    "name": node.get("name"),
                    "properties": {k: v for k, v in node.items() 
                                 if k not in ["id", "type", "name"]}
                }
            return None

    def get_nodes(self, node_type: Optional[str] = None, 
                  filters: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        """Retrieve nodes by type and optional filters.
        
        Args:
            node_type: Filter by node type
            filters: Additional property filters (key-value pairs)
            
        Returns:
            List of node dictionaries
        """
        if not self.driver:
            raise RuntimeError("Not connected to Neo4j. Call connect() first.")

        query = "MATCH (n:Node)"
        conditions = []
        params = {}

        if node_type:
            conditions.append("n.type = $node_type")
            params["node_type"] = node_type

        if filters:
            for key, value in filters.items():
                param_key = f"filter_{key}"
                conditions.append(f"n.{key} = ${param_key}")
                params[param_key] = value

        if conditions:
            query += " WHERE " + " AND ".join(conditions)

        query += " RETURN n"

        with self.driver.session() as session:
            result = session.run(query, **params)
            nodes = []
            for record in result:
                node = dict(record["n"])
                nodes.append({
                    "id": node.get("id"),
                    "type": node.get("type"),
                    "name": node.get("name"),
                    "properties": {k: v for k, v in node.items() 
                                 if k not in ["id", "type", "name"]}
                })
            return nodes

    def delete_node(self, node_id: str) -> None:
        """Delete a node and all its connected edges.
        
        Args:
            node_id: Node ID to delete
        """
        if not self.driver:
            raise RuntimeError("Not connected to Neo4j. Call connect() first.")

        query = """
        MATCH (n:Node {id: $node_id})
        DETACH DELETE n
        """
        
        with self.driver.session() as session:
            session.run(query, node_id=node_id)

    def clear_graph(self) -> None:
        """Delete all nodes and edges from the graph."""
        if not self.driver:
            raise RuntimeError("Not connected to Neo4j. Call connect() first.")

        query = "MATCH (n) DETACH DELETE n"
        
        with self.driver.session() as session:
            session.run(query)

    def __enter__(self):
        """Context manager entry."""
        self.connect()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.close()

