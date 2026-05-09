"""
RCA Agent for Telecom Network RCA System

Responsible for:
- Root cause analysis synthesis from retrieved context
- Diagnosis generation with confidence scoring
- Prioritized recommendation generation
- Citation tracking for specification sources
- Integration with MCP tools for additional data
"""

import logging
from typing import Dict, Any, List, Optional, Tuple
import asyncio
import json
from datetime import datetime

from ..orchestrator.state_models import (
    TelecomAlert,
    RetrievalResult,
    Recommendation,
    AlertCategory,
    AlertSeverity,
    AgentType
)

logger = logging.getLogger(__name__)


class TelecomRCAAgent:
    """
    Root Cause Analysis agent that synthesizes diagnosis and recommendations.

    Combines information from:
    - Triage classification results
    - Retrieved 3GPP specification content
    - MCP tool results (metrics, topology, etc.)
    - Domain-specific troubleshooting knowledge
    """

    def __init__(self, llm_client=None, mcp_client=None):
        """
        Initialize the RCA agent.

        Args:
            llm_client: LLM client for advanced reasoning
            mcp_client: MCP client for tool execution
        """
        self.llm_client = llm_client
        self.mcp_client = mcp_client
        self.agent_type = AgentType.RCA

        # Initialize knowledge base and reasoning templates
        self._setup_reasoning_templates()
        self._setup_recommendation_templates()

    def _setup_reasoning_templates(self) -> None:
        """Set up reasoning templates for different alert categories."""

        self.reasoning_templates = {
            AlertCategory.RRC_LAYER: {
                "analysis_framework": [
                    "Analyze RRC state machine transitions and failure points",
                    "Check UE capability and network configuration compatibility",
                    "Evaluate radio conditions and resource availability",
                    "Review security context and authentication status"
                ],
                "common_causes": {
                    "RRC_CONNECTION_REJECT": [
                        "Network congestion or overload",
                        "UE authentication failure",
                        "Radio resource unavailability",
                        "Configuration mismatch"
                    ],
                    "RRC_CONNECTION_TIMEOUT": [
                        "Poor radio conditions",
                        "Network element failure",
                        "Processing delays",
                        "Interface congestion"
                    ]
                }
            },
            AlertCategory.NAS_LAYER: {
                "analysis_framework": [
                    "Examine NAS message flow and procedure compliance",
                    "Verify EMM/ESM state consistency",
                    "Check security context and authentication",
                    "Analyze mobility management procedures"
                ],
                "common_causes": {
                    "ATTACH_REJECT": [
                        "Authentication/authorization failure",
                        "Subscription profile issues",
                        "Core network unavailability",
                        "Policy enforcement"
                    ],
                    "SERVICE_REJECT": [
                        "Bearer establishment failure",
                        "QoS policy violation",
                        "Network capacity limits",
                        "Service unavailability"
                    ]
                }
            },
            AlertCategory.CORE_NETWORK: {
                "analysis_framework": [
                    "Check 5GC network function status and connectivity",
                    "Verify service registration and discovery",
                    "Analyze inter-NF communication and dependencies",
                    "Review load balancing and scaling behavior"
                ],
                "common_causes": {
                    "AMF_UNAVAILABLE": [
                        "AMF service failure or restart",
                        "Database connectivity issues",
                        "Network function overload",
                        "Configuration errors"
                    ],
                    "SMF_SESSION_FAILURE": [
                        "UPF connectivity failure",
                        "Policy rule conflicts",
                        "Resource allocation limits",
                        "Inter-PLMN routing issues"
                    ]
                }
            },
            AlertCategory.ACCESS_NETWORK: {
                "analysis_framework": [
                    "Evaluate base station health and connectivity",
                    "Check cell coverage and interference patterns",
                    "Analyze handover performance and neighbor relations",
                    "Review backhaul network performance"
                ],
                "common_causes": {
                    "CELL_OUTAGE": [
                        "Base station hardware failure",
                        "Backhaul connectivity loss",
                        "Power supply issues",
                        "Software faults"
                    ],
                    "HANDOVER_FAILURE": [
                        "Inter-cell interference",
                        "Neighbor relation misconfiguration",
                        "Load imbalance",
                        "Timing synchronization issues"
                    ]
                }
            }
        }

    def _setup_recommendation_templates(self) -> None:
        """Set up recommendation templates for different scenarios."""

        self.recommendation_templates = {
            AlertCategory.RRC_LAYER: {
                "immediate_actions": [
                    {
                        "action": "Check UE registration status and retry connection",
                        "priority": 1,
                        "estimated_impact": "Resolves individual UE connectivity issues",
                        "requires_approval": False
                    },
                    {
                        "action": "Review cell load and consider load balancing",
                        "priority": 2,
                        "estimated_impact": "Reduces network congestion",
                        "requires_approval": True
                    }
                ],
                "preventive_actions": [
                    {
                        "action": "Optimize RRC connection parameters",
                        "priority": 3,
                        "estimated_impact": "Improves connection success rate",
                        "requires_approval": True
                    }
                ]
            },
            AlertCategory.CORE_NETWORK: {
                "immediate_actions": [
                    {
                        "action": "Verify AMF/SMF service status and restart if needed",
                        "priority": 1,
                        "estimated_impact": "Restores core network functionality",
                        "requires_approval": True
                    },
                    {
                        "action": "Check network function service discovery",
                        "priority": 2,
                        "estimated_impact": "Resolves service routing issues",
                        "requires_approval": False
                    }
                ],
                "preventive_actions": [
                    {
                        "action": "Implement enhanced monitoring for critical NFs",
                        "priority": 4,
                        "estimated_impact": "Improves early problem detection",
                        "requires_approval": True
                    }
                ]
            }
        }

    async def analyze_root_cause(self, rca_context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Perform comprehensive root cause analysis.

        Args:
            rca_context: Context containing all available information

        Returns:
            Dictionary with diagnosis, recommendations, and citations
        """
        logger.info("Starting comprehensive root cause analysis")

        try:
            # Extract context components
            alert = rca_context.get("alert")
            category = rca_context.get("category")
            severity = rca_context.get("severity")
            triage_reasoning = rca_context.get("triage_reasoning")
            retrieval_context = rca_context.get("retrieval_context", [])
            tool_results = rca_context.get("tool_results", {})

            # Perform multi-stage analysis
            analysis_results = await self._perform_analysis(
                alert, category, severity, retrieval_context, tool_results
            )

            # Generate diagnosis
            diagnosis = self._synthesize_diagnosis(
                alert, category, analysis_results, retrieval_context
            )

            # Calculate confidence score
            confidence_score = self._calculate_confidence(
                analysis_results, retrieval_context, category
            )

            # Generate recommendations
            recommendations = self._generate_recommendations(
                category, analysis_results, severity
            )

            # Extract citations
            citation_sources = self._extract_citations(retrieval_context)

            return {
                "diagnosis": diagnosis,
                "confidence_score": confidence_score,
                "recommendations": recommendations,
                "citation_sources": citation_sources,
                "analysis_details": analysis_results
            }

        except Exception as e:
            logger.error(f"Root cause analysis failed: {str(e)}", exc_info=True)
            return {
                "diagnosis": f"RCA analysis failed: {str(e)}",
                "confidence_score": 0.0,
                "recommendations": [],
                "citation_sources": [],
                "analysis_details": {"error": str(e)}
            }

    async def _perform_analysis(
        self,
        alert: TelecomAlert,
        category: AlertCategory,
        severity: AlertSeverity,
        retrieval_context: List[RetrievalResult],
        tool_results: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Perform detailed analysis using multiple information sources."""

        analysis = {
            "alert_analysis": {},
            "specification_analysis": {},
            "tool_analysis": {},
            "pattern_analysis": {},
            "impact_analysis": {}
        }

        # Analyze alert content
        analysis["alert_analysis"] = self._analyze_alert_content(alert, category)

        # Analyze retrieved specifications
        analysis["specification_analysis"] = self._analyze_specifications(
            retrieval_context, category
        )

        # Analyze tool results if available
        if tool_results:
            analysis["tool_analysis"] = await self._analyze_tool_results(tool_results)

        # Perform pattern recognition
        analysis["pattern_analysis"] = self._analyze_patterns(alert, category)

        # Assess impact
        analysis["impact_analysis"] = self._assess_impact(alert, category, severity)

        return analysis

    def _analyze_alert_content(
        self, alert: TelecomAlert, category: AlertCategory
    ) -> Dict[str, Any]:
        """Analyze the alert content for key indicators."""

        analysis = {
            "key_indicators": [],
            "error_codes": [],
            "network_elements": [],
            "timing_info": {}
        }

        alert_text = alert.alert_text.lower()

        # Extract error codes and identifiers
        import re

        # Look for common error patterns
        error_patterns = [
            r'error[:\s]+(\w+)',
            r'code[:\s]+(\d+)',
            r'result[:\s]+(\w+)',
            r'cause[:\s]+(\w+)'
        ]

        for pattern in error_patterns:
            matches = re.findall(pattern, alert_text)
            analysis["error_codes"].extend(matches)

        # Extract network element information
        if alert.network_element:
            analysis["network_elements"].append(alert.network_element)

        # Network element patterns
        ne_patterns = [
            r'(gnb|enb)[-_]?(\w+)',
            r'cell[-_]?(\w+)',
            r'(amf|smf|upf)[-_]?(\w+)'
        ]

        for pattern in ne_patterns:
            matches = re.findall(pattern, alert_text)
            analysis["network_elements"].extend([match[0] if isinstance(match, tuple) else match for match in matches])

        # Key indicators based on category
        if category in self.reasoning_templates:
            template = self.reasoning_templates[category]
            for cause_key, indicators in template.get("common_causes", {}).items():
                if any(indicator.lower() in alert_text for indicator in cause_key.lower().split('_')):
                    analysis["key_indicators"].extend(indicators)

        # Timing analysis
        analysis["timing_info"] = {
            "alert_timestamp": alert.timestamp.isoformat(),
            "time_since_alert": (datetime.utcnow() - alert.timestamp).total_seconds()
        }

        return analysis

    def _analyze_specifications(
        self, retrieval_context: List[RetrievalResult], category: AlertCategory
    ) -> Dict[str, Any]:
        """Analyze retrieved specification content for relevant procedures."""

        analysis = {
            "relevant_procedures": [],
            "specification_compliance": [],
            "procedure_steps": [],
            "error_handling": []
        }

        if not retrieval_context:
            return analysis

        for result in retrieval_context:
            content_lower = result.content.lower()

            # Extract procedure names
            procedure_patterns = [
                r'(\w+\s+procedure)',
                r'(\w+\s+establishment)',
                r'(\w+\s+release)',
                r'(\w+\s+setup)'
            ]

            for pattern in procedure_patterns:
                matches = re.findall(pattern, content_lower)
                analysis["relevant_procedures"].extend(matches)

            # Look for error handling guidance
            if any(word in content_lower for word in ['error', 'failure', 'reject', 'timeout']):
                analysis["error_handling"].append({
                    "source": result.source,
                    "clause": result.clause_number,
                    "content": result.content[:200] + "..." if len(result.content) > 200 else result.content
                })

            # Extract procedure steps
            if "shall" in content_lower or "should" in content_lower:
                analysis["procedure_steps"].append({
                    "source": result.source,
                    "content": result.content[:150] + "..." if len(result.content) > 150 else result.content
                })

        return analysis

    async def _analyze_tool_results(self, tool_results: Dict[str, Any]) -> Dict[str, Any]:
        """Analyze results from MCP tool executions."""

        analysis = {
            "metrics_analysis": {},
            "topology_analysis": {},
            "ticketing_analysis": {}
        }

        # Analyze Prometheus metrics if available
        if "prometheus" in tool_results:
            metrics_data = tool_results["prometheus"]
            analysis["metrics_analysis"] = {
                "has_metrics": True,
                "metric_trends": "Analysis pending - requires metric processing implementation",
                "anomalies": []
            }

        # Analyze network topology if available
        if "network_topology" in tool_results:
            topology_data = tool_results["network_topology"]
            analysis["topology_analysis"] = {
                "affected_nodes": [],
                "impact_radius": "To be determined",
                "redundancy_status": "Unknown"
            }

        # Analyze ticketing system if available
        if "ticketing" in tool_results:
            ticket_data = tool_results["ticketing"]
            analysis["ticketing_analysis"] = {
                "similar_incidents": [],
                "resolution_patterns": [],
                "escalation_history": []
            }

        return analysis

    def _analyze_patterns(
        self, alert: TelecomAlert, category: AlertCategory
    ) -> Dict[str, Any]:
        """Analyze patterns and correlations."""

        analysis = {
            "known_patterns": [],
            "correlation_indicators": [],
            "seasonal_factors": []
        }

        alert_text = alert.alert_text.lower()

        # Known pattern recognition
        if category in self.reasoning_templates:
            template = self.reasoning_templates[category]
            for cause_type, causes in template.get("common_causes", {}).items():
                pattern_score = 0
                for cause in causes:
                    if any(word in alert_text for word in cause.lower().split()):
                        pattern_score += 1

                if pattern_score > 0:
                    analysis["known_patterns"].append({
                        "pattern_type": cause_type,
                        "confidence": pattern_score / len(causes),
                        "matched_causes": causes[:pattern_score]
                    })

        # Time-based correlation indicators
        hour = alert.timestamp.hour
        if 8 <= hour <= 17:
            analysis["correlation_indicators"].append("Business hours - high traffic period")
        elif 0 <= hour <= 6:
            analysis["correlation_indicators"].append("Maintenance window - possible configuration changes")

        return analysis

    def _assess_impact(
        self, alert: TelecomAlert, category: AlertCategory, severity: AlertSeverity
    ) -> Dict[str, Any]:
        """Assess the impact of the alert on network operations."""

        impact = {
            "service_impact": "Unknown",
            "user_impact": "Unknown",
            "business_impact": "Unknown",
            "geographic_scope": "Unknown",
            "estimated_affected_users": 0
        }

        # Impact assessment based on category and severity
        category_impact_map = {
            AlertCategory.CORE_NETWORK: {
                AlertSeverity.CRITICAL: {
                    "service_impact": "Complete service disruption",
                    "user_impact": "All users unable to connect or maintain sessions",
                    "business_impact": "Severe revenue loss and SLA violations"
                },
                AlertSeverity.HIGH: {
                    "service_impact": "Significant degradation",
                    "user_impact": "Connection failures and dropped calls",
                    "business_impact": "Customer complaints and potential churn"
                }
            },
            AlertCategory.ACCESS_NETWORK: {
                AlertSeverity.CRITICAL: {
                    "service_impact": "Cell coverage loss",
                    "user_impact": "Users in affected area cannot connect",
                    "business_impact": "Regional service outage"
                }
            }
        }

        # Get impact details
        if category in category_impact_map:
            category_impacts = category_impact_map[category]
            if severity in category_impacts:
                impact.update(category_impacts[severity])

        # Estimate affected users based on category and network element
        if alert.network_element:
            if "cell" in alert.network_element.lower():
                impact["estimated_affected_users"] = 500  # Typical cell capacity
                impact["geographic_scope"] = "Local cell coverage area"
            elif any(nf in alert.network_element.lower() for nf in ["amf", "smf"]):
                impact["estimated_affected_users"] = 10000  # Regional NF impact
                impact["geographic_scope"] = "Regional network function coverage"

        return impact

    def _synthesize_diagnosis(
        self,
        alert: TelecomAlert,
        category: AlertCategory,
        analysis_results: Dict[str, Any],
        retrieval_context: List[RetrievalResult]
    ) -> str:
        """Synthesize comprehensive diagnosis from all analysis results."""

        diagnosis_parts = []

        # Start with alert summary
        diagnosis_parts.append(
            f"Analysis of {category.value.replace('_', ' ').title()} alert: "
            f"'{alert.alert_text[:100]}{'...' if len(alert.alert_text) > 100 else ''}'"
        )

        # Add key findings from alert analysis
        alert_analysis = analysis_results.get("alert_analysis", {})
        if alert_analysis.get("key_indicators"):
            indicators = alert_analysis["key_indicators"][:3]  # Top 3 indicators
            diagnosis_parts.append(
                f"Key indicators suggest: {', '.join(indicators)}"
            )

        # Add specification-based analysis
        spec_analysis = analysis_results.get("specification_analysis", {})
        if spec_analysis.get("error_handling"):
            diagnosis_parts.append(
                f"According to retrieved specifications, this type of error typically "
                f"requires following standard {category.value} procedures"
            )

        # Add pattern recognition results
        pattern_analysis = analysis_results.get("pattern_analysis", {})
        known_patterns = pattern_analysis.get("known_patterns", [])
        if known_patterns:
            best_pattern = max(known_patterns, key=lambda p: p["confidence"])
            diagnosis_parts.append(
                f"Pattern analysis indicates {best_pattern['pattern_type']} scenario "
                f"with {best_pattern['confidence']:.1%} confidence"
            )

        # Add impact assessment
        impact_analysis = analysis_results.get("impact_analysis", {})
        if impact_analysis.get("service_impact", "Unknown") != "Unknown":
            diagnosis_parts.append(
                f"Service impact: {impact_analysis['service_impact']}"
            )

        # Combine all parts
        diagnosis = ". ".join(diagnosis_parts) + "."

        return diagnosis

    def _calculate_confidence(
        self,
        analysis_results: Dict[str, Any],
        retrieval_context: List[RetrievalResult],
        category: AlertCategory
    ) -> float:
        """Calculate confidence score for the diagnosis."""

        confidence_factors = []

        # Factor 1: Quality of retrieved context
        if retrieval_context:
            avg_relevance = sum(r.relevance_score for r in retrieval_context) / len(retrieval_context)
            confidence_factors.append(min(avg_relevance, 0.9))
        else:
            confidence_factors.append(0.2)  # Low confidence without context

        # Factor 2: Pattern matching confidence
        pattern_analysis = analysis_results.get("pattern_analysis", {})
        known_patterns = pattern_analysis.get("known_patterns", [])
        if known_patterns:
            best_pattern_conf = max(p["confidence"] for p in known_patterns)
            confidence_factors.append(best_pattern_conf)
        else:
            confidence_factors.append(0.3)

        # Factor 3: Category classification confidence
        if category != AlertCategory.UNKNOWN:
            confidence_factors.append(0.8)
        else:
            confidence_factors.append(0.2)

        # Factor 4: Analysis completeness
        completed_analyses = sum(1 for analysis in analysis_results.values() if analysis)
        completeness_score = completed_analyses / 5.0  # 5 total analysis types
        confidence_factors.append(completeness_score)

        # Calculate weighted average
        return sum(confidence_factors) / len(confidence_factors)

    def _generate_recommendations(
        self,
        category: AlertCategory,
        analysis_results: Dict[str, Any],
        severity: AlertSeverity
    ) -> List[Recommendation]:
        """Generate prioritized recommendations based on analysis."""

        recommendations = []

        # Get template recommendations for this category
        if category in self.recommendation_templates:
            template = self.recommendation_templates[category]

            # Add immediate actions
            for action_template in template.get("immediate_actions", []):
                recommendation = Recommendation(
                    action=action_template["action"],
                    priority=action_template["priority"],
                    estimated_impact=action_template["estimated_impact"],
                    requires_approval=action_template["requires_approval"],
                    supporting_evidence=[
                        f"Category-specific recommendation for {category.value}",
                        f"Severity level: {severity.value}"
                    ]
                )
                recommendations.append(recommendation)

            # Add preventive actions for non-critical alerts
            if severity != AlertSeverity.CRITICAL:
                for action_template in template.get("preventive_actions", []):
                    recommendation = Recommendation(
                        action=action_template["action"],
                        priority=action_template["priority"],
                        estimated_impact=action_template["estimated_impact"],
                        requires_approval=action_template["requires_approval"],
                        supporting_evidence=[
                            "Preventive measure to avoid recurrence",
                            "Based on best practices"
                        ]
                    )
                    recommendations.append(recommendation)

        # Add analysis-specific recommendations
        impact_analysis = analysis_results.get("impact_analysis", {})
        if impact_analysis.get("estimated_affected_users", 0) > 1000:
            recommendations.append(
                Recommendation(
                    action="Activate incident response team and customer communications",
                    priority=1,
                    estimated_impact="Minimizes customer impact and maintains transparency",
                    requires_approval=True,
                    supporting_evidence=[
                        f"High user impact: {impact_analysis['estimated_affected_users']} estimated users",
                        "Large-scale incident response required"
                    ]
                )
            )

        # Sort by priority
        recommendations.sort(key=lambda r: r.priority)

        return recommendations

    def _extract_citations(self, retrieval_context: List[RetrievalResult]) -> List[str]:
        """Extract citation sources from retrieval results."""

        citations = set()

        for result in retrieval_context:
            if result.clause_number:
                citation = f"{result.source} § {result.clause_number}"
            else:
                citation = result.source

            citations.add(citation)

        return sorted(list(citations))


# Factory function for creating RCA agent instances
def create_rca_agent(llm_client=None, mcp_client=None) -> TelecomRCAAgent:
    """Create and return a configured RCA agent instance."""
    return TelecomRCAAgent(llm_client, mcp_client)