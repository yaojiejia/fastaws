from pydantic import BaseModel
from typing import List, Optional, Dict


class Plan(BaseModel):
    intent_summary: str
    environment: str
    architecture: List[str]
    aws_services: List[str]
    steps: List[str]
    risks: List[str]
    assumptions: List[str]
    requires_approval: bool
    evidence_used: List[str] = []
    QnA: Dict[str, Optional[str]] = {}  # Questions and Answers: question -> answer (None if unknown/unanswered)

