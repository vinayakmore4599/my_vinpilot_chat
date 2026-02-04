#!/usr/bin/env python3
"""
Comprehensive test suite for MCP Code Completion Server agents.
Tests all three main tools: complete_code, debug_code, suggest_improvements
"""

import asyncio
import sys
from pathlib import Path
import tempfile

# Add src to path
sys.path.insert(0, str(Path(__file__).parent / 'src'))

from extractor import extract_snippets_from_file, CodeSnippet
from cache import LazyCache
from analyzer import DependencyGraph, ContextOptimizer
from budget import TokenBudgetManager
from llm_client import ClaudeClient
from logging_config import setup_logging, get_logger

logger = get_logger('test')


class TestResults:
    """Track test results."""
    def __init__(self):
        self.passed = 0
        self.failed = 0
        self.errors = []
    
    def add_pass(self, test_name: str):
        self.passed += 1
        print(f"✅ PASS: {test_name}")
    
    def add_fail(self, test_name: str, error: str):
        self.failed += 1
        self.errors.append((test_name, error))
        print(f"❌ FAIL: {test_name}")
        print(f"   Error: {error}")
    
    def summary(self):
        total = self.passed + self.failed
        print("\n" + "="*60)
        print("TEST SUMMARY")
        print("="*60)
        print(f"Total tests: {total}")
        print(f"Passed: {self.passed} ({self.passed/total*100:.1f}%)")
        print(f"Failed: {self.failed} ({self.failed/total*100:.1f}%)")
        
        if self.errors:
            print("\nFailed tests:")
            for name, error in self.errors:
                print(f"  - {name}: {error}")
        
        return self.failed == 0


async def test_complete_code_agent(results: TestResults):
    """Test code completion functionality."""
    print("\n" + "="*60)
    print("TEST: Code Completion Agent")
    print("="*60)
    
    client = ClaudeClient()
    
    try:
        context = """
# File: calculator.py

def add(a, b):
    \"\"\"Add two numbers.\"\"\"
    return a + b

def subtract(a, b):
    \"\"\"Subtract b from a.\"\"\"
    return a - b

# TODO: Implement multiply function below
"""
        
        query = "Complete the multiply function that multiplies two numbers"
        
        print(f"Context preview: {context[:100]}...")
        print(f"Query: {query}")
        
        result = await client.complete_code(context=context, query=query)
        
        # Validate response structure
        assert 'suggestion' in result, "Missing 'suggestion' in response"
        assert 'tokens_used' in result, "Missing 'tokens_used' in response"
        assert 'model' in result, "Missing 'model' in response"
        
        # Validate content
        suggestion = result['suggestion']
        assert len(suggestion) > 0, "Empty suggestion"
        assert 'def' in suggestion.lower() or 'multiply' in suggestion.lower(), \
            "Suggestion doesn't contain function definition"
        
        print(f"\n📝 Suggestion preview:")
        print(suggestion[:200] + "..." if len(suggestion) > 200 else suggestion)
        print(f"\n📊 Tokens used: {result['tokens_used']}")
        print(f"🤖 Model: {result['model']}")
        
        if result.get('from_cache'):
            print("⚠️  Result from cache (API unavailable)")
        
        results.add_pass("complete_code_agent")
    
    except Exception as e:
        results.add_fail("complete_code_agent", str(e))
    
    finally:
        await client.close()


async def test_debug_code_agent(results: TestResults):
    """Test debugging functionality."""
    print("\n" + "="*60)
    print("TEST: Debug Code Agent")
    print("="*60)
    
    client = ClaudeClient()
    
    try:
        context = """
# File: data_processor.py

def process_list(data):
    total = 0
    for item in data:
        total += item
    average = total / len(data)
    return average

# This code fails with certain inputs
result = process_list([])
print(result)
"""
        
        error_message = "ZeroDivisionError: division by zero at line 6"
        
        print(f"Context preview: {context[:100]}...")
        print(f"Error: {error_message}")
        
        result = await client.debug_code(context=context, error_message=error_message)
        
        # Validate response structure
        assert 'analysis' in result, "Missing 'analysis' in response"
        assert 'tokens_used' in result, "Missing 'tokens_used' in response"
        assert 'model' in result, "Missing 'model' in response"
        
        # Validate content
        analysis = result['analysis']
        assert len(analysis) > 0, "Empty analysis"
        assert any(keyword in analysis.lower() for keyword in ['error', 'fix', 'empty', 'check']), \
            "Analysis doesn't mention error or fix"
        
        print(f"\n🔍 Analysis preview:")
        print(analysis[:200] + "..." if len(analysis) > 200 else analysis)
        print(f"\n📊 Tokens used: {result['tokens_used']}")
        print(f"🤖 Model: {result['model']}")
        
        if result.get('from_cache'):
            print("⚠️  Result from cache (API unavailable)")
        
        results.add_pass("debug_code_agent")
    
    except Exception as e:
        results.add_fail("debug_code_agent", str(e))
    
    finally:
        await client.close()


async def test_suggest_improvements_agent(results: TestResults):
    """Test code improvement suggestions."""
    print("\n" + "="*60)
    print("TEST: Suggest Improvements Agent")
    print("="*60)
    
    client = ClaudeClient()
    
    try:
        context = """
# File: inefficient_code.py

def find_duplicates(items):
    duplicates = []
    for i in range(len(items)):
        for j in range(len(items)):
            if i != j and items[i] == items[j]:
                if items[i] not in duplicates:
                    duplicates.append(items[i])
    return duplicates

def calculate_total(prices):
    result = 0
    for i in range(len(prices)):
        result = result + prices[i]
    return result
"""
        
        focus_area = "performance and readability"
        
        print(f"Context preview: {context[:100]}...")
        print(f"Focus: {focus_area}")
        
        result = await client.suggest_improvements(
            context=context,
            focus_area=focus_area
        )
        
        # Validate response structure
        assert 'suggestions' in result, "Missing 'suggestions' in response"
        assert 'tokens_used' in result, "Missing 'tokens_used' in response"
        assert 'model' in result, "Missing 'model' in response"
        
        # Validate content
        suggestions = result['suggestions']
        assert len(suggestions) > 0, "Empty suggestions"
        assert any(keyword in suggestions.lower() for keyword in 
                  ['improve', 'better', 'optimize', 'refactor']), \
            "Suggestions don't mention improvements"
        
        print(f"\n💡 Suggestions preview:")
        print(suggestions[:200] + "..." if len(suggestions) > 200 else suggestions)
        print(f"\n📊 Tokens used: {result['tokens_used']}")
        print(f"🤖 Model: {result['model']}")
        
        if result.get('from_cache'):
            print("⚠️  Result from cache (API unavailable)")
        
        results.add_pass("suggest_improvements_agent")
    
    except Exception as e:
        results.add_fail("suggest_improvements_agent", str(e))
    
    finally:
        await client.close()


async def test_context_building(results: TestResults):
    """Test context building with actual workspace files."""
    print("\n" + "="*60)
    print("TEST: Context Building from Workspace")
    print("="*60)
    
    try:
        # Use actual workspace files
        workspace_root = Path(__file__).parent
        test_file = workspace_root / "src" / "extractor.py"
        
        assert test_file.exists(), f"Test file not found: {test_file}"
        
        # Extract snippets
        print(f"Extracting snippets from: {test_file}")
        snippets = extract_snippets_from_file(str(test_file))
        
        assert len(snippets) > 0, "No snippets extracted"
        
        print(f"✅ Extracted {len(snippets)} snippets:")
        for snippet in snippets[:3]:  # Show first 3
            print(f"  - {snippet.name} ({snippet.type}) at line {snippet.start_line}")
        
        # Test dependency graph
        dep_graph = DependencyGraph(workspace_root)
        dep_graph.build_graph(str(test_file))
        
        related_files = dep_graph.get_related_files(str(test_file), depth=1)
        print(f"\n✅ Found {len(related_files)} related files")
        
        # Test context optimizer
        optimizer = ContextOptimizer(workspace_root)
        source = test_file.read_text()
        optimizer.build_call_graph(str(test_file), source)
        
        ranked = optimizer.rank_snippets(
            current_file=str(test_file),
            cursor_line=50,
            all_snippets=snippets
        )
        
        print(f"\n✅ Ranked {len(ranked)} snippets by relevance")
        if ranked:
            top_snippet, top_score = ranked[0]
            print(f"  Top snippet: {top_snippet.name} (score: {top_score:.2f})")
        
        results.add_pass("context_building")
    
    except Exception as e:
        results.add_fail("context_building", str(e))


async def test_caching_system(results: TestResults):
    """Test lazy cache validation."""
    print("\n" + "="*60)
    print("TEST: Caching System")
    print("="*60)
    
    try:
        # Create temporary cache directory
        with tempfile.TemporaryDirectory() as temp_dir:
            cache = LazyCache(cache_dir=temp_dir, max_memory_items=10)
            
            # Create a test file
            test_file = Path(temp_dir) / "test.py"
            test_code = """
def test_function():
    return "Hello"
"""
            test_file.write_text(test_code)
            
            # Extract and cache
            snippets = extract_snippets_from_file(str(test_file))
            cache.set(str(test_file), snippets)
            
            # Retrieve from cache
            cached = cache.get(str(test_file))
            assert cached is not None, "Failed to retrieve from cache"
            assert len(cached) == len(snippets), "Cached snippets mismatch"
            
            print("✅ Cache write/read successful")
            
            # Modify file and test invalidation
            test_file.write_text(test_code + "\n# Modified")
            
            cached_after_mod = cache.get(str(test_file))
            assert cached_after_mod is None, "Cache didn't invalidate after modification"
            
            print("✅ Cache invalidation successful")
            
            # Check stats
            stats = cache.get_stats()
            print(f"\n📊 Cache stats:")
            print(f"  Hits: {stats['hits']}")
            print(f"  Misses: {stats['misses']}")
            print(f"  Hit rate: {stats['hit_rate']}")
        
        results.add_pass("caching_system")
    
    except Exception as e:
        results.add_fail("caching_system", str(e))


async def test_token_budget_management(results: TestResults):
    """Test token budget allocation and truncation."""
    print("\n" + "="*60)
    print("TEST: Token Budget Management")
    print("="*60)
    
    try:
        budget_mgr = TokenBudgetManager(max_tokens=8000)
        
        # Create test snippets
        current_snippets = [
            CodeSnippet(
                name="test_func",
                type="function",
                source="def test_func():\n    pass\n" * 50,  # Make it long
                start_line=1,
                end_line=100,
                file_path="test.py"
            )
        ]
        
        related_snippets = [
            (CodeSnippet(
                name="helper",
                type="function",
                source="def helper():\n    return 42\n",
                start_line=1,
                end_line=2,
                file_path="helper.py"
            ), 50.0)  # relevance score
        ]
        
        system_prompt = "You are a code assistant."
        
        # Test allocation
        allocation = budget_mgr.allocate_context(
            current_file_snippets=current_snippets,
            related_snippets=related_snippets,
            system_prompt=system_prompt
        )
        
        assert 'current_file' in allocation, "Missing current_file in allocation"
        assert len(allocation['current_file']) > 0, "No current file snippets allocated"
        
        print(f"✅ Allocated snippets:")
        print(f"  Current file: {len(allocation['current_file'])}")
        print(f"  Direct imports: {len(allocation['direct_imports'])}")
        print(f"  Indirect imports: {len(allocation['indirect_imports'])}")
        
        # Test context formatting
        context = budget_mgr.format_context(allocation, system_prompt)
        token_count = budget_mgr.count_tokens(context)
        
        assert token_count < 8000, f"Context exceeds budget: {token_count} tokens"
        
        print(f"\n📊 Final context: {token_count} tokens (budget: 8000)")
        
        results.add_pass("token_budget_management")
    
    except Exception as e:
        results.add_fail("token_budget_management", str(e))


async def main():
    """Run all tests."""
    print("\n🧪 MCP Code Completion Server - Agent Test Suite")
    print("="*60)
    print(f"Workspace: {Path(__file__).parent}")
    print("="*60)
    
    # Setup logging
    setup_logging(log_level="INFO", enable_file=False)
    
    results = TestResults()
    
    try:
        # Run all tests
        await test_complete_code_agent(results)
        await test_debug_code_agent(results)
        await test_suggest_improvements_agent(results)
        await test_context_building(results)
        await test_caching_system(results)
        await test_token_budget_management(results)
        
        # Print summary
        success = results.summary()
        
        if success:
            print("\n🎉 All tests passed!")
            sys.exit(0)
        else:
            print("\n⚠️  Some tests failed. Check errors above.")
            sys.exit(1)
    
    except KeyboardInterrupt:
        print("\n\n⚠️  Tests interrupted by user")
        sys.exit(130)
    except Exception as e:
        print(f"\n\n❌ Test suite failed with error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())