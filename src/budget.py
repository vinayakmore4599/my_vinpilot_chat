"""
Token budget manager for context optimization.
Manages token allocation and intelligent snippet truncation.
"""

import tiktoken
from typing import List, Tuple, Dict, Optional
from extractor import CodeSnippet
from logging_config import get_logger

logger = get_logger('budget')


class TokenBudgetManager:
    """
    Manage token budget for LLM context.
    
    Allocates tokens across different context categories and
    intelligently truncates content when exceeding limits.
    """
    
    def __init__(self, max_tokens: int = 8000, encoding_name: str = "cl100k_base"):
        """
        Initialize token budget manager.
        
        Args:
            max_tokens: Maximum total tokens allowed
            encoding_name: tiktoken encoding name (cl100k_base for Claude/GPT-4)
        """
        self.max_tokens = max_tokens
        self.encoding = tiktoken.get_encoding(encoding_name)
        
        # Priority weights
        self.PRIORITY_CURRENT_FILE = 1.0
        self.PRIORITY_DIRECT_IMPORT = 0.7
        self.PRIORITY_INDIRECT = 0.4
        
        # Reserve tokens for different purposes
        self.RESERVE_SYSTEM = 500          # System prompt
        self.RESERVE_CURRENT_FILE = 3000   # Current file context
        self.RESERVE_COMPLETION = 1000     # Space for completion
        self.RESERVE_IMPORTS = self.max_tokens - (
            self.RESERVE_SYSTEM + self.RESERVE_CURRENT_FILE + self.RESERVE_COMPLETION
        )
        
        logger.info(f"Initialized token budget manager (max={max_tokens}, imports_budget={self.RESERVE_IMPORTS})")
    
    def count_tokens(self, text: str) -> int:
        """
        Count tokens in text using tiktoken.
        
        Args:
            text: Text to count
            
        Returns:
            Number of tokens
        """
        return len(self.encoding.encode(text))
    
    def allocate_context(
        self,
        current_file_snippets: List[CodeSnippet],
        related_snippets: List[Tuple[CodeSnippet, float]],
        system_prompt: str
    ) -> Dict[str, List[CodeSnippet]]:
        """
        Allocate tokens across different context categories.
        
        Args:
            current_file_snippets: Snippets from the file being edited
            related_snippets: Related snippets with relevance scores
            system_prompt: System prompt text
            
        Returns:
            Dict with allocated snippets by category
        """
        allocation = {
            'system': [],
            'current_file': [],
            'direct_imports': [],
            'indirect_imports': []
        }
        
        # 1. Validate system prompt fits budget
        system_tokens = self.count_tokens(system_prompt)
        if system_tokens > self.RESERVE_SYSTEM:
            logger.warning(f"System prompt exceeds budget: {system_tokens} > {self.RESERVE_SYSTEM}")
            # Truncate system prompt if needed
            system_prompt = self._truncate_text(system_prompt, self.RESERVE_SYSTEM)
            system_tokens = self.count_tokens(system_prompt)
        
        remaining_tokens = self.max_tokens - system_tokens - self.RESERVE_COMPLETION
        logger.debug(f"System prompt: {system_tokens} tokens, remaining: {remaining_tokens}")
        
        # 2. Allocate current file snippets (highest priority)
        current_file_tokens = 0
        for snippet in current_file_snippets:
            snippet_tokens = self.count_tokens(snippet.source)
            
            if current_file_tokens + snippet_tokens <= self.RESERVE_CURRENT_FILE:
                allocation['current_file'].append(snippet)
                current_file_tokens += snippet_tokens
            else:
                # Try to fit a truncated version
                available = self.RESERVE_CURRENT_FILE - current_file_tokens
                truncated = self._truncate_snippet(snippet, available)
                if truncated:
                    allocation['current_file'].append(truncated)
                    current_file_tokens += self.count_tokens(truncated.source)
                break
        
        remaining_tokens -= current_file_tokens
        logger.debug(f"Current file: {current_file_tokens} tokens ({len(allocation['current_file'])} snippets)")
        
        # 3. Allocate related snippets by priority
        for snippet, relevance_score in related_snippets:
            snippet_tokens = self.count_tokens(snippet.source)
            
            if snippet_tokens > remaining_tokens:
                # Try to fit a truncated version
                truncated = self._truncate_snippet(snippet, remaining_tokens)
                if truncated:
                    self._add_to_allocation(allocation, truncated, relevance_score)
                    remaining_tokens -= self.count_tokens(truncated.source)
                break
            
            self._add_to_allocation(allocation, snippet, relevance_score)
            remaining_tokens -= snippet_tokens
            
            if remaining_tokens < 100:  # Not enough for meaningful content
                logger.debug("Token budget exhausted")
                break
        
        logger.info(
            f"Token allocation: current={len(allocation['current_file'])}, "
            f"direct={len(allocation['direct_imports'])}, "
            f"indirect={len(allocation['indirect_imports'])}"
        )
        
        return allocation
    
    def _add_to_allocation(
        self,
        allocation: dict,
        snippet: CodeSnippet,
        relevance_score: float
    ) -> None:
        """Add snippet to appropriate allocation category based on relevance."""
        # High relevance = direct import, lower = indirect
        if relevance_score >= 40:
            allocation['direct_imports'].append(snippet)
        else:
            allocation['indirect_imports'].append(snippet)
    
    def _truncate_snippet(
        self,
        snippet: CodeSnippet,
        max_tokens: int
    ) -> Optional[CodeSnippet]:
        """
        Intelligently truncate a snippet to fit token budget.
        
        Strategy:
        - Keep function/class signature
        - Keep docstring
        - Truncate body with "# ... (truncated)" comment
        
        Args:
            snippet: Snippet to truncate
            max_tokens: Maximum tokens allowed
            
        Returns:
            Truncated snippet or None if too small to be useful
        """
        if max_tokens < 50:  # Too small to be useful
            return None
        
        lines = snippet.source.splitlines()
        truncated_lines = []
        tokens_used = 0
        in_docstring = False
        docstring_complete = False
        
        for i, line in enumerate(lines):
            line_tokens = self.count_tokens(line + '\n')
            
            # Always keep first few lines (signature)
            if i < 2:
                truncated_lines.append(line)
                tokens_used += line_tokens
                continue
            
            # Track docstring
            if '"""' in line or "'''" in line:
                in_docstring = not in_docstring
                if not in_docstring:
                    docstring_complete = True
                truncated_lines.append(line)
                tokens_used += line_tokens
                continue
            
            # Keep docstring content
            if in_docstring:
                truncated_lines.append(line)
                tokens_used += line_tokens
                continue
            
            # Check if we can fit this line
            if tokens_used + line_tokens > max_tokens:
                # Add truncation marker
                if truncated_lines and not truncated_lines[-1].strip().startswith('#'):
                    indent = len(line) - len(line.lstrip())
                    truncated_lines.append(' ' * max(indent, 4) + '# ... (truncated)')
                break
            
            truncated_lines.append(line)
            tokens_used += line_tokens
        
        if not truncated_lines:
            return None
        
        # Create truncated snippet
        truncated_source = '\n'.join(truncated_lines)
        
        return CodeSnippet(
            name=snippet.name,
            type=snippet.type,
            source=truncated_source,
            start_line=snippet.start_line,
            end_line=snippet.start_line + len(truncated_lines),
            imports=snippet.imports,
            decorators=snippet.decorators,
            docstring=snippet.docstring,
            file_path=snippet.file_path
        )
    
    def _truncate_text(self, text: str, max_tokens: int) -> str:
        """Truncate plain text to fit token budget."""
        tokens = self.encoding.encode(text)
        if len(tokens) <= max_tokens:
            return text
        
        truncated_tokens = tokens[:max_tokens]
        return self.encoding.decode(truncated_tokens)
    
    def format_context(
        self,
        allocation: Dict[str, List[CodeSnippet]],
        system_prompt: str
    ) -> str:
        """
        Format allocated snippets into final context string.
        
        Args:
            allocation: Allocated snippets by category
            system_prompt: System prompt
            
        Returns:
            Formatted context string
        """
        sections = [system_prompt]
        
        # Current file context
        if allocation['current_file']:
            sections.append("\n# Current File Context:\n")
            for snippet in allocation['current_file']:
                sections.append(f"\n## {snippet.name} ({snippet.type})\n")
                sections.append(f"```python\n{snippet.source}\n```\n")
        
        # Direct imports
        if allocation['direct_imports']:
            sections.append("\n# Direct Dependencies:\n")
            for snippet in allocation['direct_imports']:
                sections.append(f"\n## {snippet.name} from {Path(snippet.file_path).name}\n")
                sections.append(f"```python\n{snippet.source}\n```\n")
        
        # Indirect imports (if space permits)
        if allocation['indirect_imports']:
            sections.append("\n# Related Code:\n")
            for snippet in allocation['indirect_imports']:
                sections.append(f"\n## {snippet.name} from {Path(snippet.file_path).name}\n")
                sections.append(f"```python\n{snippet.source}\n```\n")
        
        final_context = '\n'.join(sections)
        
        # Verify token count
        final_tokens = self.count_tokens(final_context)
        available = self.max_tokens - self.RESERVE_COMPLETION
        
        if final_tokens > available:
            logger.warning(f"Context exceeds budget: {final_tokens} > {available}")
        else:
            logger.info(f"Final context: {final_tokens} tokens (budget: {available})")
        
        return final_context


from pathlib import Path
