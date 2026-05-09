# Telecom Network RCA Agent System

A production-ready multi-agent system for telecom network root cause analysis that demonstrates enterprise-level AI orchestration for telecom network troubleshooting.

## System Architecture

- **LangGraph orchestrator** coordinating three specialized agents (Triage, Retrieval, RCA)
- **RAG over real 3GPP specifications** (TS 23.501, TS 38.300, O-RAN docs) stored in Milvus
- **MCP servers** exposing mock Prometheus metrics and ticketing system tools
- **Local k3s deployment** with comprehensive Kubernetes manifests
- **Multi-agent workflow** processing synthetic telecom alerts to produce cited root cause analysis

## Quick Start

1. Install dependencies:
```bash
pip install -r requirements.txt
```

2. Set up local k3s cluster:
```bash
./scripts/setup_k3s.sh
```

3. Deploy the system:
```bash
./scripts/deploy.sh
```

4. Access the dashboard:
```bash
streamlit run ui/streamlit_dashboard.py
```

## Technology Stack

- **Orchestration**: LangGraph 0.2.x with StateGraph and MessagesState
- **LLM**: Claude Opus 4.6 via AWS Bedrock (primary) + GPT-4 Turbo (fallback)
- **Vector Database**: Milvus 2.3.x with IVF_FLAT indexing, L2 similarity
- **Embeddings**: OpenAI text-embedding-3-large (3072-dim) + BM25 sparse
- **MCP Framework**: FastMCP with stdio transport for tool exposure
- **Container Platform**: k3s 1.28+ with Containerd runtime
- **API Framework**: FastAPI 0.110+ with async/await patterns
- **UI**: Streamlit for interactive dashboard and monitoring

## Project Structure

```
telecom-rca-agent/
├── agents/                    # Multi-agent implementations
├── knowledge_base/            # RAG pipeline and vector storage
├── mcp_servers/              # MCP tool servers
├── data/                     # Specifications and synthetic data
├── k8s-manifests/            # Kubernetes deployment files
├── ui/                       # Streamlit dashboard
├── tests/                    # Unit and integration tests
├── docker/                   # Container definitions
└── scripts/                  # Setup and deployment scripts
```

## License

MIT License