import json
import os
from typing import Optional
from dotenv import load_dotenv
from openai import OpenAI
from tools.manager.models import ProjectContext
from rag.indexer import RAGIndexer
from rag.chunker import Chunk
from .model import Plan
from .prompt import PLANNER_SYSTEM_PROMPT

load_dotenv()
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))


def _format_context_for_llm(context: ProjectContext) -> str:
    """Format ProjectContext as a readable string for the LLM."""
    lines = [
        f"Project: {context.project_name}",
        f"Environments: {', '.join(context.environments)}",
        f"Infrastructure: {context.infrastructure.iac}",
        "",
        "Components:"
    ]
    
    for name, component in context.components.items():
        if component.type == "microservice":
            lines.append(f"  - {name}: {component.type} ({component.language}, {component.framework or 'unknown framework'}, dockerized={component.dockerized})")
            if component.depends_on:
                lines.append(f"    Depends on: {', '.join(component.depends_on)}")
        else:
            lines.append(f"  - {name}: {component.type} ({component.engine})")
    
    lines.append("")
    lines.append("Policies:")
    lines.append(f"  - No public datastores: {context.policies.no_public_datastores}")
    lines.append(f"  - Approval required for prod: {context.policies.approval_required_for_prod}")
    lines.append(f"  - Restrict admin IAM: {context.policies.restrict_admin_iam}")
    
    return "\n".join(lines)


def _format_rag_evidence(chunks: list[Chunk]) -> str:
    """Format RAG chunks as evidence for the LLM."""
    if not chunks:
        return "No evidence found."
    
    lines = ["Evidence from codebase:"]
    for i, chunk in enumerate(chunks, 1):
        lines.append(f"\n[{i}] {chunk.file_path}")
        if chunk.symbol:
            lines.append(f"    Symbol: {chunk.symbol} ({chunk.chunk_type})")
        lines.append(f"    Content:\n{chunk.content[:500]}...")
    
    return "\n".join(lines)


def _identify_unknowns(user_intent: str, context: ProjectContext) -> list[str]:
    """
    Identify what we need to know to plan safely.
    Returns a list of questions to ask RAG.
    """
    unknowns = []
    
    if any("deploy" in user_intent.lower() or "start" in user_intent.lower() or "run" in user_intent.lower() 
           for _ in [user_intent]):
        unknowns.append("How does the service start? What is the entry point?")
    
    if any("port" in user_intent.lower() or "listen" in user_intent.lower() 
           for _ in [user_intent]):
        unknowns.append("What port does the service bind to?")
    
    if any("config" in user_intent.lower() or "environment" in user_intent.lower() 
           for _ in [user_intent]):
        unknowns.append("How is configuration provided? What environment variables are needed?")
    
    if any("dependency" in user_intent.lower() or "database" in user_intent.lower() 
           for _ in [user_intent]):
        unknowns.append("What are the service dependencies? Database connections? External APIs?")
    
    for name, component in context.components.items():
        if component.type == "microservice" and component.framework:
            if component.framework == "fastapi":
                unknowns.append(f"How is {name} configured? What routes does it expose?")
            elif component.framework == "flask":
                unknowns.append(f"How is {name} configured? What is the application factory pattern?")
            elif component.framework == "django":
                unknowns.append(f"How is {name} configured? What are the settings?")
    
    return unknowns


def _query_rag_for_unknowns(
    indexer: RAGIndexer,
    unknowns: list[str],
    context: ProjectContext
) -> dict[str, list[Chunk]]:
    """
    Query RAG for each unknown, scoped to relevant components.
    Returns a dict mapping questions to retrieved chunks.
    """
    evidence = {}
    
    if not indexer or not indexer.vectorstore:
        return evidence
    
    for question in unknowns:
        chunks = []
        
        for component_name in context.components.keys():
            component_chunks = indexer.retrieve(question, component_filter=component_name, top_k=3)
            chunks.extend(component_chunks)
        
        if not chunks:
            chunks = indexer.retrieve(question, top_k=5)
        
        evidence[question] = chunks[:5]
    
    return evidence


def create_plan(
    user_intent: str,
    context: ProjectContext,
    indexer: Optional[RAGIndexer] = None
) -> Plan:
    """
    Create a plan from user intent using ProjectContext and RAG evidence.
    
    Args:
        user_intent: User's request/instruction
        context: ProjectContext from Context Manager
        indexer: Optional RAGIndexer for code evidence
        
    Returns:
        Plan object with structured plan
    """
    context_str = _format_context_for_llm(context)
    unknowns = _identify_unknowns(user_intent, context)
    rag_evidence = {}
    evidence_summary = "No RAG indexer available."
    if indexer:
        import os
        debug_mode = os.getenv("PLANNER_DEBUG", "false").lower() == "true"
        
        if debug_mode:
            print(f"\nQuerying RAG for {len(unknowns)} unknowns...")
        
        rag_evidence = _query_rag_for_unknowns(indexer, unknowns, context)
        
        if debug_mode:
            total_chunks = 0
            for question, chunks in rag_evidence.items():
                print(f"  Q: {question}")
                print(f"    Found {len(chunks)} chunks")
                if chunks:
                    for i, chunk in enumerate(chunks[:2], 1):
                        print(f"      [{i}] {chunk.file_path} ({chunk.chunk_type})")
                        if chunk.symbol:
                            print(f"          Symbol: {chunk.symbol}")
                        print(f"          Preview: {chunk.content[:100]}...")
                else:
                    print(f"      No evidence found for this question")
                total_chunks += len(chunks)
            print(f"  Total evidence chunks retrieved: {total_chunks}\n")
        
        evidence_summary = _format_rag_evidence(
            [chunk for chunks in rag_evidence.values() for chunk in chunks]
        )
    
    unknowns_section = ""
    if unknowns:
        unknowns_section = f"""
**Questions to Answer (use RAG evidence above):**
{chr(10).join(f"- {q}" for q in unknowns)}

IMPORTANT: Use the code evidence provided above to answer each question. Only mark a question as "unknown" in your final plan if the evidence was insufficient to answer it. If you found evidence, use it to inform your plan and do NOT include that question in the unknowns list."""
    
    user_prompt = f"""User Intent: {user_intent}

**Project Context (Authoritative):**
{context_str}

**Code Evidence (from RAG):**
{evidence_summary}
{unknowns_section}

Please create a plan based on the user intent, using the ProjectContext as authoritative truth and the code evidence to answer the questions above. Only include questions in the "unknowns" field if the evidence was truly insufficient to answer them."""

    response = client.chat.completions.create(
        model="gpt-4o",
        messages=[
            {"role": "system", "content": PLANNER_SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt}
        ],
        temperature=0.1,
        response_format={"type": "json_object"}
    )

    raw_json = response.choices[0].message.content
    parsed = json.loads(raw_json)
    evidence_files = list(set(
        chunk.file_path 
        for chunks in rag_evidence.values() 
        for chunk in chunks
    ))
    if "evidence_used" not in parsed or not parsed["evidence_used"]:
        parsed["evidence_used"] = evidence_files
    
    qna = {}
    
    if "QnA" in parsed and isinstance(parsed["QnA"], dict):
        qna = parsed["QnA"]
    else:
        questions_answered = parsed.get("questions_answered", {})
        unknowns_list = parsed.get("unknowns", [])
        
        for question, answer in questions_answered.items():
            qna[question] = answer
        
        for question in unknowns_list:
            if question not in qna:
                qna[question] = None
        
        for question in unknowns:
            if question not in qna:
                qna[question] = None
    
    parsed["QnA"] = qna
    
    parsed.pop("questions_answered", None)
    parsed.pop("unknowns", None)
    
    import os
    debug_mode = os.getenv("PLANNER_DEBUG", "false").lower() == "true"
    
    if debug_mode:
        answered_count = sum(1 for answer in qna.values() if answer)
        unanswered_count = len(qna) - answered_count
        
        print("\n" + "=" * 80)
        print("QUESTIONS STATUS SUMMARY")
        print("=" * 80)
        print(f"\nTotal questions asked: {len(qna)}")
        print(f"Answered: {answered_count}")
        print(f"Unanswered: {unanswered_count}")
    
    return Plan(**parsed)

