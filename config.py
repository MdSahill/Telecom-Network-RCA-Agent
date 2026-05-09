"""
Configuration module for Telecom RCA Agent System

Handles environment variable loading and validation using Pydantic settings.
Provides centralized configuration management for all system components.
"""

import os
from typing import Optional, List, Dict, Any
from pathlib import Path

from pydantic import BaseSettings, Field, validator
from pydantic.env_settings import SettingsSourceCallable


class LLMConfig(BaseSettings):
    """Large Language Model configuration."""

    # OpenAI Configuration
    openai_api_key: Optional[str] = Field(None, env="OPENAI_API_KEY")
    openai_model: str = Field("gpt-4-turbo", env="OPENAI_MODEL")
    openai_embedding_model: str = Field("text-embedding-3-large", env="OPENAI_EMBEDDING_MODEL")

    # Anthropic Configuration
    anthropic_api_key: Optional[str] = Field(None, env="ANTHROPIC_API_KEY")
    anthropic_model: str = Field("claude-3-opus-20240229", env="ANTHROPIC_MODEL")

    # AWS Bedrock Configuration
    aws_access_key_id: Optional[str] = Field(None, env="AWS_ACCESS_KEY_ID")
    aws_secret_access_key: Optional[str] = Field(None, env="AWS_SECRET_ACCESS_KEY")
    aws_region: str = Field("us-east-1", env="AWS_REGION")
    bedrock_model_id: str = Field("anthropic.claude-3-opus-20240229-v1:0", env="BEDROCK_MODEL_ID")


class VectorDBConfig(BaseSettings):
    """Vector database (Milvus) configuration."""

    host: str = Field("localhost", env="MILVUS_HOST")
    port: int = Field(19530, env="MILVUS_PORT")
    user: str = Field("", env="MILVUS_USER")
    password: str = Field("", env="MILVUS_PASSWORD")
    database: str = Field("telecom_rca", env="MILVUS_DATABASE")
    collection_name: str = Field("specifications", env="MILVUS_COLLECTION_NAME")
    index_type: str = Field("IVF_FLAT", env="MILVUS_INDEX_TYPE")
    metric_type: str = Field("L2", env="MILVUS_METRIC_TYPE")
    nlist: int = Field(1024, env="MILVUS_NLIST")

    @validator("port")
    def validate_port(cls, v):
        if not 1 <= v <= 65535:
            raise ValueError("Port must be between 1 and 65535")
        return v


class MCPServerConfig(BaseSettings):
    """MCP (Model Context Protocol) servers configuration."""

    # Prometheus Mock Server
    prometheus_host: str = Field("localhost", env="PROMETHEUS_SERVER_HOST")
    prometheus_port: int = Field(8001, env="PROMETHEUS_SERVER_PORT")
    prometheus_mock_data_path: str = Field("./data/synthetic/prometheus_metrics.json", env="PROMETHEUS_MOCK_DATA_PATH")

    # Ticketing System Server
    ticketing_host: str = Field("localhost", env="TICKETING_SERVER_HOST")
    ticketing_port: int = Field(8002, env="TICKETING_SERVER_PORT")
    ticketing_database_url: str = Field("sqlite:///./data/tickets.db", env="TICKETING_DATABASE_URL")

    # Network Topology Server
    topology_host: str = Field("localhost", env="TOPOLOGY_SERVER_HOST")
    topology_port: int = Field(8003, env="TOPOLOGY_SERVER_PORT")
    topology_data_path: str = Field("./data/synthetic/network_topology.json", env="TOPOLOGY_DATA_PATH")


class AppConfig(BaseSettings):
    """Main application configuration."""

    # FastAPI Server
    host: str = Field("0.0.0.0", env="APP_HOST")
    port: int = Field(8000, env="APP_PORT")
    workers: int = Field(4, env="APP_WORKERS")
    log_level: str = Field("INFO", env="APP_LOG_LEVEL")
    reload: bool = Field(False, env="APP_RELOAD")

    # Streamlit Dashboard
    streamlit_port: int = Field(8501, env="STREAMLIT_PORT")
    streamlit_host: str = Field("localhost", env="STREAMLIT_HOST")

    # Environment
    environment: str = Field("development", env="ENVIRONMENT")
    debug: bool = Field(True, env="DEBUG")
    testing: bool = Field(False, env="TESTING")

    @validator("log_level")
    def validate_log_level(cls, v):
        valid_levels = ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
        if v.upper() not in valid_levels:
            raise ValueError(f"Log level must be one of {valid_levels}")
        return v.upper()


class RedisConfig(BaseSettings):
    """Redis cache configuration."""

    host: str = Field("localhost", env="REDIS_HOST")
    port: int = Field(6379, env="REDIS_PORT")
    db: int = Field(0, env="REDIS_DB")
    password: str = Field("", env="REDIS_PASSWORD")
    cache_ttl: int = Field(3600, env="CACHE_TTL")

    @validator("port")
    def validate_port(cls, v):
        if not 1 <= v <= 65535:
            raise ValueError("Port must be between 1 and 65535")
        return v


class WorkflowConfig(BaseSettings):
    """LangGraph workflow configuration."""

    # LangGraph Configuration
    checkpointer: str = Field("memory", env="LANGGRAPH_CHECKPOINTER")
    thread_ttl: int = Field(7200, env="LANGGRAPH_THREAD_TTL")

    # Agent Configuration
    max_retrieval_results: int = Field(5, env="MAX_RETRIEVAL_RESULTS")
    min_confidence_threshold: float = Field(0.7, env="MIN_CONFIDENCE_THRESHOLD")
    enable_human_review: bool = Field(True, env="ENABLE_HUMAN_REVIEW")
    timeout_seconds: int = Field(300, env="WORKFLOW_TIMEOUT_SECONDS")
    parallel_tool_execution: bool = Field(True, env="PARALLEL_TOOL_EXECUTION")
    citation_required: bool = Field(True, env="CITATION_REQUIRED")

    @validator("min_confidence_threshold")
    def validate_confidence_threshold(cls, v):
        if not 0.0 <= v <= 1.0:
            raise ValueError("Confidence threshold must be between 0.0 and 1.0")
        return v

    @validator("max_retrieval_results")
    def validate_max_results(cls, v):
        if not 1 <= v <= 20:
            raise ValueError("Max retrieval results must be between 1 and 20")
        return v


class KnowledgeBaseConfig(BaseSettings):
    """Knowledge base and document processing configuration."""

    # Data Paths
    spec_data_path: str = Field("./data/specifications", env="SPEC_DATA_PATH")
    runbook_data_path: str = Field("./data/runbooks", env="RUNBOOK_DATA_PATH")
    synthetic_data_path: str = Field("./data/synthetic", env="SYNTHETIC_DATA_PATH")

    # Document Processing
    chunk_size: int = Field(1000, env="CHUNK_SIZE")
    chunk_overlap: int = Field(200, env="CHUNK_OVERLAP")
    max_chunk_size: int = Field(2000, env="MAX_CHUNK_SIZE")
    preserve_clause_numbers: bool = Field(True, env="PRESERVE_CLAUSE_NUMBERS")

    @validator("chunk_size", "chunk_overlap", "max_chunk_size")
    def validate_chunk_sizes(cls, v):
        if v <= 0:
            raise ValueError("Chunk sizes must be positive integers")
        return v


class MonitoringConfig(BaseSettings):
    """Monitoring and observability configuration."""

    # LangSmith Tracing
    langchain_tracing_v2: bool = Field(False, env="LANGCHAIN_TRACING_V2")
    langchain_api_key: Optional[str] = Field(None, env="LANGCHAIN_API_KEY")
    langchain_project: str = Field("telecom-rca-agent", env="LANGCHAIN_PROJECT")

    # Prometheus Metrics
    prometheus_metrics_port: int = Field(8080, env="PROMETHEUS_METRICS_PORT")
    metrics_enabled: bool = Field(True, env="METRICS_ENABLED")

    # Logging Configuration
    log_level: str = Field("INFO", env="LOG_LEVEL")
    log_format: str = Field("json", env="LOG_FORMAT")
    log_file: str = Field("./logs/telecom-rca.log", env="LOG_FILE")

    @validator("log_format")
    def validate_log_format(cls, v):
        valid_formats = ["json", "text", "structured"]
        if v.lower() not in valid_formats:
            raise ValueError(f"Log format must be one of {valid_formats}")
        return v.lower()


class SecurityConfig(BaseSettings):
    """Security and authentication configuration."""

    # JWT Configuration
    jwt_secret_key: str = Field("your_jwt_secret_key_here", env="JWT_SECRET_KEY")
    jwt_algorithm: str = Field("HS256", env="JWT_ALGORITHM")
    jwt_access_token_expire_minutes: int = Field(60, env="JWT_ACCESS_TOKEN_EXPIRE_MINUTES")

    # API Keys
    api_key_header: str = Field("X-API-Key", env="API_KEY_HEADER")
    admin_api_key: str = Field("your_admin_api_key_here", env="ADMIN_API_KEY")


class FeatureFlagsConfig(BaseSettings):
    """Feature flags configuration."""

    enable_real_3gpp_specs: bool = Field(False, env="ENABLE_REAL_3GPP_SPECS")
    enable_mcp_tools: bool = Field(True, env="ENABLE_MCP_TOOLS")
    enable_vector_search: bool = Field(True, env="ENABLE_VECTOR_SEARCH")
    enable_mock_data: bool = Field(True, env="ENABLE_MOCK_DATA")
    enable_metrics_collection: bool = Field(True, env="ENABLE_METRICS_COLLECTION")
    enable_async_processing: bool = Field(True, env="ENABLE_ASYNC_PROCESSING")


class TelecomRCAConfig(BaseSettings):
    """
    Main configuration class that combines all config sections.

    This class loads configuration from environment variables and provides
    a single entry point for accessing all system configurations.
    """

    # Component configurations
    llm: LLMConfig = LLMConfig()
    vector_db: VectorDBConfig = VectorDBConfig()
    mcp_servers: MCPServerConfig = MCPServerConfig()
    app: AppConfig = AppConfig()
    redis: RedisConfig = RedisConfig()
    workflow: WorkflowConfig = WorkflowConfig()
    knowledge_base: KnowledgeBaseConfig = KnowledgeBaseConfig()
    monitoring: MonitoringConfig = MonitoringConfig()
    security: SecurityConfig = SecurityConfig()
    feature_flags: FeatureFlagsConfig = FeatureFlagsConfig()

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False
        allow_population_by_field_name = True

    def __init__(self, env_file: Optional[str] = None):
        """
        Initialize configuration.

        Args:
            env_file: Optional path to environment file
        """
        if env_file:
            self.Config.env_file = env_file

        super().__init__()

        # Validate configuration
        self._validate_configuration()

    def _validate_configuration(self) -> None:
        """Validate configuration consistency and requirements."""

        # Check required API keys based on feature flags
        if not self.feature_flags.enable_mock_data:
            if not self.llm.openai_api_key and not self.llm.anthropic_api_key:
                raise ValueError(
                    "At least one LLM API key must be provided when mock data is disabled"
                )

        # Validate data paths exist
        for path_name, path_value in [
            ("spec_data_path", self.knowledge_base.spec_data_path),
            ("runbook_data_path", self.knowledge_base.runbook_data_path),
            ("synthetic_data_path", self.knowledge_base.synthetic_data_path),
        ]:
            if not Path(path_value).exists():
                Path(path_value).mkdir(parents=True, exist_ok=True)

        # Validate chunk size relationships
        if self.knowledge_base.chunk_overlap >= self.knowledge_base.chunk_size:
            raise ValueError("Chunk overlap must be smaller than chunk size")

        if self.knowledge_base.max_chunk_size < self.knowledge_base.chunk_size:
            raise ValueError("Max chunk size must be >= chunk size")

    def get_database_url(self) -> str:
        """Get database URL for the environment."""
        if self.app.testing:
            return "sqlite:///./test.db"
        return self.mcp_servers.ticketing_database_url

    def get_milvus_uri(self) -> str:
        """Get Milvus connection URI."""
        if self.vector_db.user and self.vector_db.password:
            return f"http://{self.vector_db.user}:{self.vector_db.password}@{self.vector_db.host}:{self.vector_db.port}"
        return f"http://{self.vector_db.host}:{self.vector_db.port}"

    def get_redis_url(self) -> str:
        """Get Redis connection URL."""
        auth_part = f":{self.redis.password}@" if self.redis.password else ""
        return f"redis://{auth_part}{self.redis.host}:{self.redis.port}/{self.redis.db}"

    def is_development(self) -> bool:
        """Check if running in development environment."""
        return self.app.environment.lower() == "development"

    def is_production(self) -> bool:
        """Check if running in production environment."""
        return self.app.environment.lower() == "production"

    def get_log_config(self) -> Dict[str, Any]:
        """Get logging configuration dictionary."""
        return {
            "version": 1,
            "disable_existing_loggers": False,
            "formatters": {
                "default": {
                    "format": "%(asctime)s - %(name)s - %(levelname)s - %(message)s",
                },
                "detailed": {
                    "format": "%(asctime)s - %(name)s - %(levelname)s - %(module)s - %(funcName)s - %(message)s",
                },
            },
            "handlers": {
                "default": {
                    "formatter": "default",
                    "class": "logging.StreamHandler",
                    "stream": "ext://sys.stdout",
                },
                "file": {
                    "formatter": "detailed",
                    "class": "logging.FileHandler",
                    "filename": self.monitoring.log_file,
                },
            },
            "root": {
                "level": self.monitoring.log_level,
                "handlers": ["default", "file"],
            },
        }


# Global configuration instance
config = TelecomRCAConfig()


def get_config() -> TelecomRCAConfig:
    """Get the global configuration instance."""
    return config


def reload_config(env_file: Optional[str] = None) -> TelecomRCAConfig:
    """Reload configuration from environment."""
    global config
    config = TelecomRCAConfig(env_file)
    return config