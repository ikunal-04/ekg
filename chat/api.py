"""FastAPI backend for natural language chat interface."""

import os
import json
from typing import Dict, List, Optional, Any
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel
from google import genai
from dotenv import load_dotenv

from graph.query import QueryEngine
from graph.storage import GraphStorage

load_dotenv()

app = FastAPI(title="EKG Chat Interface")

# Global query engine (will be initialized in main)
query_engine: Optional[QueryEngine] = None

# Conversation context (simple in-memory store)
conversation_context: Dict[str, List[Dict[str, str]]] = {}


class ChatRequest(BaseModel):
    """Chat request model."""
    message: str
    session_id: str = "default"


class ChatResponse(BaseModel):
    """Chat response model."""
    response: str
    query_type: Optional[str] = None
    data: Optional[Any] = None


# Global storage (will be initialized in main)
storage: Optional[GraphStorage] = None

def initialize_query_engine(storage_instance: GraphStorage):
    """Initialize the query engine with storage."""
    global query_engine, storage
    storage = storage_instance
    query_engine = QueryEngine(storage)


def get_llm_client() -> Optional[genai.Client]:
    """Get GEMINI client if API key is available."""
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        return None
    return genai.Client(api_key=api_key)




from enum import Enum

class Intent(str, Enum):
    OWNERSHIP = "ownership"
    DEPENDENCY = "dependency"
    BLAST_RADIUS = "blast_radius"
    PATH = "path"
    EXPLORATION = "exploration"
    FOLLOW_UP = "follow_up"

class QueryType(str, Enum):
    GET_OWNER = "get_owner"
    DOWNSTREAM = "downstream"
    UPSTREAM = "upstream"
    BLAST_RADIUS = "blast_radius"
    PATH = "path"
    GET_NODES = "get_nodes"

class QueryParams(BaseModel):
    node_id: Optional[str] = None
    node_type: Optional[str] = None
    from_id: Optional[str] = None
    to_id: Optional[str] = None
    team_name: Optional[str] = None

class QueryClassification(BaseModel):
    intent: Intent
    query_type: QueryType
    params: QueryParams

def classify_intent_and_map_query(message: str, context: List[Dict[str, str]]) -> Dict[str, Any]:
    """Use LLM to classify intent and map to graph query.
    
    Returns:
        Dictionary with 'intent', 'query_type', 'params', and 'query_function'
    """
    client = get_llm_client()
    
    if not client:
        # Fallback to simple keyword matching if no API key
        return _fallback_intent_classification(message)

    # Build context string
    context_str = ""
    if context:
        context_str = "\nPrevious conversation:\n"
        for msg in context[-3:]:  # Last 3 messages
            context_str += f"User: {msg.get('user', '')}\n"
            context_str += f"Assistant: {msg.get('assistant', '')}\n"

    system_prompt = """You are a query classifier for an Engineering Knowledge Graph system.
Your job is to classify user queries into one of these categories and extract parameters:

1. **ownership** - Questions about who owns something
   - Examples: "Who owns payment-service?", "What does orders-team own?"
   - Parameters: node_id (service/database name) or team_name

2. **dependency** - Questions about dependencies
   - Examples: "What does order-service depend on?", "What services use redis?"
   - Parameters: node_id, direction (downstream/upstream)

3. **blast_radius** - Questions about impact analysis
   - Examples: "What breaks if redis-main goes down?", "What's the blast radius of users-db?"
   - Parameters: node_id

4. **path** - Questions about connections between nodes
   - Examples: "How does api-gateway connect to orders-db?", "What's between order-service and notification-service?"
   - Parameters: from_id, to_id

5. **exploration** - Questions about listing nodes
   - Examples: "List all services", "Show me all databases", "What teams are there?"
   - Parameters: node_type

6. **follow_up** - Follow-up questions referring to previous context
   - Examples: "What about payments?", "Who owns that?"
   - Parameters: reference to previous query

Extract node IDs in format: "type:name" (e.g., "service:order-service", "database:orders-db")
If the user provides just a name, infer the type from context.
"""

    user_prompt = f"""{context_str}

User query: {message}

Classify this query."""

    try:
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=user_prompt,
            config={
                "system_instruction": system_prompt,
                "response_mime_type": "application/json",
                "response_schema": QueryClassification,
                "temperature": 0.1,
            }
        )
        
        result = json.loads(response.text)
        return result
    except Exception as e:
        print(f"LLM classification error: {e}")
        return _fallback_intent_classification(message)


def _fallback_intent_classification(message: str) -> Dict[str, Any]:
    """Fallback keyword-based intent classification."""
    message_lower = message.lower()
    
    # Ownership queries
    if "own" in message_lower or "owner" in message_lower:
        return {
            "intent": "ownership",
            "query_type": "get_owner",
            "params": {"node_id": _extract_node_name(message)}
        }
    
    # Blast radius queries
    if "blast radius" in message_lower or "break" in message_lower or "fail" in message_lower:
        return {
            "intent": "blast_radius",
            "query_type": "blast_radius",
            "params": {"node_id": _extract_node_name(message)}
        }
    
    # Dependency queries
    if "depend" in message_lower or "use" in message_lower:
        if "what does" in message_lower or "what" in message_lower:
            return {
                "intent": "dependency",
                "query_type": "downstream",
                "params": {"node_id": _extract_node_name(message)}
            }
        else:
            return {
                "intent": "dependency",
                "query_type": "upstream",
                "params": {"node_id": _extract_node_name(message)}
            }
    
    # Path queries
    if "connect" in message_lower or "path" in message_lower or "between" in message_lower:
        nodes = _extract_node_names(message)
        if len(nodes) >= 2:
            return {
                "intent": "path",
                "query_type": "path",
                "params": {"from_id": nodes[0], "to_id": nodes[1]}
            }
    
    # Exploration queries
    if "list" in message_lower or "show" in message_lower or "all" in message_lower:
        node_type = "service"
        if "database" in message_lower:
            node_type = "database"
        elif "team" in message_lower:
            node_type = "team"
        elif "cache" in message_lower:
            node_type = "cache"
        return {
            "intent": "exploration",
            "query_type": "get_nodes",
            "params": {"node_type": node_type}
        }
    
    # Default to exploration
    return {
        "intent": "exploration",
        "query_type": "get_nodes",
        "params": {"node_type": "service"}
    }


def _extract_node_name(message: str) -> str:
    """Extract node name from message (simple heuristic)."""
    # Try to find service/database names
    words = message.split()
    for i, word in enumerate(words):
        if word.endswith("-service") or word.endswith("-db") or word.endswith("-main"):
            return word
        if i > 0 and words[i-1] in ["the", "this", "that"]:
            if "-" in word:
                return word
    return ""


def _extract_node_names(message: str) -> List[str]:
    """Extract multiple node names from message."""
    names = []
    words = message.split()
    for word in words:
        if word.endswith("-service") or word.endswith("-db") or word.endswith("-main"):
            names.append(word)
    return names


def execute_query(query_type: str, params: Dict[str, Any]) -> Any:
    """Execute a graph query based on type and parameters."""
    if not query_engine:
        raise RuntimeError("Query engine not initialized")

    if query_type == "get_owner":
        node_id = _normalize_node_id(params.get("node_id", ""))
        return query_engine.get_owner(node_id)
    
    elif query_type == "downstream":
        node_id = _normalize_node_id(params.get("node_id", ""))
        return query_engine.downstream(node_id)
    
    elif query_type == "upstream":
        node_id = _normalize_node_id(params.get("node_id", ""))
        return query_engine.upstream(node_id)
    
    elif query_type == "blast_radius":
        node_id = _normalize_node_id(params.get("node_id", ""))
        return query_engine.blast_radius(node_id)
    
    elif query_type == "path":
        from_id = _normalize_node_id(params.get("from_id", ""))
        to_id = _normalize_node_id(params.get("to_id", ""))
        return query_engine.path(from_id, to_id)
    
    elif query_type == "get_nodes":
        node_type = params.get("node_type")
        filters = params.get("filters", {})
        return query_engine.get_nodes(node_type, filters if filters else None)
    
    else:
        raise ValueError(f"Unknown query type: {query_type}")


def _normalize_node_id(node_id: str) -> str:
    """Normalize node ID to standard format (type:name)."""
    if not node_id:
        return ""
    
    # If already in format type:name, return as is
    if ":" in node_id:
        return node_id
    
    # Try to infer type from name
    if node_id.endswith("-db"):
        return f"database:{node_id}"
    elif node_id.endswith("-main") or "redis" in node_id.lower():
        return f"cache:{node_id}"
    elif node_id.endswith("-service"):
        return f"service:{node_id}"
    elif node_id.endswith("-team"):
        return f"team:{node_id}"
    else:
        # Default to service
        return f"service:{node_id}"


def format_response(intent: str, query_type: str, data: Any, original_message: str) -> str:
    """Format query results into human-readable response."""
    if data is None:
        return "I couldn't find any information for that query. Could you rephrase it?"

    if query_type == "get_owner":
        if not data:
            return "I couldn't find ownership information for that resource."
        team_name = data.get("name", "Unknown")
        lead = data.get("properties", {}).get("lead", "")
        return f"That resource is owned by **{team_name}** (Lead: {lead})."

    elif query_type == "downstream":
        if not data:
            return "This resource has no dependencies."
        nodes = [f"- {node.get('name', node.get('id', ''))} ({node.get('type', '')})" 
                for node in data]
        return f"This resource depends on:\n" + "\n".join(nodes)

    elif query_type == "upstream":
        if not data:
            return "Nothing depends on this resource."
        nodes = [f"- {node.get('name', node.get('id', ''))} ({node.get('type', '')})" 
                for node in data]
        return f"The following depend on this resource:\n" + "\n".join(nodes)

    elif query_type == "blast_radius":
        node = data.get("node", {})
        upstream = data.get("upstream", [])
        downstream = data.get("downstream", [])
        teams = data.get("affected_teams", [])
        
        response = f"**Blast Radius Analysis for {node.get('name', 'resource')}:**\n\n"
        
        if downstream:
            response += f"**Dependencies ({len(downstream)}):**\n"
            for node in downstream[:10]:  # Limit to 10
                response += f"- {node.get('name', '')}\n"
            if len(downstream) > 10:
                response += f"... and {len(downstream) - 10} more\n"
        
        if upstream:
            response += f"\n**Affected Services ({len(upstream)}):**\n"
            for node in upstream[:10]:
                response += f"- {node.get('name', '')}\n"
            if len(upstream) > 10:
                response += f"... and {len(upstream) - 10} more\n"
        
        if teams:
            team_names = [t.get('name', '') for t in teams]
            response += f"\n**Affected Teams:** {', '.join(team_names)}"
        
        return response

    elif query_type == "path":
        if not data:
            return "No path found between these resources."
        path_names = [node.get('name', node.get('id', '')) for node in data]
        return "Path: " + " → ".join(path_names)

    elif query_type == "get_nodes":
        if not data:
            return "No resources found."
        nodes = [f"- {node.get('name', node.get('id', ''))}" for node in data[:20]]
        response = f"Found {len(data)} resources:\n" + "\n".join(nodes)
        if len(data) > 20:
            response += f"\n... and {len(data) - 20} more"
        return response

    return "Query executed successfully."


@app.post("/api/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    """Handle chat requests."""
    if not query_engine:
        raise HTTPException(status_code=500, detail="Query engine not initialized")

    # Get conversation context
    context = conversation_context.get(request.session_id, [])

    # Classify intent and map to query
    classification = classify_intent_and_map_query(request.message, context)
    
    intent = classification.get("intent", "exploration")
    query_type = classification.get("query_type", "get_nodes")
    params = classification.get("params", {})

    try:
        # Execute query
        data = execute_query(query_type, params)
        
        # Format response
        response_text = format_response(intent, query_type, data, request.message)
        
        # Update context
        context.append({
            "user": request.message,
            "assistant": response_text
        })
        # Keep only last 10 messages
        conversation_context[request.session_id] = context[-10:]

        return ChatResponse(
            response=response_text,
            query_type=query_type,
            data=data
        )
    except Exception as e:
        error_msg = f"I encountered an error processing your query: {str(e)}"
        return ChatResponse(
            response=error_msg,
            query_type=query_type
        )


@app.get("/", response_class=HTMLResponse)
async def root():
    """Serve the chat interface."""
    with open("templates/index.html", "r") as f:
        return f.read()


# Mount static files (only if directory exists)
import os
if os.path.exists("static"):
    app.mount("/static", StaticFiles(directory="static"), name="static")

