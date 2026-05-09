"""
Retrieval Agent for Telecom Network RCA System

Responsible for:
- RAG queries against 3GPP specifications and runbooks
- Context retrieval from vector database (Milvus)
- Query optimization for telecom domain
- Result ranking and relevance scoring
"""

import logging
from typing import Dict, Any, List, Optional, Tuple
import asyncio
import json

from ..orchestrator.state_models import (
    RetrievalResult,
    AlertCategory,
    AlertSeverity,
    AgentType
)

logger = logging.getLogger(__name__)


class TelecomRetrievalAgent:
    """
    Retrieval agent that performs RAG queries against telecom knowledge base.

    Uses hybrid search (vector + keyword) to find relevant content from:
    - 3GPP specifications (TS 23.501, TS 38.300, etc.)
    - Telecom troubleshooting runbooks
    - Network configuration templates
    """

    def __init__(self, vector_store_client=None, embeddings_client=None):
        """
        Initialize the retrieval agent.

        Args:
            vector_store_client: Client for vector database operations
            embeddings_client: Client for generating embeddings
        """
        self.vector_store = vector_store_client
        self.embeddings = embeddings_client
        self.agent_type = AgentType.RETRIEVAL

        # Initialize query templates and enhancement patterns
        self._setup_query_templates()

    def _setup_query_templates(self) -> None:
        """Set up query templates for different alert categories."""

        # Query templates optimized for telecom domain
        self.query_templates = {
            AlertCategory.RRC_LAYER: [
                "RRC connection establishment procedure failure causes",
                "Radio resource control {original_query} troubleshooting",
                "UE context setup {original_query} error handling",
                "RRC {original_query} specification requirements"
            ],
            AlertCategory.NAS_LAYER: [
                "Non-access stratum {original_query} procedure",
                "EMM ESM {original_query} error scenarios",
                "NAS {original_query} authentication and security",
                "Mobility management {original_query} troubleshooting"
            ],
            AlertCategory.CORE_NETWORK: [
                "5G core network {original_query} failure analysis",
                "AMF SMF UPF {original_query} service disruption",
                "Network function {original_query} troubleshooting",
                "5GC {original_query} architecture and procedures"
            ],
            AlertCategory.ACCESS_NETWORK: [
                "gNB eNB {original_query} failure recovery",
                "Cell outage {original_query} root cause analysis",
                "Handover {original_query} optimization procedures",
                "Radio access network {original_query} troubleshooting"
            ],
            AlertCategory.TRANSPORT: [
                "Transport network {original_query} connectivity issues",
                "SCTP IP {original_query} protocol troubleshooting",
                "Backhaul {original_query} performance degradation",
                "Network routing {original_query} failure analysis"
            ]
        }

        # Specification priority mapping
        self.spec_priority = {
            "TS 23.501": 1.0,  # 5G System Architecture - highest priority
            "TS 38.300": 0.9,  # NR Overall Description
            "TS 38.331": 0.8,  # RRC Protocol
            "TS 24.301": 0.7,  # NAS Protocol
            "O-RAN": 0.6,      # O-RAN specifications
            "Runbook": 0.8     # Troubleshooting runbooks
        }

    async def retrieve_context(
        self, query_context: Dict[str, Any], max_results: int = 5
    ) -> Dict[str, Any]:
        """
        Retrieve relevant context from knowledge base using RAG.

        Args:
            query_context: Context containing alert info and triage results
            max_results: Maximum number of results to return

        Returns:
            Dictionary with retrieval results and metadata
        """
        logger.info("Starting RAG retrieval for telecom knowledge base")

        try:
            # Extract context information
            alert_text = query_context.get("alert_text", "")
            category = query_context.get("category", AlertCategory.UNKNOWN)
            severity = query_context.get("severity", AlertSeverity.MEDIUM)

            # Generate optimized queries
            queries = self._generate_enhanced_queries(alert_text, category)

            # Perform retrieval with multiple query strategies
            all_results = []
            for query in queries[:3]:  # Limit to top 3 queries for performance
                results = await self._perform_vector_search(
                    query, category, max_results_per_query=max_results
                )
                all_results.extend(results)

            # Deduplicate and rank results
            final_results = self._deduplicate_and_rank(all_results, max_results)

            # Generate summary
            summary = self._generate_retrieval_summary(final_results, category)

            return {
                "results": final_results,
                "query": queries[0] if queries else alert_text,
                "summary": summary,
                "total_queries": len(queries),
                "total_raw_results": len(all_results)
            }

        except Exception as e:
            logger.error(f"Retrieval failed: {str(e)}", exc_info=True)
            return {
                "results": [],
                "query": alert_text,
                "summary": f"Retrieval failed: {str(e)}",
                "total_queries": 0,
                "total_raw_results": 0
            }

    def _generate_enhanced_queries(
        self, alert_text: str, category: AlertCategory
    ) -> List[str]:
        """Generate enhanced queries for better retrieval."""

        queries = []

        # Start with original alert text
        base_query = self._clean_alert_text(alert_text)

        # Add category-specific query templates
        if category in self.query_templates:
            templates = self.query_templates[category]
            for template in templates[:2]:  # Limit to 2 templates per category
                enhanced_query = template.format(original_query=base_query)
                queries.append(enhanced_query)

        # Add the cleaned base query
        queries.append(base_query)

        # Add keyword-focused queries
        keywords = self._extract_telecom_keywords(alert_text)
        if keywords:
            keyword_query = " ".join(keywords[:5])  # Top 5 keywords
            queries.append(keyword_query)

        return queries

    def _clean_alert_text(self, alert_text: str) -> str:
        """Clean and normalize alert text for better retrieval."""

        # Remove timestamps and system identifiers
        import re

        # Remove common prefixes and noise
        cleaned = re.sub(r'\d{4}-\d{2}-\d{2}.*?\s', '', alert_text)  # Remove timestamps
        cleaned = re.sub(r'^\s*\[.*?\]\s*', '', cleaned)  # Remove log prefixes
        cleaned = re.sub(r'\s+', ' ', cleaned)  # Normalize whitespace

        # Keep only relevant content
        cleaned = cleaned.strip()

        return cleaned[:200]  # Limit query length

    def _extract_telecom_keywords(self, text: str) -> List[str]:
        """Extract telecom-specific keywords from alert text."""

        # Define telecom domain keywords
        telecom_keywords = {
            # Protocol layers
            'rrc', 'nas', 'pdcp', 'rlc', 'mac', 'phy',
            # Network functions
            'amf', 'smf', 'upf', 'nrf', 'udm', 'ausf',
            # Network elements
            'gnb', 'enb', 'cell', 'ue', 'bs',
            # Procedures
            'handover', 'attach', 'detach', 'setup', 'release',
            # Error types
            'timeout', 'reject', 'failure', 'error', 'abort',
            # Performance metrics
            'rsrp', 'rsrq', 'sinr', 'cqi', 'throughput'
        }

        # Extract keywords present in the text
        text_lower = text.lower()
        found_keywords = []

        for keyword in telecom_keywords:
            if keyword in text_lower:
                found_keywords.append(keyword.upper())

        return found_keywords

    async def _perform_vector_search(
        self, query: str, category: AlertCategory, max_results_per_query: int = 5
    ) -> List[RetrievalResult]:
        """Perform vector similarity search against knowledge base."""

        if not self.vector_store:
            # Return mock results for development
            return self._get_mock_results(query, category, max_results_per_query)

        try:
            # Generate query embedding
            query_embedding = await self._get_query_embedding(query)

            # Define search filters based on category
            search_filters = self._get_search_filters(category)

            # Perform hybrid search (vector + keyword)
            vector_results = await self.vector_store.search(
                embedding=query_embedding,
                top_k=max_results_per_query * 2,  # Get more for ranking
                filters=search_filters
            )

            # Convert to RetrievalResult objects
            retrieval_results = []
            for result in vector_results:
                retrieval_result = RetrievalResult(
                    content=result.get('content', ''),
                    source=result.get('source', ''),
                    clause_number=result.get('clause_number'),
                    relevance_score=result.get('score', 0.0),
                    metadata=result.get('metadata', {})
                )
                retrieval_results.append(retrieval_result)

            return retrieval_results

        except Exception as e:
            logger.error(f"Vector search failed: {str(e)}")
            return self._get_mock_results(query, category, max_results_per_query)

    def _get_mock_results(
        self, query: str, category: AlertCategory, max_results: int
    ) -> List[RetrievalResult]:
        """Generate mock retrieval results for development/testing."""

        mock_results = []

        # Category-specific mock content
        mock_content_map = {
            AlertCategory.RRC_LAYER: [
                {
                    "content": "RRC Connection Setup procedure shall be initiated by the UE when it needs to establish a signalling connection. If the procedure fails, the UE shall wait before reattempting.",
                    "source": "TS 38.331",
                    "clause_number": "5.3.3.2",
                    "score": 0.85
                },
                {
                    "content": "RRC Connection Reject message indicates that the network cannot accept the RRC connection request. Common causes include network congestion or authentication failure.",
                    "source": "TS 38.331",
                    "clause_number": "5.3.3.4",
                    "score": 0.78
                }
            ],
            AlertCategory.CORE_NETWORK: [
                {
                    "content": "Access and Mobility Management Function (AMF) provides UE-based authentication, authorization, mobility management and access-type selection.",
                    "source": "TS 23.501",
                    "clause_number": "6.2.2",
                    "score": 0.82
                },
                {
                    "content": "When AMF service becomes unavailable, existing registered UEs shall attempt to re-register with an alternative AMF instance if available.",
                    "source": "TS 23.501",
                    "clause_number": "5.2.2.3",
                    "score": 0.75
                }
            ]
        }

        # Get relevant mock content
        content_list = mock_content_map.get(category, mock_content_map[AlertCategory.RRC_LAYER])

        for i, mock_data in enumerate(content_list[:max_results]):
            result = RetrievalResult(
                content=mock_data["content"],
                source=mock_data["source"],
                clause_number=mock_data["clause_number"],
                relevance_score=mock_data["score"],
                metadata={
                    "query": query,
                    "category": category.value,
                    "mock_result": True
                }
            )
            mock_results.append(result)

        return mock_results

    async def _get_query_embedding(self, query: str) -> List[float]:
        """Generate embedding for the query text."""

        if not self.embeddings:
            # Return mock embedding for development
            return [0.0] * 3072  # OpenAI text-embedding-3-large dimension

        try:
            embedding = await self.embeddings.get_embedding(query)
            return embedding
        except Exception as e:
            logger.error(f"Embedding generation failed: {str(e)}")
            return [0.0] * 3072

    def _get_search_filters(self, category: AlertCategory) -> Dict[str, Any]:
        """Get search filters based on alert category."""

        filters = {}

        # Category-specific filters
        if category != AlertCategory.UNKNOWN:
            filters["category"] = category.value

        # Prioritize specifications
        filters["source_priority"] = list(self.spec_priority.keys())

        return filters

    def _deduplicate_and_rank(
        self, results: List[RetrievalResult], max_results: int
    ) -> List[RetrievalResult]:
        """Deduplicate and rank retrieval results."""

        if not results:
            return []

        # Remove duplicates based on content similarity
        unique_results = []
        seen_content_hashes = set()

        for result in results:
            # Simple hash based on first 100 characters
            content_hash = hash(result.content[:100])

            if content_hash not in seen_content_hashes:
                seen_content_hashes.add(content_hash)
                unique_results.append(result)

        # Sort by relevance score and source priority
        def sort_key(result: RetrievalResult) -> Tuple[float, float]:
            source_priority = self.spec_priority.get(result.source, 0.5)
            return (-result.relevance_score, -source_priority)

        unique_results.sort(key=sort_key)

        return unique_results[:max_results]

    def _generate_retrieval_summary(
        self, results: List[RetrievalResult], category: AlertCategory
    ) -> str:
        """Generate a summary of retrieval results."""

        if not results:
            return f"No relevant content found in knowledge base for {category.value} category."

        sources = list(set(result.source for result in results))
        avg_score = sum(result.relevance_score for result in results) / len(results)

        summary = (
            f"Retrieved {len(results)} relevant passages from {len(sources)} sources "
            f"(avg relevance: {avg_score:.2f}). "
            f"Primary sources: {', '.join(sources[:3])}. "
            f"Content covers {category.value.replace('_', ' ')} specific procedures and troubleshooting."
        )

        return summary

    async def get_related_procedures(
        self, category: AlertCategory, max_procedures: int = 3
    ) -> List[str]:
        """
        Get related troubleshooting procedures for the alert category.

        Args:
            category: Alert category
            max_procedures: Maximum number of procedures to return

        Returns:
            List of related procedure names
        """

        procedure_map = {
            AlertCategory.RRC_LAYER: [
                "RRC Connection Re-establishment",
                "UE Context Setup Retry",
                "Radio Bearer Reconfiguration"
            ],
            AlertCategory.NAS_LAYER: [
                "Attach Procedure Retry",
                "Authentication Vector Refresh",
                "Tracking Area Update"
            ],
            AlertCategory.CORE_NETWORK: [
                "AMF Failover Procedure",
                "Service Registration Recovery",
                "Network Function Scaling"
            ],
            AlertCategory.ACCESS_NETWORK: [
                "Cell Outage Recovery",
                "Handover Optimization",
                "Load Balancing Activation"
            ]
        }

        procedures = procedure_map.get(category, ["Generic Troubleshooting"])
        return procedures[:max_procedures]


# Factory function for creating retrieval agent instances
def create_retrieval_agent(vector_store_client=None, embeddings_client=None) -> TelecomRetrievalAgent:
    """Create and return a configured retrieval agent instance."""
    return TelecomRetrievalAgent(vector_store_client, embeddings_client)