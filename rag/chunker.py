from pathlib import Path
from typing import List, Optional
from pydantic import BaseModel
import ast


class Chunk(BaseModel):
    content: str
    component_name: str
    file_path: str
    symbol: Optional[str] = None
    language: str
    chunk_type: str  # function, class, config, module, docstring


def _is_safe_file(file_path: Path) -> bool:
    """Filter out unsafe or irrelevant files."""
    skip_patterns = {
        '.git', '__pycache__', '.venv', 'venv', 'env', 'node_modules',
        'dist', 'build', '.pytest_cache', '.mypy_cache', '.terraform',
        'terraform', 'infrastructure', 'infra', '.github'
    }
    
    # Skip if any part of path matches skip patterns
    if any(pattern in str(file_path) for pattern in skip_patterns):
        return False
    
    # Skip binary/compiled files
    skip_extensions = {'.pyc', '.pyo', '.pyd', '.so', '.dll', '.exe', '.bin'}
    if file_path.suffix.lower() in skip_extensions:
        return False
    
    # Skip large files (likely not source code)
    try:
        if file_path.stat().st_size > 1_000_000:  # 1MB
            return False
    except:
        return False
    
    return True


def _chunk_python_file(file_path: Path, component_name: str) -> List[Chunk]:
    """Chunk a Python file into semantic units."""
    chunks = []
    
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()
    except:
        return chunks
    
    try:
        tree = ast.parse(content, filename=str(file_path))
    except:
        # If AST parsing fails, treat as single module chunk
        chunks.append(Chunk(
            content=content[:5000],  # Limit size
            component_name=component_name,
            file_path=str(file_path),
            language="python",
            chunk_type="module"
        ))
        return chunks
    
    # Extract module-level docstring
    if ast.get_docstring(tree):
        chunks.append(Chunk(
            content=ast.get_docstring(tree),
            component_name=component_name,
            file_path=str(file_path),
            language="python",
            chunk_type="docstring"
        ))
    
    # Extract classes
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            class_start = node.lineno - 1
            class_end = max((n.lineno for n in ast.walk(node) if hasattr(n, 'lineno')), default=class_start)
            class_content = '\n'.join(content.split('\n')[class_start:class_end + 1])
            
            chunks.append(Chunk(
                content=class_content[:5000],
                component_name=component_name,
                file_path=str(file_path),
                symbol=node.name,
                language="python",
                chunk_type="class"
            ))
    
    # Extract functions
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef):
            func_start = node.lineno - 1
            func_end = max((n.lineno for n in ast.walk(node) if hasattr(n, 'lineno')), default=func_start)
            func_content = '\n'.join(content.split('\n')[func_start:func_end + 1])
            
            chunks.append(Chunk(
                content=func_content[:5000],
                component_name=component_name,
                file_path=str(file_path),
                symbol=node.name,
                language="python",
                chunk_type="function"
            ))
    
    # If no semantic units found, create module chunk
    if not chunks:
        chunks.append(Chunk(
            content=content[:5000],
            component_name=component_name,
            file_path=str(file_path),
            language="python",
            chunk_type="module"
        ))
    
    return chunks


def _chunk_config_file(file_path: Path, component_name: str) -> List[Chunk]:
    """Chunk configuration files."""
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()
    except:
        return []
    
    # For config files, treat as single chunk
    return [Chunk(
        content=content[:5000],
        component_name=component_name,
        file_path=str(file_path),
        language=file_path.suffix[1:] if file_path.suffix else "config",
        chunk_type="config"
    )]


def chunk_file(file_path: Path, component_name: str) -> List[Chunk]:
    """
    Chunk a file into semantic units with metadata.
    
    Args:
        file_path: Path to the file
        component_name: Name of the component this file belongs to
        
    Returns:
        List of Chunk objects with metadata
    """
    if not _is_safe_file(file_path):
        return []
    
    if file_path.suffix == '.py':
        return _chunk_python_file(file_path, component_name)
    elif file_path.suffix in ['.txt', '.yml', '.yaml', '.json', '.toml', '.ini', '.cfg']:
        return _chunk_config_file(file_path, component_name)
    else:
        # For other text files, treat as single chunk
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
            return [Chunk(
                content=content[:5000],
                component_name=component_name,
                file_path=str(file_path),
                language=file_path.suffix[1:] if file_path.suffix else "text",
                chunk_type="module"
            )]
        except:
            return []


def chunk_component_files(component_dir: Path, component_name: str) -> List[Chunk]:
    """
    Chunk all relevant files for a component.
    
    Args:
        component_dir: Directory containing the component
        component_name: Name of the component
        
    Returns:
        List of all chunks from the component
    """
    all_chunks = []
    
    # Find all Python files
    for py_file in component_dir.rglob('*.py'):
        if _is_safe_file(py_file):
            all_chunks.extend(chunk_file(py_file, component_name))
    
    # Find config files
    config_extensions = ['.txt', '.yml', '.yaml', '.json', '.toml', '.ini', '.cfg']
    for ext in config_extensions:
        for config_file in component_dir.rglob(f'*{ext}'):
            if _is_safe_file(config_file):
                all_chunks.extend(chunk_file(config_file, component_name))
    
    return all_chunks

