"""
Поисковый модуль. Использует DuckDuckGo (бесплатно, без API-ключей).
"""
from duckduckgo_search import DDGS
from loguru import logger
import time
from typing import Optional, List, Dict
import json
from pathlib import Path

from config import config

class WebSearcher:
    def __init__(self, max_results: int = 3, cooldown_sec: int = 120):
        self.max_results = max_results
        self.cooldown = cooldown_sec
        self.last_search_time = 0
        self.last_query = ""
        self.cache_file = config.data_dir / "web_search_cache.json"
        self.cache: Dict[str, str] = self._load_cache()
        
    def _load_cache(self) -> Dict[str, str]:
        if self.cache_file.exists():
            try:
                with open(self.cache_file, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except:
                return {}
        return {}
        
    def save_cache(self):
        with open(self.cache_file, 'w', encoding='utf-8') as f:
            json.dump(self.cache, f, ensure_ascii=False, indent=2)
            
    def is_cached(self, query: str) -> bool:
        q = query.lower().strip()
        return any(q in k.lower() for k in self.cache.keys())
        
    def get_cached(self, query: str) -> Optional[str]:
        q = query.lower().strip()
        for k, v in self.cache.items():
            if q in k.lower():
                return v
        return None
        
    def search(self, query: str, max_results: int = None, force: bool = False) -> Optional[str]:
        """Выполнить поиск. Возвращает отформатированную строку или None."""
        mr = max_results or self.max_results
        now = time.time()
        
        # Проверка кэша
        cached = self.get_cached(query)
        if cached and not force:
            return cached
            
        # Кулдаун
        if not force and (now - self.last_search_time < self.cooldown or query == self.last_query):
            return None
            
        self.last_search_time = now
        self.last_query = query
        
        try:
            with DDGS() as ddgs:
                results = list(ddgs.text(query, max_results=mr, safesearch='moderate'))
                
            if not results:
                return None
                
            formatted = f"🌐 Результаты поиска: '{query}'\n\n"
            for i, r in enumerate(results, 1):
                title = r.get('title', 'Без названия')
                snippet = (r.get('body', '') or '').replace('\n', ' ')[:250]
                url = r.get('href', '')
                formatted += f"{i}. **{title}**\n   {snippet}\n   🔗 {url}\n\n"
                
            # Сохраняем в кэш
            self.cache[query] = formatted
            self.save_cache()
            
            return formatted.strip()
            
        except Exception as e:
            logger.error(f"Ошибка поиска DuckDuckGo: {e}")
            return None