import json
import os
from pathlib import Path
from tools.scanner.signals import ScanSignals
from tools.manager.models import ProjectContext
from tools.planner.model import Plan
from tools.executor.executor import execute_plan


def execute_node(state: ScanSignals) -> dict:
    """
    Node that executes a plan using the executor.
    
    Args:
        state: Current ScanSignals state with plan and project_context
        dry_run: If True, only simulate execution without creating files
        output_dir: Directory to write generated files (defaults to ./generated)
        
    Returns:
        dict: State updates with execution_result
    """
    if not state.plan:
        print("Warning: No plan in state. Cannot execute.")
        return {}
    
    if not state.project_context:
        print("Warning: No project_context in state. Cannot execute.")
        return {}
    
    # Reconstruct Plan and ProjectContext from state
    plan = Plan(**state.plan)
    context = ProjectContext(**state.project_context)
    
    repo_path = Path(state.repo_dir)
    output_dir = repo_path / "generated"
    dry_run_env = os.getenv("EXECUTOR_DRY_RUN", "false").lower() == "true"
    dry_run = dry_run_env
    
    print("\n" + "=" * 80)
    print("EXECUTION")
    print("=" * 80)
    
    try:
        execution_result = execute_plan(plan, context, output_dir=output_dir, dry_run=dry_run)
        
        return {
            "execution_result": execution_result
        }
    except Exception as e:
        print(f"Error during execution: {e}")
        import traceback
        traceback.print_exc()
        return {
            "execution_result": {
                "error": str(e),
                "intent_summary": plan.intent_summary,
                "environment": plan.environment,
                "steps": [],
                "dry_run": dry_run,
            }
        }

