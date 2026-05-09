#!/usr/bin/env python3
"""
Main Application Entry Point for Telecom RCA Agent System

Integrates all components:
- LangGraph orchestrator with multi-agent workflow
- MCP servers for tools and data access
- RAG pipeline with vector database
- Streamlit dashboard for user interface
"""

import asyncio
import logging
import argparse
import sys
from pathlib import Path
from typing import Dict, Any, Optional

# Add current directory to Python path
sys.path.append(str(Path(__file__).parent))

from config import get_config
from agents.orchestrator.state_graph import create_orchestrator
from agents.orchestrator.state_models import TelecomAlert, WorkflowConfig
from agents.triage.agent import create_triage_agent
from agents.retrieval.agent import create_retrieval_agent
from agents.rca.agent import create_rca_agent
from agents.orchestrator.mcp_client import create_mcp_client
from knowledge_base.embeddings.telecom_embedder import create_telecom_embedder
from knowledge_base.vector_store.milvus_client import create_milvus_client

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class TelecomRCASystem:
    """
    Main system class that orchestrates all components of the Telecom RCA Agent.

    Provides:
    - System initialization and configuration
    - Component integration and lifecycle management
    - API endpoints for external access
    - Health monitoring and diagnostics
    """

    def __init__(self, config_file: Optional[str] = None):
        """Initialize the RCA system with configuration."""
        # Load configuration
        self.config = get_config()
        if config_file:
            # Reload with custom config file
            from config import reload_config
            self.config = reload_config(config_file)

        # Initialize components
        self.orchestrator = None
        self.mcp_client = None
        self.embedder = None
        self.vector_store = None
        self._initialized = False

        logger.info("Telecom RCA System initialized with configuration")

    async def initialize(self) -> bool:
        """
        Initialize all system components.

        Returns:
            True if initialization successful, False otherwise
        """
        logger.info("Initializing Telecom RCA Agent System...")

        try:
            # Initialize embeddings client
            if self.config.feature_flags.enable_vector_search:
                logger.info("Initializing embeddings client...")
                self.embedder = create_telecom_embedder(
                    primary_model=self.config.llm.openai_embedding_model,
                    cache_dir="./embeddings_cache"
                )

                # Initialize vector store if not using mock data
                if not self.config.feature_flags.enable_mock_data:
                    logger.info("Initializing vector database connection...")
                    self.vector_store = create_milvus_client(
                        host=self.config.vector_db.host,
                        port=self.config.vector_db.port,
                        collection_name=self.config.vector_db.collection_name
                    )
                    await self.vector_store.connect()
                    logger.info("Vector database connected")

            # Initialize MCP client for tool access
            if self.config.feature_flags.enable_mcp_tools:
                logger.info("Initializing MCP client...")
                self.mcp_client = create_mcp_client()
                await self.mcp_client.discover_tools()
                logger.info("MCP tools discovered")

            # Initialize workflow configuration
            workflow_config = WorkflowConfig(
                max_retrieval_results=self.config.workflow.max_retrieval_results,
                min_confidence_threshold=self.config.workflow.min_confidence_threshold,
                enable_human_review=self.config.workflow.enable_human_review,
                timeout_seconds=self.config.workflow.timeout_seconds,
                parallel_tool_execution=self.config.workflow.parallel_tool_execution,
                citation_required=self.config.workflow.citation_required
            )

            # Create and configure orchestrator
            logger.info("Initializing LangGraph orchestrator...")
            self.orchestrator = create_orchestrator(workflow_config)

            # Register agents with orchestrator
            triage_agent = create_triage_agent()
            retrieval_agent = create_retrieval_agent(self.vector_store, self.embedder)
            rca_agent = create_rca_agent(llm_client=None, mcp_client=self.mcp_client)

            self.orchestrator.register_agent("triage", triage_agent)
            self.orchestrator.register_agent("retrieval", retrieval_agent)
            self.orchestrator.register_agent("rca", rca_agent)

            self._initialized = True
            logger.info("Telecom RCA Agent System initialization completed successfully!")
            return True

        except Exception as e:
            logger.error(f"System initialization failed: {str(e)}", exc_info=True)
            return False

    async def process_alert(self, alert_text: str, **kwargs) -> Dict[str, Any]:
        """
        Process a telecom alert through the complete RCA workflow.

        Args:
            alert_text: Raw alert text to analyze
            **kwargs: Additional alert metadata

        Returns:
            Complete analysis results with diagnosis and recommendations
        """
        if not self._initialized:
            raise RuntimeError("System not initialized. Call initialize() first.")

        logger.info(f"Processing alert: {alert_text[:100]}...")

        try:
            # Create alert object
            alert = TelecomAlert(
                alert_text=alert_text,
                network_element=kwargs.get('network_element'),
                alarm_code=kwargs.get('alarm_code'),
                source_system=kwargs.get('source_system', 'api'),
                additional_context=kwargs.get('additional_context', {})
            )

            # Process through orchestrator
            thread_id = kwargs.get('thread_id', f"alert_{hash(alert_text) % 10000}")
            final_state = await self.orchestrator.process_alert(alert, thread_id)

            # Format response
            response = {
                "success": True,
                "alert": {
                    "alert_text": alert.alert_text,
                    "timestamp": alert.timestamp.isoformat(),
                    "source_system": alert.source_system
                },
                "analysis": {
                    "category": final_state.alert_category.value if final_state.alert_category else None,
                    "severity": final_state.severity.value if final_state.severity else None,
                    "confidence_score": final_state.confidence_score,
                    "diagnosis": final_state.diagnosis,
                    "recommendations": [
                        {
                            "action": rec.action,
                            "priority": rec.priority,
                            "estimated_impact": rec.estimated_impact,
                            "requires_approval": rec.requires_approval,
                            "supporting_evidence": rec.supporting_evidence
                        }
                        for rec in final_state.recommendations
                    ],
                    "citations": final_state.citation_sources,
                    "processing_time": final_state.total_processing_time
                },
                "workflow": {
                    "current_step": final_state.current_step.value,
                    "step_completion_times": {
                        step.value: time.isoformat()
                        for step, time in final_state.step_completion_times.items()
                    },
                    "requires_human_review": final_state.requires_human_review,
                    "human_review_reason": final_state.human_review_reason
                },
                "errors": final_state.errors,
                "warnings": final_state.warnings
            }

            logger.info(f"Alert processing completed in {final_state.total_processing_time:.2f}s")
            return response

        except Exception as e:
            logger.error(f"Alert processing failed: {str(e)}", exc_info=True)
            return {
                "success": False,
                "error": str(e),
                "alert": {
                    "alert_text": alert_text,
                    "timestamp": alert.timestamp.isoformat() if 'alert' in locals() else None
                }
            }

    async def get_system_status(self) -> Dict[str, Any]:
        """
        Get comprehensive system status and health information.

        Returns:
            System status dictionary
        """
        status = {
            "system_initialized": self._initialized,
            "timestamp": datetime.now().isoformat(),
            "configuration": {
                "environment": self.config.app.environment,
                "debug_mode": self.config.app.debug,
                "feature_flags": {
                    "mock_data": self.config.feature_flags.enable_mock_data,
                    "mcp_tools": self.config.feature_flags.enable_mcp_tools,
                    "vector_search": self.config.feature_flags.enable_vector_search,
                    "real_3gpp_specs": self.config.feature_flags.enable_real_3gpp_specs
                }
            },
            "components": {}
        }

        if self._initialized:
            # Check orchestrator status
            status["components"]["orchestrator"] = {
                "status": "active" if self.orchestrator else "inactive",
                "registered_agents": len(self.orchestrator._agents) if self.orchestrator else 0
            }

            # Check MCP client status
            if self.mcp_client:
                status["components"]["mcp_client"] = {
                    "status": "active",
                    "available_tools": len(self.mcp_client.available_tools),
                    "servers": list(self.mcp_client.servers.keys())
                }

            # Check vector database status
            if self.vector_store:
                try:
                    vector_stats = await self.vector_store.get_collection_stats()
                    status["components"]["vector_database"] = {
                        "status": "connected",
                        "stats": vector_stats
                    }
                except Exception as e:
                    status["components"]["vector_database"] = {
                        "status": "error",
                        "error": str(e)
                    }

            # Check embeddings client
            if self.embedder:
                try:
                    embedder_info = await self.embedder.get_model_info()
                    status["components"]["embeddings"] = {
                        "status": "active",
                        "info": embedder_info
                    }
                except Exception as e:
                    status["components"]["embeddings"] = {
                        "status": "error",
                        "error": str(e)
                    }

        return status

    async def shutdown(self):
        """Gracefully shutdown all system components."""
        logger.info("Shutting down Telecom RCA Agent System...")

        try:
            # Disconnect vector store
            if self.vector_store:
                await self.vector_store.disconnect()

            # Clear caches
            if self.embedder:
                self.embedder.clear_cache()

            self._initialized = False
            logger.info("System shutdown completed")

        except Exception as e:
            logger.error(f"Error during shutdown: {str(e)}")


async def run_api_server(system: TelecomRCASystem, port: int = 8000):
    """
    Run FastAPI server for HTTP access to the RCA system.

    Args:
        system: Initialized RCA system instance
        port: Port to run the server on
    """
    try:
        from fastapi import FastAPI, HTTPException
        from fastapi.middleware.cors import CORSMiddleware
        from pydantic import BaseModel
        import uvicorn

        app = FastAPI(
            title="Telecom Network RCA Agent",
            description="AI-powered root cause analysis for telecom networks",
            version="1.0.0"
        )

        # Add CORS middleware
        app.add_middleware(
            CORSMiddleware,
            allow_origins=["*"],
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

        class AlertRequest(BaseModel):
            alert_text: str
            network_element: Optional[str] = None
            alarm_code: Optional[str] = None
            source_system: Optional[str] = None
            thread_id: Optional[str] = None

        @app.get("/health")
        async def health_check():
            """Health check endpoint."""
            return {"status": "healthy", "timestamp": datetime.now().isoformat()}

        @app.get("/status")
        async def get_status():
            """Get system status."""
            return await system.get_system_status()

        @app.post("/analyze")
        async def analyze_alert(request: AlertRequest):
            """Analyze a telecom alert."""
            try:
                result = await system.process_alert(
                    alert_text=request.alert_text,
                    network_element=request.network_element,
                    alarm_code=request.alarm_code,
                    source_system=request.source_system,
                    thread_id=request.thread_id
                )
                return result
            except Exception as e:
                raise HTTPException(status_code=500, detail=str(e))

        logger.info(f"Starting API server on port {port}")
        config = uvicorn.Config(app, host="0.0.0.0", port=port, log_level="info")
        server = uvicorn.Server(config)
        await server.serve()

    except ImportError:
        logger.error("FastAPI not available. Install with: pip install fastapi uvicorn")
        return


async def run_cli_mode(system: TelecomRCASystem):
    """
    Run in CLI mode for interactive testing.

    Args:
        system: Initialized RCA system instance
    """
    print("\n🔧 Telecom Network RCA Agent - CLI Mode")
    print("=" * 50)
    print("Enter telecom alerts for analysis. Type 'quit' to exit.")
    print("Examples:")
    print("- RRC Connection Reject received from gNB-001")
    print("- AMF Service Unavailable in region US-WEST")
    print("- High packet loss detected on BACKHAUL_SF_002")
    print()

    while True:
        try:
            alert_text = input("\n🚨 Enter alert: ").strip()

            if alert_text.lower() in ['quit', 'exit', 'q']:
                break

            if not alert_text:
                continue

            print("\n⏳ Processing alert...")
            result = await system.process_alert(alert_text)

            if result["success"]:
                analysis = result["analysis"]
                print(f"\n✅ Analysis Complete (confidence: {analysis['confidence_score']:.1%})")
                print(f"📋 Category: {analysis['category']}")
                print(f"⚠️  Severity: {analysis['severity']}")
                print(f"🔍 Diagnosis: {analysis['diagnosis']}")

                if analysis['recommendations']:
                    print(f"\n💡 Recommendations:")
                    for i, rec in enumerate(analysis['recommendations'], 1):
                        print(f"  {i}. [{rec['priority']}] {rec['action']}")

                if analysis['citations']:
                    print(f"\n📚 Citations: {', '.join(analysis['citations'])}")

                print(f"⏱️  Processing time: {analysis['processing_time']:.1f}s")
            else:
                print(f"\n❌ Analysis failed: {result['error']}")

        except KeyboardInterrupt:
            break
        except Exception as e:
            print(f"\n❌ Error: {str(e)}")

    print("\n👋 Goodbye!")


async def main():
    """Main application entry point."""
    parser = argparse.ArgumentParser(description="Telecom Network RCA Agent")
    parser.add_argument("--config", help="Configuration file path")
    parser.add_argument("--mode", choices=["api", "cli", "dashboard"], default="api",
                       help="Run mode: api (default), cli, or dashboard")
    parser.add_argument("--port", type=int, default=8000, help="API server port")
    parser.add_argument("--init-data", action="store_true",
                       help="Initialize with synthetic data")

    args = parser.parse_args()

    # Initialize system
    system = TelecomRCASystem(args.config)

    if not await system.initialize():
        logger.error("System initialization failed. Exiting.")
        return 1

    try:
        # Initialize synthetic data if requested
        if args.init_data:
            logger.info("Initializing synthetic data...")
            from scripts.generate_synthetic_data import main as generate_data
            generate_data()

        # Run in selected mode
        if args.mode == "api":
            await run_api_server(system, args.port)
        elif args.mode == "cli":
            await run_cli_mode(system)
        elif args.mode == "dashboard":
            # Start API server in background for dashboard
            import subprocess
            import os

            # Start dashboard
            dashboard_cmd = ["streamlit", "run", "ui/streamlit_dashboard.py",
                           "--server.port", "8501", "--server.address", "0.0.0.0"]

            logger.info("Starting Streamlit dashboard on http://localhost:8501")
            subprocess.run(dashboard_cmd, cwd=os.path.dirname(__file__))

    except KeyboardInterrupt:
        logger.info("Received interrupt signal")
    finally:
        await system.shutdown()

    return 0


if __name__ == "__main__":
    try:
        exit_code = asyncio.run(main())
        sys.exit(exit_code)
    except Exception as e:
        logger.error(f"Application failed: {str(e)}", exc_info=True)
        sys.exit(1)