import os
import re
from pathlib import Path
from typing import Dict, Optional, List

from dotenv import load_dotenv
from openai import OpenAI

from tools.planner.model import Plan
from tools.manager.models import ProjectContext

load_dotenv()
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))


class StepExecutionResult:
    def __init__(
        self,
        index: int,
        description: str,
        status: str,
        detail: Optional[str] = None,
        artifacts: Optional[List[str]] = None,
    ) -> None:
        self.index = index
        self.description = description
        self.status = status
        self.detail = detail
        self.artifacts = artifacts or []

    def to_dict(self) -> Dict:
        return {
            "index": self.index,
            "description": self.description,
            "status": self.status,
            "detail": self.detail,
            "artifacts": self.artifacts,
        }


def _extract_qna_value(qna: Dict[str, Optional[str]], keywords: List[str]) -> Optional[str]:
    """Extract a value from QnA by matching keywords in questions."""
    for question, answer in qna.items():
        if not answer:
            continue
        q_lower = question.lower()
        if any(keyword.lower() in q_lower for keyword in keywords):
            return answer
    return None


def _extract_port(qna: Dict[str, Optional[str]]) -> Optional[int]:
    """Extract port number from QnA."""
    port_str = _extract_qna_value(qna, ["port", "listen", "bind"])
    if port_str:
        numbers = re.findall(r'\d+', port_str)
        if numbers:
            return int(numbers[0])
    return None


def _extract_entrypoint(qna: Dict[str, Optional[str]]) -> Optional[str]:
    """Extract entrypoint/main file from QnA."""
    return _extract_qna_value(qna, ["entrypoint", "main", "start", "entry"])


def _extract_component_name(step: str, context: ProjectContext) -> Optional[str]:
    """Extract component name from step description."""
    step_lower = step.lower()
    for comp_name in context.components.keys():
        if comp_name.lower() in step_lower:
            return comp_name
    if context.components:
        return list(context.components.keys())[0]
    return None


def _classify_step(step: str) -> str:
    """Classify step into action type."""
    step_lower = step.lower()
    
    if any(word in step_lower for word in ["terraform", "iac", "infrastructure", "provision", "ec2", "vpc", "s3", "rds", "lambda"]):
        return "terraform"
    elif any(word in step_lower for word in ["docker", "container", "dockerfile"]):
        return "docker"
    elif any(word in step_lower for word in ["deploy", "deployment", "ci/cd", "pipeline"]):
        return "deploy"
    elif any(word in step_lower for word in ["verify", "test", "validate", "check"]):
        return "verify"
    else:
        return "unknown"


def _format_qna_for_prompt(qna: Dict[str, Optional[str]]) -> str:
    lines: List[str] = []
    for q, a in qna.items():
        if not q:
            continue
        answer = a if a else "unknown"
        lines.append(f"- {q}: {answer}")
    return "\n".join(lines) if lines else "None"


def _llm_generate_file(prompt: str) -> str:
    response = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[
            {"role": "system", "content": "You generate infrastructure-as-code files exactly as requested. Return only the file content, no explanations."},
            {"role": "user", "content": prompt},
        ],
        temperature=0.2,
        max_tokens=2000,
    )
    return response.choices[0].message.content.strip()


def _build_terraform_prompt(
    plan: Plan,
    context: ProjectContext,
    component_name: Optional[str],
    port: int,
) -> str:
    return f"""
Project: {context.project_name}
Environment: {plan.environment}
Component: {component_name or "app"}
AWS services: {", ".join(plan.aws_services)}
Port: {port}

QnA (evidence):
{_format_qna_for_prompt(plan.QnA)}

Generate a single Terraform file named main.tf that meets ALL of the following requirements.

GENERAL
- Output ONLY valid Terraform code.
- Do NOT include comments, explanations, or markdown.
- Assume the default VPC (do NOT create VPCs, subnets, route tables, internet gateways, or NAT gateways).
- Do NOT include SSH access, key pairs, user_data, IAM roles, instance profiles, or load balancers.
- Do NOT include remote backends, variables, locals, or outputs.
- Do NOT include any AWS resources other than those explicitly listed below.

PROVIDER
- Include a terraform block with required_providers for aws:
  source = "hashicorp/aws"
  version = "~> 5.0"
- Configure provider "aws" with region = "us-east-1".

AMI
- Use a data source to select the most recent Ubuntu 22.04 LTS AMI.
- Use Canonical owner ID 099720109477.

AMI FILTER (STRICT)
- The aws_ami data source MUST include a filter with:
  name = "name"
  values = ["ubuntu/images/hvm-ssd/ubuntu-jammy-22.04-amd64-server-*"]
- Do NOT shorten, rename, or alter this path.
- Do NOT use any other AMI name patterns.
- If this exact filter cannot be used, STOP and output Terraform code that clearly fails validation.

SECURITY GROUP
- Create exactly one security group named aws_security_group.app_sg.
- Allow inbound TCP traffic on port {port} from 0.0.0.0/0 only.
- Do NOT open any other inbound ports.
- Do NOT reference any other security groups.
- Apply the following tags:
  - Environment = "{plan.environment}"
  - Project = "{context.project_name}"
  - Component = "{component_name or "app"}"
  - ManagedBy = "fastaws"

EC2 INSTANCE
- Create exactly one EC2 instance named aws_instance.app_server.
- Use instance_type = "t3.micro" unless Environment is "prod", then use "t3.medium".
- Attach the security group using vpc_security_group_ids (NOT security_groups).
- Do NOT associate a public IP explicitly.
- Apply the same tags as the security group.

Do NOT include any other AWS resources or Terraform blocks.

""".strip()


def _generate_terraform_main(plan: Plan, context: ProjectContext, output_dir: Path, component_name: Optional[str]) -> Path:
    """Generate main.tf file for Terraform using LLM."""
    env = plan.environment
    terraform_dir = output_dir / "terraform" / env
    terraform_dir.mkdir(parents=True, exist_ok=True)

    port = _extract_port(plan.QnA) or 8000
    prompt = _build_terraform_prompt(plan, context, component_name, port)
    main_tf = _llm_generate_file(prompt)

    output_file = terraform_dir / "main.tf"
    return output_file, main_tf


def _generate_terraform_outputs(output_dir: Path, env: str) -> tuple[Path, str]:
    """Generate outputs.tf file."""
    terraform_dir = output_dir / "terraform" / env
    terraform_dir.mkdir(parents=True, exist_ok=True)
    
    outputs_tf = '''output "instance_id" {
  description = "ID of the EC2 instance"
  value       = aws_instance.app_server.id
}

output "instance_public_ip" {
  description = "Public IP address of the EC2 instance"
  value       = aws_instance.app_server.public_ip
}
'''
    
    output_file = terraform_dir / "outputs.tf"
    return output_file, outputs_tf


def _generate_dockerfile(plan: Plan, context: ProjectContext, component_name: Optional[str], output_dir: Path) -> Optional[tuple[Path, str]]:
    """Generate or update Dockerfile."""
    if not component_name:
        return None
    
    component = context.components.get(component_name)
    if not component or component.type != "microservice":
        return None
    
    entrypoint = _extract_entrypoint(plan.QnA) or "main.py"
    port = _extract_port(plan.QnA) or 8000
    
    dockerfile_content = f'''FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE {port}

CMD ["python", "{entrypoint}"]
'''
    
    dockerfile_path = output_dir / "docker" / component_name / "Dockerfile"
    dockerfile_path.parent.mkdir(parents=True, exist_ok=True)
    
    return dockerfile_path, dockerfile_content


def _execute_terraform_step(step: str, plan: Plan, context: ProjectContext, output_dir: Path, dry_run: bool) -> StepExecutionResult:
    """Execute a Terraform-related step."""
    component_name = _extract_component_name(step, context)
    artifacts = []
    
    try:
        main_file, main_content = _generate_terraform_main(plan, context, output_dir, component_name)
        outputs_file, outputs_content = _generate_terraform_outputs(output_dir, plan.environment)
        
        if not dry_run:
            main_file.write_text(main_content)
            outputs_file.write_text(outputs_content)
            artifacts.extend([str(main_file), str(outputs_file)])
            status = "completed"
            detail = f"Created Terraform files in {output_dir / 'terraform' / plan.environment}"
        else:
            status = "simulated"
            detail = f"Would create Terraform files: {main_file}, {outputs_file}"
            artifacts.extend([f"[DRY-RUN] {main_file}", f"[DRY-RUN] {outputs_file}"])
        
        return StepExecutionResult(
            index=0,
            description=step,
            status=status,
            detail=detail,
            artifacts=artifacts
        )
    except Exception as e:
        return StepExecutionResult(
            index=0,
            description=step,
            status="failed",
            detail=f"Error: {str(e)}",
            artifacts=artifacts
        )


def _execute_docker_step(step: str, plan: Plan, context: ProjectContext, output_dir: Path, dry_run: bool) -> StepExecutionResult:
    """Execute a Docker-related step."""
    component_name = _extract_component_name(step, context)
    artifacts = []
    
    try:
        result = _generate_dockerfile(plan, context, component_name, output_dir)
        if not result:
            return StepExecutionResult(
                index=0,
                description=step,
                status="skipped",
                detail="No microservice component found for Dockerfile generation"
            )
        
        dockerfile_path, dockerfile_content = result
        
        if not dry_run:
            dockerfile_path.write_text(dockerfile_content)
            artifacts.append(str(dockerfile_path))
            status = "completed"
            detail = f"Created Dockerfile at {dockerfile_path}"
        else:
            status = "simulated"
            detail = f"Would create Dockerfile: {dockerfile_path}"
            artifacts.append(f"[DRY-RUN] {dockerfile_path}")
        
        return StepExecutionResult(
            index=0,
            description=step,
            status=status,
            detail=detail,
            artifacts=artifacts
        )
    except Exception as e:
        return StepExecutionResult(
            index=0,
            description=step,
            status="failed",
            detail=f"Error: {str(e)}",
            artifacts=artifacts
        )


def _execute_verify_step(step: str, plan: Plan, context: ProjectContext, output_dir: Path, dry_run: bool) -> StepExecutionResult:
    """Execute a verification/validation step."""
    terraform_dir = output_dir / "terraform" / plan.environment
    
    if not dry_run and terraform_dir.exists():
        status = "completed"
        detail = "Verification step completed (Terraform files exist)"
    else:
        status = "simulated"
        detail = "Verification step simulated"
    
    return StepExecutionResult(
        index=0,
        description=step,
        status=status,
        detail=detail
    )


def _execute_unknown_step(step: str, plan: Plan, context: ProjectContext, output_dir: Path, dry_run: bool) -> StepExecutionResult:
    """Handle unknown step types."""
    status = "skipped" if dry_run else "not_implemented"
    detail = f"Step type not recognized or not yet implemented: {step}"
    
    return StepExecutionResult(
        index=0,
        description=step,
        status=status,
        detail=detail
    )


def execute_plan(
    plan: Plan,
    context: ProjectContext,
    output_dir: Optional[Path] = None,
    dry_run: bool = True
) -> Dict:
    """
    Execute a generated plan step by step.
    
    The executor is deterministic and procedural - it maps plan steps to
    concrete actions (file creation, commands) without reasoning or LLM calls.
    
    Args:
        plan: The approved Plan to execute
        context: ProjectContext for component information
        output_dir: Directory to write generated files (defaults to ./generated)
        dry_run: If True, only simulate actions without creating files
        
    Returns:
        Dict with execution results and summary
    """
    if output_dir is None:
        output_dir = Path("./generated")
    
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    
    if plan.requires_approval and not dry_run:
        return {
            "error": "Plan requires approval but dry_run is False",
            "intent_summary": plan.intent_summary,
            "environment": plan.environment,
            "steps": [],
            "dry_run": dry_run,
        }
    
    results: List[StepExecutionResult] = []
    
    print("=" * 80)
    print("EXECUTING PLAN")
    print("=" * 80)
    print(f"Intent: {plan.intent_summary}")
    print(f"Environment: {plan.environment}")
    print(f"Output Directory: {output_dir}")
    print(f"Mode: {'DRY-RUN' if dry_run else 'REAL EXECUTION'}")
    print(f"Total steps: {len(plan.steps)}")
    print()
    
    for idx, step in enumerate(plan.steps, start=1):
        print(f"Step {idx}: {step}")
        
        related_qna = _find_relevant_qna(step, plan.QnA)
        if related_qna:
            print("  Related QnA:")
            for line in related_qna:
                print(f"    {line}")
        
        step_type = _classify_step(step)
        print(f"  Classified as: {step_type}")
        
        if step_type == "terraform":
            result = _execute_terraform_step(step, plan, context, output_dir, dry_run)
        elif step_type == "docker":
            result = _execute_docker_step(step, plan, context, output_dir, dry_run)
        elif step_type == "verify":
            result = _execute_verify_step(step, plan, context, output_dir, dry_run)
        else:
            result = _execute_unknown_step(step, plan, context, output_dir, dry_run)
        
        result.index = idx
        results.append(result)
        
        print(f"  Status: {result.status}")
        if result.detail:
            print(f"  Detail: {result.detail}")
        if result.artifacts:
            print(f"  Artifacts:")
            for artifact in result.artifacts:
                print(f"    - {artifact}")
        
        if result.status == "failed":
            print(f"\n  ERROR: Execution halted at step {idx}")
            break
        
        print()
    
    print("=" * 80)
    print("EXECUTION SUMMARY")
    print("=" * 80)
    print(f"Steps executed: {len(results)}")
    
    status_counts = {}
    for r in results:
        status_counts[r.status] = status_counts.get(r.status, 0) + 1
    
    for status, count in status_counts.items():
        print(f"  {status}: {count}")
    
    total_artifacts = sum(len(r.artifacts) for r in results)
    if total_artifacts > 0:
        print(f"\nTotal artifacts created: {total_artifacts}")
    
    failed = [r for r in results if r.status == "failed"]
    if failed:
        print(f"\nWARNING: {len(failed)} step(s) failed")
    
    print()
    
    return {
        "intent_summary": plan.intent_summary,
        "environment": plan.environment,
        "output_dir": str(output_dir),
        "steps": [r.to_dict() for r in results],
        "dry_run": dry_run,
        "summary": {
            "total": len(results),
            "by_status": status_counts,
            "artifacts_created": total_artifacts,
        }
    }


def _find_relevant_qna(step: str, qna: Dict[str, Optional[str]]) -> List[str]:
    """Find relevant QnA entries for a step."""
    matches: List[str] = []
    lower_step = step.lower()
    
    for question, answer in qna.items():
        if not question:
            continue
        
        q_lower = question.lower()
        if any(token in lower_step for token in q_lower.split()):
            if answer:
                matches.append(f"Q: {question} | A: {answer}")
            else:
                matches.append(f"Q: {question} | A: unknown (insufficient evidence)")
    
    return matches
