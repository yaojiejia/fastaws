import sys
from pathlib import Path
from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).parent.parent))

# Load environment variables from .env file
load_dotenv(Path(__file__).parent.parent / '.env')

from rag.chunker import chunk_file, chunk_component_files
from rag.indexer import RAGIndexer
from tools.manager import build_context
from tools.scanner.signals import ScanSignals
from tools.scanner.scan_repo import scan_repo
from langchain_openai import OpenAIEmbeddings
from tools.planner.planner import create_plan
from tools.executor.executor import execute_plan


# Test file path
test_file = Path(r"C:\Users\alexj\Documents\fastaws\test\test_repo1\main.py")
test_component_dir = Path(r"C:\Users\alexj\Documents\fastaws\test\test_repo1")
test_repo_path = Path(r"C:\Users\alexj\Documents\fastaws\test\test_repo1")

print("=" * 80)
print("TESTING CHUNKER - Single File")
print("=" * 80)
print(f"\nChunking file: {test_file}")
print("-" * 80)

if test_file.exists():
    chunks = chunk_file(test_file, "test_repo1")
    print(f"\nFound {len(chunks)} chunks:\n")
    
    for i, chunk in enumerate(chunks, 1):
        print(f"Chunk {i}:")
        print(f"  Component: {chunk.component_name}")
        print(f"  File Path: {chunk.file_path}")
        print(f"  Symbol: {chunk.symbol}")
        print(f"  Language: {chunk.language}")
        print(f"  Chunk Type: {chunk.chunk_type}")
        print(f"  Content Preview: {chunk.content[:200]}...")
        print()
else:
    print(f"File not found: {test_file}")

print("\n" + "=" * 80)
print("TESTING CHUNKER - Component Directory")
print("=" * 80)
print(f"\nChunking component directory: {test_component_dir}")
print("-" * 80)

if test_component_dir.exists():
    chunks = chunk_component_files(test_component_dir, "test_repo1")
    print(f"\nFound {len(chunks)} total chunks from component:\n")
    
    for i, chunk in enumerate(chunks, 1):
        print(f"Chunk {i}:")
        print(f"  Component: {chunk.component_name}")
        print(f"  File Path: {chunk.file_path}")
        print(f"  Symbol: {chunk.symbol or 'N/A'}")
        print(f"  Language: {chunk.language}")
        print(f"  Chunk Type: {chunk.chunk_type}")
        print(f"  Content Length: {len(chunk.content)} chars")
        print(f"  Content Preview: {chunk.content[:150]}...")
        print()
else:
    print(f"Directory not found: {test_component_dir}")

print("\n" + "=" * 80)
print("TESTING INDEXER - Building Context and Indexing")
print("=" * 80)

# Build context first
print("\nStep 1: Scanning repository...")
signals = scan_repo(str(test_repo_path))
print(f"  Found language hints: {signals.language_hints}")
print(f"  Found framework hints: {signals.framework_hints}")
print(f"  Found dockerfiles: {signals.dockerfiles}")

print("\nStep 2: Building ProjectContext...")
context = build_context(signals)
print(f"  Project: {context.project_name}")
print(f"  Components: {list(context.components.keys())}")

print("\nStep 3: Creating indexer...")
indexer = None
try:
    embeddings = OpenAIEmbeddings()
    indexer = RAGIndexer(context, test_repo_path, embeddings)
    print("  Indexer created successfully")
except Exception as e:
    print(f"  Error creating embeddings (check OpenAI API key in .env): {e}")
    print("  Skipping indexer tests (chunker tests above should still work)")

if indexer:
    print("\nStep 4: Indexing all components...")
    try:
        indexer.index_all()
        print(f"  Indexed {len(indexer._documents)} documents")
        
        # Show what was indexed
        print("\n  Indexed documents summary:")
        for i, doc in enumerate(indexer._documents[:10], 1):  # Show first 10
            print(f"    {i}. {doc.metadata.get('component_name')} - {doc.metadata.get('file_path')} - {doc.metadata.get('chunk_type')}")
        if len(indexer._documents) > 10:
            print(f"    ... and {len(indexer._documents) - 10} more")
            
    except Exception as e:
        print(f"  Error during indexing: {e}")
        import traceback
        traceback.print_exc()

    print("\nStep 5: Testing retrieval...")
    if indexer.vectorstore:
        print("\n  Retrieving chunks for 'test_repo1' component with query 'hello world':")
        try:
            results = indexer.retrieve("hello world", component_filter="test_repo1", top_k=3)
            print(f"  Found {len(results)} results:\n")
            
            for i, chunk in enumerate(results, 1):
                print(f"  Result {i}:")
                print(f"    Component: {chunk.component_name}")
                print(f"    File: {chunk.file_path}")
                print(f"    Symbol: {chunk.symbol or 'N/A'}")
                print(f"    Type: {chunk.chunk_type}")
                print(f"    Content: {chunk.content[:200]}...")
                print()
        except Exception as e:
            print(f"  Error during retrieval: {e}")
            import traceback
            traceback.print_exc()
    else:
        print("  Vectorstore not created (likely embedding error)")

    print("\nStep 6: Getting all chunks for a component...")
    try:
        component_chunks = indexer.get_component_chunks("test_repo1")
        print(f"  Found {len(component_chunks)} chunks for 'test_repo1' component")
        
        if component_chunks:
            print("\n  Sample chunks:")
            for i, chunk in enumerate(component_chunks[:3], 1):
                print(f"    {i}. {chunk.file_path} - {chunk.chunk_type} - {chunk.symbol or 'N/A'}")
    except Exception as e:
        print(f"  Error: {e}")
else:
    print("\n  Skipping indexer steps (indexer not created)")

print("\n" + "=" * 80)
print("TESTING COMPLETE")
print("=" * 80)


print("\n" + "=" * 80)
print("TESTING EXECUTOR - Dry Run")
print("=" * 80)

user_intent = "Deploy the FastAPI service to AWS EC2 in dev environment"
print(f"\nUser Intent: {user_intent}")

if indexer:
    try:
        print("\nCreating plan from user intent...")
        plan = create_plan(user_intent, context, indexer)
        print("Plan created. Executing plan (dry run)...\n")
        execution_result = execute_plan(plan, context, dry_run=True)
        print("Executor returned summary:")
        print(execution_result)
    except Exception as e:
        print(f"Error testing executor: {e}")
        import traceback
        traceback.print_exc()
else:
    print("Skipping executor test because indexer was not created.")

