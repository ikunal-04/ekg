# Quick Start Guide

## Prerequisites

- Docker and Docker Compose installed
- (Optional) OpenAI API key for enhanced LLM features

## Steps

1. **Set up environment** (optional):
   ```bash
   cp .env.example .env
   # Edit .env and add OPENAI_API_KEY if you have one
   ```

2. **Start the system**:
   ```bash
   docker-compose up
   ```

3. **Wait for startup**:
   - Neo4j will start first
   - System will parse configuration files
   - Graph will be built
   - Web interface will be available at http://localhost:8000

4. **Open browser**:
   Navigate to http://localhost:8000

5. **Try queries**:
   - "Who owns payment-service?"
   - "What does order-service depend on?"
   - "What breaks if redis-main goes down?"
   - "List all services"
   - "How does api-gateway connect to payments-db?"

## Troubleshooting

- **Neo4j connection errors**: Wait a bit longer, Neo4j takes time to start
- **No results**: Check that configuration files are in `data/` directory
- **LLM errors**: System works without OpenAI API key (uses fallback keyword matching)

## Stopping

Press `Ctrl+C` or run:
```bash
docker-compose down
```

