"""
Milvus Vector Database Client for Telecom Knowledge Base

Handles:
- Vector collection management for 3GPP specifications
- Hybrid search (semantic + keyword) operations
- Metadata filtering and result ranking
- Index optimization for telecom domain queries
"""

import logging
from typing import List, Dict, Any, Optional, Tuple
import json
import asyncio
from dataclasses import asdict

from pymilvus import (
    connections, Collection, CollectionSchema, FieldSchema, DataType,
    utility, Index, SearchResult
)
import numpy as np

from ..ingestion.spec_processor import DocumentChunk

logger = logging.getLogger(__name__)


class MilvusVectorStore:
    """
    Milvus vector database client optimized for telecom knowledge retrieval.

    Features:
    - Automatic collection setup with telecom-specific schema
    - Hybrid search combining vector similarity and metadata filtering
    - Index optimization for fast retrieval
    - Batch operations for efficient data loading
    """

    def __init__(
        self,
        host: str = "localhost",
        port: int = 19530,
        collection_name: str = "telecom_specifications",
        embedding_dim: int = 3072,  # text-embedding-3-large dimension
        index_type: str = "IVF_FLAT",
        metric_type: str = "L2",
        nlist: int = 1024
    ):
        """
        Initialize Milvus vector store client.

        Args:
            host: Milvus server host
            port: Milvus server port
            collection_name: Name of the collection for telecom specs
            embedding_dim: Dimension of embeddings (3072 for text-embedding-3-large)
            index_type: Vector index type (IVF_FLAT, HNSW, etc.)
            metric_type: Distance metric (L2, IP, COSINE)
            nlist: Number of clusters for IVF index
        """
        self.host = host
        self.port = port
        self.collection_name = collection_name
        self.embedding_dim = embedding_dim
        self.index_type = index_type
        self.metric_type = metric_type
        self.nlist = nlist

        self.collection = None
        self.is_connected = False

        # Search parameters
        self.search_params = {
            "IVF_FLAT": {"metric_type": metric_type, "params": {"nprobe": 16}},
            "HNSW": {"metric_type": metric_type, "params": {"ef": 64}},
            "IVF_SQ8": {"metric_type": metric_type, "params": {"nprobe": 16}},
        }

    async def connect(self) -> None:
        """Establish connection to Milvus server."""
        try:
            connections.connect(
                alias="default",
                host=self.host,
                port=self.port,
                timeout=10
            )
            self.is_connected = True
            logger.info(f"Connected to Milvus at {self.host}:{self.port}")

            # Initialize collection
            await self._ensure_collection_exists()

        except Exception as e:
            logger.error(f"Failed to connect to Milvus: {str(e)}")
            raise

    async def disconnect(self) -> None:
        """Disconnect from Milvus server."""
        try:
            connections.disconnect(alias="default")
            self.is_connected = False
            logger.info("Disconnected from Milvus")
        except Exception as e:
            logger.warning(f"Error disconnecting from Milvus: {str(e)}")

    async def _ensure_collection_exists(self) -> None:
        """Ensure the collection exists with proper schema."""
        if utility.has_collection(self.collection_name):
            self.collection = Collection(self.collection_name)
            logger.info(f"Using existing collection: {self.collection_name}")
        else:
            await self._create_collection()

        # Ensure collection is loaded
        if not self.collection.has_index():
            await self._create_index()

        self.collection.load()

    async def _create_collection(self) -> None:
        """Create collection with telecom-specific schema."""
        logger.info(f"Creating collection: {self.collection_name}")

        # Define schema fields
        fields = [
            FieldSchema(name="chunk_id", dtype=DataType.VARCHAR, max_length=100, is_primary=True),
            FieldSchema(name="content", dtype=DataType.VARCHAR, max_length=8000),
            FieldSchema(name="embedding", dtype=DataType.FLOAT_VECTOR, dim=self.embedding_dim),
            FieldSchema(name="source", dtype=DataType.VARCHAR, max_length=100),
            FieldSchema(name="clause_number", dtype=DataType.VARCHAR, max_length=50),
            FieldSchema(name="section_title", dtype=DataType.VARCHAR, max_length=200),
            FieldSchema(name="chunk_index", dtype=DataType.INT64),
            FieldSchema(name="token_count", dtype=DataType.INT64),
            FieldSchema(name="protocol_categories", dtype=DataType.VARCHAR, max_length=500),  # JSON string
            FieldSchema(name="spec_type", dtype=DataType.VARCHAR, max_length=50),
            FieldSchema(name="page_number", dtype=DataType.INT64),
            FieldSchema(name="metadata_json", dtype=DataType.VARCHAR, max_length=2000)  # JSON metadata
        ]

        schema = CollectionSchema(
            fields=fields,
            description="Telecom specifications knowledge base for RCA system",
            enable_dynamic_field=True
        )

        self.collection = Collection(
            name=self.collection_name,
            schema=schema,
            using="default"
        )

        logger.info(f"Collection {self.collection_name} created successfully")

    async def _create_index(self) -> None:
        """Create vector index for efficient similarity search."""
        logger.info(f"Creating {self.index_type} index for embeddings")

        index_params = {
            "index_type": self.index_type,
            "metric_type": self.metric_type,
            "params": {"nlist": self.nlist} if self.index_type == "IVF_FLAT" else {}
        }

        self.collection.create_index(
            field_name="embedding",
            index_params=index_params,
            timeout=300
        )

        # Create additional indexes for metadata fields
        self.collection.create_index(field_name="source")
        self.collection.create_index(field_name="spec_type")
        self.collection.create_index(field_name="protocol_categories")

        logger.info("Indexes created successfully")

    async def insert_chunks(self, chunks: List[DocumentChunk], embeddings: List[List[float]]) -> None:
        """
        Insert document chunks with their embeddings into the collection.

        Args:
            chunks: List of document chunks
            embeddings: Corresponding embeddings for each chunk
        """
        if len(chunks) != len(embeddings):
            raise ValueError("Number of chunks must match number of embeddings")

        if not chunks:
            return

        logger.info(f"Inserting {len(chunks)} chunks into collection")

        # Prepare data for insertion
        data = []
        for chunk, embedding in zip(chunks, embeddings):
            # Convert protocol categories set to JSON string
            protocol_categories_json = json.dumps(
                list(chunk.metadata.get('protocol_categories', []))
            )

            row = {
                "chunk_id": chunk.chunk_id,
                "content": chunk.content[:8000],  # Truncate if too long
                "embedding": embedding,
                "source": chunk.source,
                "clause_number": chunk.clause_number or "",
                "section_title": chunk.section_title or "",
                "chunk_index": chunk.chunk_index,
                "token_count": chunk.token_count,
                "protocol_categories": protocol_categories_json,
                "spec_type": chunk.metadata.get('spec_type', ''),
                "page_number": chunk.page_number or 0,
                "metadata_json": json.dumps(chunk.metadata)
            }
            data.append(row)

        # Insert in batches to avoid memory issues
        batch_size = 100
        for i in range(0, len(data), batch_size):
            batch = data[i:i + batch_size]
            batch_data = {
                field: [row[field] for row in batch]
                for field in batch[0].keys()
            }

            self.collection.insert(batch_data)
            logger.debug(f"Inserted batch {i//batch_size + 1}/{(len(data)-1)//batch_size + 1}")

        # Flush to ensure data is written
        self.collection.flush()
        logger.info(f"Successfully inserted {len(chunks)} chunks")

    async def search(
        self,
        query_embedding: List[float],
        top_k: int = 5,
        filters: Optional[Dict[str, Any]] = None,
        include_metadata: bool = True
    ) -> List[Dict[str, Any]]:
        """
        Perform semantic search in the vector collection.

        Args:
            query_embedding: Query vector embedding
            top_k: Number of results to return
            filters: Optional filters for metadata
            include_metadata: Whether to include full metadata in results

        Returns:
            List of search results with scores and metadata
        """
        if not self.is_connected:
            raise RuntimeError("Not connected to Milvus. Call connect() first.")

        # Build search expression from filters
        search_expr = self._build_search_expression(filters)

        # Define output fields
        output_fields = [
            "chunk_id", "content", "source", "clause_number",
            "section_title", "token_count", "protocol_categories"
        ]

        if include_metadata:
            output_fields.extend(["spec_type", "page_number", "metadata_json"])

        # Perform search
        search_params = self.search_params.get(
            self.index_type,
            {"metric_type": self.metric_type, "params": {}}
        )

        try:
            results = self.collection.search(
                data=[query_embedding],
                anns_field="embedding",
                param=search_params,
                limit=top_k,
                expr=search_expr,
                output_fields=output_fields,
                consistency_level="Strong"
            )

            # Process results
            processed_results = []
            for hit in results[0]:  # results is a list with one SearchResult
                result = {
                    "chunk_id": hit.entity.get("chunk_id"),
                    "content": hit.entity.get("content"),
                    "source": hit.entity.get("source"),
                    "clause_number": hit.entity.get("clause_number"),
                    "section_title": hit.entity.get("section_title"),
                    "score": float(hit.score),
                    "distance": float(hit.distance),
                    "token_count": hit.entity.get("token_count", 0)
                }

                # Parse protocol categories
                protocol_cats_json = hit.entity.get("protocol_categories", "[]")
                try:
                    result["protocol_categories"] = json.loads(protocol_cats_json)
                except json.JSONDecodeError:
                    result["protocol_categories"] = []

                # Include additional metadata if requested
                if include_metadata:
                    result["spec_type"] = hit.entity.get("spec_type")
                    result["page_number"] = hit.entity.get("page_number")

                    # Parse metadata JSON
                    metadata_json = hit.entity.get("metadata_json", "{}")
                    try:
                        result["metadata"] = json.loads(metadata_json)
                    except json.JSONDecodeError:
                        result["metadata"] = {}

                processed_results.append(result)

            logger.debug(f"Found {len(processed_results)} results for query")
            return processed_results

        except Exception as e:
            logger.error(f"Search failed: {str(e)}")
            raise

    async def hybrid_search(
        self,
        query_embedding: List[float],
        keyword_query: str,
        top_k: int = 5,
        filters: Optional[Dict[str, Any]] = None,
        alpha: float = 0.7  # Weight for semantic search (vs keyword)
    ) -> List[Dict[str, Any]]:
        """
        Perform hybrid search combining semantic and keyword search.

        Args:
            query_embedding: Query vector embedding
            keyword_query: Keyword query string
            top_k: Number of results to return
            filters: Optional metadata filters
            alpha: Weight for semantic search (0-1, higher = more semantic)

        Returns:
            Re-ranked results combining semantic and keyword relevance
        """
        # Get semantic search results
        semantic_results = await self.search(
            query_embedding=query_embedding,
            top_k=top_k * 2,  # Get more results for reranking
            filters=filters,
            include_metadata=True
        )

        # Perform keyword filtering
        keyword_results = self._filter_by_keywords(semantic_results, keyword_query)

        # Combine and rerank results
        final_results = self._rerank_hybrid_results(
            semantic_results, keyword_results, alpha, top_k
        )

        return final_results

    def _build_search_expression(self, filters: Optional[Dict[str, Any]]) -> Optional[str]:
        """Build Milvus search expression from filters."""
        if not filters:
            return None

        expressions = []

        # Source filter
        if "source" in filters:
            source_list = filters["source"] if isinstance(filters["source"], list) else [filters["source"]]
            source_expr = " or ".join(f'source == "{s}"' for s in source_list)
            expressions.append(f"({source_expr})")

        # Specification type filter
        if "spec_type" in filters:
            spec_types = filters["spec_type"] if isinstance(filters["spec_type"], list) else [filters["spec_type"]]
            spec_expr = " or ".join(f'spec_type == "{s}"' for s in spec_types)
            expressions.append(f"({spec_expr})")

        # Protocol category filter
        if "protocol_category" in filters:
            category = filters["protocol_category"]
            expressions.append(f'protocol_categories like "%{category}%"')

        # Token count filter
        if "min_tokens" in filters:
            expressions.append(f"token_count >= {filters['min_tokens']}")

        if "max_tokens" in filters:
            expressions.append(f"token_count <= {filters['max_tokens']}")

        return " and ".join(expressions) if expressions else None

    def _filter_by_keywords(self, results: List[Dict[str, Any]], keyword_query: str) -> List[Dict[str, Any]]:
        """Filter results by keyword relevance."""
        if not keyword_query:
            return results

        keywords = keyword_query.lower().split()
        keyword_results = []

        for result in results:
            content_lower = result["content"].lower()
            title_lower = (result["section_title"] or "").lower()

            # Calculate keyword score
            keyword_score = 0
            for keyword in keywords:
                if keyword in content_lower:
                    keyword_score += content_lower.count(keyword) * 2  # Content matches worth more
                if keyword in title_lower:
                    keyword_score += title_lower.count(keyword) * 3   # Title matches worth most

            if keyword_score > 0:
                result_copy = result.copy()
                result_copy["keyword_score"] = keyword_score
                keyword_results.append(result_copy)

        # Sort by keyword score
        keyword_results.sort(key=lambda x: x["keyword_score"], reverse=True)
        return keyword_results

    def _rerank_hybrid_results(
        self,
        semantic_results: List[Dict[str, Any]],
        keyword_results: List[Dict[str, Any]],
        alpha: float,
        top_k: int
    ) -> List[Dict[str, Any]]:
        """Rerank results combining semantic and keyword scores."""
        # Normalize scores
        max_semantic_score = max((r["score"] for r in semantic_results), default=1.0)
        max_keyword_score = max((r.get("keyword_score", 0) for r in keyword_results), default=1.0)

        # Create combined score mapping
        combined_scores = {}

        # Add semantic scores
        for result in semantic_results:
            chunk_id = result["chunk_id"]
            semantic_score = result["score"] / max_semantic_score
            combined_scores[chunk_id] = {
                "result": result,
                "semantic_score": semantic_score,
                "keyword_score": 0.0
            }

        # Add keyword scores
        for result in keyword_results:
            chunk_id = result["chunk_id"]
            if chunk_id in combined_scores:
                keyword_score = result["keyword_score"] / max_keyword_score
                combined_scores[chunk_id]["keyword_score"] = keyword_score

        # Calculate final combined scores
        final_results = []
        for chunk_id, scores in combined_scores.items():
            combined_score = (
                alpha * scores["semantic_score"] +
                (1 - alpha) * scores["keyword_score"]
            )

            result = scores["result"].copy()
            result["combined_score"] = combined_score
            result["semantic_score"] = scores["semantic_score"]
            result["keyword_score"] = scores["keyword_score"]

            final_results.append(result)

        # Sort by combined score and return top-k
        final_results.sort(key=lambda x: x["combined_score"], reverse=True)
        return final_results[:top_k]

    async def get_collection_stats(self) -> Dict[str, Any]:
        """Get statistics about the collection."""
        if not self.collection:
            return {}

        try:
            stats = {
                "total_entities": self.collection.num_entities,
                "collection_name": self.collection_name,
                "schema": {
                    "fields": [field.name for field in self.collection.schema.fields],
                    "embedding_dim": self.embedding_dim
                },
                "indexes": []
            }

            # Get index information
            indexes = self.collection.indexes
            for index in indexes:
                stats["indexes"].append({
                    "field": index.field_name,
                    "type": index.params.get("index_type", "unknown")
                })

            return stats

        except Exception as e:
            logger.error(f"Failed to get collection stats: {str(e)}")
            return {"error": str(e)}

    async def delete_collection(self) -> None:
        """Delete the entire collection."""
        if utility.has_collection(self.collection_name):
            utility.drop_collection(self.collection_name)
            self.collection = None
            logger.info(f"Collection {self.collection_name} deleted")

    async def clear_collection(self) -> None:
        """Clear all data from the collection."""
        if self.collection:
            # Delete all entities
            self.collection.delete("chunk_id != ''")
            self.collection.flush()
            logger.info(f"Collection {self.collection_name} cleared")


# Factory function
def create_milvus_client(
    host: str = "localhost",
    port: int = 19530,
    collection_name: str = "telecom_specifications"
) -> MilvusVectorStore:
    """Create and return a configured Milvus vector store client."""
    return MilvusVectorStore(host=host, port=port, collection_name=collection_name)