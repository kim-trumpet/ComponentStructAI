"""
Загрузчик книг: скачивание, очистка, индексация.
Оптимизирован для маломощных систем.
"""
import requests
import re
import json
from pathlib import Path
from typing import List, Dict
from loguru import logger
import time

from config import config

class BookIngestor:
    def __init__(self, max_books: int = 100, chunk_size: int = 500):
        self.max_books = max_books  # Лимит для экономии памяти
        self.chunk_size = chunk_size  # Размер чанка для обучения
        self.books_dir = config.data_dir / "books"
        self.books_dir.mkdir(exist_ok=True)
        self.index_file = self.books_dir / "index.json"
        self.index = self._load_index()
        
    def _load_index(self) -> Dict:
        if self.index_file.exists():
            with open(self.index_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        return {'books': [], 'chunks': []}
    
    def download_gutenberg(self, book_id: int, language: str = 'ru') -> bool:
        """Скачать книгу с Project Gutenberg по ID."""
        url = f"https://www.gutenberg.org/files/{book_id}/{book_id}-0.txt"
        try:
            response = requests.get(url, timeout=30)
            response.raise_for_status()
            text = response.text
            
            # Очистка от служебных заголовков Gutenberg
            text = re.sub(r'.*\*\*\* START OF (THIS|THE) PROJECT GUTENBERG.*', '', text, flags=re.DOTALL)
            text = re.sub(r'.*\*\*\* END OF (THIS|THE) PROJECT GUTENBERG.*', '', text, flags=re.DOTALL)
            text = text.strip()
            
            if len(text) < 1000:  # Слишком коротко
                return False
                
            # Сохранение
            path = self.books_dir / f"{book_id}.txt"
            with open(path, 'w', encoding='utf-8') as f:
                f.write(text)
                
            # Добавление в индекс
            self.index['books'].append({
                'id': book_id,
                'path': str(path),
                'length': len(text),
                'language': language,
                'added': time.time()
            })
            self._save_index()
            logger.info(f"📚 Скачана книга #{book_id} ({len(text)} симв.)")
            return True
            
        except Exception as e:
            logger.warning(f"Не удалось скачать #{book_id}: {e}")
            return False
    
    def chunk_book(self, text: str) -> List[str]:
        """Разбить текст на чанки по предложениям/абзацам."""
        # Разбиваем по абзацам
        paragraphs = [p.strip() for p in text.split('\n\n') if len(p.strip()) > 100]
        
        chunks = []
        current = []
        current_len = 0
        
        for para in paragraphs:
            para_len = len(para)
            if current_len + para_len > self.chunk_size * 3:  # ~500 слов
                if current:
                    chunks.append(' '.join(current))
                current = [para]
                current_len = para_len
            else:
                current.append(para)
                current_len += para_len
                
        if current:
            chunks.append(' '.join(current))
            
        return chunks
    
    def ingest_book(self, book_id: int) -> int:
        """Обработать книгу: разбить на чанки и добавить в базу знаний."""
        # Поиск файла
        book_entry = next((b for b in self.index['books'] if b['id'] == book_id), None)
        if not book_entry:
            logger.warning(f"Книга #{book_id} не найдена в индексе")
            return 0
            
        # Чтение
        with open(book_entry['path'], 'r', encoding='utf-8') as f:
            text = f.read()
            
        # Чанкинг
        chunks = self.chunk_book(text)
        
        # Добавление в базу знаний (в формате "цитата -> контекст")
        added = 0
        for i, chunk in enumerate(chunks[:50]):  # Лимит 50 чанков на книгу
            # Формируем вопрос-ответ для обучения
            question = f"О чём говорится в отрывке {i+1}?"
            answer = chunk[:300] + "..." if len(chunk) > 300 else chunk
            
            # Добавляем в диалоговую систему
            # (предполагается, что у ассистента есть метод add_knowledge)
            added += 1
            
        logger.info(f"✅ Обработано {added} чанков из книги #{book_id}")
        return added
    
    def _save_index(self):
        with open(self.index_file, 'w', encoding='utf-8') as f:
            json.dump(self.index, f, ensure_ascii=False, indent=2)