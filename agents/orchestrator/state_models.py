"""
Pydantic state models for the telecom RCA agent system.

Defines the data structures that flow through the LangGraph workflow,
ensuring type safety and validation across agent interactions.
"""

from datetime import datetime
from typing import Dict, List, Optional, Any, Literal
from pydantic import BaseModel, Field
from enum import Enum


class AlertSeverity(str, Enum):
    """Alert severity levels for telecom network issues."""
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


class AlertCategory(str, Enum):
    """Telecom protocol layer categories for alert classification."""
    RRC_LAYER = "rrc_layer"           # Radio Resource Control
    NAS_LAYER = "nas_layer"           # Non-Access Stratum
    PDCP_LAYER = "pdcp_layer"         # Packet Data Convergence Protocol
    RLC_LAYER = "rlc_layer"           # Radio Link Control
    MAC_LAYER = "mac_layer"           # Medium Access Control
    PHY_LAYER = "phy_layer"           # Physical Layer
    CORE_NETWORK = "core_network"     # 5G Core Network
    ACCESS_NETWORK = "access_network" # Radio Access Network
    TRANSPORT = "transport"           # Transport Network
    MANAGEMENT = "management"         # Network Management
    UNKNOWN = "unknown"


class AgentType(str, Enum):
    """Types of agents in the workflow."""
    TRIAGE = "triage"
    RETRIEVAL = "retrieval"
    RCA = "rca"


class WorkflowStep(str, Enum):
    """Workflow steps in the RCA process."""
    START = "start"
    TRIAGE = "triage"
    RETRIEVAL = "retrieval"
    RCA = "rca"
    END = "end"


class TelecomAlert(BaseModel):
    """Raw telecom network alert input."""
    alert_text: str = Field(..., description="Raw alert text from monitoring system")
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    source_system: str = Field(default="unknown", description="Originating monitoring system")
    network_element: Optional[str] = Field(None, description="Network element ID if available")
    alarm_code: Optional[str] = Field(None, description="Standard alarm code if available")
    additional_context: Dict[str, Any] = Field(default_factory=dict)


class RetrievalResult(BaseModel):
    """Result from knowledge base retrieval."""
    content: str = Field(..., description="Retrieved document content")
    source: str = Field(..., description="Source document (e.g., TS 23.501)")
    clause_number: Optional[str] = Field(None, description="Specification clause number")
    relevance_score: float = Field(..., description="Similarity score")
    metadata: Dict[str, Any] = Field(default_factory=dict)


class Recommendation(BaseModel):
    """RCA recommendation with supporting evidence."""
    action: str = Field(..., description="Recommended remediation action")
    priority: int = Field(..., ge=1, le=5, description="Priority level 1-5")
    estimated_impact: str = Field(..., description="Expected impact of the action")
    supporting_evidence: List[str] = Field(default_factory=list)
    requires_approval: bool = Field(default=False)


class ToolResult(BaseModel):
    """Result from MCP tool execution."""
    tool_name: str = Field(..., description="Name of the executed tool")
    parameters: Dict[str, Any] = Field(..., description="Tool input parameters")
    result: Any = Field(..., description="Tool execution result")
    execution_time: float = Field(..., description="Execution time in seconds")
    error: Optional[str] = Field(None, description="Error message if tool failed")


class TelecomAlertState(BaseModel):
    """
    Complete state object that flows through the LangGraph workflow.

    This represents the evolving understanding of a telecom alert as it
    progresses through triage, retrieval, and RCA agents.
    """
    # Original alert data
    alert: TelecomAlert = Field(..., description="Original alert information")

    # Triage agent outputs
    alert_category: Optional[AlertCategory] = Field(None, description="Classified alert category")
    severity: Optional[AlertSeverity] = Field(None, description="Assessed severity level")
    triage_reasoning: Optional[str] = Field(None, description="Triage classification reasoning")
    requires_immediate_attention: bool = Field(default=False)

    # Retrieval agent outputs
    retrieval_context: List[RetrievalResult] = Field(
        default_factory=list,
        description="Retrieved specification and runbook content"
    )
    retrieval_query: Optional[str] = Field(None, description="Generated RAG query")
    retrieval_summary: Optional[str] = Field(None, description="Summary of retrieved content")

    # RCA agent outputs
    diagnosis: Optional[str] = Field(None, description="Root cause diagnosis")
    confidence_score: Optional[float] = Field(
        None, ge=0.0, le=1.0, description="Confidence in diagnosis (0-1)"
    )
    recommendations: List[Recommendation] = Field(
        default_factory=list,
        description="Prioritized remediation recommendations"
    )
    citation_sources: List[str] = Field(
        default_factory=list,
        description="Cited specification sources"
    )

    # Tool execution results
    tool_results: Dict[str, ToolResult] = Field(
        default_factory=dict,
        description="Results from MCP tool executions"
    )

    # Workflow metadata
    current_step: WorkflowStep = Field(default=WorkflowStep.START)
    workflow_start_time: datetime = Field(default_factory=datetime.utcnow)
    step_completion_times: Dict[WorkflowStep, datetime] = Field(default_factory=dict)
    total_processing_time: Optional[float] = Field(None, description="Total workflow time in seconds")

    # Error handling
    errors: List[str] = Field(default_factory=list, description="Accumulated error messages")
    warnings: List[str] = Field(default_factory=list, description="Warning messages")

    # Human-in-the-loop
    requires_human_review: bool = Field(default=False)
    human_review_reason: Optional[str] = Field(None)
    approved_by_human: Optional[bool] = Field(None)

    def add_error(self, error_message: str, agent_type: Optional[AgentType] = None) -> None:
        """Add an error message to the state."""
        prefix = f"[{agent_type.value}] " if agent_type else ""
        self.errors.append(f"{prefix}{error_message}")

    def add_warning(self, warning_message: str, agent_type: Optional[AgentType] = None) -> None:
        """Add a warning message to the state."""
        prefix = f"[{agent_type.value}] " if agent_type else ""
        self.warnings.append(f"{prefix}{warning_message}")

    def mark_step_complete(self, step: WorkflowStep) -> None:
        """Mark a workflow step as completed with timestamp."""
        self.step_completion_times[step] = datetime.utcnow()

    def calculate_total_time(self) -> float:
        """Calculate total workflow processing time."""
        if WorkflowStep.END in self.step_completion_times:
            end_time = self.step_completion_times[WorkflowStep.END]
            self.total_processing_time = (end_time - self.workflow_start_time).total_seconds()
        return self.total_processing_time or 0.0

    def get_summary(self) -> Dict[str, Any]:
        """Get a summary of the current state for logging/monitoring."""
        return {
            "alert_category": self.alert_category,
            "severity": self.severity,
            "current_step": self.current_step,
            "has_diagnosis": self.diagnosis is not None,
            "num_recommendations": len(self.recommendations),
            "num_citations": len(self.citation_sources),
            "num_errors": len(self.errors),
            "processing_time": self.calculate_total_time(),
            "requires_human_review": self.requires_human_review
        }


class AgentMessage(BaseModel):
    """Standard message format between agents."""
    agent_type: AgentType = Field(..., description="Type of agent sending the message")
    content: str = Field(..., description="Message content")
    metadata: Dict[str, Any] = Field(default_factory=dict)
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class WorkflowConfig(BaseModel):
    """Configuration for the workflow execution."""
    max_retrieval_results: int = Field(default=5, ge=1, le=20)
    min_confidence_threshold: float = Field(default=0.7, ge=0.0, le=1.0)
    enable_human_review: bool = Field(default=True)
    timeout_seconds: int = Field(default=300, ge=30, le=1800)
    parallel_tool_execution: bool = Field(default=True)
    citation_required: bool = Field(default=True)