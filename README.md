# Engineering Knowledge Graph (EKG) System

A prototype system that unifies engineering knowledge across code, infrastructure, and operations into a queryable graph with a natural language interface.

## Overview

This system ingests infrastructure definitions (Docker Compose, Kubernetes, team configurations) and builds a knowledge graph that can answer questions like:
- "What breaks if this service goes down?"
- "Who owns this database?"
- "What's the blast radius of this change?"
- "How does API Gateway connect to the payments database?"

## Architecture

```mermaid
graph LR
    A[Config Files] --> B[Connectors]
    B --> C[Graph Storage<br/>Neo4j]
    C --> D[Query Engine]
    D --> E[Chat Interface<br/>FastAPI + LLM]
    E --> F[Web UI]
    
    B1[Docker Compose<br/>Connector] --> B
    B2[Teams<br/>Connector] --> B
    B3[Kubernetes<br/>Connector] --> B
```

### Data Flow

1. **Connectors** parse raw configuration files (docker-compose.yml, teams.yaml, k8s-deployments.yaml)
2. **Graph Storage** (Neo4j) persists nodes and edges
3. **Query Engine** provides graph traversal operations (downstream, upstream, path, blast_radius)
4. **Chat Interface** uses LLM to translate natural language to graph queries
5. **Web UI** provides an interactive chat interface

## Setup & Usage

### Prerequisites

- Docker and Docker Compose
- OpenAI API key (optional, for LLM features; system works with fallback keyword matching)

### Quick Start

1. **Clone the repository** (if applicable) or navigate to the project directory

2. **Set up environment variables** (optional):
   ```bash
   cp .env.example .env
   # Edit .env and add your OPENAI_API_KEY if you have one
   ```

3. **Start the system**:
   ```bash
   docker-compose up
   ```

   This will:
   - Start Neo4j database
   - Wait for Neo4j to be ready
   - Parse configuration files from `data/` directory
   - Build the knowledge graph
   - Start the web interface on http://localhost:8000

4. **Access the chat interface**:
   Open http://localhost:8000 in your browser

5. **Try example queries**:
   - "Who owns payment-service?"
   - "What does order-service depend on?"
   - "What breaks if redis-main goes down?"
   - "List all services"
   - "How does api-gateway connect to payments-db?"

### Configuration Files

Place your configuration files in the `data/` directory:
- `data/docker-compose.yml` - Docker Compose service definitions
- `data/teams.yaml` - Team ownership information
- `data/k8s-deployments.yaml` - Kubernetes deployments (optional)

### Environment Variables

- `NEO4J_URI` - Neo4j connection URI (default: `bolt://localhost:7687`)
- `NEO4J_USER` - Neo4j username (default: `neo4j`)
- `NEO4J_PASSWORD` - Neo4j password (default: `password`)
- `OPENAI_API_KEY` - OpenAI API key for LLM features (optional)

## Design Questions

### 1. Connector Pluggability

**How would someone add a new connector (e.g., Terraform)?**

To add a new connector:

1. Create a new file in `connectors/` (e.g., `terraform.py`)
2. Inherit from `BaseConnector` and implement:
   - `parse(file_path)` - Parse config file and return nodes/edges
   - `get_name()` - Return connector name
   - `get_supported_files()` - Return list of file patterns
3. Register the connector in `main.py`:
   ```python
   from connectors.terraform import TerraformConnector
   registry.register(TerraformConnector())
   ```
4. Add the config file to `data/` directory

The connector registry automatically discovers connectors, and the system will process any files matching the supported patterns. No changes to core code are needed beyond registration.

### 2. Graph Updates

**If `docker-compose.yml` changes, how does your graph stay in sync?**

Currently, the graph is rebuilt on each system startup. The `main.py` script:
1. Clears the existing graph (`storage.clear_graph()`)
2. Re-parses all configuration files
3. Rebuilds the graph from scratch

For production, I would implement:
- **File watching**: Monitor config files for changes and trigger incremental updates
- **Version tracking**: Store file hashes/timestamps to detect changes
- **Incremental updates**: Only update nodes/edges that changed, rather than full rebuild
- **Webhook/API**: Allow external systems to trigger graph updates

The current approach prioritizes simplicity and correctness over performance, which is appropriate for a prototype.

### 3. Cycle Handling

**How do you prevent infinite loops in `upstream()` and `downstream()` queries?**

Neo4j's Cypher query language handles cycles automatically. When using variable-length paths (`-[*]->`), Neo4j:
- Tracks visited nodes internally
- Prevents revisiting the same node in a single path
- Uses efficient graph algorithms (BFS-like traversal)

Additionally, the query engine uses `DISTINCT` in Cypher queries to ensure each node appears only once in results, even if multiple paths lead to it. This prevents both infinite loops and duplicate results.

### 4. Query Mapping

**How do you translate natural language to graph queries?**

The system uses a two-tier approach:

1. **LLM-based classification** (if OpenAI API key is available):
   - System prompt defines query categories (ownership, dependency, blast_radius, path, exploration)
   - Few-shot examples guide the LLM
   - LLM extracts parameters (node IDs, types) and returns structured JSON
   - Response format enforces JSON structure

2. **Fallback keyword matching** (if no API key):
   - Simple pattern matching on keywords ("own", "depend", "break", "connect", "list")
   - Heuristic extraction of node names from queries
   - Basic intent classification

The LLM approach is more flexible and handles complex queries better, while the fallback ensures the system works without external dependencies.

### 5. Failure Handling

**When the chat can't answer a question, what happens? How do you prevent hallucination?**

The system prevents hallucination through:

1. **Strict query execution**: Only execute queries that match known query types
2. **Null checks**: If a query returns no results, return "I couldn't find any information" rather than making up data
3. **Error boundaries**: Catch exceptions and return user-friendly error messages
4. **No data fabrication**: The `format_response()` function only formats actual query results

If a query can't be answered:
- The system returns a clear message: "I couldn't find any information for that query. Could you rephrase it?"
- No false information is generated
- The user is encouraged to rephrase or try a different query

### 6. Scale Considerations

**What would break first if this had 10K nodes? What would you change?**

Potential bottlenecks:

1. **Graph traversal queries** (`upstream`, `downstream`, `path`): 
   - Current: Variable-length paths can be slow on large graphs
   - Fix: Add depth limits, use Neo4j's `shortestPath` with max depth, add indexes on node types

2. **LLM API calls**: 
   - Current: Synchronous API calls block requests
   - Fix: Async LLM calls, caching common queries, batch processing

3. **In-memory conversation context**:
   - Current: Stored in memory, lost on restart
   - Fix: Persist to database, add TTL, limit context size

4. **Full graph rebuild**:
   - Current: Rebuilds entire graph on startup
   - Fix: Incremental updates, change detection, background processing

5. **Neo4j connection pooling**:
   - Current: Single connection
   - Fix: Connection pool, read replicas for queries

I would prioritize: (1) adding depth limits to traversals, (2) implementing incremental graph updates, (3) adding query result caching.

### 7. GraphDB Choice

**Why Neo4j over other graph databases?**

I chose Neo4j because:

1. **Mature ecosystem**: Excellent Python driver, comprehensive documentation, large community
2. **Cypher query language**: Expressive and intuitive for graph queries (vs. Gremlin or SQL)
3. **Native graph algorithms**: Built-in shortest path, pattern matching, efficient traversals
4. **Production-ready**: Battle-tested at scale, good performance characteristics
5. **Easy local development**: Simple Docker setup, works well for prototypes

**Alternatives considered:**
- **AWS Neptune**: Managed service, but requires AWS infrastructure and more complex setup
- **ArangoDB**: Multi-model database, but graph features less mature
- **In-memory (NetworkX)**: Fast for small graphs, but doesn't persist and doesn't scale

For a prototype, Neo4j provides the best balance of ease-of-use, features, and performance. For production at scale, I might consider Neptune for managed infrastructure or a custom solution with RedisGraph for very high throughput.

## Tradeoffs & Limitations

### What Was Intentionally Skipped

1. **Authentication/Authorization**: No user authentication; anyone can query the graph
2. **Graph visualization**: No visual graph browser (would be a nice bonus)
3. **Incremental updates**: Graph is rebuilt on each startup
4. **Query caching**: Every query hits the database
5. **Production monitoring**: No metrics, logging, or alerting
6. **Multi-tenant support**: Single graph instance
7. **Query history**: Conversation context is in-memory only
8. **Validation**: Limited validation of configuration file formats

### Weakest Part of Implementation

The **teams connector** has a limitation: it creates ownership edges to all possible node type combinations (service, database, cache) because it doesn't know which type a named resource is. This creates some "phantom" edges that don't connect to actual nodes. A better approach would be:
- Query the graph first to find the actual node
- Or use a more flexible edge creation that only creates edges to existing nodes

### What Would I Do With 20 More Hours?

1. **Graph visualization**: Add a D3.js or Cytoscape.js visualization showing the graph structure
2. **Incremental updates**: Implement file watching and incremental graph updates
3. **Query optimization**: Add indexes, query result caching, depth limits
4. **Better error handling**: More specific error messages, query validation
5. **Testing**: Comprehensive unit and integration tests
6. **Documentation**: API documentation, connector development guide
7. **Configuration validation**: Validate config files before parsing
8. **Graph metrics**: Add endpoints to show graph statistics (node counts, edge counts by type)

## AI Usage

### Which Parts Did AI Help With Most?

1. **LLM integration**: AI helped design the prompt engineering strategy for query classification
2. **Cypher query syntax**: AI assisted with Neo4j Cypher query patterns for graph traversals
3. **Error handling patterns**: AI suggested robust error handling approaches
4. **Architecture decisions**: AI helped evaluate tradeoffs between different approaches

### Where Did I Have to Correct or Override AI Suggestions?

1. **Node ID normalization**: AI initially suggested complex normalization, but I simplified to a basic heuristic
2. **Edge creation in teams connector**: AI suggested creating edges to all node types, which I kept but noted as a limitation
3. **LLM fallback**: AI suggested more complex fallback logic, but I simplified to keyword matching for reliability
4. **Storage connection management**: AI suggested connection pooling initially, but I simplified to a single persistent connection for the prototype

### What Did I Learn About AI-Assisted Development?

1. **AI is great for boilerplate**: Generating FastAPI endpoints, Pydantic models, etc.
2. **AI needs domain context**: For graph-specific queries, I had to provide Neo4j/Cypher context
3. **AI suggests complex solutions**: Often over-engineers for prototypes; I had to simplify
4. **AI helps with edge cases**: Good at suggesting error handling and validation
5. **AI accelerates iteration**: Faster to try multiple approaches and refine

The key is using AI as a **pair programmer** - it generates code quickly, but I still need to understand the domain, make architectural decisions, and ensure the code fits the specific requirements.

## Project Structure

```
ekg-assignment/
├── README.md                 # This file
├── docker-compose.yml        # System orchestration
├── Dockerfile               # Python app container
├── requirements.txt         # Python dependencies
├── main.py                  # Entry point
├── data/                    # Configuration files
│   ├── docker-compose.yml
│   ├── teams.yaml
│   └── k8s-deployments.yaml
├── connectors/              # Configuration parsers
│   ├── __init__.py
│   ├── base.py             # Base connector interface
│   ├── registry.py          # Connector registry
│   ├── docker_compose.py    # Docker Compose connector
│   ├── teams.py             # Teams connector
│   └── kubernetes.py        # Kubernetes connector (bonus)
├── graph/                   # Graph storage and queries
│   ├── __init__.py
│   ├── storage.py           # Neo4j storage layer
│   └── query.py             # Query engine
├── chat/                    # Chat interface
│   ├── __init__.py
│   └── api.py               # FastAPI backend
├── templates/               # HTML templates
│   └── index.html           # Chat UI
└── static/                  # Static assets (empty for now)
```

## License

This is a prototype assignment project.

