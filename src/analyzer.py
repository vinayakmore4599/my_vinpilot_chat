"""
Dependency analyzer and context optimizer.
Analyzes import relationships and ranks code snippets by relevance.
"""

import ast
from pathlib import Path
from typing import Set, List, Dict, Tuple, Optional
from extractor import CodeSnippet, ASTSnippetExtractor
from logging_config import get_logger

logger = get_logger('analyzer')


class DependencyGraph:
    """Build and manage code dependency graph."""
    
    def __init__(self, workspace_root: Path):
        """
        Initialize dependency graph.
        
        Args:
            workspace_root: Root directory of the workspace
        """
        self.workspace_root = workspace_root
        self.graph: Dict[str, Set[str]] = {}  # file -> set of imported files
        logger.info(f"Initialized dependency graph for {workspace_root}")
    
    def extract_imports(self, file_path: str) -> List[str]:
        """
        Extract import statements and resolve to file paths.
        
        Args:
            file_path: Path to Python file
            
        Returns:
            List of resolved Python file paths that are imported
        """
        try:
            source_code = Path(file_path).read_text(encoding='utf-8')
            tree = ast.parse(source_code, filename=file_path)
        except Exception as e:
            logger.error(f"Failed to parse {file_path}: {e}")
            return []
        
        imported_files = []
        file_dir = Path(file_path).parent
        
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    resolved = self._resolve_import(alias.name, file_dir)
                    if resolved:
                        imported_files.append(resolved)
            
            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    resolved = self._resolve_import(node.module, file_dir, node.level)
                    if resolved:
                        imported_files.append(resolved)
        
        logger.debug(f"Found {len(imported_files)} imports in {file_path}")
        return imported_files
    
    def _resolve_import(
        self, 
        module_name: str, 
        current_dir: Path,
        level: int = 0
    ) -> Optional[str]:
        """
        Resolve import to absolute file path.
        
        Args:
            module_name: Name of module (e.g., 'mypackage.mymodule')
            current_dir: Directory of the importing file
            level: Relative import level (0 for absolute)
            
        Returns:
            Absolute path to Python file if found in workspace
        """
        # Handle relative imports
        if level > 0:
            # Go up 'level' directories
            base_dir = current_dir
            for _ in range(level):
                base_dir = base_dir.parent
        else:
            # Absolute import - start from workspace root
            base_dir = self.workspace_root
        
        # Convert module name to path
        module_parts = module_name.split('.')
        potential_path = base_dir / '/'.join(module_parts)
        
        # Try as package (__init__.py)
        package_init = potential_path / '__init__.py'
        if package_init.exists():
            return str(package_init.resolve())
        
        # Try as module (.py file)
        module_file = potential_path.with_suffix('.py')
        if module_file.exists():
            return str(module_file.resolve())
        
        # Check if it's in the parent directory
        parent_module = base_dir / f"{module_parts[0]}.py"
        if parent_module.exists():
            return str(parent_module.resolve())
        
        logger.debug(f"Could not resolve import: {module_name}")
        return None
    
    def build_graph(self, file_path: str) -> None:
        """
        Build dependency graph starting from a file.
        
        Args:
            file_path: Path to file to analyze
        """
        normalized_path = str(Path(file_path).resolve())
        
        if normalized_path in self.graph:
            return  # Already processed
        
        imported_files = self.extract_imports(normalized_path)
        self.graph[normalized_path] = set(imported_files)
        
        logger.debug(f"Added {normalized_path} to dependency graph")
    
    def get_related_files(self, file_path: str, depth: int = 1) -> List[str]:
        """
        Get files related to the given file via imports.
        
        Args:
            file_path: Path to file
            depth: How many levels of imports to follow (1 = direct imports only)
            
        Returns:
            List of related file paths
        """
        normalized_path = str(Path(file_path).resolve())
        
        # Build graph if not already done
        if normalized_path not in self.graph:
            self.build_graph(normalized_path)
        
        related = set()
        visited = set()
        queue = [(normalized_path, 0)]
        
        while queue:
            current, level = queue.pop(0)
            
            if current in visited or level > depth:
                continue
            
            visited.add(current)
            
            # Add imports of current file
            if current in self.graph:
                for imported in self.graph[current]:
                    if imported != normalized_path:  # Don't include self
                        related.add(imported)
                        if level < depth:
                            queue.append((imported, level + 1))
        
        result = list(related)
        logger.info(f"Found {len(result)} related files for {file_path} (depth={depth})")
        return result


class ContextOptimizer:
    """Optimize code context by ranking snippet relevance."""
    
    def __init__(self, workspace_root: Path):
        """
        Initialize context optimizer.
        
        Args:
            workspace_root: Root directory of the workspace
        """
        self.workspace_root = workspace_root
        self.call_graph: Dict[str, Set[str]] = {}  # function -> set of called functions
        logger.info(f"Initialized context optimizer")
    
    def build_call_graph(self, file_path: str, source_code: str) -> None:
        """
        Build call graph for a file to track function dependencies.
        
        Args:
            file_path: Path to file
            source_code: Source code of the file
        """
        try:
            tree = ast.parse(source_code, filename=file_path)
        except SyntaxError as e:
            logger.error(f"Syntax error in {file_path}: {e}")
            return
        
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                func_name = f"{file_path}::{node.name}"
                called_funcs = self._extract_function_calls(node)
                
                if func_name not in self.call_graph:
                    self.call_graph[func_name] = set()
                self.call_graph[func_name].update(called_funcs)
        
        logger.debug(f"Built call graph for {file_path}")
    
    def _extract_function_calls(self, node: ast.AST) -> Set[str]:
        """Extract all function calls within a node."""
        calls = set()
        
        for child in ast.walk(node):
            if isinstance(child, ast.Call):
                if isinstance(child.func, ast.Name):
                    calls.add(child.func.id)
                elif isinstance(child.func, ast.Attribute):
                    # For Class.method() or obj.method()
                    if isinstance(child.func.value, ast.Name):
                        calls.add(f"{child.func.value.id}.{child.func.attr}")
                    else:
                        calls.add(child.func.attr)
        
        return calls
    
    def rank_snippets(
        self,
        current_file: str,
        cursor_line: int,
        all_snippets: List[CodeSnippet]
    ) -> List[Tuple[CodeSnippet, float]]:
        """
        Rank snippets by relevance score.
        
        Args:
            current_file: Path to current file being edited
            cursor_line: Current cursor line number
            all_snippets: All available snippets
            
        Returns:
            List of (snippet, score) tuples, sorted by score descending
        """
        # Find current function/class being edited
        current_context = self._get_current_context(current_file, cursor_line, all_snippets)
        
        ranked = []
        for snippet in all_snippets:
            score = self._calculate_relevance_score(
                snippet,
                current_context,
                current_file,
                cursor_line
            )
            ranked.append((snippet, score))
        
        # Sort by score descending
        ranked.sort(key=lambda x: x[1], reverse=True)
        
        logger.debug(f"Ranked {len(ranked)} snippets")
        return ranked
    
    def _get_current_context(
        self,
        file_path: str,
        cursor_line: int,
        snippets: List[CodeSnippet]
    ) -> Optional[CodeSnippet]:
        """Find the function/class at cursor position."""
        for snippet in snippets:
            if (snippet.file_path == file_path and 
                snippet.start_line <= cursor_line <= snippet.end_line):
                return snippet
        return None
    
    def _calculate_relevance_score(
        self,
        snippet: CodeSnippet,
        current_context: Optional[CodeSnippet],
        current_file: str,
        cursor_line: int
    ) -> float:
        """
        Calculate relevance score for a snippet.
        
        Scoring factors:
        - File proximity (50 points): Same file > different file
        - Call relationship (30 points): Called by current function
        - Reference count (20 points): How often function is called
        - Line distance (10 points): Proximity in same file
        - Type match (5 points): Related types (class/function)
        
        Returns:
            Relevance score (higher is more relevant)
        """
        score = 0.0
        
        # Factor 1: File proximity (0-50 points)
        if snippet.file_path == current_file:
            score += 50
        else:
            # Different file - lower score
            score += 10
        
        # Factor 2: Call relationship (0-30 points)
        if current_context:
            current_key = f"{current_file}::{current_context.name}"
            if current_key in self.call_graph:
                called_funcs = self.call_graph[current_key]
                if snippet.name in called_funcs or any(snippet.name in cf for cf in called_funcs):
                    score += 30  # Directly called
        
        # Factor 3: Reference count (0-20 points)
        ref_count = sum(
            1 for calls in self.call_graph.values()
            if snippet.name in calls or any(snippet.name in c for c in calls)
        )
        score += min(20, ref_count * 2)
        
        # Factor 4: Line proximity in same file (0-10 points)
        if current_context and snippet.file_path == current_file:
            line_distance = abs(snippet.start_line - cursor_line)
            proximity_score = max(0, 10 - (line_distance / 100))
            score += proximity_score
        
        # Factor 5: Type match (0-5 points)
        if current_context:
            if current_context.type == snippet.type:
                score += 5
        
        return score
    
    def filter_by_relevance(
        self,
        ranked_snippets: List[Tuple[CodeSnippet, float]],
        threshold: float = 10.0
    ) -> List[CodeSnippet]:
        """
        Filter snippets below relevance threshold.
        
        Args:
            ranked_snippets: List of (snippet, score) tuples
            threshold: Minimum relevance score
            
        Returns:
            List of relevant snippets
        """
        filtered = [snippet for snippet, score in ranked_snippets if score >= threshold]
        logger.info(f"Filtered to {len(filtered)} snippets above threshold {threshold}")
        return filtered
