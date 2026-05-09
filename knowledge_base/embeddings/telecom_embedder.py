"""
Telecom Domain Embeddings Generator

Handles:
- Domain-specific embedding generation for telecom specifications
- Batch processing for efficient embedding computation
- Caching and optimization for repeated queries
- Integration with multiple embedding providers
"""

import logging
import asyncio
import hashlib
from typing import List, Dict, Any, Optional, Union
from pathlib import Path
import json
import time

import openai
import numpy as np
from sentence_transformers import SentenceTransformer
import tiktoken

from ...config import get_config

logger = logging.getLogger(__name__)


class TelecomEmbedder:
    """
    Embedding generator optimized for telecom domain content.

    Features:
    - Multiple embedding model support (OpenAI, Sentence Transformers)
    - Telecom-specific text preprocessing
    - Batch processing with rate limiting
    - Local caching for repeated queries
    - Fallback mechanisms for reliability
    """

    def __init__(
        self,
        primary_model: str = "text-embedding-3-large",
        fallback_model: str = "all-MiniLM-L6-v2",
        cache_dir: Optional[str] = None,
        batch_size: int = 100,
        max_tokens: int = 8191
    ):
        """
        Initialize the telecom embedder.

        Args:
            primary_model: Primary embedding model (OpenAI)
            fallback_model: Fallback model (Sentence Transformers)
            cache_dir: Directory for embedding cache
            batch_size: Batch size for processing
            max_tokens: Maximum tokens per text (for OpenAI models)
        """
        self.primary_model = primary_model
        self.fallback_model = fallback_model
        self.batch_size = batch_size
        self.max_tokens = max_tokens

        # Load configuration
        self.config = get_config()

        # Initialize clients
        self.openai_client = None
        self.sentence_transformer = None
        self.tokenizer = None

        # Setup caching
        self.cache_dir = Path(cache_dir) if cache_dir else Path("./embeddings_cache")
        self.cache_dir.mkdir(exist_ok=True, parents=True)
        self.embedding_cache = {}

        # Rate limiting
        self.last_request_time = 0
        self.min_request_interval = 0.1  # 100ms between requests

        # Initialize models
        self._initialize_models()

    def _initialize_models(self):
        """Initialize embedding models."""
        try:
            # Initialize OpenAI client if API key is available
            if self.config.llm.openai_api_key:
                self.openai_client = openai.AsyncOpenAI(
                    api_key=self.config.llm.openai_api_key
                )
                # Initialize tokenizer for token counting
                try:
                    self.tokenizer = tiktoken.encoding_for_model("text-embedding-3-large")
                except:
                    self.tokenizer = tiktoken.get_encoding("cl100k_base")
                logger.info("OpenAI embedding client initialized")
            else:
                logger.warning("OpenAI API key not available")

            # Initialize Sentence Transformer as fallback
            try:
                self.sentence_transformer = SentenceTransformer(self.fallback_model)
                logger.info(f"Sentence Transformer {self.fallback_model} initialized")
            except Exception as e:
                logger.warning(f"Failed to initialize Sentence Transformer: {str(e)}")

        except Exception as e:
            logger.error(f"Error initializing embedding models: {str(e)}")

    async def embed_texts(
        self,
        texts: Union[str, List[str]],
        use_cache: bool = True,
        preprocess: bool = True
    ) -> Union[List[float], List[List[float]]]:
        """
        Generate embeddings for text(s).

        Args:
            texts: Single text or list of texts to embed
            use_cache: Whether to use cached embeddings
            preprocess: Whether to preprocess texts for telecom domain

        Returns:
            Single embedding or list of embeddings
        """
        # Normalize input
        if isinstance(texts, str):
            texts = [texts]
            single_input = True
        else:
            single_input = False

        # Preprocess texts if requested
        if preprocess:
            texts = [self._preprocess_telecom_text(text) for text in texts]

        # Check cache first
        embeddings = []
        uncached_texts = []
        uncached_indices = []

        if use_cache:
            for i, text in enumerate(texts):
                cache_key = self._get_cache_key(text)
                cached_embedding = self._get_cached_embedding(cache_key)

                if cached_embedding is not None:
                    embeddings.append(cached_embedding)
                else:
                    embeddings.append(None)
                    uncached_texts.append(text)
                    uncached_indices.append(i)
        else:
            uncached_texts = texts
            uncached_indices = list(range(len(texts)))
            embeddings = [None] * len(texts)

        # Generate embeddings for uncached texts
        if uncached_texts:
            try:
                new_embeddings = await self._generate_embeddings_batch(uncached_texts)

                # Cache new embeddings and update results
                for i, (text, embedding) in enumerate(zip(uncached_texts, new_embeddings)):
                    result_index = uncached_indices[i]
                    embeddings[result_index] = embedding

                    if use_cache:
                        cache_key = self._get_cache_key(text)
                        self._cache_embedding(cache_key, embedding)

            except Exception as e:
                logger.error(f"Failed to generate embeddings: {str(e)}")
                raise

        # Return single embedding or list based on input
        if single_input:
            return embeddings[0]
        else:
            return embeddings

    async def embed_chunks(
        self,
        chunks: List[Dict[str, Any]],
        text_field: str = "content"
    ) -> List[List[float]]:
        """
        Generate embeddings for document chunks.

        Args:
            chunks: List of document chunks with text content
            text_field: Field name containing text to embed

        Returns:
            List of embeddings corresponding to input chunks
        """
        texts = [chunk.get(text_field, "") for chunk in chunks]

        # Filter out empty texts
        valid_texts = []
        valid_indices = []
        for i, text in enumerate(texts):
            if text.strip():
                valid_texts.append(text)
                valid_indices.append(i)

        if not valid_texts:
            return []

        # Generate embeddings
        embeddings = await self.embed_texts(valid_texts)

        # Create result list with proper indexing
        result_embeddings = []
        embedding_iter = iter(embeddings)

        for i in range(len(texts)):
            if i in valid_indices:
                result_embeddings.append(next(embedding_iter))
            else:
                # Use zero vector for empty texts
                result_embeddings.append([0.0] * self._get_embedding_dimension())

        return result_embeddings

    def _preprocess_telecom_text(self, text: str) -> str:
        """Preprocess text for better telecom domain embeddings."""
        # Normalize common telecom abbreviations
        text = self._normalize_telecom_terms(text)

        # Clean up formatting artifacts
        text = self._clean_formatting(text)

        # Truncate to max tokens if needed
        if self.tokenizer:
            tokens = self.tokenizer.encode(text)
            if len(tokens) > self.max_tokens:
                tokens = tokens[:self.max_tokens]
                text = self.tokenizer.decode(tokens)

        return text

    def _normalize_telecom_terms(self, text: str) -> str:
        """Normalize telecom-specific terms for better embeddings."""
        # Common telecom abbreviation mappings
        term_mappings = {
            'gNB': 'gNodeB base station',
            'eNB': 'eNodeB base station',
            'UE': 'User Equipment',
            'AMF': 'Access and Mobility Management Function',
            'SMF': 'Session Management Function',
            'UPF': 'User Plane Function',
            'NRF': 'Network Repository Function',
            'PCF': 'Policy Control Function',
            'UDM': 'Unified Data Management',
            'AUSF': 'Authentication Server Function',
            'RRC': 'Radio Resource Control',
            'NAS': 'Non-Access Stratum',
            'PDCP': 'Packet Data Convergence Protocol',
            'RLC': 'Radio Link Control',
            'MAC': 'Medium Access Control',
            'QoS': 'Quality of Service',
            'SLA': 'Service Level Agreement',
            '5GC': '5G Core Network',
            'NG-RAN': 'Next Generation Radio Access Network',
            'PLMN': 'Public Land Mobile Network'
        }

        # Apply mappings (preserve original + add expansion)
        for abbrev, expansion in term_mappings.items():
            if abbrev in text:
                text = text.replace(abbrev, f"{abbrev} ({expansion})")

        return text

    def _clean_formatting(self, text: str) -> str:
        """Clean formatting artifacts from text."""
        import re

        # Remove excessive whitespace
        text = re.sub(r'\s+', ' ', text)

        # Remove page markers
        text = re.sub(r'\[Page \d+\]', '', text)

        # Clean up bullet points
        text = re.sub(r'[•·▪▫]\s*', '- ', text)

        # Fix common formatting issues
        text = re.sub(r'\s+([,.;:!?])', r'\1', text)  # Remove space before punctuation
        text = re.sub(r'([.!?])\s*([A-Z])', r'\1 \2', text)  # Ensure space after sentence end

        return text.strip()

    async def _generate_embeddings_batch(self, texts: List[str]) -> List[List[float]]:
        """Generate embeddings for a batch of texts."""
        # Try primary model (OpenAI) first
        if self.openai_client:
            try:
                return await self._generate_openai_embeddings(texts)
            except Exception as e:
                logger.warning(f"OpenAI embedding failed, using fallback: {str(e)}")

        # Fallback to Sentence Transformer
        if self.sentence_transformer:
            try:
                return await self._generate_sentence_transformer_embeddings(texts)
            except Exception as e:
                logger.error(f"Sentence Transformer embedding failed: {str(e)}")

        raise RuntimeError("No embedding models available")

    async def _generate_openai_embeddings(self, texts: List[str]) -> List[List[float]]:
        """Generate embeddings using OpenAI API."""
        embeddings = []

        # Process in batches to respect rate limits
        for i in range(0, len(texts), self.batch_size):
            batch = texts[i:i + self.batch_size]

            # Rate limiting
            await self._rate_limit()

            try:
                response = await self.openai_client.embeddings.create(
                    model=self.primary_model,
                    input=batch,
                    encoding_format="float"
                )

                batch_embeddings = [data.embedding for data in response.data]
                embeddings.extend(batch_embeddings)

                logger.debug(f"Generated OpenAI embeddings for batch {i//self.batch_size + 1}")

            except Exception as e:
                logger.error(f"OpenAI API error for batch {i}: {str(e)}")
                raise

        return embeddings

    async def _generate_sentence_transformer_embeddings(self, texts: List[str]) -> List[List[float]]:
        """Generate embeddings using Sentence Transformer."""
        # Run in thread pool to avoid blocking
        loop = asyncio.get_event_loop()
        embeddings = await loop.run_in_executor(
            None, self.sentence_transformer.encode, texts
        )

        # Convert to list of lists
        return embeddings.tolist()

    async def _rate_limit(self):
        """Apply rate limiting for API calls."""
        current_time = time.time()
        time_since_last = current_time - self.last_request_time

        if time_since_last < self.min_request_interval:
            await asyncio.sleep(self.min_request_interval - time_since_last)

        self.last_request_time = time.time()

    def _get_cache_key(self, text: str) -> str:
        """Generate cache key for text."""
        # Include model name and preprocessing settings in key
        key_data = {
            'text': text,
            'model': self.primary_model,
            'preprocess': True  # Current preprocessing setting
        }
        key_string = json.dumps(key_data, sort_keys=True)
        return hashlib.md5(key_string.encode()).hexdigest()

    def _get_cached_embedding(self, cache_key: str) -> Optional[List[float]]:
        """Retrieve cached embedding."""
        # Check memory cache first
        if cache_key in self.embedding_cache:
            return self.embedding_cache[cache_key]

        # Check disk cache
        cache_file = self.cache_dir / f"{cache_key}.json"
        if cache_file.exists():
            try:
                with open(cache_file, 'r') as f:
                    embedding = json.load(f)
                    self.embedding_cache[cache_key] = embedding  # Cache in memory
                    return embedding
            except Exception as e:
                logger.warning(f"Failed to load cached embedding: {str(e)}")

        return None

    def _cache_embedding(self, cache_key: str, embedding: List[float]):
        """Cache embedding to memory and disk."""
        # Cache in memory
        self.embedding_cache[cache_key] = embedding

        # Cache to disk
        cache_file = self.cache_dir / f"{cache_key}.json"
        try:
            with open(cache_file, 'w') as f:
                json.dump(embedding, f)
        except Exception as e:
            logger.warning(f"Failed to cache embedding to disk: {str(e)}")

    def _get_embedding_dimension(self) -> int:
        """Get the dimension of embeddings from the primary model."""
        if self.primary_model == "text-embedding-3-large":
            return 3072
        elif self.primary_model == "text-embedding-3-small":
            return 1536
        elif self.sentence_transformer:
            return self.sentence_transformer.get_sentence_embedding_dimension()
        else:
            return 384  # Default dimension

    async def get_model_info(self) -> Dict[str, Any]:
        """Get information about available models."""
        info = {
            "primary_model": self.primary_model,
            "fallback_model": self.fallback_model,
            "embedding_dimension": self._get_embedding_dimension(),
            "openai_available": self.openai_client is not None,
            "sentence_transformer_available": self.sentence_transformer is not None,
            "cache_entries": len(self.embedding_cache),
            "cache_dir": str(self.cache_dir)
        }

        return info

    def clear_cache(self):
        """Clear all cached embeddings."""
        # Clear memory cache
        self.embedding_cache.clear()

        # Clear disk cache
        for cache_file in self.cache_dir.glob("*.json"):
            try:
                cache_file.unlink()
            except Exception as e:
                logger.warning(f"Failed to delete cache file {cache_file}: {str(e)}")

        logger.info("Embedding cache cleared")


# Factory function
def create_telecom_embedder(
    primary_model: str = "text-embedding-3-large",
    cache_dir: Optional[str] = None
) -> TelecomEmbedder:
    """Create and return a configured telecom embedder."""
    return TelecomEmbedder(primary_model=primary_model, cache_dir=cache_dir)