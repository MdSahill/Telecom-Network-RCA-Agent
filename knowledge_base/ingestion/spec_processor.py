"""
Specification Processor for Telecom RCA Knowledge Base

Handles:
- Document chunking with clause number preservation
- Metadata extraction from 3GPP specifications
- Content preprocessing for optimal retrieval
- Hierarchical section analysis
"""

import logging
import re
from typing import List, Dict, Any, Optional, Tuple
from pathlib import Path
from dataclasses import dataclass
import hashlib

from pypdf import PdfReader
from bs4 import BeautifulSoup
import docx
import json

logger = logging.getLogger(__name__)


@dataclass
class DocumentChunk:
    """Represents a processed document chunk with metadata."""
    content: str
    source: str
    chunk_id: str
    clause_number: Optional[str] = None
    section_title: Optional[str] = None
    page_number: Optional[int] = None
    chunk_index: int = 0
    token_count: int = 0
    metadata: Dict[str, Any] = None

    def __post_init__(self):
        if self.metadata is None:
            self.metadata = {}
        if not self.chunk_id:
            self.chunk_id = self._generate_id()

    def _generate_id(self) -> str:
        """Generate unique chunk ID based on content and metadata."""
        content_hash = hashlib.md5(self.content.encode()).hexdigest()[:8]
        return f"{self.source}_{self.chunk_index}_{content_hash}"


class SpecificationProcessor:
    """
    Processor for 3GPP specifications and telecom documents.

    Handles document parsing, chunking, and metadata extraction optimized
    for telecom domain knowledge retrieval.
    """

    def __init__(self, chunk_size: int = 1000, chunk_overlap: int = 200, max_chunk_size: int = 2000):
        """
        Initialize the specification processor.

        Args:
            chunk_size: Target chunk size in characters
            chunk_overlap: Overlap between chunks in characters
            max_chunk_size: Maximum chunk size before forced split
        """
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.max_chunk_size = max_chunk_size

        # Compile regex patterns for 3GPP specifications
        self._setup_patterns()

    def _setup_patterns(self):
        """Set up regex patterns for document structure recognition."""

        # 3GPP clause number patterns
        self.clause_patterns = [
            re.compile(r'^(\d+(?:\.\d+)*)\s+(.+)$', re.MULTILINE),  # Standard numbering
            re.compile(r'^(\d+(?:\.\d+)*)\s*[-–]\s*(.+)$', re.MULTILINE),  # With dash
            re.compile(r'^\s*(\d+(?:\.\d+)*)\s+(.{1,100})\s*$', re.MULTILINE)  # Flexible spacing
        ]

        # Section header patterns
        self.section_patterns = [
            re.compile(r'^([A-Z][A-Z\s,&-]+)$', re.MULTILINE),  # ALL CAPS headers
            re.compile(r'^\s*([A-Z][a-z\s]+(?:procedure|Process|Protocol|Function))\s*$', re.MULTILINE),
            re.compile(r'^\s*(\d+\.\d+\s+[A-Z][a-zA-Z\s]+)\s*$', re.MULTILINE)  # Numbered sections
        ]

        # 3GPP specification identifiers
        self.spec_patterns = [
            re.compile(r'TS\s+(\d{2}\.\d{3})', re.IGNORECASE),
            re.compile(r'3GPP\s+TS\s+(\d{2}\.\d{3})', re.IGNORECASE),
            re.compile(r'ETSI\s+TS\s+(\d{3}\s+\d{3})', re.IGNORECASE)
        ]

        # Protocol keywords for categorization
        self.protocol_keywords = {
            'rrc': ['rrc', 'radio resource control', 'connection establishment', 'ue context'],
            'nas': ['nas', 'non-access stratum', 'emm', 'esm', 'attach', 'detach'],
            'pdcp': ['pdcp', 'packet data convergence protocol', 'header compression'],
            'rlc': ['rlc', 'radio link control', 'acknowledged mode', 'unacknowledged mode'],
            'mac': ['mac', 'medium access control', 'harq', 'scheduling'],
            'phy': ['physical layer', 'phy', 'modulation', 'coding', 'antenna'],
            'core': ['amf', 'smf', 'upf', 'core network', '5gc', 'network function'],
            'ran': ['gnb', 'enb', 'base station', 'cell', 'handover', 'radio access']
        }

    def process_document(self, file_path: str, source_name: Optional[str] = None) -> List[DocumentChunk]:
        """
        Process a document and return chunked content.

        Args:
            file_path: Path to the document file
            source_name: Optional source name override

        Returns:
            List of processed document chunks
        """
        file_path = Path(file_path)
        if not file_path.exists():
            raise FileNotFoundError(f"Document not found: {file_path}")

        source = source_name or file_path.stem
        logger.info(f"Processing document: {source}")

        try:
            # Extract text based on file type
            if file_path.suffix.lower() == '.pdf':
                text, metadata = self._extract_pdf_content(file_path)
            elif file_path.suffix.lower() == '.docx':
                text, metadata = self._extract_docx_content(file_path)
            elif file_path.suffix.lower() in ['.txt', '.md']:
                text, metadata = self._extract_text_content(file_path)
            else:
                raise ValueError(f"Unsupported file type: {file_path.suffix}")

            # Process and chunk the text
            chunks = self._chunk_document(text, source, metadata)

            logger.info(f"Processed {source}: {len(chunks)} chunks created")
            return chunks

        except Exception as e:
            logger.error(f"Error processing document {source}: {str(e)}")
            raise

    def _extract_pdf_content(self, file_path: Path) -> Tuple[str, Dict[str, Any]]:
        """Extract text content from PDF file."""
        try:
            reader = PdfReader(str(file_path))
            text_parts = []
            metadata = {
                'total_pages': len(reader.pages),
                'file_type': 'pdf'
            }

            # Extract PDF metadata
            if reader.metadata:
                metadata.update({
                    'title': reader.metadata.get('/Title', ''),
                    'author': reader.metadata.get('/Author', ''),
                    'subject': reader.metadata.get('/Subject', ''),
                    'creator': reader.metadata.get('/Creator', '')
                })

            # Extract text from each page
            for page_num, page in enumerate(reader.pages, 1):
                try:
                    page_text = page.extract_text()
                    if page_text.strip():
                        # Clean up common PDF extraction artifacts
                        page_text = self._clean_pdf_text(page_text)
                        text_parts.append(f"[Page {page_num}]\n{page_text}")
                except Exception as e:
                    logger.warning(f"Error extracting text from page {page_num}: {str(e)}")

            full_text = '\n\n'.join(text_parts)
            return full_text, metadata

        except Exception as e:
            logger.error(f"Error reading PDF {file_path}: {str(e)}")
            raise

    def _extract_docx_content(self, file_path: Path) -> Tuple[str, Dict[str, Any]]:
        """Extract text content from DOCX file."""
        try:
            doc = docx.Document(str(file_path))
            text_parts = []
            metadata = {
                'file_type': 'docx',
                'total_paragraphs': len(doc.paragraphs)
            }

            # Extract document properties
            if doc.core_properties:
                metadata.update({
                    'title': doc.core_properties.title or '',
                    'author': doc.core_properties.author or '',
                    'subject': doc.core_properties.subject or '',
                    'keywords': doc.core_properties.keywords or ''
                })

            # Extract text from paragraphs
            for para in doc.paragraphs:
                if para.text.strip():
                    text_parts.append(para.text)

            full_text = '\n'.join(text_parts)
            return full_text, metadata

        except Exception as e:
            logger.error(f"Error reading DOCX {file_path}: {str(e)}")
            raise

    def _extract_text_content(self, file_path: Path) -> Tuple[str, Dict[str, Any]]:
        """Extract content from text file."""
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                text = f.read()

            metadata = {
                'file_type': file_path.suffix[1:],  # Remove the dot
                'file_size': file_path.stat().st_size
            }

            return text, metadata

        except Exception as e:
            logger.error(f"Error reading text file {file_path}: {str(e)}")
            raise

    def _clean_pdf_text(self, text: str) -> str:
        """Clean common PDF extraction artifacts."""
        # Remove excessive whitespace
        text = re.sub(r'\s+', ' ', text)

        # Remove page headers/footers patterns (common in 3GPP docs)
        text = re.sub(r'3GPP\s+TS\s+\d{2}\.\d{3}\s+V\d+\.\d+\.\d+\s+\(\d{4}-\d{2}\)', '', text)
        text = re.sub(r'Release\s+\d+\s+\d+\s+3GPP', '', text)

        # Clean up bullet points and formatting
        text = re.sub(r'•\s*', '- ', text)  # Replace bullet with dash
        text = re.sub(r'-\s*-\s*', '- ', text)  # Clean up double dashes

        # Fix common OCR errors in technical documents
        text = re.sub(r'\bl\b', 'I', text)  # Common OCR error: l instead of I
        text = re.sub(r'\bO\b(?=\d)', '0', text)  # O instead of 0 before numbers

        return text.strip()

    def _chunk_document(self, text: str, source: str, base_metadata: Dict[str, Any]) -> List[DocumentChunk]:
        """
        Chunk document content preserving clause structure.

        Args:
            text: Full document text
            source: Document source identifier
            base_metadata: Base metadata for all chunks

        Returns:
            List of document chunks
        """
        # Identify document structure
        structure = self._analyze_document_structure(text)

        # Split into sections based on structure
        sections = self._split_into_sections(text, structure)

        # Create chunks from sections
        chunks = []
        chunk_index = 0

        for section in sections:
            section_chunks = self._create_section_chunks(
                section, source, base_metadata, chunk_index
            )
            chunks.extend(section_chunks)
            chunk_index += len(section_chunks)

        # Post-process chunks for quality
        chunks = self._post_process_chunks(chunks)

        return chunks

    def _analyze_document_structure(self, text: str) -> Dict[str, Any]:
        """Analyze document structure to identify sections and clauses."""
        structure = {
            'clauses': [],
            'sections': [],
            'spec_type': None,
            'protocol_categories': set()
        }

        # Find clause numbers
        for pattern in self.clause_patterns:
            matches = pattern.findall(text)
            for match in matches:
                if len(match) == 2:  # Number and title
                    structure['clauses'].append({
                        'number': match[0],
                        'title': match[1].strip(),
                        'position': text.find(f"{match[0]} {match[1]}")
                    })

        # Find section headers
        for pattern in self.section_patterns:
            matches = pattern.findall(text)
            for match in matches:
                structure['sections'].append({
                    'title': match.strip(),
                    'position': text.find(match)
                })

        # Identify specification type
        for pattern in self.spec_patterns:
            match = pattern.search(text)
            if match:
                structure['spec_type'] = f"TS {match.group(1)}"
                break

        # Identify protocol categories
        text_lower = text.lower()
        for category, keywords in self.protocol_keywords.items():
            if any(keyword in text_lower for keyword in keywords):
                structure['protocol_categories'].add(category)

        # Sort by position
        structure['clauses'].sort(key=lambda x: x['position'])
        structure['sections'].sort(key=lambda x: x['position'])

        return structure

    def _split_into_sections(self, text: str, structure: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Split text into logical sections based on structure analysis."""
        sections = []

        # Use clauses as primary division points
        clause_points = [(c['position'], c['number'], c['title']) for c in structure['clauses']]
        clause_points = [p for p in clause_points if p[0] >= 0]  # Only valid positions

        if not clause_points:
            # No clear structure, split by size
            return self._split_by_size(text, structure)

        # Create sections based on clause boundaries
        for i, (pos, number, title) in enumerate(clause_points):
            start_pos = pos
            end_pos = clause_points[i + 1][0] if i + 1 < len(clause_points) else len(text)

            section_text = text[start_pos:end_pos].strip()
            if section_text:
                sections.append({
                    'text': section_text,
                    'clause_number': number,
                    'title': title,
                    'start_pos': start_pos,
                    'end_pos': end_pos
                })

        return sections

    def _split_by_size(self, text: str, structure: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Split text by size when no clear structure is found."""
        sections = []
        words = text.split()

        # Estimate words per chunk (rough approximation: 1 word ≈ 5 characters)
        words_per_chunk = self.chunk_size // 5

        for i in range(0, len(words), words_per_chunk):
            chunk_words = words[i:i + words_per_chunk]
            section_text = ' '.join(chunk_words)

            sections.append({
                'text': section_text,
                'clause_number': None,
                'title': f"Section {i // words_per_chunk + 1}",
                'start_pos': i * 5,  # Approximate
                'end_pos': (i + len(chunk_words)) * 5
            })

        return sections

    def _create_section_chunks(
        self, section: Dict[str, Any], source: str, base_metadata: Dict[str, Any], start_index: int
    ) -> List[DocumentChunk]:
        """Create chunks from a document section."""
        section_text = section['text']
        section_clause = section['clause_number']
        section_title = section['title']

        # If section is small enough, create single chunk
        if len(section_text) <= self.max_chunk_size:
            chunk_metadata = {**base_metadata}
            chunk_metadata.update({
                'clause_number': section_clause,
                'section_title': section_title,
                'protocol_categories': list(self._identify_chunk_protocols(section_text))
            })

            return [DocumentChunk(
                content=section_text,
                source=source,
                chunk_id='',  # Will be auto-generated
                clause_number=section_clause,
                section_title=section_title,
                chunk_index=start_index,
                token_count=self._estimate_token_count(section_text),
                metadata=chunk_metadata
            )]

        # Split large section into overlapping chunks
        chunks = []
        start_pos = 0

        while start_pos < len(section_text):
            # Find a good breaking point
            end_pos = min(start_pos + self.chunk_size, len(section_text))

            if end_pos < len(section_text):
                # Try to break at sentence boundary
                sentence_break = section_text.rfind('.', start_pos, end_pos)
                if sentence_break > start_pos:
                    end_pos = sentence_break + 1

            chunk_text = section_text[start_pos:end_pos].strip()

            if chunk_text:
                chunk_metadata = {**base_metadata}
                chunk_metadata.update({
                    'clause_number': section_clause,
                    'section_title': section_title,
                    'chunk_start': start_pos,
                    'chunk_end': end_pos,
                    'protocol_categories': list(self._identify_chunk_protocols(chunk_text))
                })

                chunks.append(DocumentChunk(
                    content=chunk_text,
                    source=source,
                    chunk_id='',
                    clause_number=section_clause,
                    section_title=section_title,
                    chunk_index=start_index + len(chunks),
                    token_count=self._estimate_token_count(chunk_text),
                    metadata=chunk_metadata
                ))

            # Move to next chunk with overlap
            start_pos = end_pos - self.chunk_overlap

        return chunks

    def _identify_chunk_protocols(self, text: str) -> set:
        """Identify protocol categories mentioned in chunk text."""
        text_lower = text.lower()
        categories = set()

        for category, keywords in self.protocol_keywords.items():
            if any(keyword in text_lower for keyword in keywords):
                categories.add(category)

        return categories

    def _estimate_token_count(self, text: str) -> int:
        """Estimate token count for text (rough approximation)."""
        # Simple heuristic: average 4 characters per token
        return len(text) // 4

    def _post_process_chunks(self, chunks: List[DocumentChunk]) -> List[DocumentChunk]:
        """Post-process chunks for quality improvements."""
        processed_chunks = []

        for chunk in chunks:
            # Clean up chunk content
            cleaned_content = self._clean_chunk_content(chunk.content)

            # Skip chunks that are too short or mostly whitespace
            if len(cleaned_content.strip()) < 50:
                continue

            # Update chunk with cleaned content
            chunk.content = cleaned_content

            # Regenerate chunk ID after content changes
            chunk.chunk_id = chunk._generate_id()

            processed_chunks.append(chunk)

        return processed_chunks

    def _clean_chunk_content(self, content: str) -> str:
        """Clean chunk content for better quality."""
        # Remove excessive whitespace
        content = re.sub(r'\s+', ' ', content)

        # Remove isolated page numbers
        content = re.sub(r'\[Page \d+\]\s*', '', content)

        # Remove isolated clause references that got separated
        content = re.sub(r'^\d+\.\d+\s*$', '', content, flags=re.MULTILINE)

        # Ensure proper sentence endings
        content = re.sub(r'([.!?])\s*([A-Z])', r'\1 \2', content)

        return content.strip()

    def create_synthetic_chunks(self, output_dir: str) -> None:
        """Create synthetic 3GPP-style chunks for development and testing."""
        output_path = Path(output_dir)
        output_path.mkdir(parents=True, exist_ok=True)

        logger.info("Creating synthetic 3GPP specification chunks")

        # Generate synthetic chunks for different specifications
        synthetic_specs = {
            'TS 23.501': self._generate_5g_system_chunks(),
            'TS 38.331': self._generate_rrc_chunks(),
            'TS 24.301': self._generate_nas_chunks(),
            'O-RAN': self._generate_oran_chunks()
        }

        all_chunks = []
        for spec_name, chunks in synthetic_specs.items():
            all_chunks.extend(chunks)

        # Save chunks to JSON
        chunks_data = []
        for chunk in all_chunks:
            chunk_data = {
                'chunk_id': chunk.chunk_id,
                'content': chunk.content,
                'source': chunk.source,
                'clause_number': chunk.clause_number,
                'section_title': chunk.section_title,
                'token_count': chunk.token_count,
                'metadata': chunk.metadata
            }
            chunks_data.append(chunk_data)

        with open(output_path / 'synthetic_chunks.json', 'w', encoding='utf-8') as f:
            json.dump(chunks_data, f, indent=2, ensure_ascii=False)

        logger.info(f"Created {len(all_chunks)} synthetic chunks in {output_path}")

    def _generate_5g_system_chunks(self) -> List[DocumentChunk]:
        """Generate synthetic chunks for 5G system architecture."""
        chunks = []

        chunk_data = [
            {
                'clause': '5.2.2.3',
                'title': 'Registration Procedure',
                'content': (
                    'The Registration procedure is used by the UE to register with the 5G System. '
                    'The AMF receives the Registration Request from the UE and performs authentication '
                    'and authorization. If successful, the AMF establishes UE context and responds '
                    'with Registration Accept. Failure cases include authentication failure, '
                    'network congestion, or invalid UE credentials.'
                )
            },
            {
                'clause': '6.2.2',
                'title': 'AMF Functions',
                'content': (
                    'The Access and Mobility Management Function (AMF) provides registration management, '
                    'reachability management, mobility management, and access authentication and authorization. '
                    'AMF maintains UE context and coordinates with other network functions. When AMF becomes '
                    'unavailable, registered UEs shall attempt re-registration with alternative AMF instances.'
                )
            },
            {
                'clause': '6.2.3',
                'title': 'SMF Functions',
                'content': (
                    'The Session Management Function (SMF) is responsible for session management, '
                    'UE IP address allocation and management, selection and control of UP function, '
                    'traffic steering configuration to route traffic to proper destination. SMF failures '
                    'result in PDU session establishment failures and service disruption.'
                )
            }
        ]

        for i, data in enumerate(chunk_data):
            chunks.append(DocumentChunk(
                content=data['content'],
                source='TS 23.501',
                chunk_id='',
                clause_number=data['clause'],
                section_title=data['title'],
                chunk_index=i,
                token_count=len(data['content']) // 4,
                metadata={
                    'spec_type': 'TS 23.501',
                    'protocol_categories': ['core'],
                    'synthetic': True
                }
            ))

        return chunks

    def _generate_rrc_chunks(self) -> List[DocumentChunk]:
        """Generate synthetic chunks for RRC protocol."""
        chunks = []

        chunk_data = [
            {
                'clause': '5.3.3.2',
                'title': 'RRC Connection Establishment',
                'content': (
                    'RRC connection establishment procedure is initiated by the UE when it needs to '
                    'establish a signalling connection to the network. The UE sends RRCSetupRequest '
                    'to the gNB. If network accepts, it responds with RRCSetup message containing '
                    'configuration parameters. If rejected, gNB sends RRCReject with cause value '
                    'indicating the reason for rejection such as congestion or barring.'
                )
            },
            {
                'clause': '5.3.3.4',
                'title': 'RRC Connection Reject',
                'content': (
                    'RRCReject message is sent by the network to indicate that the RRC connection '
                    'request cannot be accepted. Common causes include network congestion, cell barring, '
                    'UE authentication failure, or insufficient radio resources. The UE shall wait '
                    'for the time specified in waitTime before reattempting connection establishment.'
                )
            },
            {
                'clause': '5.3.8',
                'title': 'RRC Connection Re-establishment',
                'content': (
                    'RRC connection re-establishment procedure is used to re-establish the RRC connection '
                    'after radio link failure or handover failure. The UE initiates the procedure by '
                    'sending RRCReestablishmentRequest. The network verifies UE context and either '
                    'accepts with RRCReestablishment or rejects with RRCReestablishmentReject.'
                )
            }
        ]

        for i, data in enumerate(chunk_data):
            chunks.append(DocumentChunk(
                content=data['content'],
                source='TS 38.331',
                chunk_id='',
                clause_number=data['clause'],
                section_title=data['title'],
                chunk_index=i,
                token_count=len(data['content']) // 4,
                metadata={
                    'spec_type': 'TS 38.331',
                    'protocol_categories': ['rrc'],
                    'synthetic': True
                }
            ))

        return chunks

    def _generate_nas_chunks(self) -> List[DocumentChunk]:
        """Generate synthetic chunks for NAS protocol."""
        chunks = []

        chunk_data = [
            {
                'clause': '5.5.1.2.2',
                'title': 'Attach Procedure',
                'content': (
                    'The attach procedure is used by the UE to register with the network for packet services. '
                    'UE sends Attach Request containing UE identity and capability information. '
                    'The MME authenticates the UE and establishes security context. If successful, '
                    'MME responds with Attach Accept. Attach Reject is sent when authentication fails '
                    'or network cannot provide service due to policy or capacity limitations.'
                )
            },
            {
                'clause': '5.5.2.2.2',
                'title': 'Service Request Procedure',
                'content': (
                    'Service request procedure is initiated by UE to request access to services '
                    'when in EMM-IDLE state. The procedure includes authentication and security '
                    'mode command if required. Service Reject may be sent when UE is not authorized '
                    'for requested service or network resources are unavailable.'
                )
            }
        ]

        for i, data in enumerate(chunk_data):
            chunks.append(DocumentChunk(
                content=data['content'],
                source='TS 24.301',
                chunk_id='',
                clause_number=data['clause'],
                section_title=data['title'],
                chunk_index=i,
                token_count=len(data['content']) // 4,
                metadata={
                    'spec_type': 'TS 24.301',
                    'protocol_categories': ['nas'],
                    'synthetic': True
                }
            ))

        return chunks

    def _generate_oran_chunks(self) -> List[DocumentChunk]:
        """Generate synthetic chunks for O-RAN specifications."""
        chunks = []

        chunk_data = [
            {
                'clause': '2.1',
                'title': 'O-RAN Functional Architecture',
                'content': (
                    'O-RAN architecture defines disaggregated RAN functions with open interfaces. '
                    'The architecture includes O-CU (Central Unit), O-DU (Distributed Unit), and O-RU '
                    '(Radio Unit) connected via standardized interfaces. Failures in O-RAN components '
                    'can cause service disruption and require specific troubleshooting procedures '
                    'different from traditional RAN architectures.'
                )
            },
            {
                'clause': '3.2',
                'title': 'O-RAN Interface Specifications',
                'content': (
                    'O-RAN defines open fronthaul interfaces between different functional units. '
                    'The O1 interface provides management and orchestration functions. F1 interface '
                    'connects O-CU and O-DU. Open fronthaul interface connects O-DU and O-RU. '
                    'Interface failures result in connectivity loss and require interface-specific '
                    'diagnostic procedures.'
                )
            }
        ]

        for i, data in enumerate(chunk_data):
            chunks.append(DocumentChunk(
                content=data['content'],
                source='O-RAN',
                chunk_id='',
                clause_number=data['clause'],
                section_title=data['title'],
                chunk_index=i,
                token_count=len(data['content']) // 4,
                metadata={
                    'spec_type': 'O-RAN',
                    'protocol_categories': ['ran'],
                    'synthetic': True
                }
            ))

        return chunks


# Factory function
def create_spec_processor(chunk_size: int = 1000, chunk_overlap: int = 200) -> SpecificationProcessor:
    """Create and return a configured specification processor."""
    return SpecificationProcessor(chunk_size, chunk_overlap)