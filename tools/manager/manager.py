from pathlib import Path
from typing import Dict, Optional
from .models import ProjectContext, Microservice, Infrastructure, Policies
from tools.scanner.signals import ScanSignals


def _is_microservice_dir(dir_path: Path) -> bool:
    """Check if a directory is a microservice."""
    skip_dirs = {'node_modules', '.git', '__pycache__', '.venv', 'venv', 'env', 
                 'dist', 'build', '.idea', '.vscode', 'terraform', '.terraform',
                 'infrastructure', 'infra', 'docs', 'tests', 'test', '.github'}
    
    if dir_path.name.lower() in skip_dirs:
        return False
    
    files = [f.name.lower() for f in dir_path.iterdir() if f.is_file()]
    
    # Check for Python indicators
    if any(f in files for f in ['requirements.txt', 'setup.py', 'pyproject.toml', 'pipfile']):
        return True
    if any(f.endswith('.py') for f in files):
        return True
    
    # Check for entry points
    entry_points = ['main.py', 'app.py', 'server.py']
    if any(ep in files for ep in entry_points):
        return True
    
    return False


def _detect_framework_for_dir(dir_path: Path) -> Optional[str]:
    """Detect framework for a specific directory."""
    files = [f.name.lower() for f in dir_path.iterdir() if f.is_file()]
    
    if 'requirements.txt' in files:
        try:
            with open(dir_path / 'requirements.txt', 'r', encoding='utf-8') as f:
                content = f.read().lower()
                if 'fastapi' in content or 'uvicorn' in content:
                    return 'fastapi'
                if 'flask' in content:
                    return 'flask'
                if 'django' in content:
                    return 'django'
        except:
            pass
    
    if 'pyproject.toml' in files:
        try:
            with open(dir_path / 'pyproject.toml', 'r', encoding='utf-8') as f:
                content = f.read().lower()
                if 'fastapi' in content:
                    return 'fastapi'
                if 'flask' in content:
                    return 'flask'
                if 'django' in content:
                    return 'django'
        except:
            pass
    
    if 'manage.py' in files:
        return 'django'
    
    # Check Python files
    py_files = [f for f in dir_path.iterdir() if f.is_file() and f.name.endswith('.py')]
    for py_file in py_files:
        try:
            with open(py_file, 'r', encoding='utf-8') as f:
                content = f.read()
                if 'from flask import' in content or 'import flask' in content or 'Flask(' in content:
                    return 'flask'
                if 'from fastapi import' in content or 'FastAPI' in content or 'from fastapi' in content:
                    return 'fastapi'
                if 'from django' in content or 'import django' in content:
                    return 'django'
        except:
            pass
    
    return None


def _is_dockerized_dir(dir_path: Path) -> bool:
    """Check if directory has Dockerfile."""
    files = [f.name for f in dir_path.iterdir() if f.is_file()]
    return 'Dockerfile' in files or 'docker-compose.yml' in files or 'docker-compose.yaml' in files


def build_context(signals: ScanSignals, project_name: Optional[str] = None) -> ProjectContext:
    """
    Builds a ProjectContext from scan signals.
    
    Args:
        signals: ScanSignals from repository scan
        project_name: Optional project name, defaults to repo directory name
        
    Returns:
        ProjectContext with normalized components
    """
    if project_name is None:
        repo_path = Path(signals.repo_dir)
        project_name = repo_path.name
    
    components: Dict[str, Microservice] = {}
    repo_path = Path(signals.repo_dir)
    
    # Check if the repo root itself is a microservice
    if _is_microservice_dir(repo_path):
        framework = _detect_framework_for_dir(repo_path) or (signals.framework_hints[0] if signals.framework_hints else None)
        dockerized = _is_dockerized_dir(repo_path)
        
        components[project_name] = Microservice(
            type="microservice",
            language="python",
            framework=framework,
            dockerized=dockerized,
            depends_on=[]
        )
    
    # Check subdirectories for microservices
    for item in repo_path.iterdir():
        if item.is_dir() and _is_microservice_dir(item):
            framework = _detect_framework_for_dir(item) or (signals.framework_hints[0] if signals.framework_hints else None)
            dockerized = _is_dockerized_dir(item)
            
            components[item.name] = Microservice(
                type="microservice",
                language="python",
                framework=framework,
                dockerized=dockerized,
                depends_on=[]
            )
    
    default_infrastructure = Infrastructure()
    default_policies = Policies()
    
    return ProjectContext(
        project_name=project_name,
        environments=["dev"],
        components=components,
        infrastructure=default_infrastructure,
        policies=default_policies
    )

