"""
Perplexity API client with retry logic and fallback.
Handles code completion, debugging, and suggestions.
"""

import asyncio
import os
from typing import Dict, Any, Optional, List
import httpx
from dotenv import load_dotenv
from logging_config import get_logger

logger = get_logger('llm')

# Load environment variables
load_dotenv()


class ClaudeClient:
    """Client for interacting with Perplexity API (OpenAI-compatible)."""
    
    def __init__(
        self,
        api_key: Optional[str] = None,
        model_name: Optional[str] = None,
        max_retries: int = 3
    ):
        """
        Initialize Perplexity client.
        
        Args:
            api_key: Perplexity API key (defaults to env variable)
            model_name: Perplexity model name (defaults to env variable or 'sonar')
            max_retries: Maximum retry attempts on failure
        """
        self.api_key = api_key or os.getenv('API_KEY')
        if not self.api_key:
            raise ValueError("API_KEY not found in environment")
        
        self.api_url = os.getenv('API_URL', 'https://api.perplexity.ai/chat/completions')
        self.model_name = model_name or os.getenv('MODEL_NAME', 'sonar')
        self.max_retries = max_retries
        
        # Initialize async HTTP client
        self.async_client = httpx.AsyncClient(
            timeout=60.0,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json"
            }
        )
        
        # Retry delays (exponential backoff)
        self.retry_delays = [1, 2, 4]  # seconds
        
        # Cache for partial results
        self.fallback_cache: Dict[str, str] = {}
        
        logger.info(f"Initialized Perplexity client (model={self.model_name}, url={self.api_url})")
    
    async def complete_code(
        self,
        context: str,
        query: str,
        max_tokens: int = 1000
    ) -> Dict[str, Any]:
        """
        Get code completion suggestion.
        
        Args:
            context: Code context (formatted snippets)
            query: User's completion request
            max_tokens: Maximum tokens for completion
            
        Returns:
            Dict with 'suggestion' and metadata
        """
        system_prompt = (
            "You are an expert Python code completion assistant. "
            "Provide concise, accurate code completions based on the context. "
            "Only return the code that should be added, without explanations unless requested."
        )
        
        user_message = f"{context}\n\n# Completion Request:\n{query}"
        
        cache_key = f"complete:{hash(user_message)}"
        
        result = await self._call_with_retry(
            system_prompt=system_prompt,
            user_message=user_message,
            max_tokens=max_tokens,
            cache_key=cache_key
        )
        
        return {
            'suggestion': result['content'],
            'tokens_used': result['tokens_used'],
            'model': result['model'],
            'from_cache': result.get('from_cache', False)
        }
    
    async def debug_code(
        self,
        context: str,
        error_message: str,
        max_tokens: int = 1500
    ) -> Dict[str, Any]:
        """
        Analyze code and provide debugging suggestions.
        
        Args:
            context: Code context with error
            error_message: Error message or description
            max_tokens: Maximum tokens for response
            
        Returns:
            Dict with 'analysis' and 'suggestions'
        """
        system_prompt = (
            "You are an expert Python debugger. "
            "Analyze the code and error, identify the root cause, "
            "and provide specific fixes with explanations."
        )
        
        user_message = f"{context}\n\n# Error:\n{error_message}\n\nAnalyze and suggest fixes."
        
        cache_key = f"debug:{hash(user_message)}"
        
        result = await self._call_with_retry(
            system_prompt=system_prompt,
            user_message=user_message,
            max_tokens=max_tokens,
            cache_key=cache_key
        )
        
        return {
            'analysis': result['content'],
            'tokens_used': result['tokens_used'],
            'model': result['model'],
            'from_cache': result.get('from_cache', False)
        }
    
    async def suggest_improvements(
        self,
        context: str,
        focus_area: Optional[str] = None,
        max_tokens: int = 1500
    ) -> Dict[str, Any]:
        """
        Suggest code improvements and refactoring.
        
        Args:
            context: Code context to improve
            focus_area: Specific area to focus on (e.g., "performance", "readability")
            max_tokens: Maximum tokens for response
            
        Returns:
            Dict with 'suggestions' and metadata
        """
        focus = f" focusing on {focus_area}" if focus_area else ""
        
        system_prompt = (
            "You are an expert Python code reviewer. "
            "Suggest improvements for code quality, performance, readability, "
            "and best practices. Provide specific, actionable recommendations."
        )
        
        user_message = f"{context}\n\n# Request:\nSuggest improvements{focus}."
        
        cache_key = f"improve:{hash(user_message)}"
        
        result = await self._call_with_retry(
            system_prompt=system_prompt,
            user_message=user_message,
            max_tokens=max_tokens,
            cache_key=cache_key
        )
        
        return {
            'suggestions': result['content'],
            'tokens_used': result['tokens_used'],
            'model': result['model'],
            'from_cache': result.get('from_cache', False)
        }
    
    async def _call_with_retry(
        self,
        system_prompt: str,
        user_message: str,
        max_tokens: int,
        cache_key: str
    ) -> Dict[str, Any]:
        """
        Call Perplexity API with retry logic and fallback to cache.
        
        Args:
            system_prompt: System prompt
            user_message: User message
            max_tokens: Maximum completion tokens
            cache_key: Key for fallback cache
            
        Returns:
            Dict with 'content', 'tokens_used', 'model'
        """
        last_error = None
        
        for attempt in range(self.max_retries):
            try:
                logger.debug(f"API call attempt {attempt + 1}/{self.max_retries}")
                
                # Prepare request payload
                payload = {
                    "model": self.model_name,
                    "messages": [
                        {
                            "role": "system",
                            "content": system_prompt
                        },
                        {
                            "role": "user",
                            "content": user_message
                        }
                    ],
                    "max_tokens": max_tokens,
                    "temperature": 0.2,
                    "top_p": 0.9
                }
                
                # Make API request
                response = await self.async_client.post(
                    self.api_url,
                    json=payload
                )
                response.raise_for_status()
                
                # Parse response
                data = response.json()
                content = data['choices'][0]['message']['content']
                tokens_used = data['usage']['total_tokens']
                
                # Cache successful response
                self.fallback_cache[cache_key] = content
                
                logger.info(f"API call successful (tokens={tokens_used})")
                
                return {
                    'content': content,
                    'tokens_used': tokens_used,
                    'model': data.get('model', self.model_name),
                    'from_cache': False
                }
            
            except Exception as e:
                last_error = e
                logger.warning(f"API call failed (attempt {attempt + 1}): {e}")
                
                # Wait before retry (exponential backoff)
                if attempt < self.max_retries - 1:
                    delay = self.retry_delays[attempt]
                    logger.debug(f"Retrying in {delay} seconds...")
                    await asyncio.sleep(delay)
        
        # All retries failed - try fallback cache
        logger.error(f"All API retries failed: {last_error}")
        
        if cache_key in self.fallback_cache:
            logger.info("Returning partial cached result as fallback")
            return {
                'content': self.fallback_cache[cache_key],
                'tokens_used': 0,
                'model': self.model_name,
                'from_cache': True,
                'warning': 'API unavailable - using cached result'
            }
        
        # No cache available - return error message
        logger.error("No cached fallback available")
        return {
            'content': (
                f"Error: Unable to process request after {self.max_retries} attempts.\n"
                f"Last error: {str(last_error)}\n\n"
                "Please check your API connection and try again."
            ),
            'tokens_used': 0,
            'model': self.model_name,
            'from_cache': False,
            'error': str(last_error)
        }
    
    def clear_cache(self) -> None:
        """Clear fallback cache."""
        self.fallback_cache.clear()
        logger.info("Cleared fallback cache")
    
    async def close(self) -> None:
        """Close HTTP client."""
        await self.async_client.aclose()
        logger.info("Closed HTTP client")
