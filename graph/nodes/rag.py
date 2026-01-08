from pathlib import Path
from tools.scanner.signals import ScanSignals
from tools.manager import build_context
from tools.manager.models import ProjectContext
from rag.indexer import RAGIndexer
from langchain_openai import OpenAIEmbeddings


def index_repo_node(state: ScanSignals) -> dict:
    """
    Node that indexes the repository using RAG indexer.
    
    Args:
        state: Current ScanSignals state with project_context
        
    Returns:
        dict: State updates (unchanged, just passes through)
    """
    if not state.project_context:
        print("Warning: No project_context in state. Building context first...")
        context = build_context(state)
        state.project_context = context.model_dump(mode='json')
    
    # Reconstruct ProjectContext from state
    context = ProjectContext(**state.project_context)
    repo_path = Path(state.repo_dir)
    
    print("\n" + "=" * 80)
    print("INDEXING REPOSITORY")
    print("=" * 80)
    
    try:
        embeddings = OpenAIEmbeddings()
        indexer = RAGIndexer(context, repo_path, embeddings)
        
        print("\nIndexing all components...")
        indexer.index_all()
        print(f"Indexed {len(indexer._documents)} documents across {len(context.components)} components")
        
        print("\nIndexed components:")
        for component_name in context.components.keys():
            component_chunks = indexer.get_component_chunks(component_name)
            print(f"  - {component_name}: {len(component_chunks)} chunks")
        
    except Exception as e:
        print(f"Error during indexing: {e}")
        import traceback
        traceback.print_exc()
    
    return {}

