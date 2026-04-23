"""
Модуль памяти диалога: хранит историю сообщений, контекст и последние извлечённые числа.
"""
from collections import deque
from typing import List, Dict, Optional, Any
from datetime import datetime
import json
import re
from pathlib import Path
from loguru import logger

from config import config
from core.number_parser import NumberParser

class ConversationMemory:
    def __init__(self, max_messages: int = 10):
        self.messages: deque = deque(maxlen=max_messages)
        self.context: Dict[str, Any] = {}
        self.max_messages = max_messages
        self.recent_numbers: List[float] = []
        self.number_parser = NumberParser()
        
    def add_message(self, role: str, content: str) -> None:
        """Добавить сообщение в историю."""
        self.messages.append({
            'role': role,
            'content': content,
            'timestamp': datetime.now()
        })
        
    def update_numbers(self, text: str) -> None:
        """Обновить кэш чисел из нового текста (для 1С/отчётов)."""
        extracted = self.number_parser.extract_numbers(text)
        self.recent_numbers = [n['value'] for n in extracted]
        
    def get_recent_context(self, last_n: int = 3) -> str:
        """Получить последние N сообщений как контекст."""
        recent = list(self.messages)[-last_n:]
        return " | ".join([f"{m['role']}: {m['content']}" for m in recent])
    
    def extract_context(self, user_input: str, response: str) -> None:
        """Извлечь и запомнить факты из диалога."""
        patterns = {
            'name': [r'меня зовут (.+)', r'я (.+)', r'зови меня (.+)'],
            'preference': [r'я люблю (.+)', r'мне нравится (.+)', r'предпочитаю (.+)'],
        }
        for key, regex_list in patterns.items():
            for pattern in regex_list:
                match = re.search(pattern, user_input.lower())
                if match:
                    self.context[key] = match.group(1).strip()
                    logger.info(f"💡 Запомнил {key}: {self.context[key]}")
                    return
    
    def save(self, path: Optional[Path] = None) -> None:
        """Сохранить память в файл."""
        if path is None:
            path = config.data_dir / "conversation_memory.json"
        data = {
            'messages': list(self.messages),
            'context': self.context,
            'recent_numbers': self.recent_numbers,
            'saved_at': datetime.now().isoformat()
        }
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2, default=str)
    
    def load(self, path: Optional[Path] = None) -> None:
        """Загрузить память из файла."""
        if path is None:
            path = config.data_dir / "conversation_memory.json"
        if path.exists():
            try:
                with open(path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                self.messages = deque(data.get('messages', []), maxlen=self.max_messages)
                self.context = data.get('context', {})
                self.recent_numbers = data.get('recent_numbers', [])
                logger.info(f"🧠 Память загружена: {len(self.messages)} сообщений, {len(self.recent_numbers)} чисел")
            except Exception as e:
                logger.warning(f"Ошибка загрузки памяти: {e}")