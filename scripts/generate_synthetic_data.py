#!/usr/bin/env python3
"""
Generate Synthetic Data for Telecom RCA Agent System

This script creates synthetic 3GPP specification chunks, runbooks,
and other test data for the knowledge base ingestion pipeline.
"""

import logging
import json
import sys
import os
from pathlib import Path

# Add parent directory to path
sys.path.append(str(Path(__file__).parent.parent))

from knowledge_base.ingestion.spec_processor import SpecificationProcessor
from config import get_config

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def main():
    """Main function to generate synthetic data."""
    logger.info("Starting synthetic data generation for Telecom RCA Agent")

    try:
        # Load configuration
        config = get_config()

        # Ensure synthetic data directory exists
        synthetic_dir = Path(config.knowledge_base.synthetic_data_path)
        synthetic_dir.mkdir(parents=True, exist_ok=True)

        # Create specification processor
        processor = SpecificationProcessor(
            chunk_size=config.knowledge_base.chunk_size,
            chunk_overlap=config.knowledge_base.chunk_overlap,
            max_chunk_size=config.knowledge_base.max_chunk_size
        )

        # Generate synthetic chunks
        logger.info("Generating synthetic 3GPP specification chunks...")
        processor.create_synthetic_chunks(str(synthetic_dir))

        # Generate synthetic runbooks
        logger.info("Generating synthetic troubleshooting runbooks...")
        generate_synthetic_runbooks(synthetic_dir)

        # Generate synthetic alert patterns
        logger.info("Generating synthetic alert patterns...")
        generate_alert_patterns(synthetic_dir)

        logger.info("Synthetic data generation completed successfully!")
        logger.info(f"Data saved to: {synthetic_dir}")

    except Exception as e:
        logger.error(f"Failed to generate synthetic data: {str(e)}")
        return 1

    return 0


def generate_synthetic_runbooks(output_dir: Path):
    """Generate synthetic troubleshooting runbooks."""

    runbooks = {
        "rrc_connection_failure": {
            "title": "RRC Connection Failure Troubleshooting",
            "category": "rrc_layer",
            "severity_levels": ["high", "critical"],
            "symptoms": [
                "UE unable to establish RRC connection",
                "High RRC connection reject rate",
                "RRC connection timeout errors"
            ],
            "root_causes": [
                {
                    "cause": "Network congestion",
                    "indicators": ["High cell utilization", "Resource allocation failures"],
                    "solutions": [
                        "Check cell load balancing configuration",
                        "Review admission control parameters",
                        "Consider additional capacity deployment"
                    ]
                },
                {
                    "cause": "UE authentication failure",
                    "indicators": ["Authentication reject messages", "Invalid UE credentials"],
                    "solutions": [
                        "Verify UE subscription status",
                        "Check HSS/UDM connectivity",
                        "Review security configuration"
                    ]
                },
                {
                    "cause": "Radio conditions",
                    "indicators": ["Poor RSRP/RSRQ values", "High interference"],
                    "solutions": [
                        "Optimize antenna configuration",
                        "Check for interference sources",
                        "Review neighbor cell relations"
                    ]
                }
            ],
            "diagnostic_steps": [
                "1. Check UE registration status and capabilities",
                "2. Verify cell availability and capacity",
                "3. Review RRC connection attempt logs",
                "4. Check authentication and security context",
                "5. Analyze radio measurement reports",
                "6. Verify network function connectivity"
            ],
            "related_specifications": ["TS 38.331", "TS 23.501", "TS 38.300"],
            "escalation_criteria": [
                "Multiple cells affected simultaneously",
                "Impact > 1000 users",
                "Issue persists > 30 minutes"
            ]
        },
        "core_network_failure": {
            "title": "5G Core Network Service Failure",
            "category": "core_network",
            "severity_levels": ["critical", "high"],
            "symptoms": [
                "AMF service unavailable",
                "SMF session establishment failures",
                "UPF forwarding issues"
            ],
            "root_causes": [
                {
                    "cause": "Network function failure",
                    "indicators": ["NF registration failures", "Service discovery issues"],
                    "solutions": [
                        "Restart affected network function",
                        "Check NRF connectivity and registration",
                        "Verify service mesh configuration"
                    ]
                },
                {
                    "cause": "Database connectivity",
                    "indicators": ["Database timeout errors", "Transaction failures"],
                    "solutions": [
                        "Check database server status",
                        "Verify connection pool configuration",
                        "Review database performance metrics"
                    ]
                },
                {
                    "cause": "Resource exhaustion",
                    "indicators": ["High CPU/memory usage", "Thread pool exhaustion"],
                    "solutions": [
                        "Scale up network function instances",
                        "Optimize resource allocation",
                        "Implement auto-scaling policies"
                    ]
                }
            ],
            "diagnostic_steps": [
                "1. Check network function health and status",
                "2. Verify service registration with NRF",
                "3. Test inter-NF connectivity",
                "4. Review resource utilization metrics",
                "5. Check database connectivity and performance",
                "6. Analyze application logs for errors"
            ],
            "related_specifications": ["TS 23.501", "TS 23.502", "TS 29.500"],
            "escalation_criteria": [
                "Multiple NF instances affected",
                "Regional service outage",
                "SLA breach imminent"
            ]
        },
        "handover_failure": {
            "title": "Inter-Cell Handover Failure Analysis",
            "category": "access_network",
            "severity_levels": ["medium", "high"],
            "symptoms": [
                "High handover failure rate",
                "Call drops during mobility",
                "Poor user experience in cell edge areas"
            ],
            "root_causes": [
                {
                    "cause": "Neighbor relation misconfiguration",
                    "indicators": ["Missing neighbor cells", "Wrong PCI assignments"],
                    "solutions": [
                        "Update neighbor cell list",
                        "Optimize PCI planning",
                        "Configure automatic neighbor relations"
                    ]
                },
                {
                    "cause": "Load imbalance",
                    "indicators": ["Asymmetric cell loading", "Capacity mismatch"],
                    "solutions": [
                        "Implement load balancing algorithms",
                        "Adjust handover thresholds",
                        "Optimize coverage areas"
                    ]
                },
                {
                    "cause": "Timing synchronization",
                    "indicators": ["GPS sync failures", "Clock drift detected"],
                    "solutions": [
                        "Check GPS antenna and receiver",
                        "Verify timing synchronization sources",
                        "Implement precision time protocol (PTP)"
                    ]
                }
            ],
            "diagnostic_steps": [
                "1. Analyze handover statistics and patterns",
                "2. Check neighbor cell configurations",
                "3. Review measurement reports and thresholds",
                "4. Verify timing synchronization status",
                "5. Check inter-cell interference levels",
                "6. Validate X2/Xn interface connectivity"
            ],
            "related_specifications": ["TS 38.300", "TS 38.331", "TS 38.423"],
            "escalation_criteria": [
                "Handover success rate < 90%",
                "Multiple cell pairs affected",
                "Customer complaints increasing"
            ]
        }
    }

    # Save runbooks as JSON
    runbooks_file = output_dir / "troubleshooting_runbooks.json"
    with open(runbooks_file, 'w', encoding='utf-8') as f:
        json.dump(runbooks, f, indent=2, ensure_ascii=False)

    logger.info(f"Generated {len(runbooks)} troubleshooting runbooks")


def generate_alert_patterns(output_dir: Path):
    """Generate synthetic alert patterns for pattern matching."""

    alert_patterns = {
        "rrc_patterns": [
            {
                "pattern_id": "RRC_CONN_REJECT_HIGH",
                "name": "High RRC Connection Reject Rate",
                "keywords": ["rrc", "connection", "reject", "establishment", "failure"],
                "regex_patterns": [
                    r"RRC.*[Cc]onnection.*[Rr]eject",
                    r"RRC.*[Ss]etup.*[Ff]ail",
                    r"[Cc]onnection.*[Ee]stablishment.*[Ff]ail"
                ],
                "severity_mapping": {
                    "rate > 10%": "critical",
                    "rate > 5%": "high",
                    "rate > 2%": "medium"
                },
                "typical_causes": [
                    "Network congestion",
                    "Authentication failure",
                    "Resource unavailability"
                ],
                "related_metrics": [
                    "cell_utilization",
                    "admission_control_rate",
                    "authentication_success_rate"
                ]
            },
            {
                "pattern_id": "RRC_TIMEOUT",
                "name": "RRC Connection Timeout",
                "keywords": ["rrc", "timeout", "connection", "timer", "expiry"],
                "regex_patterns": [
                    r"RRC.*[Tt]imeout",
                    r"[Cc]onnection.*[Tt]imer.*[Ee]xpir",
                    r"T300.*[Tt]imeout"
                ],
                "severity_mapping": {
                    "timeout > 30s": "critical",
                    "timeout > 15s": "high",
                    "timeout > 5s": "medium"
                },
                "typical_causes": [
                    "Poor radio conditions",
                    "Network processing delays",
                    "Backhaul congestion"
                ]
            }
        ],
        "nas_patterns": [
            {
                "pattern_id": "ATTACH_REJECT",
                "name": "NAS Attach Reject",
                "keywords": ["nas", "attach", "reject", "registration", "emm"],
                "regex_patterns": [
                    r"[Aa]ttach.*[Rr]eject",
                    r"NAS.*[Rr]egistration.*[Ff]ail",
                    r"EMM.*[Aa]ttach.*[Ff]ail"
                ],
                "severity_mapping": {
                    "rate > 15%": "critical",
                    "rate > 8%": "high",
                    "rate > 3%": "medium"
                },
                "typical_causes": [
                    "Authentication/authorization failure",
                    "Core network unavailability",
                    "Subscription issues"
                ]
            }
        ],
        "core_patterns": [
            {
                "pattern_id": "AMF_UNAVAILABLE",
                "name": "AMF Service Unavailable",
                "keywords": ["amf", "unavailable", "service", "failure", "down"],
                "regex_patterns": [
                    r"AMF.*[Uu]navailable",
                    r"AMF.*[Ss]ervice.*[Ff]ail",
                    r"AMF.*[Dd]own"
                ],
                "severity_mapping": {
                    "all instances": "critical",
                    "primary instance": "high",
                    "secondary instance": "medium"
                },
                "typical_causes": [
                    "Software failure",
                    "Database connectivity issues",
                    "Resource exhaustion"
                ]
            },
            {
                "pattern_id": "SMF_SESSION_FAIL",
                "name": "SMF Session Establishment Failure",
                "keywords": ["smf", "session", "establishment", "failure", "pdu"],
                "regex_patterns": [
                    r"SMF.*[Ss]ession.*[Ff]ail",
                    r"PDU.*[Ss]ession.*[Ee]stablishment.*[Ff]ail",
                    r"SMF.*[Ss]ervice.*[Ff]ail"
                ],
                "severity_mapping": {
                    "rate > 20%": "critical",
                    "rate > 10%": "high",
                    "rate > 5%": "medium"
                },
                "typical_causes": [
                    "UPF connectivity failure",
                    "Policy enforcement issues",
                    "Resource allocation failure"
                ]
            }
        ],
        "transport_patterns": [
            {
                "pattern_id": "SCTP_ASSOC_DOWN",
                "name": "SCTP Association Down",
                "keywords": ["sctp", "association", "down", "connection", "transport"],
                "regex_patterns": [
                    r"SCTP.*[Aa]ssociation.*[Dd]own",
                    r"SCTP.*[Cc]onnection.*[Ff]ail",
                    r"[Tt]ransport.*[Cc]onnection.*[Ll]ost"
                ],
                "severity_mapping": {
                    "primary path": "critical",
                    "backup path": "high",
                    "redundant path": "medium"
                },
                "typical_causes": [
                    "Network connectivity loss",
                    "Firewall blocking",
                    "Interface failure"
                ]
            }
        ]
    }

    # Save alert patterns as JSON
    patterns_file = output_dir / "alert_patterns.json"
    with open(patterns_file, 'w', encoding='utf-8') as f:
        json.dump(alert_patterns, f, indent=2, ensure_ascii=False)

    total_patterns = sum(len(patterns) for patterns in alert_patterns.values())
    logger.info(f"Generated {total_patterns} alert patterns across {len(alert_patterns)} categories")


if __name__ == "__main__":
    sys.exit(main())