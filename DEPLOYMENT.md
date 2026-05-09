# Deployment Guide - Telecom Network RCA Agent

This guide provides complete instructions for deploying the Telecom Network RCA Agent System in various environments.

## Quick Start

### 1. Local Development Setup

```bash
# Clone or navigate to project directory
cd telecom-rca-agent

# Copy environment configuration
cp .env.example .env

# Edit .env with your API keys and configuration
nano .env

# Install Python dependencies
pip install -r requirements.txt

# Generate synthetic data for testing
python scripts/generate_synthetic_data.py

# Run in CLI mode for testing
python main.py --mode cli --init-data

# Or run API server
python main.py --mode api --port 8000

# Or run with dashboard
python main.py --mode dashboard
```

### 2. Docker Deployment

```bash
# Build and run with Docker Compose
docker-compose up --build

# Access services:
# - API: http://localhost:8000
# - Dashboard: http://localhost:8501
# - Grafana: http://localhost:3000
# - Prometheus: http://localhost:9090
```

### 3. Kubernetes Deployment

```bash
# Setup local k3s cluster
./scripts/setup_k3s.sh

# Deploy the system
./scripts/deploy.sh

# Access dashboard
kubectl port-forward -n telecom-rca svc/telecom-rca-dashboard 8501:8501
```

## Detailed Deployment Options

### Environment Variables Configuration

Key environment variables to configure:

```bash
# LLM Configuration
OPENAI_API_KEY=your_openai_api_key
ANTHROPIC_API_KEY=your_anthropic_api_key

# Vector Database
MILVUS_HOST=localhost
MILVUS_PORT=19530

# Feature Flags
ENABLE_MOCK_DATA=true          # Use synthetic data for testing
ENABLE_MCP_TOOLS=true          # Enable MCP server integration
ENABLE_VECTOR_SEARCH=true      # Enable RAG functionality
ENABLE_REAL_3GPP_SPECS=false   # Use real 3GPP specifications

# System Configuration
APP_PORT=8000
STREAMLIT_PORT=8501
LOG_LEVEL=INFO
```

### Production Deployment Checklist

#### Prerequisites
- [ ] Python 3.9+ installed
- [ ] Docker and Docker Compose (for container deployment)
- [ ] Kubernetes cluster (for K8s deployment)
- [ ] OpenAI API key (for embeddings)
- [ ] Anthropic API key (optional, for Claude)

#### Security Configuration
- [ ] Configure API key management (use secrets)
- [ ] Set up network security (firewalls, VPCs)
- [ ] Enable TLS/SSL for external endpoints
- [ ] Configure authentication and authorization
- [ ] Set up logging and monitoring

#### Performance Optimization
- [ ] Configure resource limits (CPU, memory)
- [ ] Set up auto-scaling policies
- [ ] Configure caching layers
- [ ] Optimize vector database settings
- [ ] Enable performance monitoring

#### High Availability Setup
- [ ] Deploy multiple application instances
- [ ] Set up load balancing
- [ ] Configure database clustering
- [ ] Implement backup and disaster recovery
- [ ] Monitor service health

## Deployment Scenarios

### 1. Development Environment

**Purpose**: Local development and testing

**Configuration**:
```bash
ENVIRONMENT=development
DEBUG=true
ENABLE_MOCK_DATA=true
LOG_LEVEL=DEBUG
```

**Resources**: Minimal (laptop/workstation)

**Services**: All-in-one container or local process

### 2. Staging Environment

**Purpose**: Integration testing and validation

**Configuration**:
```bash
ENVIRONMENT=staging
DEBUG=false
ENABLE_MOCK_DATA=false
ENABLE_REAL_3GPP_SPECS=true
```

**Resources**: Medium (cloud VM or small cluster)

**Services**: Multi-container deployment with persistent storage

### 3. Production Environment

**Purpose**: Live operational deployment

**Configuration**:
```bash
ENVIRONMENT=production
DEBUG=false
ENABLE_MOCK_DATA=false
ENABLE_REAL_3GPP_SPECS=true
ENABLE_METRICS_COLLECTION=true
```

**Resources**: High availability cluster with auto-scaling

**Services**: Full Kubernetes deployment with monitoring

## Service Architecture

### Component Overview

```
┌─────────────────────────────────────────────────────────┐
│                    Load Balancer                        │
└─────────────────────┬───────────────────────────────────┘
                      │
┌─────────────────────▼───────────────────────────────────┐
│              API Gateway / Ingress                      │
└─────┬─────────────┬─────────────┬─────────────┬─────────┘
      │             │             │             │
┌─────▼─────┐ ┌─────▼─────┐ ┌─────▼─────┐ ┌─────▼─────┐
│    RCA    │ │ Dashboard │ │    MCP    │ │    API    │
│ Processor │ │   (UI)    │ │  Servers  │ │  Server   │
└─────┬─────┘ └───────────┘ └─────┬─────┘ └───────────┘
      │                           │
┌─────▼─────┐                ┌─────▼─────┐
│   Vector  │                │   Cache   │
│ Database  │                │  (Redis)  │
│ (Milvus)  │                └───────────┘
└───────────┘
```

### Service Dependencies

1. **Core Services** (always required):
   - RCA Processor (main application)
   - Configuration service

2. **Storage Services** (production):
   - Vector database (Milvus)
   - Cache (Redis)
   - Persistent storage

3. **Interface Services** (user access):
   - API server (FastAPI)
   - Dashboard (Streamlit)

4. **Tool Services** (enhanced functionality):
   - MCP servers (Prometheus, Ticketing, Topology)
   - External API integrations

5. **Infrastructure Services** (production):
   - Load balancer
   - Monitoring and logging
   - Backup and recovery

## Monitoring and Observability

### Health Checks

The system provides health check endpoints:

```bash
# Basic health check
curl http://localhost:8000/health

# Detailed system status
curl http://localhost:8000/status
```

### Metrics Collection

Key metrics to monitor:

- **Application Metrics**:
  - Alert processing latency
  - Workflow success rate
  - Agent response times
  - Confidence score distribution

- **System Metrics**:
  - CPU and memory usage
  - Database query performance
  - Cache hit rates
  - API request rates

- **Business Metrics**:
  - Alerts processed per hour
  - RCA accuracy rate
  - Resolution time improvement
  - User satisfaction scores

### Logging Configuration

Configure structured logging:

```python
LOG_LEVEL=INFO
LOG_FORMAT=json
LOG_FILE=./logs/telecom-rca.log
```

Recommended log aggregation:
- ELK Stack (Elasticsearch, Logstash, Kibana)
- Fluentd with centralized logging
- Cloud logging services (AWS CloudWatch, GCP Logging)

## Troubleshooting

### Common Issues

1. **Vector Database Connection Failed**
   ```bash
   # Check Milvus status
   docker ps | grep milvus

   # Check network connectivity
   telnet localhost 19530

   # Restart Milvus
   docker-compose restart milvus
   ```

2. **API Key Authentication Errors**
   ```bash
   # Verify environment variables
   echo $OPENAI_API_KEY

   # Test API connectivity
   curl -H "Authorization: Bearer $OPENAI_API_KEY" \
        https://api.openai.com/v1/models
   ```

3. **MCP Server Connection Issues**
   ```bash
   # Check MCP server processes
   ps aux | grep mcp_servers

   # Test MCP server directly
   python -m mcp_servers.prometheus_server.server
   ```

4. **Dashboard Not Loading**
   ```bash
   # Check Streamlit process
   ps aux | grep streamlit

   # Restart dashboard
   streamlit run ui/streamlit_dashboard.py --server.port 8501
   ```

### Performance Optimization

1. **Memory Usage**:
   - Limit vector database cache size
   - Configure embedding cache cleanup
   - Set appropriate batch sizes

2. **Response Times**:
   - Enable embedding caching
   - Optimize vector search parameters
   - Use parallel tool execution

3. **Throughput**:
   - Scale horizontally with load balancer
   - Implement request queuing
   - Optimize database connections

## Backup and Recovery

### Data Backup Strategy

1. **Configuration Backup**:
   - Environment variables
   - Application configurations
   - Deployment manifests

2. **Vector Database Backup**:
   - Regular Milvus collection exports
   - Embedded document backups
   - Index backup and restoration

3. **Application State**:
   - Ticket database backups
   - Cache snapshots
   - Log archival

### Disaster Recovery Plan

1. **Failure Scenarios**:
   - Application container failure
   - Database corruption
   - Complete system outage
   - Data center failure

2. **Recovery Procedures**:
   - Automated failover mechanisms
   - Data restoration processes
   - Service dependency recovery
   - User communication plans

## Security Considerations

### API Security
- Use HTTPS for all external communications
- Implement API key authentication
- Rate limiting for public endpoints
- Input validation and sanitization

### Data Security
- Encrypt sensitive configuration data
- Secure vector database access
- Audit logging for security events
- Regular security assessments

### Network Security
- Firewall configuration
- VPN access for management
- Network segmentation
- Intrusion detection systems

This deployment guide provides the foundation for deploying the Telecom RCA Agent system across various environments. Customize the configuration based on your specific requirements and infrastructure constraints.