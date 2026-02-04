"""
AST-based snippet extractor for Python code.
Extracts functions and classes with their dependencies.
"""

import ast
from dataclasses import dataclass, field
from pathlib import Path
from typing import Set, List, Optional
from logging_config import get_logger

logger = get_logger('extractor')


@dataclass
class CodeSnippet:
    """Represents an extracted code snippet (function or class)."""
    name: str
    type: str  # 'function', 'class', 'method'
    source: str
    start_line: int
    end_line: int
    imports: Set[str] = field(default_factory=set)
    decorators: List[str] = field(default_factory=list)
    docstring: Optional[str] = None
    file_path: str = ""
    
    def __hash__(self):
        return hash((self.name, self.file_path, self.start_line))


class ASTSnippetExtractor:
    """Extract functions and classes from Python source code using AST."""
    
    def __init__(self, source_code: str, file_path: str):
        """
        Initialize extractor with source code.
        
        Args:
            source_code: Python source code to parse
            file_path: Path to the source file
        """
        self.source_code = source_code
        self.file_path = file_path
        self.lines = source_code.splitlines()
        
        try:
            self.tree = ast.parse(source_code, filename=file_path)
            logger.debug(f"Successfully parsed {file_path}")
        except SyntaxError as e:
            logger.error(f"Syntax error parsing {file_path}: {e}")
            self.tree = None
    
    def extract_snippets(self) -> List[CodeSnippet]:
        """
        Extract all functions and classes with their dependencies.
        
        Returns:
            List of CodeSnippet objects
        """
        if self.tree is None:
            return []
        
        snippets = []
        
        # First pass: collect all module-level imports
        module_imports = self._extract_imports()
        logger.debug(f"Found {len(module_imports)} imports in {self.file_path}")
        
        # Second pass: extract top-level functions and classes
        for node in self.tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                snippet = self._extract_function(node, module_imports)
                snippets.append(snippet)
            elif isinstance(node, ast.ClassDef):
                snippet = self._extract_class(node, module_imports)
                snippets.append(snippet)
        
        logger.info(f"Extracted {len(snippets)} snippets from {self.file_path}")
        return snippets
    
    def _extract_imports(self) -> dict[str, str]:
        """
        Extract all import statements with their aliases.
        
        Returns:
            Dict mapping import names to import statements
        """
        imports = {}
        
        for node in self.tree.body:
            if isinstance(node, ast.Import):
                import_source = ast.get_source_segment(self.source_code, node)
                for alias in node.names:
                    name = alias.asname if alias.asname else alias.name
                    imports[name] = import_source
                    # Also track the actual module name
                    imports[alias.name] = import_source
            
            elif isinstance(node, ast.ImportFrom):
                import_source = ast.get_source_segment(self.source_code, node)
                for alias in node.names:
                    name = alias.asname if alias.asname else alias.name
                    imports[name] = import_source
                    # Track actual name too
                    if alias.name != '*':
                        imports[alias.name] = import_source
        
        return imports
    
    def _extract_function(
        self, 
        node: ast.FunctionDef | ast.AsyncFunctionDef,
        module_imports: dict[str, str]
    ) -> CodeSnippet:
        """
        Extract function with used imports, decorators, and type hints.
        
        Args:
            node: AST function node
            module_imports: Available module imports
            
        Returns:
            CodeSnippet for the function
        """
        # Get source code for the function
        source = ast.get_source_segment(self.source_code, node)
        
        # Analyze which imports are used in this function
        used_names = self._get_used_names(node)
        used_imports = {
            name: imp for name, imp in module_imports.items()
            if name in used_names
        }
        
        # Extract decorators
        decorators = [
            ast.get_source_segment(self.source_code, dec)
            for dec in node.decorator_list
        ]
        
        # Extract docstring
        docstring = ast.get_docstring(node)
        
        # Prepend used imports to source
        if used_imports:
            # Deduplicate imports (same statement might be in multiple times)
            unique_imports = list(dict.fromkeys(used_imports.values()))
            import_lines = '\n'.join(unique_imports)
            source = f"{import_lines}\n\n{source}"
        
        return CodeSnippet(
            name=node.name,
            type='async_function' if isinstance(node, ast.AsyncFunctionDef) else 'function',
            source=source,
            start_line=node.lineno,
            end_line=node.end_lineno or node.lineno,
            imports=set(used_imports.keys()),
            decorators=decorators,
            docstring=docstring,
            file_path=self.file_path
        )
    
    def _extract_class(
        self, 
        node: ast.ClassDef,
        module_imports: dict[str, str]
    ) -> CodeSnippet:
        """
        Extract class with all methods, used imports, and decorators.
        
        Args:
            node: AST class node
            module_imports: Available module imports
            
        Returns:
            CodeSnippet for the class
        """
        source = ast.get_source_segment(self.source_code, node)
        
        # Get all names used in class and its methods
        used_names = self._get_used_names(node)
        used_imports = {
            name: imp for name, imp in module_imports.items()
            if name in used_names
        }
        
        # Extract decorators
        decorators = [
            ast.get_source_segment(self.source_code, dec)
            for dec in node.decorator_list
        ]
        
        # Extract docstring
        docstring = ast.get_docstring(node)
        
        # Prepend used imports to source
        if used_imports:
            unique_imports = list(dict.fromkeys(used_imports.values()))
            import_lines = '\n'.join(unique_imports)
            source = f"{import_lines}\n\n{source}"
        
        return CodeSnippet(
            name=node.name,
            type='class',
            source=source,
            start_line=node.lineno,
            end_line=node.end_lineno or node.lineno,
            imports=set(used_imports.keys()),
            decorators=decorators,
            docstring=docstring,
            file_path=self.file_path
        )
    
    def _get_used_names(self, node: ast.AST) -> Set[str]:
        """
        Collect all names (variables, functions, classes) used in a node.
        
        Args:
            node: AST node to analyze
            
        Returns:
            Set of used names
        """
        used_names = set()
        
        for child in ast.walk(node):
            if isinstance(child, ast.Name):
                used_names.add(child.id)
            elif isinstance(child, ast.Attribute):
                # For things like 'np.array', get 'np'
                if isinstance(child.value, ast.Name):
                    used_names.add(child.value.id)
        
        return used_names


def extract_snippets_from_file(file_path: str) -> List[CodeSnippet]:
    """
    Convenience function to extract snippets from a file.
    
    Args:
        file_path: Path to Python file
        
    Returns:
        List of extracted snippets
    """
    try:
        source_code = Path(file_path).read_text(encoding='utf-8')
        extractor = ASTSnippetExtractor(source_code, file_path)
        return extractor.extract_snippets()
    except Exception as e:
        logger.error(f"Failed to extract snippets from {file_path}: {e}")
        return []
