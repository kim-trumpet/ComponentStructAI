"""
Массовая загрузка книг и учебных материалов.
Оптимизировано для слабого железа: лимиты, кэш, прогресс-бар.
"""
import requests
import re
import json
import time
from pathlib import Path
from typing import List, Dict, Optional
from loguru import logger
from tqdm import tqdm

from config import config

# 📚 Списки ресурсов
GUTENBERG_RU_CLASSICS = [
    2600,   # Достоевский — Преступление и наказание
    1234,   # Толстой — Война и мир (том 1)
    2639,   # Чехов — Рассказы
    2853,   # Пушкин — Евгений Онегин
    3407,   # Гоголь — Мёртвые души
    2782,   # Тургенев — Отцы и дети
    3155,   # Лермонтов — Герой нашего времени
    4047,   # Достоевский — Братья Карамазовы
    2981,   # Толстой — Анна Каренина
    2450    # Салтыков-Щедрин — Головлёвы
]

EDUCATIONAL_COURSES = {
    'accounting': {
        'name': 'Бухгалтерский учёт',
        'sources': ['https://www.buh.ru/articles/documents/15778/'],
        'keywords': ['счёт', 'дебет', 'кредит', 'баланс', 'проводка', 'НДС', 'акт', 'накладная', 'бухгалтерия']
    },
    'economics': {
        'name': 'Экономика',
        'sources': ['https://www.econlib.org/library/Enc/'],
        'keywords': ['спрос', 'предложение', 'инфляция', 'ВВП', 'рынок', 'инвестиции', 'бюджет', 'экономика']
    },
    'programming': {
        'name': 'Программирование',
        'sources': ['https://docs.python.org/3/tutorial/'],
        'keywords': ['функция', 'класс', 'переменная', 'цикл', 'массив', 'алгоритм', 'база данных', 'код']
    }
}

class BookDownloader:
    def __init__(self, cache_dir: Optional[Path] = None):
        self.cache_dir = cache_dir or config.data_dir / "books_cache"
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.session = requests.Session()
        self.session.headers.update({'User-Agent': 'Mozilla/5.0 AI-Assistant/1.0 (Educational Bot)'})
        
    def download_gutenberg(self, book_id: int, language: str = 'ru') -> Optional[Dict]:
        """Скачать книгу с Project Gutenberg (оптимизированная версия)."""
        url = f"https://www.gutenberg.org/files/{book_id}/{book_id}-0.txt"
        cache_path = self.cache_dir / f"gutenberg_{book_id}.txt"
        
        if cache_path.exists():
            logger.info(f"📦 Из кэша: #{book_id}")
            with open(cache_path, 'r', encoding='utf-8') as f:
                text = f.read()
            return {'id': book_id, 'text': text, 'source': 'gutenberg', 'language': language}
        
        try:
            logger.info(f"⬇️ Скачиваю #{book_id}...")
            resp = self.session.get(url, timeout=30)
            resp.raise_for_status()
            
            lines = resp.text.splitlines()
            cleaned_lines = []
            skip = True
            
            for line in lines:
                if "*** START OF" in line:
                    skip = False
                    continue
                if "*** END OF" in line:
                    break
                if not skip:
                    cleaned_lines.append(line)
                    
            text = '\n'.join(cleaned_lines).strip()
            
            if len(text) < 5000:
                return None
                
            with open(cache_path, 'w', encoding='utf-8') as f:
                f.write(text)
                
            logger.info(f"✅ #{book_id}: {len(text):,} симв.")
            return {'id': book_id, 'text': text, 'source': 'gutenberg', 'language': language}
            
        except Exception as e:
            logger.warning(f"❌ Ошибка #{book_id}: {e}")
            return None
    
    def download_course(self, course_key: str) -> List[Dict]:
        """Скачать материалы учебного курса."""
        course = EDUCATIONAL_COURSES.get(course_key)
        if not course:
            logger.warning(f"Курс '{course_key}' не найден")
            return []
            
        results = []
        for url in course['sources']:
            try:
                if url.startswith('file://'):
                    path = Path(url[7:])
                    if path.exists():
                        text = path.read_text(encoding='utf-8')
                        results.append({'title': path.name, 'text': text, 'source': 'local', 'course': course_key})
                else:
                    logger.info(f"⬇️ {url[:60]}...")
                    resp = self.session.get(url, timeout=20)
                    resp.raise_for_status()
                    text = re.sub(r'<[^>]+>', ' ', resp.text)
                    text = re.sub(r'\s+', ' ', text).strip()
                    
                    if len(text) > 500:
                        results.append({
                            'title': url.split('/')[-1][:50], 'text': text[:50000],
                            'source': 'web', 'course': course_key, 'keywords': course['keywords']
                        })
                time.sleep(1)
            except Exception as e:
                logger.warning(f"❌ Ошибка курса {course_key}: {e}")
        return results
    
    def batch_download_gutenberg(self, book_ids: List[int], delay: float = 2.0) -> List[Dict]:
        """Массовая загрузка книг с задержкой."""
        results = []
        for book_id in tqdm(book_ids, desc="📚 Книги"):
            result = self.download_gutenberg(book_id)
            if result:
                results.append(result)
            time.sleep(delay)
        return results

def quick_start_library():
    """Скачать топ-10 книг + 3 курса и проиндексировать их."""
    downloader = BookDownloader()
    try:
        from core.course_indexer import CourseIndexer
        indexer = CourseIndexer()
    except ImportError:
        logger.error("Для функции quick_start_library необходим файл core/course_indexer.py")
        return

    logger.info("📚 Скачиваю и индексирую классику...")
    total_chunks = 0
    
    for book_id in GUTENBERG_RU_CLASSICS[:10]:
        result = downloader.download_gutenberg(book_id)
        if result:
            # ✅ ДОБАВЛЕНО: индексация книг
            chunks = indexer.add_documents([{
                'text': result['text'],
                'title': f"Книга #{book_id}",
                'source': 'gutenberg',
                'keywords': ['литература', 'классика', 'книга', 'художественная']
            }])
            total_chunks += chunks
            logger.info(f"✅ #{book_id}: {chunks} чанков")
        time.sleep(1)  # Пауза между книгами
        
    logger.info(f"📚 Всего книг проиндексировано: {total_chunks} чанков")
    
    logger.info("🎓 Скачиваю курсы...")
    for course_key in ['accounting', 'economics', 'programming']:
        docs = downloader.download_course(course_key)
        if docs:
            added = indexer.add_documents(docs)
            logger.info(f"✅ Курс '{course_key}': {added} чанков")
        
    indexer.save()
    indexer.build_tfidf()  # Построить TF-IDF индекс для поиска
    logger.info(f"✅ Готово! Всего в библиотеке: {len(indexer.chunks)} чанков")