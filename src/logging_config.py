"""
Logging configuration for MCP Code Completion Server.
Provides structured logging with file rotation and console output.
"""

import logging
import logging.handlers
from pathlib import Path
from typing import Optional
import json
from datetime import datetime


class JSONFormatter(logging.Formatter):
    """Format log records as JSON for structured logging."""
    
    def format(self, record: logging.LogRecord) -> str:
        log_data = {
            'timestamp': datetime.utcnow().isoformat(),
            'level': record.levelname,
            'module': record.name,
            'message': record.getMessage(),
            'function': record.funcName,
            'line': record.lineno,
        }
        
        # Add exception info if present
        if record.exc_info:
            log_data['exception'] = self.formatException(record.exc_info)
        
        # Add any extra fields
        if hasattr(record, 'extra'):
            log_data.update(record.extra)
        
        return json.dumps(log_data)


class ColoredConsoleFormatter(logging.Formatter):
    """Format log records with colors for console output."""
    
    COLORS = {
        'DEBUG': '\033[36m',      # Cyan
        'INFO': '\033[32m',       # Green
        'WARNING': '\033[33m',    # Yellow
        'ERROR': '\033[31m',      # Red
        'CRITICAL': '\033[35m',   # Magenta
    }
    RESET = '\033[0m'
    
    def format(self, record: logging.LogRecord) -> str:
        color = self.COLORS.get(record.levelname, self.RESET)
        record.levelname = f"{color}{record.levelname}{self.RESET}"
        return super().format(record)


def setup_logging(
    log_dir: str = "logs",
    log_level: str = "INFO",
    enable_console: bool = True,
    enable_file: bool = True,
) -> None:
    """
    Configure logging for the MCP server.
    
    Args:
        log_dir: Directory for log files
        log_level: Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        enable_console: Enable colored console output
        enable_file: Enable file logging with rotation
    """
    # Create logs directory
    log_path = Path(log_dir)
    log_path.mkdir(exist_ok=True)
    
    # Get root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.DEBUG)  # Capture all, filter at handler level
    
    # Clear any existing handlers
    root_logger.handlers.clear()
    
    # Console handler with colors
    if enable_console:
        console_handler = logging.StreamHandler()
        console_handler.setLevel(getattr(logging, log_level))
        console_formatter = ColoredConsoleFormatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        console_handler.setFormatter(console_formatter)
        root_logger.addHandler(console_handler)
    
    # File handler with rotation (10MB max, 5 backups)
    if enable_file:
        file_handler = logging.handlers.RotatingFileHandler(
            log_path / "mcp_server.log",
            maxBytes=10 * 1024 * 1024,  # 10MB
            backupCount=5,
            encoding='utf-8'
        )
        file_handler.setLevel(logging.DEBUG)  # Capture everything in file
        file_formatter = JSONFormatter()
        file_handler.setFormatter(file_formatter)
        root_logger.addHandler(file_handler)
    
    # Configure module-specific loggers
    configure_module_loggers(log_level)
    
    logging.info("Logging system initialized", extra={
        'log_dir': str(log_path),
        'log_level': log_level,
        'console_enabled': enable_console,
        'file_enabled': enable_file
    })


def configure_module_loggers(log_level: str = "INFO") -> None:
    """Configure logging levels for specific modules."""
    
    # MCP Server modules
    logging.getLogger('mcp.server').setLevel(getattr(logging, log_level))
    logging.getLogger('mcp.cache').setLevel(logging.DEBUG)
    logging.getLogger('mcp.llm').setLevel(getattr(logging, log_level))
    logging.getLogger('mcp.bridge').setLevel(logging.DEBUG)
    logging.getLogger('mcp.extractor').setLevel(logging.DEBUG)
    logging.getLogger('mcp.analyzer').setLevel(logging.DEBUG)
    logging.getLogger('mcp.budget').setLevel(logging.DEBUG)
    
    # Suppress noisy third-party loggers
    logging.getLogger('anthropic').setLevel(logging.WARNING)
    logging.getLogger('httpx').setLevel(logging.WARNING)
    logging.getLogger('uvicorn.access').setLevel(logging.WARNING)


def get_logger(name: str) -> logging.Logger:
    """Get a logger instance for a module."""
    return logging.getLogger(f'mcp.{name}')
