from pydantic import BaseModel, Field
from typing import Dict, List, Optional, Literal


class Microservice(BaseModel):
    type: Literal["microservice"]
    language: str
    framework: Optional[str] = None
    dockerized: bool = True
    depends_on: List[str] = Field(default_factory=list)


class Database(BaseModel):
    type: Literal["database"]
    engine: Literal["postgres", "mysql", "dynamodb", "redis"]
    managed: bool = True
    data_classification: Literal["public", "internal", "sensitive"]


Component = Microservice | Database


class Infrastructure(BaseModel):
    iac: Literal["terraform"] = "terraform"
    state_backend: Optional[Literal["s3"]] = "s3"
    networking: Optional[Literal["shared-vpc", "dedicated-vpc"]] = "shared-vpc"


class Policies(BaseModel):
    no_public_datastores: bool = True
    approval_required_for_prod: bool = True
    restrict_admin_iam: bool = True


class ProjectContext(BaseModel):
    project_name: str
    environments: List[Literal["dev", "staging", "prod"]]
    components: Dict[str, Component]
    infrastructure: Infrastructure
    policies: Policies

