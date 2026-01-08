import json
from pathlib import Path
from tools.scanner.signals import ScanSignals
from tools.manager import build_context
from tools.manager.models import ProjectContext
from tools.planner.planner import create_plan
from rag.indexer import RAGIndexer
from langchain_openai import OpenAIEmbeddings


def plan_node(state: ScanSignals) -> dict:
    """
    Node that creates a plan from user intent using ProjectContext and RAG.
    
    Args:
        state: Current ScanSignals state with project_context and user_intent
        
    Returns:
        dict: State updates with plan
    """
    if not state.user_intent:
        print("Warning: No user_intent in state. Cannot create plan.")
        return {}
    
    if not state.project_context:
        print("Warning: No project_context in state. Building context first...")
        context = build_context(state)
        state.project_context = context.model_dump(mode='json')
    
    # Reconstruct ProjectContext from state
    context = ProjectContext(**state.project_context)
    repo_path = Path(state.repo_dir)
    
    print("\n" + "=" * 80)
    print("PLANNING")
    print("=" * 80)
    print(f"\nUser Intent: {state.user_intent}")
    
    # Create RAG indexer (recreate it since we can't serialize vectorstore)
    indexer = None
    try:
        embeddings = OpenAIEmbeddings()
        indexer = RAGIndexer(context, repo_path, embeddings)
        
        # Check if we need to index (if vectorstore doesn't exist)
        if not indexer.vectorstore:
            print("\nIndexing repository for RAG retrieval...")
            indexer.index_all()
            print(f"Indexed {len(indexer._documents)} documents")
    except Exception as e:
        print(f"Warning: Could not create RAG indexer: {e}")
        print("Proceeding without RAG evidence...")
    
    # Create plan
    try:
        plan = create_plan(state.user_intent, context, indexer)
        
        print("\n" + "=" * 80)
        print("PLAN GENERATED")
        print("=" * 80)
        print(json.dumps(plan.model_dump(mode='json'), indent=2))
        
        return {
            "plan": plan.model_dump(mode='json')
        }
    except Exception as e:
        print(f"Error creating plan: {e}")
        import traceback
        traceback.print_exc()
        return {}
    
