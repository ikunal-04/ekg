"""Main entry point for EKG system."""

import os
import sys
import time
from pathlib import Path
import uvicorn

from graph.storage import GraphStorage
from graph.query import QueryEngine
from connectors.registry import ConnectorRegistry, get_registry
from connectors.docker_compose import DockerComposeConnector
from connectors.teams import TeamsConnector
from connectors.kubernetes import KubernetesConnector
from chat.api import initialize_query_engine, app


def wait_for_neo4j(max_retries=30, retry_delay=2):
    """Wait for Neo4j to be ready."""
    print("Waiting for Neo4j to be ready...")
    storage = GraphStorage()
    
    for i in range(max_retries):
        try:
            storage.connect()
            print("✓ Neo4j is ready!")
            storage.close()
            return True
        except Exception as e:
            if i < max_retries - 1:
                print(f"  Retrying in {retry_delay} seconds... ({i+1}/{max_retries})")
                time.sleep(retry_delay)
            else:
                print(f"✗ Failed to connect to Neo4j: {e}")
                return False
    
    return False


def load_graph_data():
    """Load configuration files and populate graph."""
    print("\n" + "="*60)
    print("Loading Engineering Knowledge Graph")
    print("="*60)
    
    # Initialize storage
    storage = GraphStorage()
    storage.connect()
    
    try:
        # Clear existing graph
        print("\nClearing existing graph...")
        storage.clear_graph()
        
        # Initialize connector registry
        registry = get_registry()
        registry.register(DockerComposeConnector())
        registry.register(TeamsConnector())
        registry.register(KubernetesConnector())
        
        # Find and process configuration files
        data_dir = Path("data")
        if not data_dir.exists():
            print(f"✗ Data directory not found: {data_dir}")
            return False
        
        all_nodes = []
        all_edges = []
        
        # Process docker-compose.yml
        docker_compose_file = data_dir / "docker-compose.yml"
        if docker_compose_file.exists():
            print(f"\n📄 Processing {docker_compose_file}...")
            connector = DockerComposeConnector()
            result = connector.parse(str(docker_compose_file))
            all_nodes.extend(result["nodes"])
            all_edges.extend(result["edges"])
            print(f"  ✓ Found {len(result['nodes'])} nodes, {len(result['edges'])} edges")
        else:
            print(f"⚠ Warning: {docker_compose_file} not found")
        
        # Process teams.yaml
        teams_file = data_dir / "teams.yaml"
        if teams_file.exists():
            print(f"\n📄 Processing {teams_file}...")
            connector = TeamsConnector()
            result = connector.parse(str(teams_file))
            all_nodes.extend(result["nodes"])
            all_edges.extend(result["edges"])
            print(f"  ✓ Found {len(result['nodes'])} nodes, {len(result['edges'])} edges")
        else:
            print(f"⚠ Warning: {teams_file} not found")
        
        # Process k8s-deployments.yaml (bonus)
        k8s_file = data_dir / "k8s-deployments.yaml"
        if k8s_file.exists():
            print(f"\n📄 Processing {k8s_file}...")
            connector = KubernetesConnector()
            result = connector.parse(str(k8s_file))
            all_nodes.extend(result["nodes"])
            all_edges.extend(result["edges"])
            print(f"  ✓ Found {len(result['nodes'])} nodes, {len(result['edges'])} edges")
        else:
            print(f"⚠ Info: {k8s_file} not found (optional)")
        
        # Store nodes
        print(f"\n💾 Storing {len(all_nodes)} nodes...")
        for node in all_nodes:
            storage.upsert_node(node)
        print(f"  ✓ Stored {len(all_nodes)} nodes")
        
        # Store edges
        print(f"\n💾 Storing {len(all_edges)} edges...")
        stored_edges = 0
        skipped_edges = 0
        for edge in all_edges:
            try:
                storage.upsert_edge(edge)
                stored_edges += 1
            except Exception as e:
                # Skip edges where source or target doesn't exist
                # (e.g., teams connector creating edges to nodes that might not exist)
                skipped_edges += 1
        print(f"  ✓ Stored {stored_edges} edges")
        if skipped_edges > 0:
            print(f"  ⚠ Skipped {skipped_edges} edges (source/target nodes not found)")
        
        # Verify graph
        print(f"\n🔍 Verifying graph...")
        total_nodes = len(storage.get_nodes())
        print(f"  ✓ Graph contains {total_nodes} nodes")
        
        print("\n" + "="*60)
        print("✓ Graph loaded successfully!")
        print("="*60 + "\n")
        
        return True
        
    except Exception as e:
        print(f"\n✗ Error loading graph: {e}")
        import traceback
        traceback.print_exc()
        return False
    finally:
        storage.close()


def main():
    """Main entry point."""
    # Wait for Neo4j
    if not wait_for_neo4j():
        print("Failed to connect to Neo4j. Exiting.")
        sys.exit(1)
    
    # Load graph data
    if not load_graph_data():
        print("Failed to load graph data. Exiting.")
        sys.exit(1)
    
    # Initialize query engine (keep storage connected)
    storage = GraphStorage()
    storage.connect()
    initialize_query_engine(storage)
    
    # Note: We keep storage connected for the lifetime of the application
    
    # Start FastAPI server
    print("🚀 Starting chat interface on http://0.0.0.0:8000")
    print("   Open http://localhost:8000 in your browser\n")
    
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=8000,
        log_level="info"
    )


if __name__ == "__main__":
    main()

