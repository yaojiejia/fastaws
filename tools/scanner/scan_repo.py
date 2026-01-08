from pathlib import Path
from typing import List, Optional
from .signals import ScanSignals


def _find_dockerfiles(repo_path: Path) -> List[str]:
    dockerfiles = []
    skip_dirs = {'.git', '__pycache__', '.venv', 'venv', 'env', 'node_modules', 
                 'dist', 'build', '.idea', '.vscode', '.pytest_cache', '.mypy_cache'}
    
    for item in repo_path.rglob('*'):
        if item.is_file() and item.name.lower() in ['dockerfile', 'docker-compose.yml', 'docker-compose.yaml']:
            if not any(skip_dir in item.parts for skip_dir in skip_dirs):
                dockerfiles.append(str(item.relative_to(repo_path)))
    
    return dockerfiles


def _detect_language_hints(repo_path: Path) -> List[str]:
    languages = set()
    skip_dirs = {'.git', '__pycache__', '.venv', 'venv', 'env', 'node_modules', 
                 'dist', 'build', '.idea', '.vscode', '.pytest_cache', '.mypy_cache'}
    
    for item in repo_path.rglob('*'):
        if item.is_file():
            if any(skip_dir in item.parts for skip_dir in skip_dirs):
                continue
            
            name_lower = item.name.lower()
            
            if name_lower in ['requirements.txt', 'setup.py', 'pyproject.toml', 'pipfile']:
                languages.add('python')
            if name_lower.endswith('.py'):
                languages.add('python')
    
    return sorted(list(languages))


def _detect_framework_hints(repo_path: Path) -> List[str]:
    frameworks = set()
    skip_dirs = {'.git', '__pycache__', '.venv', 'venv', 'env', 'node_modules', 
                 'dist', 'build', '.idea', '.vscode', '.pytest_cache', '.mypy_cache'}
    
    for item in repo_path.rglob('*'):
        if item.is_file():
            if any(skip_dir in item.parts for skip_dir in skip_dirs):
                continue
            
            name_lower = item.name.lower()
            
            # Check requirements.txt for Python frameworks
            if name_lower == 'requirements.txt':
                try:
                    with open(item, 'r', encoding='utf-8') as f:
                        content = f.read().lower()
                        if 'flask' in content:
                            frameworks.add('flask')
                        if 'fastapi' in content or 'uvicorn' in content:
                            frameworks.add('fastapi')
                        if 'django' in content:
                            frameworks.add('django')
                except:
                    pass
            
            # Check pyproject.toml
            if name_lower == 'pyproject.toml':
                try:
                    with open(item, 'r', encoding='utf-8') as f:
                        content = f.read().lower()
                        if 'fastapi' in content:
                            frameworks.add('fastapi')
                        if 'flask' in content:
                            frameworks.add('flask')
                        if 'django' in content:
                            frameworks.add('django')
                except:
                    pass
            
            # Check for Django manage.py
            if name_lower == 'manage.py':
                frameworks.add('django')
            
            # Check Python files for framework imports
            if name_lower.endswith('.py'):
                try:
                    with open(item, 'r', encoding='utf-8') as f:
                        content = f.read()
                        if 'from flask import' in content or 'import flask' in content or 'Flask(' in content:
                            frameworks.add('flask')
                        if 'from fastapi import' in content or 'FastAPI' in content or 'from fastapi' in content:
                            frameworks.add('fastapi')
                        if 'from django' in content or 'import django' in content:
                            frameworks.add('django')
                except:
                    pass
    
    return sorted(list(frameworks))


def scan_repo(repo_path: str) -> ScanSignals:
    path = Path(repo_path)
    
    if not path.exists():
        raise ValueError(f"Path does not exist: {repo_path}")
    
    if not path.is_dir():
        raise ValueError(f"Path is not a directory: {repo_path}")
    
    dockerfiles = _find_dockerfiles(path)
    language_hints = _detect_language_hints(path)
    framework_hints = _detect_framework_hints(path)
    
    return ScanSignals(
        repo_dir=str(path.absolute()),
        dockerfiles=dockerfiles,
        language_hints=language_hints,
        framework_hints=framework_hints
    )

