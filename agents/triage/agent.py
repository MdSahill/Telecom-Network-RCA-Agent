"""
Triage Agent for Telecom Network RCA System

Responsible for:
- Alert classification by telecom protocol layer
- Severity assessment based on network impact
- Initial routing decisions for the workflow
- Pattern recognition for known alert types
"""

import logging
import re
from typing import Dict, Any, Optional, List
import asyncio

from ..orchestrator.state_models import (
    TelecomAlert,
    AlertSeverity,
    AlertCategory,
    AgentType
)

logger = logging.getLogger(__name__)


class TelecomTriageAgent:
    """
    Triage agent that classifies telecom alerts and assesses their severity.

    Uses rule-based pattern matching combined with LLM reasoning to categorize
    alerts by protocol layer and determine appropriate severity levels.
    """

    def __init__(self, llm_client=None):
        """
        Initialize the triage agent.

        Args:
            llm_client: Optional LLM client for advanced reasoning
        """
        self.llm_client = llm_client
        self.agent_type = AgentType.TRIAGE

        # Compile regex patterns for fast alert classification
        self._compile_patterns()

    def _compile_patterns(self) -> None:
        """Compile regex patterns for telecom alert classification."""

        # RRC Layer patterns
        self.rrc_patterns = [
            re.compile(r'RRC.*(?:CONNECTION|SETUP|RELEASE|REJECT)', re.IGNORECASE),
            re.compile(r'Radio.*Resource.*Control', re.IGNORECASE),
            re.compile(r'RRC.*(?:FAILURE|ERROR|TIMEOUT)', re.IGNORECASE),
            re.compile(r'UE.*CONTEXT.*(?:SETUP|RELEASE)', re.IGNORECASE)
        ]

        # NAS Layer patterns
        self.nas_patterns = [
            re.compile(r'NAS.*(?:ATTACH|DETACH|TAU|SERVICE)', re.IGNORECASE),
            re.compile(r'Non.*Access.*Stratum', re.IGNORECASE),
            re.compile(r'EMM.*(?:PROCEDURE|FAILURE)', re.IGNORECASE),
            re.compile(r'ESM.*(?:BEARER|CONTEXT)', re.IGNORECASE)
        ]

        # PDCP Layer patterns
        self.pdcp_patterns = [
            re.compile(r'PDCP.*(?:HEADER|SEQUENCE|REORDER)', re.IGNORECASE),
            re.compile(r'Packet.*Data.*Convergence', re.IGNORECASE),
            re.compile(r'PDCP.*(?:DISCARD|DUPLICATE)', re.IGNORECASE)
        ]

        # RLC Layer patterns
        self.rlc_patterns = [
            re.compile(r'RLC.*(?:RETRANSMISSION|ACK|NACK)', re.IGNORECASE),
            re.compile(r'Radio.*Link.*Control', re.IGNORECASE),
            re.compile(r'RLC.*(?:AM|UM|TM).*MODE', re.IGNORECASE),
            re.compile(r'RLC.*(?:BUFFER|WINDOW)', re.IGNORECASE)
        ]

        # MAC Layer patterns
        self.mac_patterns = [
            re.compile(r'MAC.*(?:HARQ|BSR|PHR)', re.IGNORECASE),
            re.compile(r'Medium.*Access.*Control', re.IGNORECASE),
            re.compile(r'RACH.*(?:PROCEDURE|PREAMBLE)', re.IGNORECASE),
            re.compile(r'MAC.*(?:SCHEDULING|CONTENTION)', re.IGNORECASE)
        ]

        # PHY Layer patterns
        self.phy_patterns = [
            re.compile(r'PHY.*(?:SIGNAL|POWER|INTERFERENCE)', re.IGNORECASE),
            re.compile(r'Physical.*Layer', re.IGNORECASE),
            re.compile(r'(?:RSRP|RSRQ|SINR|CQI)', re.IGNORECASE),
            re.compile(r'RF.*(?:FAILURE|DEGRADATION)', re.IGNORECASE)
        ]

        # Core Network patterns
        self.core_network_patterns = [
            re.compile(r'AMF.*(?:FAILURE|UNAVAILABLE)', re.IGNORECASE),
            re.compile(r'SMF.*(?:SESSION|CONTEXT)', re.IGNORECASE),
            re.compile(r'UPF.*(?:FORWARDING|PATH)', re.IGNORECASE),
            re.compile(r'5GC.*(?:COMPONENT|SERVICE)', re.IGNORECASE),
            re.compile(r'NRF.*(?:DISCOVERY|REGISTRATION)', re.IGNORECASE)
        ]

        # Access Network patterns
        self.access_network_patterns = [
            re.compile(r'gNB.*(?:FAILURE|RESTART)', re.IGNORECASE),
            re.compile(r'eNB.*(?:FAILURE|RESTART)', re.IGNORECASE),
            re.compile(r'CELL.*(?:OUTAGE|DEGRADED)', re.IGNORECASE),
            re.compile(r'HANDOVER.*(?:FAILURE|DELAY)', re.IGNORECASE),
            re.compile(r'X2.*(?:LINK|INTERFACE)', re.IGNORECASE)
        ]

        # Transport Network patterns
        self.transport_patterns = [
            re.compile(r'SCTP.*(?:CONNECTION|ASSOCIATION)', re.IGNORECASE),
            re.compile(r'IP.*(?:CONNECTIVITY|ROUTING)', re.IGNORECASE),
            re.compile(r'TRANSPORT.*(?:FAILURE|TIMEOUT)', re.IGNORECASE),
            re.compile(r'BACKHAUL.*(?:CONGESTION|FAILURE)', re.IGNORECASE)
        ]

        # Management patterns
        self.management_patterns = [
            re.compile(r'OAM.*(?:FAILURE|UNAVAILABLE)', re.IGNORECASE),
            re.compile(r'SNMP.*(?:TIMEOUT|ERROR)', re.IGNORECASE),
            re.compile(r'CONFIGURATION.*(?:MISMATCH|ERROR)', re.IGNORECASE),
            re.compile(r'LICENSE.*(?:EXPIRED|VIOLATION)', re.IGNORECASE)
        ]

        # Severity keywords
        self.critical_keywords = [
            'outage', 'down', 'failed', 'critical', 'emergency', 'severe',
            'total_failure', 'system_failure', 'network_down'
        ]

        self.high_keywords = [
            'degraded', 'impaired', 'timeout', 'reject', 'abort', 'disconnect',
            'high_error_rate', 'congestion', 'overload'
        ]

        self.medium_keywords = [
            'retry', 'delay', 'warning', 'threshold', 'exceeded', 'suboptimal'
        ]

        self.low_keywords = [
            'info', 'notification', 'status', 'maintenance', 'scheduled'
        ]

    async def classify_alert(self, alert: TelecomAlert) -> Dict[str, Any]:
        """
        Classify a telecom alert by category and severity.

        Args:
            alert: The telecom alert to classify

        Returns:
            Dictionary containing classification results
        """
        logger.info(f"Classifying alert: {alert.alert_text[:100]}...")

        try:
            # Extract alert text for processing
            alert_text = alert.alert_text.lower()

            # Determine category using pattern matching
            category = self._classify_category(alert_text)

            # Assess severity
            severity = self._assess_severity(alert_text, category)

            # Generate reasoning
            reasoning = self._generate_reasoning(alert, category, severity)

            # Check if immediate attention required
            requires_immediate_attention = (
                severity == AlertSeverity.CRITICAL or
                any(keyword in alert_text for keyword in ['outage', 'down', 'failed', 'emergency'])
            )

            result = {
                'category': category,
                'severity': severity,
                'reasoning': reasoning,
                'requires_immediate_attention': requires_immediate_attention,
                'confidence_score': self._calculate_confidence(alert_text, category)
            }

            logger.info(f"Classification result: {category.value}, {severity.value}")
            return result

        except Exception as e:
            logger.error(f"Alert classification failed: {str(e)}", exc_info=True)
            return {
                'category': AlertCategory.UNKNOWN,
                'severity': AlertSeverity.MEDIUM,
                'reasoning': f"Classification failed: {str(e)}",
                'requires_immediate_attention': False,
                'confidence_score': 0.0
            }

    def _classify_category(self, alert_text: str) -> AlertCategory:
        """Classify alert by telecom protocol layer using pattern matching."""

        # Test patterns in order of specificity
        pattern_tests = [
            (self.rrc_patterns, AlertCategory.RRC_LAYER),
            (self.nas_patterns, AlertCategory.NAS_LAYER),
            (self.pdcp_patterns, AlertCategory.PDCP_LAYER),
            (self.rlc_patterns, AlertCategory.RLC_LAYER),
            (self.mac_patterns, AlertCategory.MAC_LAYER),
            (self.phy_patterns, AlertCategory.PHY_LAYER),
            (self.core_network_patterns, AlertCategory.CORE_NETWORK),
            (self.access_network_patterns, AlertCategory.ACCESS_NETWORK),
            (self.transport_patterns, AlertCategory.TRANSPORT),
            (self.management_patterns, AlertCategory.MANAGEMENT)
        ]

        for patterns, category in pattern_tests:
            for pattern in patterns:
                if pattern.search(alert_text):
                    return category

        return AlertCategory.UNKNOWN

    def _assess_severity(self, alert_text: str, category: AlertCategory) -> AlertSeverity:
        """Assess alert severity based on keywords and context."""

        # Check for critical severity indicators
        if any(keyword in alert_text for keyword in self.critical_keywords):
            return AlertSeverity.CRITICAL

        # Check for high severity indicators
        if any(keyword in alert_text for keyword in self.high_keywords):
            return AlertSeverity.HIGH

        # Category-specific severity rules
        if category in [AlertCategory.CORE_NETWORK, AlertCategory.ACCESS_NETWORK]:
            # Core and access network issues are generally more severe
            if any(keyword in alert_text for keyword in self.medium_keywords):
                return AlertSeverity.HIGH
            return AlertSeverity.MEDIUM

        # Check for medium severity indicators
        if any(keyword in alert_text for keyword in self.medium_keywords):
            return AlertSeverity.MEDIUM

        # Check for low severity indicators
        if any(keyword in alert_text for keyword in self.low_keywords):
            return AlertSeverity.LOW

        # Default to medium if unclear
        return AlertSeverity.MEDIUM

    def _generate_reasoning(
        self, alert: TelecomAlert, category: AlertCategory, severity: AlertSeverity
    ) -> str:
        """Generate human-readable reasoning for the classification."""

        reasoning_parts = []

        # Category reasoning
        if category != AlertCategory.UNKNOWN:
            reasoning_parts.append(
                f"Classified as {category.value.replace('_', ' ').title()} based on "
                f"protocol-specific keywords in the alert text."
            )
        else:
            reasoning_parts.append(
                "Could not determine specific protocol layer from alert content."
            )

        # Severity reasoning
        severity_reasons = {
            AlertSeverity.CRITICAL: "Contains critical failure indicators suggesting immediate impact",
            AlertSeverity.HIGH: "Shows signs of significant degradation or operational impact",
            AlertSeverity.MEDIUM: "Indicates potential issues that may affect service quality",
            AlertSeverity.LOW: "Appears to be informational or low-impact notification",
            AlertSeverity.INFO: "Informational alert with no operational impact"
        }

        if severity in severity_reasons:
            reasoning_parts.append(severity_reasons[severity])

        # Additional context
        if alert.alarm_code:
            reasoning_parts.append(f"Alarm code {alert.alarm_code} provides additional context")

        if alert.network_element:
            reasoning_parts.append(f"Originates from network element {alert.network_element}")

        return ". ".join(reasoning_parts) + "."

    def _calculate_confidence(self, alert_text: str, category: AlertCategory) -> float:
        """Calculate confidence score for the classification."""

        if category == AlertCategory.UNKNOWN:
            return 0.3

        # Higher confidence for clear pattern matches
        pattern_matches = 0
        total_patterns = 0

        pattern_groups = [
            self.rrc_patterns, self.nas_patterns, self.pdcp_patterns,
            self.rlc_patterns, self.mac_patterns, self.phy_patterns,
            self.core_network_patterns, self.access_network_patterns,
            self.transport_patterns, self.management_patterns
        ]

        for patterns in pattern_groups:
            total_patterns += len(patterns)
            for pattern in patterns:
                if pattern.search(alert_text):
                    pattern_matches += 1

        if total_patterns == 0:
            return 0.5

        # Base confidence from pattern matching
        base_confidence = min(pattern_matches / 3, 1.0)  # Max confidence from 3+ matches

        # Boost confidence for clear severity indicators
        severity_boost = 0.0
        all_severity_keywords = (
            self.critical_keywords + self.high_keywords +
            self.medium_keywords + self.low_keywords
        )

        severity_matches = sum(1 for keyword in all_severity_keywords if keyword in alert_text)
        severity_boost = min(severity_matches * 0.1, 0.3)

        return min(base_confidence + severity_boost, 1.0)

    async def get_suggested_actions(self, alert: TelecomAlert, category: AlertCategory) -> List[str]:
        """
        Get suggested immediate actions based on alert category.

        Args:
            alert: The classified alert
            category: Determined alert category

        Returns:
            List of suggested immediate actions
        """

        action_map = {
            AlertCategory.RRC_LAYER: [
                "Check UE context and radio bearer configuration",
                "Verify cell capacity and load distribution",
                "Review handover statistics and neighbor relations"
            ],
            AlertCategory.NAS_LAYER: [
                "Verify core network connectivity",
                "Check authentication and security context",
                "Review mobility management procedures"
            ],
            AlertCategory.CORE_NETWORK: [
                "Check AMF/SMF status and connectivity",
                "Verify service registration and discovery",
                "Review network function scaling and load"
            ],
            AlertCategory.ACCESS_NETWORK: [
                "Check base station status and connectivity",
                "Verify RF parameters and coverage",
                "Review backhaul network performance"
            ],
            AlertCategory.TRANSPORT: [
                "Check IP connectivity and routing",
                "Verify SCTP associations",
                "Review transport network capacity"
            ],
            AlertCategory.UNKNOWN: [
                "Escalate for expert analysis",
                "Gather additional diagnostic information",
                "Check related system components"
            ]
        }

        return action_map.get(category, action_map[AlertCategory.UNKNOWN])


# Factory function for creating triage agent instances
def create_triage_agent(llm_client=None) -> TelecomTriageAgent:
    """Create and return a configured triage agent instance."""
    return TelecomTriageAgent(llm_client)