
import pytest
import os
from connectors.docker_compose import DockerComposeConnector
from connectors.teams import TeamsConnector

# Path to data directory
DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data")

def test_docker_compose_connector():
    connector = DockerComposeConnector()
    file_path = os.path.join(DATA_DIR, "docker-compose.yml")
    
    # Ensure file exists
    assert os.path.exists(file_path), "docker-compose.yml not found in data directory"
    
    result = connector.parse(file_path)
    
    assert "nodes" in result
    assert "edges" in result
    
    nodes = result["nodes"]
    edges = result["edges"]
    
    # Check if we found services
    service_names = [n["name"] for n in nodes if n["type"] == "service"]
    assert "api-gateway" in service_names
    assert "order-service" in service_names
    
    # Check if we found databases
    db_names = [n["name"] for n in nodes if n["type"] == "database"]
    assert "orders-db" in db_names
    
    # Check edges
    edge_types = set(e["type"] for e in edges)
    # calls, uses, depends_on
    assert "depends_on" in edge_types
    
def test_teams_connector():
    connector = TeamsConnector()
    file_path = os.path.join(DATA_DIR, "teams.yaml")
    
    assert os.path.exists(file_path), "teams.yaml not found in data directory"
    
    result = connector.parse(file_path)
    
    nodes = result["nodes"]
    edges = result["edges"]
    
    # Check teams
    team_names = [n["name"] for n in nodes if n["type"] == "team"]
    assert "platform-team" in team_names
    assert "orders-team" in team_names
    
    # Check ownership edges
    owns_edges = [e for e in edges if e["type"] == "owns"]
    assert len(owns_edges) > 0

def test_kubernetes_connector():
    from connectors.kubernetes import KubernetesConnector
    connector = KubernetesConnector()
    file_path = os.path.join(DATA_DIR, "k8s-deployments.yaml")
    
    if not os.path.exists(file_path):
        pytest.skip("k8s-deployments.yaml not found")
        
    result = connector.parse(file_path)
    nodes = result["nodes"]
    edges = result["edges"]
    
    # Check deployments
    service_names = [n["name"] for n in nodes if n["properties"].get("namespace") == "ecommerce"]
    assert "order-service" in service_names
    assert "payment-service" in service_names
    
    # Check edges from env vars
    calls_edges = [e for e in edges if e["type"] == "calls"]
    assert len(calls_edges) > 0
