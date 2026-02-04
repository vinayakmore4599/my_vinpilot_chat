#!/usr/bin/env python3
"""
Simple test script for MCP Code Completion Server.
Tests the three main tools: complete_code, debug_code, suggest_improvements
"""

import asyncio
import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent / 'src'))

from extractor import extract_snippets_from_file
from cache import LazyCache
from analyzer import DependencyGraph, ContextOptimizer
from budget import TokenBudgetManager
from llm_client import ClaudeClient
from logging_config import setup_logging


async def test_code_completion():
    """Test code completion functionality."""
    print("\n" + "="*60)
    print("TEST 1: Code Completion")
    print("="*60)
    
    # Setup
    setup_logging(log_level="INFO", enable_file=False)
    client = ClaudeClient()
    
    # Simple test context
    context = """
# Current File: calculator.py

def add(a, b):
    \"\"\"Add two numbers.\"\"\"
    return a + b

def subtract(a, b):
    \"\"\"Subtract b from a.\"\"\"
    return a - b

# TODO: Implement multiply function
"""
    
    query = "Complete the multiply function that takes two numbers and returns their product"
    
    print(f"\nContext:\n{context}")
    print(f"\nQuery: {query}")
    print("\n" + "-"*60)
    print("Calling Perplexity API...")
    
    try:
        result = await client.complete_code(context=context, query=query)
        
        print("\n✅ SUCCESS!")
        print(f"\nSuggestion:\n{result['suggestion']}")
        print(f"\nTokens used: {result['tokens_used']}")
        print(f"Model: {result['model']}")
        
        if result.get('from_cache'):
            print("⚠️  Result from cache (API unavailable)")
    
    except Exception as e:
        print(f"\n❌ ERROR: {e}")
    
    finally:
        await client.close()


async def test_debug():
    """Test debugging functionality."""
    print("\n" + "="*60)
    print("TEST 2: Debug Code")
    print("="*60)
    
    setup_logging(log_level="INFO", enable_file=False)
    client = ClaudeClient()
    
    context = """
# Current File: buggy_code.py

def divide_numbers(a, b):
    result = a / b
    return result

# This causes an error
result = divide_numbers(10, 0)
print(result)
"""
    
    error_message = "ZeroDivisionError: division by zero"
    
    print(f"\nContext:\n{context}")
    print(f"\nError: {error_message}")
    print("\n" + "-"*60)
    print("Calling Perplexity API...")
    
    try:
        result = await client.debug_code(context=context, error_message=error_message)
        
        print("\n✅ SUCCESS!")
        print(f"\nAnalysis:\n{result['analysis']}")
        print(f"\nTokens used: {result['tokens_used']}")
        print(f"Model: {result['model']}")
        
        if result.get('from_cache'):
            print("⚠️  Result from cache (API unavailable)")
    
    except Exception as e:
        print(f"\n❌ ERROR: {e}")
    
    finally:
        await client.close()


async def test_improvements():
    """Test code improvement suggestions."""
    print("\n" + "="*60)
    print("TEST 3: Suggest Improvements")
    print("="*60)
    
    setup_logging(log_level="INFO", enable_file=False)
    client = ClaudeClient()
    
    context = """
# Current File: messy_code.py

def process_data(data):
    result = []
    for i in range(len(data)):
        if data[i] > 0:
            result.append(data[i] * 2)
    return result

def calculate(x, y, z):
    a = x + y
    b = a * z
    c = b / 2
    d = c - 10
    return d
"""
    
    focus_area = "readability and performance"
    
    print(f"\nContext:\n{context}")
    print(f"\nFocus: {focus_area}")
    print("\n" + "-"*60)
    print("Calling Perplexity API...")
    
    try:
        result = await client.suggest_improvements(context=context, focus_area=focus_area)
        
        print("\n✅ SUCCESS!")
        print(f"\nSuggestions:\n{result['suggestions']}")
        print(f"\nTokens used: {result['tokens_used']}")
        print(f"Model: {result['model']}")
        
        if result.get('from_cache'):
            print("⚠️  Result from cache (API unavailable)")
    
    except Exception as e:
        print(f"\n❌ ERROR: {e}")
    
    finally:
        await client.close()


async def test_snippet_extraction():
    """Test AST snippet extraction."""
    print("\n" + "="*60)
    print("TEST 4: Snippet Extraction")
    print("="*60)
    
    # Create a test file
    test_file = Path("test_sample.py")
    test_code = """
import numpy as np
from typing import List

def calculate_mean(numbers: List[float]) -> float:
    \"\"\"Calculate the mean of a list of numbers.\"\"\"
    return sum(numbers) / len(numbers)

class DataProcessor:
    \"\"\"Process numerical data.\"\"\"
    
    def __init__(self):
        self.data = []
    
    def add_data(self, value: float):
        \"\"\"Add a value to the dataset.\"\"\"
        self.data.append(value)
    
    def get_statistics(self):
        \"\"\"Get basic statistics.\"\"\"
        return {
            'mean': calculate_mean(self.data),
            'count': len(self.data)
        }
"""
    
    test_file.write_text(test_code)
    
    print(f"\nExtracting snippets from {test_file}...")
    
    try:
        snippets = extract_snippets_from_file(str(test_file))
        
        print(f"\n✅ Extracted {len(snippets)} snippets:")
        
        for snippet in snippets:
            print(f"\n{'-'*40}")
            print(f"Name: {snippet.name}")
            print(f"Type: {snippet.type}")
            print(f"Lines: {snippet.start_line}-{snippet.end_line}")
            print(f"Imports used: {snippet.imports}")
            if snippet.docstring:
                print(f"Docstring: {snippet.docstring[:50]}...")
    
    except Exception as e:
        print(f"\n❌ ERROR: {e}")
    
    finally:
        # Cleanup
        if test_file.exists():
            test_file.unlink()


async def main():
    """Run all tests."""
    print("\n🚀 MCP Code Completion Server - Test Suite")
    print("="*60)
    
    try:
        # Test snippet extraction first (no API needed)
        await test_snippet_extraction()
        
        # Test API-based features
        await test_code_completion()
        await test_debug()
        await test_improvements()
        
        print("\n" + "="*60)
        print("✅ All tests completed!")
        print("="*60 + "\n")
    
    except KeyboardInterrupt:
        print("\n\n⚠️  Tests interrupted by user")
    except Exception as e:
        print(f"\n\n❌ Test suite failed: {e}")


if __name__ == "__main__":
    asyncio.run(main())
