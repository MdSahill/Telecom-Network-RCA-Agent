#!/usr/bin/env python3
"""
Example Usage of Telecom RCA Agent System

Demonstrates how to use the system programmatically for telecom alert analysis.
"""

import asyncio
import json
from main import TelecomRCASystem

async def example_usage():
    """Demonstrate basic usage of the RCA system."""

    print("🔧 Telecom RCA Agent - Example Usage")
    print("=" * 50)

    # Initialize the system
    print("Initializing RCA system...")
    system = TelecomRCASystem()

    if not await system.initialize():
        print("❌ System initialization failed")
        return

    print("✅ System initialized successfully")

    # Example alerts to analyze
    example_alerts = [
        {
            "alert_text": "RRC Connection Reject received from gNB-SF-001, UE failed to establish connection due to network congestion",
            "network_element": "gNB-SF-001",
            "alarm_code": "RRC_CONN_REJ_001",
            "source_system": "prometheus"
        },
        {
            "alert_text": "AMF Service Unavailable: Access and Mobility Management Function in region US-WEST-1 is not responding to registration requests",
            "network_element": "AMF_US_WEST_001",
            "source_system": "monitoring"
        },
        {
            "alert_text": "High packet loss detected on transport link BACKHAUL_SF_002, affecting gNB connectivity",
            "network_element": "BACKHAUL_SF_002",
            "alarm_code": "TRANSPORT_LOSS_HIGH",
            "source_system": "network_monitor"
        }
    ]

    # Process each alert
    for i, alert_data in enumerate(example_alerts, 1):
        print(f"\n📋 Processing Alert {i}:")
        print(f"   {alert_data['alert_text'][:80]}...")

        # Analyze the alert
        result = await system.process_alert(**alert_data)

        if result["success"]:
            analysis = result["analysis"]

            print(f"✅ Analysis Results:")
            print(f"   📊 Category: {analysis['category']}")
            print(f"   ⚠️  Severity: {analysis['severity']}")
            print(f"   🎯 Confidence: {analysis['confidence_score']:.1%}")
            print(f"   🔍 Diagnosis: {analysis['diagnosis'][:100]}...")
            print(f"   💡 Recommendations: {len(analysis['recommendations'])}")
            print(f"   ⏱️  Processing Time: {analysis['processing_time']:.2f}s")

            if analysis['citations']:
                print(f"   📚 Citations: {', '.join(analysis['citations'][:2])}")

        else:
            print(f"❌ Analysis failed: {result['error']}")

    # Get system status
    print(f"\n🔍 System Status:")
    status = await system.get_system_status()
    print(f"   Components: {list(status['components'].keys())}")
    print(f"   Environment: {status['configuration']['environment']}")
    print(f"   Feature Flags: {status['configuration']['feature_flags']}")

    # Shutdown
    print(f"\n🛑 Shutting down system...")
    await system.shutdown()
    print("✅ Example completed successfully!")

if __name__ == "__main__":
    asyncio.run(example_usage())