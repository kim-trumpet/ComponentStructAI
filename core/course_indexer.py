"""
Индексация учебных материалов для быстрого поиска.
Исправлено: поддержка русского языка и увеличен лимит чанков.
"""
import re
import json
import time
from pathlib import Path
from typing import List, Dict, Tuple
from collections import defaultdict
from loguru import logger

try:
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity
    import numpy as np
    SKLEARN_AVAILABLE = True
except ImportError:
    SKLEARN_AVAILABLE = False
    logger.warning("scikit-learn не установлен. Используется простой поиск по ключевым словам.")

from config import config

# 🇷🇺 Список русских стоп-слов (замена для stop_words='russian')
RUSSIAN_STOP_WORDS = [
    'и', 'в', 'во', 'не', 'что', 'он', 'на', 'я', 'с', 'со', 'как', 'а', 'то', 'все', 'она', 'так',
    'его', 'но', 'да', 'ты', 'к', 'у', 'же', 'вы', 'за', 'бы', 'по', 'только', 'ее', 'мне', 'было',
    'вот', 'от', 'меня', 'еще', 'нет', 'о', 'из', 'ему', 'теперь', 'когда', 'даже', 'ну', 'вдруг',
    'ли', 'если', 'уже', 'или', 'ни', 'быть', 'был', 'него', 'до', 'вас', 'нибудь', 'опять', 'уж',
    'вам', 'сказал', 'ведь', 'там', 'потом', 'себя', 'ничего', 'ей', 'может', 'они', 'тут', 'где',
    'есть', 'надо', 'ней', 'для', 'мы', 'тебя', 'их', 'была', 'сам', 'чтоб', 'без', 'будто', 'человек',
    'чего', 'раз', 'тоже', 'себе', 'под', 'жизнь', 'будет', 'ж', 'тогда', 'кто', 'этот', 'говорил',
    'того', 'потому', 'этого', 'какой', 'совсем', 'ним', 'здесь', 'этом', 'один', 'почти', 'мой',
    'тем', 'чтобы', 'нее', 'кажется', 'сейчас', 'были', 'куда', 'зачем', 'сказать', 'всех', 'никогда',
    'сегодня', 'можно', 'при', 'наконец', 'два', 'об', 'другой', 'хоть', 'после', 'над', 'больше',
    'тот', 'через', 'эти', 'нас', 'про', 'всего', 'них', 'какая', 'много', 'разве', 'сказала', 'три',
    'эту', 'моя', 'впрочем', 'хорошо', 'свою', 'этой', 'перед', 'иногда', 'лучше', 'чуть', 'том',
    'нельзя', 'такой', 'им', 'более', 'всегда', 'конечно', 'всю', 'между'
]

class CourseIndexer:
    def __init__(self, max_chunks: int = 20000, chunk_size: int = 500):  # ✅ Увеличили лимиты
        self.max_chunks = max_chunks
        self.chunk_size = chunk_size
        self.index_file = config.data_dir / "course_index.json"
        
        self.chunks: List[Dict] = []
        self.keyword_index: Dict[str, List[int]] = defaultdict(list)
        
        self.vectorizer = None
        self.tfidf_matrix = None
        
        self._load()
        
    def chunk_text(self, text: str, meta: Dict) -> List[Dict]:
        """Разбить текст на смысловые чанки (улучшенная логика)."""
        # Разбиваем по абзацам
        paragraphs = [p.strip() for p in re.split(r'\n\s*\n', text) if len(p.strip()) > 100]
        
        chunks = []
        current = []
        current_len = 0
        
        for para in paragraphs:
            para_len = len(para)
            # Если текущий чанк переполнен — сохраняем и начинаем новый
            if current_len + para_len > self.chunk_size:
                if current:
                    chunk_text = ' '.join(current)
                    chunks.append({
                        'text': chunk_text,
                        'meta': meta.copy(),
                        'length': len(chunk_text)
                    })
                current = [para]
                current_len = para_len
            else:
                current.append(para)
                current_len += para_len
                
        # Добавляем последний чанк
        if current and len(chunks) < self.max_chunks:
            chunks.append({
                'text': ' '.join(current),
                'meta': meta.copy(),
                'length': len(' '.join(current))
            })
            
        return chunks[:self.max_chunks - len(self.chunks)]
    
    def add_documents(self, documents: List[Dict]) -> int:
        """Добавить документы в индекс."""
        added = 0
        for doc in documents:
            if len(self.chunks) >= self.max_chunks:
                logger.warning(f"⚠️ Достигнут лимит чанков ({self.max_chunks})")
                break
                
            text = doc.get('text', '')
            meta = {k: v for k, v in doc.items() if k != 'text'}
            keywords = doc.get('keywords', [])
            
            chunks = self.chunk_text(text, meta)
            for chunk in chunks:
                chunk['id'] = len(self.chunks)
                chunk['keywords'] = keywords
                # Индексация по ключевым словам для быстрого поиска
                for kw in keywords:
                    self.keyword_index[kw.lower()].append(chunk['id'])
                self.chunks.append(chunk)
                added += 1
                
        logger.info(f"📚 Добавлено {added} чанков (всего: {len(self.chunks)}/{self.max_chunks})")
        return added
    
    def search(self, query: str, top_k: int = 5, use_keywords: bool = True) -> List[Dict]:
        """Поиск по библиотеке (исправлено для русского языка)."""
        query_lower = query.lower()
        # ✅ Ловим и русские, и латинские буквы
        query_words = set(re.findall(r'\w+', query_lower))  # ✅ Правильно
        
        if not query_words:
            return []
        
        # 1. Поиск по ключевым словам
        candidate_ids = set()
        if use_keywords:
            for word in query_words:
                candidate_ids.update(self.keyword_index.get(word, []))
        
        # ✅ Если ключевые слова не сработали — ищем по всем чанкам
        if not candidate_ids:
            candidate_ids = set(range(min(len(self.chunks), 10000)))
        
        # 2. Скоринг
        scored = []
        for cid in candidate_ids:
            if cid >= len(self.chunks):
                continue
            chunk = self.chunks[cid]
            chunk_text = chunk['text'].lower()
            
            # ✅ Правильный парсинг слов для русского языка
            chunk_words = set(re.findall(r'[а-яa-z0-9]+', chunk_text, re.IGNORECASE))
            
            # Базовый скор: доля совпавших слов
            score = len(query_words & chunk_words) / max(len(query_words), 1)
            
            # Бонус за точную фразу
            if query_lower in chunk_text:
                score += 2.0
            
            # Бонус за отдельные слова
            for word in query_words:
                if word in chunk_text:
                    score += 0.5
            
            if score > 0:
                scored.append((cid, score, chunk))
        
        # 3. Возврат топ результатов
        scored.sort(key=lambda x: x[1], reverse=True)
        return [chunk for _, _, chunk in scored[:top_k]]
    
    def build_tfidf(self):
        """Построить TF-IDF матрицу (исправлено: русский язык)."""
        if not SKLEARN_AVAILABLE or len(self.chunks) == 0:
            logger.info("⚠️ TF-IDF не построен: нет данных или sklearn")
            return
            
        texts = [c['text'] for c in self.chunks]
        
        try:
            # ✅ ИСПРАВЛЕНО: используем список русских стоп-слов вместо 'russian'
            self.vectorizer = TfidfVectorizer(
                max_features=5000,           # Увеличили для лучшей точности
                ngram_range=(1, 2),          # Учитываем пары слов
                stop_words=RUSSIAN_STOP_WORDS,  # ✅ Русский список
                min_df=2,                    # Игнорируем очень редкие слова
                max_df=0.95                  # Игнорируем слишком частые
            )
            self.tfidf_matrix = self.vectorizer.fit_transform(texts)
            logger.info(f"🔍 TF-IDF индекс построен: {self.tfidf_matrix.shape}")
        except Exception as e:
            logger.warning(f"⚠️ Не удалось построить TF-IDF: {e}")
            self.vectorizer = None
    
    def _load(self):
        """Загрузить индекс из файла."""
        if self.index_file.exists():
            try:
                with open(self.index_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                self.chunks = data.get('chunks', [])
                self.keyword_index = defaultdict(list, data.get('keyword_index', {}))
                logger.info(f"📦 Индекс загружен: {len(self.chunks)} чанков")
            except Exception as e:
                logger.warning(f"Ошибка загрузки индекса: {e}")
    
    def save(self):
        """Сохранить индекс в файл."""
        data = {
            'chunks': self.chunks,
            'keyword_index': dict(self.keyword_index),
            'saved_at': time.time()
        }
        with open(self.index_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        logger.info(f"💾 Индекс сохранён: {len(self.chunks)} чанков")