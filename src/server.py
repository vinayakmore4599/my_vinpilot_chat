"""
MCP Code Completion Server.
Provides code completion, debugging, and suggestion tools via MCP protocol.
"""

import argparse
import asyncio
import sys
from pathlib import Path
from typing import Optional, Dict, Any, List
from mcp.server import Server
from mcp.types import Tool, TextContent
import mcp.server.stdio

from logging_config import setup_logging, get_logger
from extractor import extract_snippets_from_file, CodeSnippet
from cache import LazyCache
from analyzer import DependencyGraph, ContextOptimizer
from budget import TokenBudgetManager
from llm_client import ClaudeClient

logger = get_logger('server')


class MCPCodeCompletionServer:
    """MCP server for code completion, debugging, and suggestions."""
    
    def __init__(
        self,
        cache_dir: str = ".mcp_cache",
        max_tokens: int = 8000
    ):
        """
        Initialize MCP code completion server.
        
        Args:
            cache_dir: Directory for snippet cache
            max_tokens: Maximum tokens for LLM context
        """
        self.server = Server("code-completion-server")
        self.cache = LazyCache(cache_dir)
        self.token_manager = TokenBudgetManager(max_tokens)
        self.claude_client = ClaudeClient()
        
        # Will be initialized on first tool call
        self.workspace_root: Optional[Path] = None
        self.dep_graph: Optional[DependencyGraph] = None
        self.optimizer: Optional[ContextOptimizer] = None
        
        logger.info("Initialized MCP Code Completion Server")
        
        # Register handlers
        self._register_handlers()
    
    def _register_handlers(self) -> None:
        """Register MCP protocol handlers."""
        
        @self.server.list_tools()
        async def list_tools() -> List[Tool]:
            """List available tools."""
            return [
                Tool(
                    name="complete_code",
                    description="Get code completion suggestions based on context",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "file_path": {
                                "type": "string",
                                "description": "Path to the file being edited"
                            },
                            "cursor_line": {
                                "type": "integer",
                                "description": "Current cursor line number"
                            },
                            "query": {
                                "type": "string",
                                "description": "What to complete (e.g., 'complete this function')"
                            }
                        },
                        "required": ["file_path", "query"]
                    }
                ),
                Tool(
                    name="debug_code",
                    description="Analyze code and debug errors",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "file_path": {
                                "type": "string",
                                "description": "Path to the file with errors"
                            },
                            "error_message": {
                                "type": "string",
                                "description": "Error message or description of the issue"
                            },
                            "cursor_line": {
                                "type": "integer",
                                "description": "Line number where error occurs"
                            }
                        },
                        "required": ["file_path", "error_message"]
                    }
                ),
                Tool(
                    name="suggest_improvements",
                    description="Suggest code improvements and refactoring",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "file_path": {
                                "type": "string",
                                "description": "Path to the file to improve"
                            },
                            "focus_area": {
                                "type": "string",
                                "description": "Area to focus on (e.g., 'performance', 'readability')"
                            },
                            "cursor_line": {
                                "type": "integer",
                                "description": "Current cursor line number"
                            }
                        },
                        "required": ["file_path"]
                    }
                )
            ]
        
        @self.server.call_tool()
        async def call_tool(name: str, arguments: Any) -> List[TextContent]:
            """Handle tool calls."""
            try:
                logger.info(f"Tool called: {name}")
                
                if name == "complete_code":
                    result = await self.complete_code(**arguments)
                elif name == "debug_code":
                    result = await self.debug_code(**arguments)
                elif name == "suggest_improvements":
                    result = await self.suggest_improvements(**arguments)
                else:
                    return [TextContent(type="text", text=f"Unknown tool: {name}")]
                
                return [TextContent(type="text", text=result)]
            
            except Exception as e:
                logger.error(f"Error in tool {name}: {e}", exc_info=True)
                return [TextContent(
                    type="text",
                    text=f"Error: {str(e)}\n\nPlease check the logs for details."
                )]
    
    def _ensure_workspace_initialized(self, file_path: str) -> None:
        """Initialize workspace root from first file path."""
        if self.workspace_root is not None:
            return
        
        # Find workspace root by looking for .git directory
        current = Path(file_path).resolve()
        while current != current.parent:
            if (current / '.git').exists():
                self.workspace_root = current
                break
            current = current.parent
        
        # Fallback to parent directory if no .git found
        if self.workspace_root is None:
            self.workspace_root = Path(file_path).parent
        
        # Initialize dependency graph and optimizer
        self.dep_graph = DependencyGraph(self.workspace_root)
        self.optimizer = ContextOptimizer(self.workspace_root)
        
        logger.info(f"Workspace root: {self.workspace_root}")
    
    async def complete_code(
        self,
        file_path: str,
        query: str,
        cursor_line: int = 0
    ) -> str:
        """
        Get code completion suggestion.
        
        Args:
            file_path: Path to file being edited
            query: Completion request
            cursor_line: Cursor line number
            
        Returns:
            Formatted completion result
        """
        self._ensure_workspace_initialized(file_path)
        
        # Get context
        context = await self._build_context(file_path, cursor_line)
        
        # Get completion from Claude
        result = await self.claude_client.complete_code(
            context=context,
            query=query
        )
        
        # Format response
        output = f"# Code Completion\n\n{result['suggestion']}\n\n"
        output += f"---\n"
        output += f"Tokens used: {result['tokens_used']}\n"
        output += f"Model: {result['model']}\n"
        
        if result.get('from_cache'):
            output += "⚠️  Using cached result (API unavailable)\n"
        
        return output
    
    async def debug_code(
        self,
        file_path: str,
        error_message: str,
        cursor_line: int = 0
    ) -> str:
        """
        Debug code and analyze errors.
        
        Args:
            file_path: Path to file with error
            error_message: Error description
            cursor_line: Line number of error
            
        Returns:
            Formatted debug analysis
        """
        self._ensure_workspace_initialized(file_path)
        
        # Get context
        context = await self._build_context(file_path, cursor_line)
        
        # Get debug analysis from Claude
        result = await self.claude_client.debug_code(
            context=context,
            error_message=error_message
        )
        
        # Format response
        output = f"# Debug Analysis\n\n{result['analysis']}\n\n"
        output += f"---\n"
        output += f"Tokens used: {result['tokens_used']}\n"
        output += f"Model: {result['model']}\n"
        
        if result.get('from_cache'):
            output += "⚠️  Using cached result (API unavailable)\n"
        
        return output
    
    async def suggest_improvements(
        self,
        file_path: str,
        focus_area: Optional[str] = None,
        cursor_line: int = 0
    ) -> str:
        """
        Suggest code improvements.
        
        Args:
            file_path: Path to file
            focus_area: Specific area to focus on
            cursor_line: Cursor line number
            
        Returns:
            Formatted improvement suggestions
        """
        self._ensure_workspace_initialized(file_path)
        
        # Get context
        context = await self._build_context(file_path, cursor_line)
        
        # Get suggestions from Claude
        result = await self.claude_client.suggest_improvements(
            context=context,
            focus_area=focus_area
        )
        
        # Format response
        output = f"# Code Improvement Suggestions\n\n{result['suggestions']}\n\n"
        output += f"---\n"
        output += f"Tokens used: {result['tokens_used']}\n"
        output += f"Model: {result['model']}\n"
        
        if result.get('from_cache'):
            output += "⚠️  Using cached result (API unavailable)\n"
        
        return output
    
    async def _build_context(self, file_path: str, cursor_line: int) -> str:
        """
        Build context from current file and related imports.
        
        Args:
            file_path: Path to current file
            cursor_line: Cursor line number
            
        Returns:
            Formatted context string
        """
        # Extract snippets from current file (with caching)
        current_snippets = self._get_or_extract_snippets(file_path)
        
        # Build call graph for current file
        source = Path(file_path).read_text(encoding='utf-8')
        self.optimizer.build_call_graph(file_path, source)
        
        # Find related files (direct imports only)
        related_files = self.dep_graph.get_related_files(file_path, depth=1)
        logger.info(f"Found {len(related_files)} related files")
        
        # Extract snippets from related files
        all_related_snippets = []
        for related_file in related_files:
            snippets = self._get_or_extract_snippets(related_file)
            all_related_snippets.extend(snippets)
        
        # Rank snippets by relevance
        ranked_snippets = self.optimizer.rank_snippets(
            current_file=file_path,
            cursor_line=cursor_line,
            all_snippets=all_related_snippets
        )
        
        # Allocate token budget
        system_prompt = (
            "You are analyzing Python code. Below is the relevant context "
            "from the current file and its dependencies."
        )
        
        allocation = self.token_manager.allocate_context(
            current_file_snippets=current_snippets,
            related_snippets=ranked_snippets,
            system_prompt=system_prompt
        )
        
        # Format final context
        context = self.token_manager.format_context(allocation, system_prompt)
        
        return context
    
    def _get_or_extract_snippets(self, file_path: str) -> List[CodeSnippet]:
        """Get snippets from cache or extract if needed."""
        cached = self.cache.get(file_path)
        if cached:
            logger.debug(f"Cache hit for {file_path}")
            return cached
        
        # Extract fresh
        logger.debug(f"Extracting snippets from {file_path}")
        snippets = extract_snippets_from_file(file_path)
        
        # Cache for future use
        self.cache.set(file_path, snippets)
        
        return snippets


async def run_stdio_server(server: MCPCodeCompletionServer) -> None:
    """Run MCP server with stdio transport."""
    async with mcp.server.stdio.stdio_server() as (read_stream, write_stream):
        await server.server.run(
            read_stream,
            write_stream,
            server.server.create_initialization_options()
        )


async def run_http_server(
    server: MCPCodeCompletionServer,
    host: str,
    port: int
) -> None:
    """Run MCP server with HTTP/SSE transport."""
    try:
        from mcp.server.sse import SseServerTransport
        from starlette.applications import Starlette
        from starlette.routing import Route
        from starlette.requests import Request
        import uvicorn
        
        sse_transport = SseServerTransport("/messages")
        
        async def handle_sse(request: Request):
            async with sse_transport.connect_sse(
                request.scope,
                request.receive,
                request._send
            ) as streams:
                await server.server.run(
                    streams[0],
                    streams[1],
                    server.server.create_initialization_options()
                )
        
        async def handle_messages(request: Request):
            await sse_transport.handle_post_message(request.scope, request.receive, request._send)
        
        app = Starlette(
            routes=[
                Route("/sse", endpoint=handle_sse),
                Route("/messages", endpoint=handle_messages, methods=["POST"]),
            ]
        )
        
        logger.info(f"Starting HTTP server on {host}:{port}")
        config = uvicorn.Config(app, host=host, port=port, log_level="info")
        server_instance = uvicorn.Server(config)
        await server_instance.serve()
        
    except ImportError as e:
        logger.error(f"HTTP transport requires additional dependencies: {e}")
        logger.error("Install with: pip install mcp[sse] starlette uvicorn")
        sys.exit(1)


def parse_args() -> argparse.Namespace:
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description='MCP Code Completion Server',
        formatter_class=argparse.ArgumentDefaultsHelpFormatter
    )
    
    parser.add_argument(
        '--transport',
        type=str,
        choices=['stdio', 'http'],
        default='stdio',
        help='Transport protocol (stdio for Claude Desktop, http for web clients)'
    )
    
    parser.add_argument(
        '--host',
        type=str,
        default='0.0.0.0',
        help='Host address for HTTP transport'
    )
    
    parser.add_argument(
        '--port',
        type=int,
        default=8000,
        help='Port for HTTP transport'
    )
    
    parser.add_argument(
        '--cache-dir',
        type=str,
        default='.mcp_cache',
        help='Directory for caching parsed snippets'
    )
    
    parser.add_argument(
        '--max-tokens',
        type=int,
        default=8000,
        help='Maximum token budget for context'
    )
    
    parser.add_argument(
        '--log-level',
        type=str,
        choices=['DEBUG', 'INFO', 'WARNING', 'ERROR'],
        default='INFO',
        help='Logging level'
    )
    
    return parser.parse_args()


def main():
    """Main entry point."""
    args = parse_args()
    
    # Setup logging
    setup_logging(log_level=args.log_level)
    
    logger.info(f"Starting MCP Code Completion Server (transport={args.transport})")
    
    # Initialize server
    mcp_server = MCPCodeCompletionServer(
        cache_dir=args.cache_dir,
        max_tokens=args.max_tokens
    )
    
    # Run with selected transport
    if args.transport == 'stdio':
        asyncio.run(run_stdio_server(mcp_server))
    elif args.transport == 'http':
        asyncio.run(run_http_server(mcp_server, args.host, args.port))


if __name__ == '__main__':
    main()
