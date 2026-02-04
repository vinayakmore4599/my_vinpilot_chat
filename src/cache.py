"""
Lazy cache system with hash-based validation.
Provides two-tier caching (memory + disk) for code snippets.
"""

import hashlib
import json
import time
from pathlib import Path
from typing import Optional, List, Dict
from dataclasses import asdict
from extractor import CodeSnippet
from logging_config import get_logger

logger = get_logger('cache')


class CacheEntry:
    """Represents a cache entry with metadata."""
    
    def __init__(
        self,
        file_path: str,
        content_hash: str,
        snippets: List[CodeSnippet],
        timestamp: float
    ):
        self.file_path = file_path
        self.content_hash = content_hash
        self.snippets = snippets
        self.timestamp = timestamp


class LazyCache:
    """
    Lazy cache with hash-based validation.
    
    Validates cache entries only when accessed by comparing file content hashes.
    Uses two-tier storage: in-memory LRU and persistent disk cache.
    """
    
    def __init__(self, cache_dir: str = ".mcp_cache", max_memory_items: int = 100):
        """
        Initialize lazy cache.
        
        Args:
            cache_dir: Directory for persistent cache storage
            max_memory_items: Maximum items in memory cache
        """
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(exist_ok=True)
        self.max_memory_items = max_memory_items
        
        # In-memory cache: {cache_key: CacheEntry}
        self.memory_cache: Dict[str, CacheEntry] = {}
        self.access_order: List[str] = []  # For LRU eviction
        
        # Statistics
        self.stats = {
            'hits': 0,
            'misses': 0,
            'invalidations': 0,
            'memory_evictions': 0
        }
        
        logger.info(f"Initialized cache at {self.cache_dir}")
    
    def _compute_hash(self, file_path: Path) -> str:
        """
        Compute SHA256 hash of file content.
        
        Args:
            file_path: Path to file
            
        Returns:
            Hex digest of SHA256 hash
        """
        try:
            content = file_path.read_bytes()
            return hashlib.sha256(content).hexdigest()
        except Exception as e:
            logger.error(f"Failed to compute hash for {file_path}: {e}")
            return ""
    
    def _get_cache_key(self, file_path: str) -> str:
        """
        Generate cache key from normalized file path.
        
        Args:
            file_path: Path to file
            
        Returns:
            MD5 hash of normalized path
        """
        normalized = str(Path(file_path).resolve())
        return hashlib.md5(normalized.encode()).hexdigest()
    
    def get(self, file_path: str) -> Optional[List[CodeSnippet]]:
        """
        Get cached snippets with lazy validation.
        
        Args:
            file_path: Path to file
            
        Returns:
            List of cached snippets if valid, None otherwise
        """
        cache_key = self._get_cache_key(file_path)
        path = Path(file_path)
        
        if not path.exists():
            logger.warning(f"File does not exist: {file_path}")
            return None
        
        # Check memory cache first
        if cache_key in self.memory_cache:
            entry = self.memory_cache[cache_key]
            
            # Lazy validation: compute current hash
            current_hash = self._compute_hash(path)
            
            if current_hash == entry.content_hash:
                # Valid cache hit
                self._update_access_order(cache_key)
                self.stats['hits'] += 1
                logger.debug(f"Cache hit (memory): {file_path}")
                return entry.snippets
            else:
                # Hash mismatch - invalidate
                self._invalidate_entry(cache_key)
                self.stats['invalidations'] += 1
                logger.debug(f"Cache invalidated (hash mismatch): {file_path}")
        
        # Try disk cache
        disk_snippets = self._load_from_disk(cache_key, file_path, path)
        if disk_snippets is not None:
            self.stats['hits'] += 1
            logger.debug(f"Cache hit (disk): {file_path}")
            return disk_snippets
        
        self.stats['misses'] += 1
        logger.debug(f"Cache miss: {file_path}")
        return None
    
    def set(self, file_path: str, snippets: List[CodeSnippet]) -> None:
        """
        Cache snippets with current file hash.
        
        Args:
            file_path: Path to file
            snippets: List of snippets to cache
        """
        cache_key = self._get_cache_key(file_path)
        path = Path(file_path)
        
        if not path.exists():
            logger.warning(f"Cannot cache non-existent file: {file_path}")
            return
        
        content_hash = self._compute_hash(path)
        entry = CacheEntry(
            file_path=file_path,
            content_hash=content_hash,
            snippets=snippets,
            timestamp=time.time()
        )
        
        # Store in memory with LRU eviction
        self._add_to_memory(cache_key, entry)
        
        # Persist to disk
        self._save_to_disk(cache_key, entry)
        
        logger.debug(f"Cached {len(snippets)} snippets for {file_path}")
    
    def _add_to_memory(self, cache_key: str, entry: CacheEntry) -> None:
        """Add entry to memory cache with LRU eviction."""
        # Evict if at capacity
        if len(self.memory_cache) >= self.max_memory_items and cache_key not in self.memory_cache:
            self._evict_lru()
        
        self.memory_cache[cache_key] = entry
        self._update_access_order(cache_key)
    
    def _update_access_order(self, cache_key: str) -> None:
        """Update LRU access order."""
        if cache_key in self.access_order:
            self.access_order.remove(cache_key)
        self.access_order.append(cache_key)
    
    def _evict_lru(self) -> None:
        """Evict least recently used entry from memory."""
        if self.access_order:
            lru_key = self.access_order.pop(0)
            if lru_key in self.memory_cache:
                del self.memory_cache[lru_key]
                self.stats['memory_evictions'] += 1
                logger.debug(f"Evicted LRU entry: {lru_key}")
    
    def _invalidate_entry(self, cache_key: str) -> None:
        """Remove entry from memory and disk."""
        if cache_key in self.memory_cache:
            del self.memory_cache[cache_key]
        if cache_key in self.access_order:
            self.access_order.remove(cache_key)
        
        self._delete_disk_cache(cache_key)
    
    def _save_to_disk(self, cache_key: str, entry: CacheEntry) -> None:
        """Persist cache entry to disk."""
        cache_file = self.cache_dir / f"{cache_key}.json"
        
        try:
            data = {
                'file_path': entry.file_path,
                'content_hash': entry.content_hash,
                'timestamp': entry.timestamp,
                'snippets': [
                    {
                        'name': s.name,
                        'type': s.type,
                        'source': s.source,
                        'start_line': s.start_line,
                        'end_line': s.end_line,
                        'imports': list(s.imports),
                        'decorators': s.decorators,
                        'docstring': s.docstring,
                        'file_path': s.file_path
                    }
                    for s in entry.snippets
                ]
            }
            
            cache_file.write_text(json.dumps(data, indent=2))
            logger.debug(f"Saved cache to disk: {cache_file}")
        except Exception as e:
            logger.error(f"Failed to save cache to disk: {e}")
    
    def _load_from_disk(
        self, 
        cache_key: str, 
        file_path: str,
        path: Path
    ) -> Optional[List[CodeSnippet]]:
        """Load and validate cache from disk."""
        cache_file = self.cache_dir / f"{cache_key}.json"
        
        if not cache_file.exists():
            return None
        
        try:
            data = json.loads(cache_file.read_text())
            
            # Validate hash
            current_hash = self._compute_hash(path)
            if current_hash != data['content_hash']:
                # Stale cache - delete it
                cache_file.unlink()
                logger.debug(f"Deleted stale disk cache: {cache_file}")
                return None
            
            # Reconstruct snippets
            snippets = [
                CodeSnippet(
                    name=s['name'],
                    type=s['type'],
                    source=s['source'],
                    start_line=s['start_line'],
                    end_line=s['end_line'],
                    imports=set(s['imports']),
                    decorators=s['decorators'],
                    docstring=s['docstring'],
                    file_path=s.get('file_path', file_path)
                )
                for s in data['snippets']
            ]
            
            # Promote to memory cache
            entry = CacheEntry(
                file_path=file_path,
                content_hash=data['content_hash'],
                snippets=snippets,
                timestamp=data['timestamp']
            )
            self._add_to_memory(cache_key, entry)
            
            return snippets
        except Exception as e:
            logger.error(f"Failed to load disk cache: {e}")
            return None
    
    def _delete_disk_cache(self, cache_key: str) -> None:
        """Remove cache file from disk."""
        cache_file = self.cache_dir / f"{cache_key}.json"
        if cache_file.exists():
            try:
                cache_file.unlink()
                logger.debug(f"Deleted disk cache: {cache_file}")
            except Exception as e:
                logger.error(f"Failed to delete disk cache: {e}")
    
    def clear(self) -> None:
        """Clear all cached data."""
        self.memory_cache.clear()
        self.access_order.clear()
        
        # Clear disk cache
        for cache_file in self.cache_dir.glob("*.json"):
            try:
                cache_file.unlink()
            except Exception as e:
                logger.error(f"Failed to delete {cache_file}: {e}")
        
        logger.info("Cache cleared")
    
    def get_stats(self) -> dict:
        """Get cache statistics."""
        total_requests = self.stats['hits'] + self.stats['misses']
        hit_rate = (self.stats['hits'] / total_requests * 100) if total_requests > 0 else 0
        
        return {
            **self.stats,
            'total_requests': total_requests,
            'hit_rate': f"{hit_rate:.2f}%",
            'memory_size': len(self.memory_cache)
        }
