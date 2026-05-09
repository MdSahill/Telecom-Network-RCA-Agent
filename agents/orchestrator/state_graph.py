"""
LangGraph StateGraph implementation for telecom RCA agent orchestration.

Coordinates the multi-agent workflow: Alert Input → Triage → Retrieval → RCA → Output
with proper state management, error handling, and human-in-the-loop integration.
"""

import asyncio
import logging
from typing import Dict, Any, List, Optional
from datetime import datetime

from langgraph.graph import StateGraph, START, END
from langgraph.graph.state import CompiledStateGraph
from langgraph.checkpoint.memory import MemorySaver

from .state_models import (
    TelecomAlertState,
    TelecomAlert,
    WorkflowStep,
    AgentType,
    AlertSeverity,
    WorkflowConfig
)

logger = logging.getLogger(__name__)


class TelecomRCAOrchestrator:
    """
    Main orchestrator class that manages the LangGraph workflow for telecom RCA.

    Coordinates three specialized agents:
    - Triage Agent: Classifies alerts and determines routing
    - Retrieval Agent: Performs RAG queries against knowledge base
    - RCA Agent: Synthesizes diagnosis and recommendations
    """

    def __init__(self, config: WorkflowConfig = None):
        """Initialize the orchestrator with configuration."""
        self.config = config or WorkflowConfig()
        self.graph = None
        self._agents = {}
        self._setup_graph()

    def register_agent(self, agent_type: AgentType, agent_instance):
        """Register an agent instance with the orchestrator."""
        self._agents[agent_type] = agent_instance
        logger.info(f"Registered {agent_type.value} agent")

    def _setup_graph(self) -> None:
        """Set up the LangGraph StateGraph with nodes and edges."""

        # Create the state graph
        graph = StateGraph(TelecomAlertState)

        # Add workflow nodes
        graph.add_node("triage", self._triage_node)
        graph.add_node("retrieval", self._retrieval_node)
        graph.add_node("rca", self._rca_node)
        graph.add_node("human_review", self._human_review_node)

        # Define the workflow edges
        graph.add_edge(START, "triage")
        graph.add_conditional_edges(
            "triage",
            self._should_proceed_to_retrieval,
            {
                "retrieval": "retrieval",
                "end": END,
                "human_review": "human_review"
            }
        )
        graph.add_edge("retrieval", "rca")
        graph.add_conditional_edges(
            "rca",
            self._should_require_human_review,
            {
                "human_review": "human_review",
                "end": END
            }
        )
        graph.add_edge("human_review", END)

        # Compile the graph with checkpointing
        memory = MemorySaver()
        self.graph = graph.compile(checkpointer=memory)
        logger.info("LangGraph workflow compiled successfully")

    async def _triage_node(self, state: TelecomAlertState) -> Dict[str, Any]:
        """
        Triage agent node: Classifies the alert and determines severity.

        Args:
            state: Current workflow state containing the alert

        Returns:
            Updated state with classification results
        """
        logger.info(f"Starting triage for alert: {state.alert.alert_text[:100]}...")

        try:
            state.current_step = WorkflowStep.TRIAGE

            # Get triage agent
            triage_agent = self._agents.get(AgentType.TRIAGE)
            if not triage_agent:
                state.add_error("Triage agent not registered", AgentType.TRIAGE)
                return {"current_step": WorkflowStep.END}

            # Run triage classification
            result = await triage_agent.classify_alert(state.alert)

            # Update state with triage results
            state.alert_category = result.get("category")
            state.severity = result.get("severity")
            state.triage_reasoning = result.get("reasoning")
            state.requires_immediate_attention = result.get("requires_immediate_attention", False)

            # Check for critical alerts that need immediate escalation
            if state.severity == AlertSeverity.CRITICAL:
                state.requires_human_review = True
                state.human_review_reason = "Critical severity alert requires immediate human attention"

            state.mark_step_complete(WorkflowStep.TRIAGE)
            logger.info(f"Triage complete: category={state.alert_category}, severity={state.severity}")

        except Exception as e:
            error_msg = f"Triage node failed: {str(e)}"
            logger.error(error_msg, exc_info=True)
            state.add_error(error_msg, AgentType.TRIAGE)

        return {
            "alert_category": state.alert_category,
            "severity": state.severity,
            "triage_reasoning": state.triage_reasoning,
            "requires_immediate_attention": state.requires_immediate_attention,
            "current_step": state.current_step,
            "errors": state.errors,
            "step_completion_times": state.step_completion_times
        }

    async def _retrieval_node(self, state: TelecomAlertState) -> Dict[str, Any]:
        """
        Retrieval agent node: Performs RAG queries against knowledge base.

        Args:
            state: Current workflow state with triage results

        Returns:
            Updated state with retrieved context
        """
        logger.info(f"Starting retrieval for category: {state.alert_category}")

        try:
            state.current_step = WorkflowStep.RETRIEVAL

            # Get retrieval agent
            retrieval_agent = self._agents.get(AgentType.RETRIEVAL)
            if not retrieval_agent:
                state.add_error("Retrieval agent not registered", AgentType.RETRIEVAL)
                return {"current_step": WorkflowStep.END}

            # Generate retrieval query based on alert and triage results
            query_context = {
                "alert_text": state.alert.alert_text,
                "category": state.alert_category,
                "severity": state.severity,
                "triage_reasoning": state.triage_reasoning
            }

            # Perform RAG retrieval
            retrieval_results = await retrieval_agent.retrieve_context(
                query_context,
                max_results=self.config.max_retrieval_results
            )

            # Update state with retrieval results
            state.retrieval_context = retrieval_results.get("results", [])
            state.retrieval_query = retrieval_results.get("query")
            state.retrieval_summary = retrieval_results.get("summary")

            if not state.retrieval_context:
                state.add_warning("No relevant context found in knowledge base", AgentType.RETRIEVAL)

            state.mark_step_complete(WorkflowStep.RETRIEVAL)
            logger.info(f"Retrieval complete: found {len(state.retrieval_context)} results")

        except Exception as e:
            error_msg = f"Retrieval node failed: {str(e)}"
            logger.error(error_msg, exc_info=True)
            state.add_error(error_msg, AgentType.RETRIEVAL)

        return {
            "retrieval_context": state.retrieval_context,
            "retrieval_query": state.retrieval_query,
            "retrieval_summary": state.retrieval_summary,
            "current_step": state.current_step,
            "errors": state.errors,
            "warnings": state.warnings,
            "step_completion_times": state.step_completion_times
        }

    async def _rca_node(self, state: TelecomAlertState) -> Dict[str, Any]:
        """
        RCA agent node: Synthesizes diagnosis and recommendations.

        Args:
            state: Current workflow state with retrieval context

        Returns:
            Updated state with diagnosis and recommendations
        """
        logger.info("Starting RCA analysis")

        try:
            state.current_step = WorkflowStep.RCA

            # Get RCA agent
            rca_agent = self._agents.get(AgentType.RCA)
            if not rca_agent:
                state.add_error("RCA agent not registered", AgentType.RCA)
                return {"current_step": WorkflowStep.END}

            # Prepare RCA context
            rca_context = {
                "alert": state.alert,
                "category": state.alert_category,
                "severity": state.severity,
                "triage_reasoning": state.triage_reasoning,
                "retrieval_context": state.retrieval_context,
                "tool_results": state.tool_results
            }

            # Perform root cause analysis
            rca_results = await rca_agent.analyze_root_cause(rca_context)

            # Update state with RCA results
            state.diagnosis = rca_results.get("diagnosis")
            state.confidence_score = rca_results.get("confidence_score")
            state.recommendations = rca_results.get("recommendations", [])
            state.citation_sources = rca_results.get("citation_sources", [])

            # Check if confidence is below threshold
            if (state.confidence_score and
                state.confidence_score < self.config.min_confidence_threshold):
                state.requires_human_review = True
                state.human_review_reason = f"Low confidence score: {state.confidence_score:.2f}"

            # Check if diagnosis requires approval
            if any(rec.requires_approval for rec in state.recommendations):
                state.requires_human_review = True
                state.human_review_reason = "High-impact recommendations require human approval"

            state.mark_step_complete(WorkflowStep.RCA)
            logger.info(f"RCA complete: confidence={state.confidence_score:.2f}, "
                       f"recommendations={len(state.recommendations)}")

        except Exception as e:
            error_msg = f"RCA node failed: {str(e)}"
            logger.error(error_msg, exc_info=True)
            state.add_error(error_msg, AgentType.RCA)

        return {
            "diagnosis": state.diagnosis,
            "confidence_score": state.confidence_score,
            "recommendations": state.recommendations,
            "citation_sources": state.citation_sources,
            "requires_human_review": state.requires_human_review,
            "human_review_reason": state.human_review_reason,
            "current_step": state.current_step,
            "errors": state.errors,
            "step_completion_times": state.step_completion_times
        }

    async def _human_review_node(self, state: TelecomAlertState) -> Dict[str, Any]:
        """
        Human review node: Handles human-in-the-loop interactions.

        Args:
            state: Current workflow state requiring human review

        Returns:
            Updated state with human approval status
        """
        logger.info(f"Human review required: {state.human_review_reason}")

        try:
            # For now, this is a placeholder that automatically approves
            # In a real implementation, this would integrate with a UI or notification system

            # Simulate human review process
            # This would be replaced with actual human interaction
            await asyncio.sleep(0.1)  # Placeholder for human review time

            # Auto-approve for demonstration (replace with real UI integration)
            state.approved_by_human = True

            state.mark_step_complete(WorkflowStep.END)
            logger.info("Human review completed (auto-approved for demo)")

        except Exception as e:
            error_msg = f"Human review node failed: {str(e)}"
            logger.error(error_msg, exc_info=True)
            state.add_error(error_msg)

        return {
            "approved_by_human": state.approved_by_human,
            "current_step": WorkflowStep.END,
            "step_completion_times": state.step_completion_times
        }

    def _should_proceed_to_retrieval(self, state: TelecomAlertState) -> str:
        """Conditional edge: Determine if workflow should proceed to retrieval."""

        # Check for critical errors
        if state.errors:
            logger.warning(f"Stopping workflow due to errors: {state.errors}")
            return "end"

        # Check if immediate human attention is required
        if state.requires_immediate_attention and state.severity == AlertSeverity.CRITICAL:
            logger.info("Routing to human review for critical alert")
            return "human_review"

        # Normal flow to retrieval
        return "retrieval"

    def _should_require_human_review(self, state: TelecomAlertState) -> str:
        """Conditional edge: Determine if human review is required after RCA."""

        # Check for errors
        if state.errors:
            return "end"

        # Check if human review is explicitly required
        if self.config.enable_human_review and state.requires_human_review:
            return "human_review"

        # Normal completion
        return "end"

    async def process_alert(self, alert: TelecomAlert, thread_id: str = None) -> TelecomAlertState:
        """
        Process a telecom alert through the complete RCA workflow.

        Args:
            alert: The telecom alert to process
            thread_id: Optional thread ID for conversation tracking

        Returns:
            Final workflow state with diagnosis and recommendations
        """
        logger.info(f"Processing alert: {alert.alert_text[:100]}...")

        # Initialize state
        initial_state = TelecomAlertState(alert=alert)

        # Configure thread
        config = {"configurable": {"thread_id": thread_id or "default"}}

        try:
            # Execute the workflow
            final_state = None
            async for state in self.graph.astream(initial_state, config):
                final_state = state

            # Calculate final timing
            if final_state:
                for key, state_value in final_state.items():
                    if isinstance(state_value, TelecomAlertState):
                        final_state = state_value
                        break

                final_state.calculate_total_time()
                logger.info(f"Workflow completed in {final_state.total_processing_time:.2f}s")

            return final_state

        except Exception as e:
            error_msg = f"Workflow execution failed: {str(e)}"
            logger.error(error_msg, exc_info=True)
            initial_state.add_error(error_msg)
            initial_state.current_step = WorkflowStep.END
            return initial_state

    def get_workflow_status(self, thread_id: str = None) -> Dict[str, Any]:
        """Get the current status of a workflow thread."""
        config = {"configurable": {"thread_id": thread_id or "default"}}

        try:
            # Get current state from checkpointer
            current_state = self.graph.get_state(config)
            if current_state and current_state.values:
                state = TelecomAlertState(**current_state.values)
                return state.get_summary()
        except Exception as e:
            logger.error(f"Failed to get workflow status: {str(e)}")

        return {"status": "unknown"}


# Factory function for creating orchestrator instances
def create_orchestrator(config: WorkflowConfig = None) -> TelecomRCAOrchestrator:
    """Create and return a configured orchestrator instance."""
    return TelecomRCAOrchestrator(config)