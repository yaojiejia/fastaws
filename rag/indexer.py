from pathlib import Path
from typing import List, Optional, Dict
from langchain_community.vectorstores import FAISS
from langchain_openai import OpenAIEmbeddings
from langchain_core.documents import Document
from tools.manager.models import ProjectContext, Microservice
from rag.chunker import chunk_component_files, Chunk


class RAGIndexer:
    def __init__(self, context: ProjectContext, repo_path: Path, embeddings: Optional[OpenAIEmbeddings] = None):
        """
        Initialize RAG Indexer with ProjectContext.
        
        Args:
            context: Validated ProjectContext from Context Manager
            repo_path: Root path of the repository
            embeddings: OpenAIEmbeddings instance (if None, creates new one)
        """
        self.context = context
        self.repo_path = repo_path
        self.embeddings = embeddings or OpenAIEmbeddings()
        self.vectorstore: Optional[FAISS] = None
        self._documents: List[Document] = []
    
    def _get_component_files(self, component_name: str, repo_path: Path) -> List[Path]:
        """
        Get list of files belonging to a component.
        Asks Context Manager (via ProjectContext) which files belong to which components.
        """
        component = self.context.components.get(component_name)
        if not component or not isinstance(component, Microservice):
            return []
        
        component_files = []
        
        # Find component directory
        # If component name matches a directory, use that
        component_dir = repo_path / component_name
        if not component_dir.exists():
            # Try repo root if component name matches project name
            if component_name == self.context.project_name:
                component_dir = repo_path
            else:
                # Search for directory matching component name
                for item in repo_path.iterdir():
                    if item.is_dir() and item.name == component_name:
                        component_dir = item
                        break
        
        if component_dir.exists() and component_dir.is_dir():
            # Get Python files
            component_files.extend(component_dir.rglob('*.py'))
            # Get config files
            for ext in ['.txt', '.yml', '.yaml', '.json', '.toml', '.ini', '.cfg']:
                component_files.extend(component_dir.rglob(f'*{ext}'))
        
        return component_files
    
    def _filter_files(self, files: List[Path]) -> List[Path]:
        """Filter out unsafe or irrelevant files."""
        filtered = []
        skip_patterns = {
            '.git', '__pycache__', '.venv', 'venv', 'env', 'node_modules',
            'dist', 'build', '.pytest_cache', '.mypy_cache', '.terraform',
            'terraform', 'infrastructure', 'infra', '.github', 'test', 'tests'
        }
        
        for file_path in files:
            # Skip if in skip patterns
            if any(pattern in str(file_path) for pattern in skip_patterns):
                continue
            
            # Skip test files
            if 'test' in file_path.parts or file_path.stem.startswith('test_'):
                continue
            
            # Skip if too large
            try:
                if file_path.stat().st_size > 1_000_000:  # 1MB
                    continue
            except:
                continue
            
            filtered.append(file_path)
        
        return filtered
    
    def index_component(self, component_name: str, repo_path: Path):
        """
        Index all files for a specific component.
        
        Args:
            component_name: Name of the component to index
            repo_path: Root path of the repository
        """
        # Get files belonging to this component from Context Manager
        component_files = self._get_component_files(component_name, repo_path)
        
        # Filter out unsafe/irrelevant files
        safe_files = self._filter_files(component_files)
        
        # Chunk all files for this component
        component_dir = repo_path / component_name
        if not component_dir.exists() and component_name == self.context.project_name:
            component_dir = repo_path
        
        chunks = chunk_component_files(component_dir, component_name)
        
        # Convert chunks to LangChain Documents with metadata
        for chunk in chunks:
            doc = Document(
                page_content=chunk.content,
                metadata={
                    "component_name": chunk.component_name,
                    "file_path": chunk.file_path,
                    "symbol": chunk.symbol or "",
                    "language": chunk.language,
                    "chunk_type": chunk.chunk_type,
                    "chunk_id": f"{chunk.component_name}:{chunk.file_path}:{chunk.symbol or 'module'}"
                }
            )
            self._documents.append(doc)
    
    def index_all(self):
        """
        Index all components from the ProjectContext.
        Creates FAISS vectorstore after indexing all components.
        """
        for component_name in self.context.components.keys():
            self.index_component(component_name, self.repo_path)
        
        # Create FAISS vectorstore from all documents
        if self._documents:
            self.vectorstore = FAISS.from_documents(self._documents, self.embeddings)
    
    def retrieve(self, query: str, component_filter: Optional[str] = None, top_k: int = 5) -> List[Chunk]:
        """
        Retrieve chunks with scoped search using vector similarity.
        
        Args:
            query: Natural language query
            component_filter: Component name to filter results (required for scoped retrieval)
            top_k: Number of results to return
            
        Returns:
            List of relevant chunks, only from specified component if filter provided
        """
        if not self.vectorstore:
            return []  # Not indexed yet
        
        if component_filter and component_filter not in self.context.components:
            return []  # Unknown component, return empty
        
        # Perform similarity search
        docs = self.vectorstore.similarity_search(query, k=top_k * 2)  # Get more to filter
        
        # Filter by component if specified
        if component_filter:
            docs = [doc for doc in docs if doc.metadata.get("component_name") == component_filter]
        
        # Convert to Chunk objects and limit to top_k
        chunks = []
        for doc in docs[:top_k]:
            chunk = Chunk(
                content=doc.page_content,
                component_name=doc.metadata.get("component_name", ""),
                file_path=doc.metadata.get("file_path", ""),
                symbol=doc.metadata.get("symbol") or None,
                language=doc.metadata.get("language", "python"),
                chunk_type=doc.metadata.get("chunk_type", "module")
            )
            chunks.append(chunk)
        
        return chunks
    
    def get_component_chunks(self, component_name: str) -> List[Chunk]:
        """Get all chunks for a specific component."""
        if not self.vectorstore:
            return []
        
        # Get all documents and filter by component
        chunks = []
        for doc in self._documents:
            if doc.metadata.get("component_name") == component_name:
                chunk = Chunk(
                    content=doc.page_content,
                    component_name=doc.metadata.get("component_name", ""),
                    file_path=doc.metadata.get("file_path", ""),
                    symbol=doc.metadata.get("symbol") or None,
                    language=doc.metadata.get("language", "python"),
                    chunk_type=doc.metadata.get("chunk_type", "module")
                )
                chunks.append(chunk)
        
        return chunks
    
    def save_index(self, path: str):
        """Save FAISS index to disk."""
        if self.vectorstore:
            self.vectorstore.save_local(path)
    
    def load_index(self, path: str):
        """Load FAISS index from disk."""
        self.vectorstore = FAISS.load_local(path, self.embeddings)

