import sys
from pathlib import Path
from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).parent.parent))

# Load environment variables from .env file
load_dotenv(Path(__file__).parent.parent / '.env')

from planner.planner import create_plan
from tools.manager import build_context
from tools.scanner.scan_repo import scan_repo
from rag.indexer import RAGIndexer
from langchain_openai import OpenAIEmbeddings

# Test configuration
DEBUG_MODE = True  # Set to True for verbose output, False for info mode
test_repo_path = Path(r"C:\Users\alexj\Documents\fastaws\test\test_repo1")
user_intent = "Deploy the FastAPI service to AWS EC2 in dev environment"

# Set environment variable for planner debug mode
import os
os.environ["PLANNER_DEBUG"] = "true" if DEBUG_MODE else "false"

if DEBUG_MODE:
    print("=" * 80)
    print("TESTING PLANNER AGENT (DEBUG MODE)")
    print("=" * 80)
else:
    print("=" * 80)
    print("TESTING PLANNER AGENT")
    print("=" * 80)

# Step 1: Scan repository
if DEBUG_MODE:
    print("\nStep 1: Scanning repository...")
else:
    print("\nStep 1: Scanning repository...", end=" ")
signals = scan_repo(str(test_repo_path))
if DEBUG_MODE:
    print(f"  Found language hints: {signals.language_hints}")
    print(f"  Found framework hints: {signals.framework_hints}")
    print(f"  Found dockerfiles: {signals.dockerfiles}")
else:
    print("Done")

# Step 2: Build context
if DEBUG_MODE:
    print("\nStep 2: Building ProjectContext...")
else:
    print("Step 2: Building ProjectContext...", end=" ")
context = build_context(signals)
if DEBUG_MODE:
    print(f"  Project: {context.project_name}")
    print(f"  Components: {list(context.components.keys())}")
    for name, component in context.components.items():
        print(f"    - {name}: {component.type} ({component.language}, {component.framework or 'unknown'})")
else:
        print(f"Done ({len(context.components)} components)")

# Step 3: Create RAG indexer
if DEBUG_MODE:
    print("\nStep 3: Creating RAG indexer...")
else:
    print("Step 3: Creating RAG indexer...", end=" ")
indexer = None
try:
    embeddings = OpenAIEmbeddings()
    indexer = RAGIndexer(context, test_repo_path, embeddings)
    if DEBUG_MODE:
        print("  Indexer created successfully")
    else:
        print("Done")
    
    if DEBUG_MODE:
        print("\nStep 4: Indexing repository...")
    else:
        print("Step 4: Indexing repository...", end=" ")
    indexer.index_all()
    if DEBUG_MODE:
        print(f"  Indexed {len(indexer._documents)} documents")
        print("\n  Indexed components:")
        for component_name in context.components.keys():
            component_chunks = indexer.get_component_chunks(component_name)
            print(f"    - {component_name}: {len(component_chunks)} chunks")
    else:
        print(f"Done ({len(indexer._documents)} documents)")
        
except Exception as e:
    if DEBUG_MODE:
        print(f"  Error creating/indexing: {e}")
        import traceback
        traceback.print_exc()
    else:
        print(f"Error: {e}")

# Step 5: Create plan
if DEBUG_MODE:
    print("\n" + "=" * 80)
    print("Step 5: Creating plan from user intent")
    print("=" * 80)
    print(f"\nUser Intent: {user_intent}\n")
    print("Note: The planner will query RAG for unknowns and show what evidence was retrieved.\n")
else:
    print("Step 5: Creating plan...", end=" ")

try:
    plan = create_plan(user_intent, context, indexer)
    
    if not DEBUG_MODE:
        print("Done")
    
    if DEBUG_MODE:
        print("\n" + "=" * 80)
        print("PLAN GENERATED")
        print("=" * 80)
        print(f"\nIntent Summary: {plan.intent_summary}")
        print(f"\nEnvironment: {plan.environment}")
        
        print(f"\nArchitecture ({len(plan.architecture)} items):")
        for i, arch in enumerate(plan.architecture, 1):
            print(f"  {i}. {arch}")
        
        print(f"\nAWS Services ({len(plan.aws_services)} items):")
        for i, service in enumerate(plan.aws_services, 1):
            print(f"  {i}. {service}")
        
        print(f"\nSteps ({len(plan.steps)} items):")
        for i, step in enumerate(plan.steps, 1):
            print(f"  {i}. {step}")
        
        print(f"\nRisks ({len(plan.risks)} items):")
        if plan.risks:
            for i, risk in enumerate(plan.risks, 1):
                print(f"  {i}. {risk}")
        else:
            print("  None identified")
        
        print(f"\nAssumptions ({len(plan.assumptions)} items):")
        if plan.assumptions:
            for i, assumption in enumerate(plan.assumptions, 1):
                print(f"  {i}. {assumption}")
        else:
            print("  None made")
        
        print(f"\nRequires Approval: {plan.requires_approval}")
        
        print(f"\nEvidence Used ({len(plan.evidence_used)} files):")
        if plan.evidence_used:
            for i, evidence in enumerate(plan.evidence_used, 1):
                print(f"  {i}. {evidence}")
        else:
            print("  No evidence files tracked")
        
        # Show QnA (Questions and Answers)
        print("\n" + "=" * 80)
        print("QUESTIONS AND ANSWERS (QnA)")
        print("=" * 80)
        
        if plan.QnA:
            answered_count = sum(1 for answer in plan.QnA.values() if answer)
            unanswered_count = len(plan.QnA) - answered_count
            
            print(f"\nTotal questions: {len(plan.QnA)}")
            print(f"Answered: {answered_count}")
            print(f"Unanswered: {unanswered_count}\n")
            
            for i, (question, answer) in enumerate(plan.QnA.items(), 1):
                if answer:
                    print(f"  {i}. Q: {question}")
                    print(f"       A: {answer}")
                else:
                    print(f"  {i}. Q: {question}")
                    print(f"       A: [Unknown - insufficient evidence]")
                print()
        else:
            print("\nNo questions were identified or tracked.")
        
        print("\n" + "=" * 80)
        print("FULL PLAN JSON")
        print("=" * 80)
        import json
        print(json.dumps(plan.model_dump(mode='json'), indent=2))
    else:
        # Info mode - show summary only
        print("\n" + "=" * 80)
        print("PLAN SUMMARY")
        print("=" * 80)
        print(f"\nIntent: {plan.intent_summary}")
        print(f"Environment: {plan.environment}")
        print(f"Architecture: {len(plan.architecture)} decisions")
        print(f"AWS Services: {', '.join(plan.aws_services)}")
        print(f"Steps: {len(plan.steps)} steps")
        print(f"Risks: {len(plan.risks)} identified")
        print(f"Assumptions: {len(plan.assumptions)} made")
        print(f"Requires Approval: {plan.requires_approval}")
        
        if plan.QnA:
            answered_count = sum(1 for answer in plan.QnA.values() if answer)
            unanswered_count = len(plan.QnA) - answered_count
            print(f"\nQuestions: {len(plan.QnA)} total ({answered_count} answered, {unanswered_count} unanswered)")
    
except Exception as e:
    if DEBUG_MODE:
        print(f"\nError creating plan: {e}")
        import traceback
        traceback.print_exc()
    else:
        print(f"Error: {e}")

print("\n" + "=" * 80)
print("TESTING COMPLETE")
print("=" * 80)

