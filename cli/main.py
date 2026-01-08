import sys
from pathlib import Path
from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).parent.parent))

# Load environment variables from .env file
load_dotenv(Path(__file__).parent.parent / '.env')

from langgraph.graph import StateGraph, START, END
from tools.scanner.signals import ScanSignals
from graph.nodes import scan_repo_node, build_context_node, index_repo_node, plan_node, execute_node

builder = StateGraph(ScanSignals)

builder.add_node("scan_repo", scan_repo_node)
builder.add_node("build_context", build_context_node)
builder.add_node("index_repo", index_repo_node)
builder.add_node("plan", plan_node)
builder.add_node("execute", execute_node)
builder.add_edge(START, "scan_repo")
builder.add_edge("scan_repo", "build_context")
builder.add_edge("build_context", "index_repo")
builder.add_edge("index_repo", "plan")
builder.add_edge("plan", "execute")
builder.add_edge("execute", END)

graph = builder.compile()

initial_state = ScanSignals(
    repo_dir=r"C:\Users\alexj\Documents\fastaws\test\test_repo1",
    dockerfiles=[],
    language_hints=[],
    framework_hints=[],
    user_intent="Deploy the FastAPI service to AWS EC2 in dev environment"
)

graph.invoke(initial_state)