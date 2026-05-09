# Multi-stage Dockerfile for Telecom RCA Agent System
# Optimized for production deployment with minimal image size

# ============================================
# Base Stage - Common dependencies
# ============================================
FROM python:3.11-slim as base

# Set environment variables
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    POETRY_VERSION=1.7.1

# Install system dependencies
RUN apt-get update && apt-get install -y \
    curl \
    gcc \
    g++ \
    make \
    libffi-dev \
    libssl-dev \
    && rm -rf /var/lib/apt/lists/*

# ============================================
# Dependencies Stage - Install Python packages
# ============================================
FROM base as dependencies

# Install Poetry
RUN pip install poetry==$POETRY_VERSION

# Copy dependency files
COPY pyproject.toml poetry.lock* requirements.txt ./

# Configure Poetry
ENV POETRY_NO_INTERACTION=1 \
    POETRY_VENV_IN_PROJECT=1 \
    POETRY_CACHE_DIR=/tmp/poetry_cache

# Install dependencies
RUN if [ -f "pyproject.toml" ] && [ -f "poetry.lock" ]; then \
        poetry install --only=main --no-root; \
    else \
        pip install -r requirements.txt; \
    fi && \
    rm -rf /tmp/poetry_cache

# ============================================
# Runtime Stage - Final application image
# ============================================
FROM base as runtime

# Create non-root user
RUN groupadd --gid 1000 telecom && \
    useradd --uid 1000 --gid telecom --shell /bin/bash --create-home telecom

# Set working directory
WORKDIR /app

# Copy virtual environment from dependencies stage
COPY --from=dependencies /.venv /.venv

# Copy application code
COPY --chown=telecom:telecom . .

# Create necessary directories
RUN mkdir -p /app/logs /app/data/specifications /app/data/runbooks /app/data/synthetic && \
    chown -R telecom:telecom /app

# Switch to non-root user
USER telecom

# Add virtual environment to PATH
ENV PATH="/.venv/bin:$PATH"

# Health check
HEALTHCHECK --interval=30s --timeout=30s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

# Default command
CMD ["python", "-m", "uvicorn", "telecom_rca_agent.api.main:app", "--host", "0.0.0.0", "--port", "8000"]

# ============================================
# Development Stage - For local development
# ============================================
FROM runtime as development

# Switch back to root to install dev dependencies
USER root

# Install development tools
RUN apt-get update && apt-get install -y \
    git \
    vim \
    htop \
    && rm -rf /var/lib/apt/lists/*

# Copy development requirements if they exist
COPY requirements-dev.txt* ./

# Install development dependencies
RUN if [ -f "requirements-dev.txt" ]; then \
        pip install -r requirements-dev.txt; \
    fi

# Switch back to non-root user
USER telecom

# Override for development
CMD ["python", "-m", "uvicorn", "telecom_rca_agent.api.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]

# ============================================
# Production Stage - Optimized for production
# ============================================
FROM runtime as production

# Production-specific configurations
ENV ENVIRONMENT=production \
    DEBUG=false \
    APP_RELOAD=false

# Remove unnecessary files
RUN rm -rf /app/tests /app/docs /app/.git* /app/README.md

# Production command with optimizations
CMD ["python", "-m", "gunicorn", "telecom_rca_agent.api.main:app", "-w", "4", "-k", "uvicorn.workers.UvicornWorker", "--bind", "0.0.0.0:8000"]

# ============================================
# MCP Servers Stage - For MCP server containers
# ============================================
FROM base as mcp-servers

# Install MCP-specific dependencies
COPY requirements-mcp.txt* ./
RUN if [ -f "requirements-mcp.txt" ]; then \
        pip install -r requirements-mcp.txt; \
    else \
        pip install fastmcp mcp; \
    fi

# Copy MCP server code
COPY --chown=telecom:telecom mcp_servers/ /app/mcp_servers/
COPY --chown=telecom:telecom data/synthetic/ /app/data/synthetic/

# Create non-root user
RUN groupadd --gid 1000 telecom && \
    useradd --uid 1000 --gid telecom --shell /bin/bash --create-home telecom && \
    chown -R telecom:telecom /app

USER telecom
WORKDIR /app

# Default MCP server command (override in docker-compose)
CMD ["python", "-m", "mcp_servers.prometheus_server.server"]

# ============================================
# Worker Stage - For background processing
# ============================================
FROM runtime as worker

# Worker-specific environment variables
ENV WORKER_TYPE=general \
    WORKER_CONCURRENCY=4

# Command for worker processes
CMD ["python", "-m", "telecom_rca_agent.worker.main"]

# ============================================
# Testing Stage - For running tests
# ============================================
FROM development as testing

# Copy test files
COPY tests/ /app/tests/

# Install test dependencies
RUN pip install pytest pytest-asyncio pytest-cov pytest-xdist

# Test command
CMD ["python", "-m", "pytest", "tests/", "-v", "--cov=telecom_rca_agent"]

# ============================================
# Build information
# ============================================
LABEL maintainer="Telecom RCA Agent Team <team@telecom-rca.com>" \
      version="1.0.0" \
      description="Production-ready multi-agent system for telecom network root cause analysis" \
      org.opencontainers.image.title="Telecom RCA Agent" \
      org.opencontainers.image.description="LangGraph-based multi-agent system for 5G network troubleshooting" \
      org.opencontainers.image.vendor="Telecom RCA Team" \
      org.opencontainers.image.licenses="MIT" \
      org.opencontainers.image.source="https://github.com/your-org/telecom-rca-agent"

# Expose ports
EXPOSE 8000 8001 8002 8003 8080 8501