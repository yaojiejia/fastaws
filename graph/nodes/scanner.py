from tools.scanner.signals import ScanSignals
from tools.scanner.scan_repo import scan_repo


def scan_repo_node(state: ScanSignals) -> dict:
    """
    Node function that scans a repository and updates the state with scan results.
    
    Args:
        state: Current ScanSignals state containing repo_dir
        
    Returns:
        dict: State updates with dockerfiles, language_hints, and framework_hints
    """
    repo_path = state.repo_dir
    result = scan_repo(repo_path)
    
    return {
        "repo_dir": result.repo_dir,
        "dockerfiles": result.dockerfiles,
        "language_hints": result.language_hints,
        "framework_hints": result.framework_hints
    }

