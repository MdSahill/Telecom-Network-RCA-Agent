"""
Streamlit Dashboard for Telecom Network RCA Agent System

Interactive web interface for:
- Alert input and submission
- Real-time workflow visualization
- Results display with citations
- System monitoring and metrics
- Historical analysis and trends
"""

import streamlit as st
import pandas as pd
import plotly.graph_objects as go
import plotly.express as px
from datetime import datetime, timedelta
import asyncio
import json
import requests
from typing import Dict, Any, List, Optional
import logging
import sys
import os

# Add parent directory to path for imports
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agents.orchestrator.state_models import (
    TelecomAlert,
    AlertCategory,
    AlertSeverity,
    WorkflowStep,
    TelecomAlertState
)
from config import get_config

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Load configuration
config = get_config()

# Page configuration
st.set_page_config(
    page_title="Telecom Network RCA Agent",
    page_icon="📡",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom CSS
st.markdown("""
<style>
    .main-header {
        font-size: 2.5rem;
        color: #1f77b4;
        margin-bottom: 1rem;
    }
    .metric-card {
        background: linear-gradient(90deg, #667eea 0%, #764ba2 100%);
        padding: 1rem;
        border-radius: 0.5rem;
        color: white;
        margin: 0.5rem 0;
    }
    .alert-input {
        background: #f8f9fa;
        padding: 1rem;
        border-radius: 0.5rem;
        border-left: 4px solid #007bff;
        margin: 1rem 0;
    }
    .workflow-step {
        padding: 0.5rem;
        margin: 0.25rem;
        border-radius: 0.25rem;
        text-align: center;
    }
    .step-completed {
        background-color: #28a745;
        color: white;
    }
    .step-current {
        background-color: #007bff;
        color: white;
    }
    .step-pending {
        background-color: #6c757d;
        color: white;
    }
    .citation {
        background-color: #e9ecef;
        padding: 0.5rem;
        border-left: 3px solid #007bff;
        margin: 0.5rem 0;
        font-style: italic;
    }
</style>
""", unsafe_allow_html=True)


class TelecomRCADashboard:
    """Main dashboard class for the Telecom RCA Agent system."""

    def __init__(self):
        """Initialize the dashboard."""
        self.api_base_url = f"http://{config.app.host}:{config.app.port}"
        self.session_state = st.session_state

        # Initialize session state
        self._initialize_session_state()

    def _initialize_session_state(self):
        """Initialize Streamlit session state variables."""
        if 'alert_history' not in self.session_state:
            self.session_state.alert_history = []

        if 'current_workflow' not in self.session_state:
            self.session_state.current_workflow = None

        if 'workflow_results' not in self.session_state:
            self.session_state.workflow_results = []

        if 'mock_mode' not in self.session_state:
            self.session_state.mock_mode = config.feature_flags.enable_mock_data

    def render_header(self):
        """Render the main header."""
        st.markdown('<h1 class="main-header">📡 Telecom Network RCA Agent</h1>', unsafe_allow_html=True)
        st.markdown("---")

        # System status indicators
        col1, col2, col3, col4 = st.columns(4)

        with col1:
            st.metric(
                label="System Status",
                value="🟢 Online" if self._check_api_health() else "🔴 Offline"
            )

        with col2:
            st.metric(
                label="Active Alerts",
                value=len([a for a in self.session_state.alert_history if a.get('status') == 'processing'])
            )

        with col3:
            st.metric(
                label="Processed Today",
                value=len([a for a in self.session_state.alert_history
                          if a.get('timestamp', '').startswith(datetime.now().strftime('%Y-%m-%d'))])
            )

        with col4:
            st.metric(
                label="Success Rate",
                value=f"{self._calculate_success_rate():.1%}"
            )

    def render_alert_input(self):
        """Render the alert input section."""
        st.subheader("🚨 Submit Network Alert")

        with st.form("alert_form"):
            col1, col2 = st.columns([3, 1])

            with col1:
                alert_text = st.text_area(
                    "Alert Text",
                    placeholder="Enter the network alert text here...\nExample: RRC Connection Reject received from gNB-001, UE failed to establish connection",
                    height=100,
                    help="Paste the raw alert text from your monitoring system"
                )

            with col2:
                network_element = st.text_input(
                    "Network Element",
                    placeholder="e.g., gNB-001",
                    help="Optional: Specify the network element ID"
                )

                alarm_code = st.text_input(
                    "Alarm Code",
                    placeholder="e.g., ALM-001",
                    help="Optional: Standard alarm code if available"
                )

                source_system = st.selectbox(
                    "Source System",
                    ["Prometheus", "Grafana", "EMS", "OSS", "Network Monitoring", "Other"],
                    help="Select the originating monitoring system"
                )

            # Sample alerts for quick testing
            st.markdown("**Quick Test Alerts:**")
            sample_alerts = {
                "RRC Connection Failure": "RRC Connection Setup Failure: UE 123456789 failed to establish RRC connection with gNB-001. Cause: Network congestion detected.",
                "Core Network Issue": "AMF Service Unavailable: Access and Mobility Management Function in region US-WEST-1 is not responding to registration requests.",
                "Handover Problem": "Handover Failure: Inter-cell handover from Cell-A to Cell-B failed for 15 UEs. High interference detected on target cell.",
                "Transport Failure": "SCTP Association Down: Transport connection between gNB-002 and AMF-001 has been lost. Backhaul connectivity issue suspected."
            }

            selected_sample = st.selectbox(
                "Or select a sample alert:",
                [""] + list(sample_alerts.keys())
            )

            if selected_sample:
                alert_text = sample_alerts[selected_sample]
                st.text_area("Selected Alert:", value=alert_text, height=60, disabled=True)

            submitted = st.form_submit_button("🔍 Analyze Alert", type="primary")

            if submitted:
                if alert_text.strip():
                    self._process_alert(alert_text, network_element, alarm_code, source_system)
                else:
                    st.error("Please enter alert text before submitting.")

    def render_workflow_visualization(self):
        """Render the workflow visualization section."""
        st.subheader("🔄 Workflow Status")

        if self.session_state.current_workflow:
            self._render_active_workflow()
        else:
            st.info("No active workflow. Submit an alert above to start analysis.")

    def render_results_display(self):
        """Render the results display section."""
        st.subheader("📊 Analysis Results")

        if self.session_state.workflow_results:
            latest_result = self.session_state.workflow_results[-1]
            self._render_result_details(latest_result)
        else:
            st.info("No results available. Process an alert to see analysis results.")

    def render_historical_analysis(self):
        """Render historical analysis and trends."""
        st.subheader("📈 Historical Analysis")

        if len(self.session_state.alert_history) > 1:
            self._render_alert_trends()
            self._render_category_distribution()
            self._render_performance_metrics()
        else:
            st.info("Process multiple alerts to see historical trends and analysis.")

    def render_system_monitoring(self):
        """Render system monitoring section."""
        with st.sidebar:
            st.subheader("⚙️ System Configuration")

            # Mock mode toggle
            mock_mode = st.toggle(
                "Mock Mode",
                value=self.session_state.mock_mode,
                help="Use mock data for testing when API is unavailable"
            )
            self.session_state.mock_mode = mock_mode

            # System health indicators
            st.subheader("🔍 System Health")

            health_status = self._get_system_health()
            for component, status in health_status.items():
                status_icon = "🟢" if status else "🔴"
                st.write(f"{status_icon} {component}")

            # Configuration display
            st.subheader("📋 Configuration")
            st.json({
                "API Endpoint": self.api_base_url,
                "Vector DB": f"{config.vector_db.host}:{config.vector_db.port}",
                "MCP Servers": f"{config.mcp_servers.prometheus_port}, {config.mcp_servers.ticketing_port}",
                "Mock Mode": self.session_state.mock_mode
            })

    def _process_alert(self, alert_text: str, network_element: str, alarm_code: str, source_system: str):
        """Process an alert through the RCA system."""
        try:
            # Create alert object
            alert = TelecomAlert(
                alert_text=alert_text,
                network_element=network_element if network_element else None,
                alarm_code=alarm_code if alarm_code else None,
                source_system=source_system,
                timestamp=datetime.utcnow()
            )

            # Add to history
            alert_record = {
                'id': len(self.session_state.alert_history) + 1,
                'timestamp': alert.timestamp.isoformat(),
                'alert_text': alert_text[:100] + "..." if len(alert_text) > 100 else alert_text,
                'network_element': network_element,
                'source_system': source_system,
                'status': 'processing'
            }
            self.session_state.alert_history.append(alert_record)

            if self.session_state.mock_mode:
                # Generate mock workflow result
                result = self._generate_mock_result(alert)
            else:
                # Call actual API
                result = self._call_api(alert)

            # Update workflow state
            self.session_state.current_workflow = result
            self.session_state.workflow_results.append(result)

            # Update alert history
            alert_record['status'] = 'completed'
            alert_record['result'] = result

            st.success(f"Alert processed successfully! Analysis ID: {alert_record['id']}")
            st.rerun()

        except Exception as e:
            st.error(f"Error processing alert: {str(e)}")
            logger.error(f"Alert processing error: {e}", exc_info=True)

    def _generate_mock_result(self, alert: TelecomAlert) -> Dict[str, Any]:
        """Generate mock workflow result for testing."""
        import random

        # Simulate processing time
        import time
        time.sleep(2)

        # Mock classification
        categories = list(AlertCategory)
        severities = list(AlertSeverity)

        mock_result = {
            'alert': {
                'alert_text': alert.alert_text,
                'timestamp': alert.timestamp.isoformat(),
                'network_element': alert.network_element,
                'source_system': alert.source_system
            },
            'triage': {
                'category': random.choice(categories).value,
                'severity': random.choice(severities).value,
                'reasoning': f"Mock classification based on keywords in alert text. Detected patterns suggest {random.choice(['network congestion', 'hardware failure', 'configuration issue', 'protocol error'])}."
            },
            'retrieval': {
                'results_count': random.randint(3, 8),
                'top_sources': ['TS 23.501', 'TS 38.331', 'O-RAN Specification'],
                'confidence': random.uniform(0.7, 0.95)
            },
            'diagnosis': f"Root cause analysis indicates {random.choice(['RRC connection establishment failure', 'Core network service disruption', 'Radio resource allocation issue', 'Transport network congestion'])} caused by {random.choice(['high network load', 'configuration mismatch', 'hardware degradation', 'software bug'])}.",
            'recommendations': [
                {
                    'action': 'Check network element status and restart if necessary',
                    'priority': 1,
                    'impact': 'High - resolves immediate connectivity issues'
                },
                {
                    'action': 'Review configuration parameters for optimization',
                    'priority': 2,
                    'impact': 'Medium - prevents future occurrences'
                },
                {
                    'action': 'Monitor system performance for 24 hours',
                    'priority': 3,
                    'impact': 'Low - ensures stability'
                }
            ],
            'citations': [
                'TS 23.501 § 5.2.2.3.2 - Registration Procedures',
                'TS 38.331 § 5.3.3 - RRC Connection Establishment',
                'O-RAN Alliance § 2.1 - Functional Architecture'
            ],
            'confidence_score': random.uniform(0.75, 0.95),
            'processing_time': random.uniform(15.5, 45.2),
            'workflow_steps': {
                'triage': 'completed',
                'retrieval': 'completed',
                'rca': 'completed'
            }
        }

        return mock_result

    def _call_api(self, alert: TelecomAlert) -> Dict[str, Any]:
        """Call the actual RCA API."""
        try:
            response = requests.post(
                f"{self.api_base_url}/analyze",
                json=alert.dict(),
                timeout=300
            )
            response.raise_for_status()
            return response.json()
        except requests.RequestException as e:
            logger.error(f"API call failed: {e}")
            # Fallback to mock data
            st.warning("API unavailable, using mock data for demonstration")
            return self._generate_mock_result(alert)

    def _render_active_workflow(self):
        """Render the active workflow visualization."""
        workflow = self.session_state.current_workflow

        # Workflow steps progress
        steps = ['Triage', 'Retrieval', 'RCA Analysis']
        step_status = workflow.get('workflow_steps', {})

        cols = st.columns(len(steps))
        for i, (col, step) in enumerate(zip(cols, steps)):
            with col:
                status = step_status.get(step.lower(), 'pending')
                if status == 'completed':
                    st.success(f"✅ {step}")
                elif status == 'processing':
                    st.info(f"⏳ {step}")
                else:
                    st.info(f"⭕ {step}")

        # Progress bar
        completed_steps = sum(1 for status in step_status.values() if status == 'completed')
        progress = completed_steps / len(steps)
        st.progress(progress)

        # Processing time
        processing_time = workflow.get('processing_time', 0)
        st.metric("Processing Time", f"{processing_time:.1f}s")

    def _render_result_details(self, result: Dict[str, Any]):
        """Render detailed analysis results."""
        col1, col2 = st.columns([2, 1])

        with col1:
            st.subheader("🔍 Diagnosis")
            st.write(result.get('diagnosis', 'No diagnosis available'))

            # Confidence score
            confidence = result.get('confidence_score', 0)
            st.metric("Confidence Score", f"{confidence:.1%}")

            # Triage results
            st.subheader("🎯 Classification")
            triage = result.get('triage', {})
            st.write(f"**Category:** {triage.get('category', 'Unknown').replace('_', ' ').title()}")
            st.write(f"**Severity:** {triage.get('severity', 'Unknown').upper()}")
            st.write(f"**Reasoning:** {triage.get('reasoning', 'No reasoning provided')}")

        with col2:
            st.subheader("📋 Recommendations")
            recommendations = result.get('recommendations', [])
            for i, rec in enumerate(recommendations, 1):
                with st.expander(f"Priority {rec.get('priority', i)}: {rec.get('action', 'No action')[:50]}..."):
                    st.write(f"**Action:** {rec.get('action', 'No action specified')}")
                    st.write(f"**Impact:** {rec.get('impact', 'No impact specified')}")

        # Citations
        st.subheader("📚 Citations")
        citations = result.get('citations', [])
        if citations:
            for citation in citations:
                st.markdown(f'<div class="citation">{citation}</div>', unsafe_allow_html=True)
        else:
            st.info("No citations available")

        # Retrieval information
        st.subheader("🔍 Knowledge Base Results")
        retrieval = result.get('retrieval', {})
        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric("Results Found", retrieval.get('results_count', 0))
        with col2:
            st.metric("Retrieval Confidence", f"{retrieval.get('confidence', 0):.1%}")
        with col3:
            top_sources = retrieval.get('top_sources', [])
            st.write(f"**Top Sources:** {', '.join(top_sources[:2])}")

    def _render_alert_trends(self):
        """Render alert trends chart."""
        df = pd.DataFrame(self.session_state.alert_history)
        df['timestamp'] = pd.to_datetime(df['timestamp'])
        df['hour'] = df['timestamp'].dt.hour

        # Alerts by hour
        hourly_counts = df.groupby('hour').size().reset_index(name='count')

        fig = px.bar(
            hourly_counts,
            x='hour',
            y='count',
            title='Alerts by Hour of Day',
            labels={'hour': 'Hour', 'count': 'Number of Alerts'}
        )
        st.plotly_chart(fig, use_container_width=True)

    def _render_category_distribution(self):
        """Render alert category distribution."""
        # Extract categories from results
        categories = []
        for result in self.session_state.workflow_results:
            triage = result.get('triage', {})
            category = triage.get('category', 'Unknown')
            categories.append(category.replace('_', ' ').title())

        if categories:
            category_counts = pd.Series(categories).value_counts()

            fig = px.pie(
                values=category_counts.values,
                names=category_counts.index,
                title='Alert Category Distribution'
            )
            st.plotly_chart(fig, use_container_width=True)

    def _render_performance_metrics(self):
        """Render system performance metrics."""
        processing_times = [
            result.get('processing_time', 0)
            for result in self.session_state.workflow_results
        ]

        if processing_times:
            col1, col2, col3 = st.columns(3)
            with col1:
                st.metric("Avg Processing Time", f"{sum(processing_times)/len(processing_times):.1f}s")
            with col2:
                st.metric("Min Processing Time", f"{min(processing_times):.1f}s")
            with col3:
                st.metric("Max Processing Time", f"{max(processing_times):.1f}s")

    def _check_api_health(self) -> bool:
        """Check if the API is healthy."""
        try:
            response = requests.get(f"{self.api_base_url}/health", timeout=5)
            return response.status_code == 200
        except:
            return False

    def _get_system_health(self) -> Dict[str, bool]:
        """Get system health status for all components."""
        return {
            "RCA API": self._check_api_health(),
            "Vector Database": True,  # Mock for now
            "MCP Servers": True,      # Mock for now
            "Cache": True             # Mock for now
        }

    def _calculate_success_rate(self) -> float:
        """Calculate the success rate of processed alerts."""
        if not self.session_state.alert_history:
            return 1.0

        completed = len([a for a in self.session_state.alert_history if a.get('status') == 'completed'])
        total = len(self.session_state.alert_history)
        return completed / total if total > 0 else 1.0

    def run(self):
        """Run the Streamlit dashboard."""
        self.render_header()

        # Main content tabs
        tab1, tab2, tab3, tab4 = st.tabs(["🚨 Alert Analysis", "🔄 Workflow", "📊 Results", "📈 Analytics"])

        with tab1:
            self.render_alert_input()

        with tab2:
            self.render_workflow_visualization()

        with tab3:
            self.render_results_display()

        with tab4:
            self.render_historical_analysis()

        # Sidebar
        self.render_system_monitoring()


def main():
    """Main function to run the dashboard."""
    dashboard = TelecomRCADashboard()
    dashboard.run()


if __name__ == "__main__":
    main()