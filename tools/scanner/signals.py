from pydantic import BaseModel
from typing import List, Dict, Optional

class ScanSignals(BaseModel):
    repo_dir: str
    dockerfiles: List[str]
    language_hints: List[str]
    framework_hints: List[str]
    project_context: Optional[Dict] = None
    user_intent: Optional[str] = None
    plan: Optional[Dict] = None
    execution_result: Optional[Dict] = None
    
    