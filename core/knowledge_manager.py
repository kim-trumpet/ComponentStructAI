"""
Менеджер базы знаний: очистка, дедупликация, сжатие.
"""
import hashlib
import json
import re
from pathlib import Path
from typing import List, Tuple, Optional, Dict
from datetime import datetime, timedelta
from collections import Counter
import joblib
from loguru import logger

from config import config


class KnowledgeEntry:
    """Запись в базе знаний."""
    def __init__(self, question: str, answer: str, 
                 source: str = "manual", timestamp: Optional[datetime] = None):
        self.question = question.strip()
        self.answer = answer.strip()
        self.source = source  # "manual", "auto_screen", "auto_ocr"
        self.timestamp = timestamp or datetime.now()
        self.use_count: int = 0  # Сколько раз использовался
        self.last_used: Optional[datetime] = None
        self.priority: float = 1.0  # 0.0-1.0, чем выше - тем важнее
        
    def to_dict(self) -> Dict:
        return {
            'question': self.question,
            'answer': self.answer,
            'source': self.source,
            'timestamp': self.timestamp.isoformat(),
            'use_count': self.use_count,
            'last_used': self.last_used.isoformat() if self.last_used else None,
            'priority': self.priority
        }
    
    @classmethod
    def from_dict(cls, data: Dict) -> 'KnowledgeEntry':
        entry = cls(
            question=data['question'],
            answer=data['answer'],
            source=data.get('source', 'manual'),
            timestamp=datetime.fromisoformat(data['timestamp']) if 'timestamp' in data else None
        )
        entry.use_count = data.get('use_count', 0)
        entry.last_used = datetime.fromisoformat(data['last_used']) if data.get('last_used') else None
        entry.priority = data.get('priority', 1.0)
        return entry
    
    def get_hash(self) -> str:
        """Хэш для поиска дубликатов."""
        text = f"{self.question.lower()}:{self.answer.lower()}"
        return hashlib.md5(text.encode()).hexdigest()
    
    def is_similar_to(self, other: 'KnowledgeEntry', threshold: float = 0.8) -> bool:
        """Проверка на схожесть с другой записью."""
        q1 = set(re.findall(r'\w+', self.question.lower()))
        q2 = set(re.findall(r'\w+', other.question.lower()))
        if q1 and q2:
            similarity = len(q1 & q2) / len(q1 | q2)
            return similarity >= threshold
        return False


class KnowledgeManager:
    """Управление базой знаний с оптимизацией."""
    
    def __init__(self, max_entries: int = 5000, 
                 max_age_days: int = 90,
                 min_priority: float = 0.3,
                 auto_cleanup_interval_hours: int = 24):
        self.entries: List[KnowledgeEntry] = []
        self.max_entries = max_entries
        self.max_age_days = max_age_days
        self.min_priority = min_priority
        self.cleanup_interval = timedelta(hours=auto_cleanup_interval_hours)
        self.last_cleanup: Optional[datetime] = None
        
        self._load()
        
    def add(self, question: str, answer: str, source: str = "manual") -> bool:
        """Добавить запись с проверкой на дубликаты."""
        new_entry = KnowledgeEntry(question, answer, source)
        
        # Проверка на точный дубликат
        new_hash = new_entry.get_hash()
        for entry in self.entries:
            if entry.get_hash() == new_hash:
                entry.use_count += 1
                entry.last_used = datetime.now()
                return False  # Уже есть, не добавляем
        
        # Проверка на похожие вопросы
        for entry in self.entries:
            if new_entry.is_similar_to(entry):
                # Обновляем существующую запись
                if len(new_entry.answer) > len(entry.answer):
                    entry.answer = new_entry.answer
                entry.use_count += 1
                entry.last_used = datetime.now()
                return False
        
        # Добавляем новую
        self.entries.append(new_entry)
        
        # Автоочистка если нужно
        if len(self.entries) > self.max_entries * 0.9:
            self._cleanup()
            
        return True
    
    def mark_used(self, question: str) -> None:
        """Отметить запись как использованную (повышает приоритет)."""
        for entry in self.entries:
            if entry.question.lower() == question.lower():
                entry.use_count += 1
                entry.last_used = datetime.now()
                # Повышаем приоритет за использование
                entry.priority = min(1.0, entry.priority + 0.05)
                return
    
    def _calculate_score(self, entry: KnowledgeEntry) -> float:
        """Рассчитать приоритет записи для удаления."""
        score = 0.0
        
        # Приоритет источника
        source_weights = {"manual": 1.0, "auto_screen": 0.7, "auto_ocr": 0.5}
        score += source_weights.get(entry.source, 0.3) * 0.3
        
        # Частота использования
        score += min(entry.use_count * 0.1, 0.3)
        
        # Свежесть
        if entry.last_used:
            days_since_use = (datetime.now() - entry.last_used).days
            score += max(0, (30 - days_since_use) / 30) * 0.2
        else:
            days_since_create = (datetime.now() - entry.timestamp).days
            score += max(0, (30 - days_since_create) / 30) * 0.2
        
        # Явный приоритет
        score += entry.priority * 0.2
        
        return score
    
    def _cleanup(self) -> int:
        """Удалить старые/ненужные записи."""
        initial_count = len(self.entries)
        
        # Сортируем по приоритету (худшие первыми)
        scored = [(entry, self._calculate_score(entry)) for entry in self.entries]
        scored.sort(key=lambda x: x[1])
        
        # Удаляем пока не достигнем лимита
        to_remove = []
        for entry, score in scored:
            if len(self.entries) - len(to_remove) <= self.max_entries:
                break
                
            # Критерии удаления
            age_days = (datetime.now() - entry.timestamp).days
            
            should_remove = (
                score < self.min_priority or
                (age_days > self.max_age_days and entry.source != "manual") or
                (entry.use_count == 0 and age_days > 30)
            )
            
            if should_remove:
                to_remove.append(entry)
        
        # Удаляем
        for entry in to_remove:
            self.entries.remove(entry)
        
        self.last_cleanup = datetime.now()
        
        removed = initial_count - len(self.entries)
        if removed > 0:
            logger.info(f"🧹 Очистка базы: удалено {removed} записей, осталось {len(self.entries)}")
        
        return removed
    
    def _compress_answers(self) -> None:
        """Сжать длинные ответы (опционально)."""
        for entry in self.entries:
            if len(entry.answer) > 2000:
                # Оставляем первые 1000 и последние 500 символов
                entry.answer = entry.answer[:1000] + "\n...[сокращено]...\n" + entry.answer[-500:]
    
    def _load(self) -> None:
        """Загрузить базу из файла."""
        path = config.data_dir / "knowledge_base.json"
        if path.exists():
            try:
                with open(path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                self.entries = [KnowledgeEntry.from_dict(e) for e in data.get('entries', [])]
                self.last_cleanup = datetime.fromisoformat(data['last_cleanup']) if data.get('last_cleanup') else None
                logger.info(f"📚 База знаний загружена: {len(self.entries)} записей")
            except Exception as e:
                logger.warning(f"Ошибка загрузки базы: {e}")
                self.entries = []
    
    def save(self) -> None:
        """Сохранить базу в файл."""
        path = config.data_dir / "knowledge_base.json"
        
        # Сжимаем перед сохранением если много записей
        if len(self.entries) > 3000:
            self._compress_answers()
        
        data = {
            'entries': [e.to_dict() for e in self.entries],
            'last_cleanup': self.last_cleanup.isoformat() if self.last_cleanup else None,
            'saved_at': datetime.now().isoformat()
        }
        
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        
        # Оценка размера
        size_mb = path.stat().st_size / 1024 / 1024
        logger.info(f"💾 База сохранена: {len(self.entries)} записей, {size_mb:.2f} MB")
    
    def get_stats(self) -> Dict:
        """Статистика базы знаний."""
        sources = Counter(e.source for e in self.entries)
        avg_age = sum((datetime.now() - e.timestamp).days for e in self.entries) / max(len(self.entries), 1)
        
        return {
            'total_entries': len(self.entries),
            'by_source': dict(sources),
            'avg_age_days': round(avg_age, 1),
            'avg_use_count': round(sum(e.use_count for e in self.entries) / max(len(self.entries), 1), 2),
            'file_size_mb': round((config.data_dir / "knowledge_base.json").stat().st_size / 1024 / 1024, 2)
            if (config.data_dir / "knowledge_base.json").exists() else 0
        }
    
    def export_archive(self, path: Optional[Path] = None) -> Path:
        """Экспортировать старые записи в архив."""
        if path is None:
            path = config.data_dir / f"knowledge_archive_{datetime.now().strftime('%Y%m%d')}.json"
        
        # Находим старые и малоиспользуемые записи
        old_entries = [
            e for e in self.entries 
            if (datetime.now() - e.timestamp).days > 60 and e.use_count < 3 and e.source != "manual"
        ]
        
        archive_data = {
            'exported_at': datetime.now().isoformat(),
            'entries': [e.to_dict() for e in old_entries],
            'count': len(old_entries)
        }
        
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(archive_data, f, ensure_ascii=False, indent=2)
        
        # Удаляем из активной базы
        for entry in old_entries:
            if entry in self.entries:
                self.entries.remove(entry)
        
        logger.info(f"📦 Архив создан: {path}, {len(old_entries)} записей")
        return path