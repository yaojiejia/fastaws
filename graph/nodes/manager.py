import json
from tools.scanner.signals import ScanSignals
from tools.manager import build_context


def build_context_node(state: ScanSignals) -> dict:
    """
    Node that builds ProjectContext from scan signals and prints it as JSON.
    
    Args:
        state: Current ScanSignals state
        
    Returns:
        dict: State updates with project_context
    """
    context = build_context(state)
    print(json.dumps(context.model_dump(mode='json'), indent=2))
    
    return {
        "project_context": context.model_dump(mode='json')
    }

