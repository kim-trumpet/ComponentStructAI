import sys
import signal
import re
import time
import gc
import threading
from pathlib import Path
from loguru import logger
from datetime import datetime

sys.path.insert(0, str(Path(__file__).parent))

from config import config
from models.dialog_model import DialogSystem
from monitor.window_monitor import WindowMonitor, WindowManager
from monitor.screen_reader import ScreenTextReader
from monitor.browser_reader import BrowserContentReader
from learning.rl_agent import QLearningAgent, ActionRecommender, ProductivityAnalyzer
from gui.dialog_window import AssistantWindow

try:
    from core.conversation_memory import ConversationMemory
    from core.personality import Personality
except ImportError:
    ConversationMemory = None
    Personality = None

try:
    from core.knowledge_manager import KnowledgeManager
except ImportError:
    KnowledgeManager = None

from core.calculator import Calculator
from core.book_downloader import BookDownloader, EDUCATIONAL_COURSES
from core.web_searcher import WebSearcher

try:
    from core.course_indexer import CourseIndexer
except ImportError:
    CourseIndexer = None


class AIAssistant:
    def __init__(self):
        logger.info("Инициализация AI Assistant (Optimized Mode)...")
        
        # 1. Основные компоненты (легкие)
        self.dialog_system = DialogSystem()
        self.window_monitor = WindowMonitor()
        self.screen_reader = ScreenTextReader()
        self.browser_reader = BrowserContentReader()
        self.rl_agent = QLearningAgent()
        self.action_recommender = ActionRecommender(self.rl_agent)
        self.productivity_analyzer = ProductivityAnalyzer()
        
        # 2. Память и личность
        if ConversationMemory:
            self.memory = ConversationMemory(max_messages=10)
        else:
            self.memory = None
            
        if Personality:
            self.personality = Personality(name="Ассистент", friendly=True, empathetic=True)
        else:
            self.personality = None
        
        # 3. Менеджер знаний
        if KnowledgeManager:
            self.knowledge_manager = KnowledgeManager(max_entries=3000, max_age_days=60)
        else:
            self.knowledge_manager = None
            
        # 4. Библиотека (LAZY LOADING - не грузим сразу!)
        self.book_downloader = BookDownloader()
        self.course_indexer = None  # Будет загружен по требованию
        self.indexer_loaded = False
        
        self.web_searcher = WebSearcher()
            
        # 5. Загрузка данных (только легких)
        self._load_light_data()
        self._init_base_knowledge()
        
        self.is_running = False
        self.monitoring_thread = None
        self.auto_learn_thread = None
        self.last_screen_text = ""
        self.last_active_window_title = ""
        self.last_ocr_time = 0
        
        logger.info("AI Assistant готов к работе (RAM Optimized)")
        
    def _load_light_data(self):
        """Загружает только то, что нужно для старта."""
        try:
            self.dialog_system.load()
            self.rl_agent.load(config.models_dir / "rl_agent.pkl")
            if self.knowledge_manager: self.knowledge_manager._load()
            if self.memory: self.memory.load()
            logger.info("Легкие данные загружены")
        except Exception as e:
            logger.warning(f"Не удалось загрузить данные: {e}")

    def _ensure_indexer(self):
        """Загружает индекс книг только при первом запросе."""
        if not self.indexer_loaded and CourseIndexer:
            logger.info("⏳ Загрузка индекса книг в память...")
            try:
                self.course_indexer = CourseIndexer(max_chunks=20000, chunk_size=500)
                self.course_indexer._load()
                self.indexer_loaded = True
                logger.info("✅ Индекс книг загружен.")
            except Exception as e:
                logger.error(f"Ошибка загрузки индекса: {e}")

    def _init_base_knowledge(self):
        base_knowledge = [
            ("привет", "Привет! 👋 Рад вас видеть! Чем могу помочь?"),
            ("здравствуй", "Здравствуйте! 😊 Как ваши дела?"),
            ("как дела", "У меня всё отлично! Готов помогать вам работать эффективнее."),
            ("что делаешь", "Анализирую контекст и учусь помогать вам лучше."),
            ("расскажи о себе", "Я AI-помощник для повышения продуктивности. Учусь на ваших действиях."),
            ("что умеешь", "Я умею:\n• Отвечать на вопросы\n• Искать в интернете\n• Читать экран (OCR)\n• Считать (1С, калькулятор)"),
            ("помощь", "Просто пишите вопросы. Я запомню наш разговор!"),
            ("спасибо", "Всегда пожалуйста! 😊"),
        ]
        
        for question, answer in base_knowledge:
            if self.knowledge_manager:
                if self.knowledge_manager.add(question, answer, source="manual"):
                    self.dialog_system.add_knowledge(question, answer)
            else:
                if not any(question.lower() == q.lower().strip() for q, _ in self.dialog_system.knowledge_base):
                    self.dialog_system.add_knowledge(question, answer)
        
        if self.dialog_system.knowledge_base:
            try:
                self.dialog_system.train_initial(epochs=5)
            except Exception:
                pass

    def _safe_add_knowledge(self, question: str, answer: str, source: str = "auto"):
        try:
            added = True
            if self.knowledge_manager:
                added = self.knowledge_manager.add(question, answer, source=source)
            if added:
                self.dialog_system.add_knowledge(question, answer)
        except Exception as e:
            logger.error(f"Ошибка добавления знания: {e}")
            
    def auto_learn_from_screen(self):
        """Оптимизированный цикл: OCR только при смене окна."""
        garbage_keywords = ['def ', 'import ', 'Traceback', 'File "', 'line ', 'C:\\\\', '.py']
        
        while self.is_running:
            try:
                active = self.window_monitor.get_active_window()
                current_title = active.title if active else "No Window"
                now = time.time()

                if current_title == self.last_active_window_title and (now - self.last_ocr_time < 30):
                    time.sleep(5)
                    continue

                self.last_active_window_title = current_title
                self.last_ocr_time = now

                browser_data = self.browser_reader.read_active_browser(self.screen_reader)
                
                # ✅ ИСПРАВЛЕНО: полная проверка условия
                if browser_data:  # ✅ ИСПРАВЛЕННАЯ СТРОКА
                    text = browser_data['text']
                    url = browser_data.get('url', 'Unknown')
                    logger.info(f"📖 Читаем сайт: {url}")
                    
                    sentences = re.split(r'[.!?]+', text)
                    count = 0
                    for i in range(0, len(sentences) - 1, 2):
                        s1 = sentences[i].strip()
                        s2 = sentences[i+1].strip() if i+1 < len(sentences) else ""
                        if 40 < len(s1) < 300 and 40 < len(s2) < 300:
                            if not any(s1[:50].lower() in q.lower() for q, _ in self.dialog_system.knowledge_base):
                                self._safe_add_knowledge(s1, s2, source=f"web:{url}")
                                count += 1
                    if count > 0: logger.info(f"✅ Выучено {count} фактов")
                    time.sleep(60)
                    continue

                result = self.screen_reader.extract_text_from_active_window()
                if not result or not result.get('text'):
                    time.sleep(10); continue
                
                txt = result['text'].strip()
                if len(txt) < 50 or len(txt) > 3000:
                    time.sleep(10); continue
                
                t_low = txt.lower()
                if any(k in t_low for k in garbage_keywords):
                    time.sleep(10); continue
                
                if txt == self.last_screen_text:
                    time.sleep(15); continue
                
                self.last_screen_text = txt
                
                sentences = [s.strip() for s in re.split(r'[.!?]+', txt) if 30 < len(s.strip()) < 200]
                
                if len(sentences) > 1:
                    s1, s2 = sentences[0], sentences[1]
                    if '?' in s1 or len(s1) > 40:
                         self._safe_add_knowledge(s1, s2, source="auto_screen")
                
                time.sleep(10)
                
            except Exception as e:
                logger.debug(f"Auto-learn loop pause: {e}")
                time.sleep(30)
            
    def process_user_input(self, user_input: str) -> str:
        user_lower = user_input.lower().strip()
        
        if self.memory:
            self.memory.add_message('user', user_input)
        
        if user_lower in ["который час", "время"]:
            return f"⏰ {datetime.now().strftime('%H:%M:%S')}"
        
        if user_lower in ["продуктивность"]:
            return self.window_monitor.get_productivity_report()
        
        if user_lower in ["окна", "покажи окна"]:
            wins = self.window_monitor.get_window_list()
            return f"🖥️ Открыто: {len(wins)}"

        if user_lower.startswith("обучить:"):
            parts = user_lower.split("обучить:", 1)[1].strip()
            if ":" in parts:
                q, a = parts.split(":", 1)
                self._safe_add_knowledge(q.strip(), a.strip(), "manual")
                return f"✅ Запомнил."

        if user_lower.startswith("найти в книгах:") or user_lower.startswith("библиотека"):
            self._ensure_indexer()
            if not self.indexer_loaded:
                return "Ошибка загрузки базы книг."

        if user_lower.startswith("найти в книгах:") or user_lower.startswith("поиск:"):
            query = user_lower.split(":", 1)[1].strip()
            if self.course_indexer:
                results = self.course_indexer.search(query, top_k=2)
                if results:
                    answer = f"🔍 Найдено по '{query}':\n"
                    for i, chunk in enumerate(results, 1):
                        preview = chunk['text'][:150] + "..."
                        answer += f"{i}. {preview}\n"
                    return answer
            return "Ничего не найдено."
        
        if user_lower in ["библиотека", "мои книги"]:
            if self.course_indexer:
                return f"📖 В базе: {len(self.course_indexer.chunks)} фрагментов."
            return "База книг не загружена (введите 'найти в книгах: ...' для загрузки)."

        if user_lower.startswith("найди в интернете:"):
            query = user_lower.split(":", 1)[1].strip()
            return self.web_searcher.search(query, force=True) or "Ничего не найдено."

        try:
            ctx = self.memory.get_recent_context(3) if self.memory else ""
            resp = self.dialog_system.get_response(user_input, context=ctx)
            
            if self.personality:
                resp = self.personality.format_response(resp, is_greeting=(user_lower in ['привет']), is_closing=(user_lower in ['пока']))
            
            generic_answers = ['анализирую контекст', 'учусь помогать', 'чем могу помочь']
            is_generic = any(g in resp.lower() for g in generic_answers) and len(user_input) > 10
            
            fallback_phrases = ['не уверен', 'не знаю', 'произошла ошибка', 'попробуйте переформулировать']
            is_fallback = any(phrase in resp.lower() for phrase in fallback_phrases)

            if is_fallback or is_generic:
                web_result = self.web_searcher.search(user_input)
                if web_result:
                    resp = f"🔍 Нашёл в сети:\n{web_result}"
                elif is_generic:
                    resp = f"Я пока не знаю ответа на '{user_input}'."
            
            if self.memory:
                self.memory.add_message('assistant', resp)
            return resp
            
        except Exception as e:
            return f"Ошибка: {e}"
        
    def start_monitoring(self):
        self.is_running = True
        self.window_monitor.start_session()
        
        def monitor_loop():
            while self.is_running:
                try: self.window_monitor.update_session()
                except: pass
                time.sleep(config.window_check_interval)
        
        def learn_loop():
            self.auto_learn_from_screen()
        
        threading.Thread(target=monitor_loop, daemon=True).start()
        threading.Thread(target=learn_loop, daemon=True).start()
        
    def stop(self):
        self.is_running = False
        try:
            self.dialog_system.save()
            self.rl_agent.save(config.models_dir / "rl_agent.pkl")
            if self.memory: self.memory.save()
            if self.course_indexer: self.course_indexer.save()
            self.web_searcher.save_cache()
            gc.collect()
        except Exception:
            pass
        
    def run(self):
        self.start_monitoring()
        app = AssistantWindow(self)
        app.root.protocol("WM_DELETE_WINDOW", lambda: (self.stop(), app.root.destroy()))
        app.run()

def setup_logging():
    logger.remove()
    logger.add(sys.stderr, format="{time:HH:mm:ss} | {message}", level="INFO")

def main():
    setup_logging()
    assistant = AIAssistant()
    signal.signal(signal.SIGINT, lambda s,f: (assistant.stop(), sys.exit(0)))
    try:
        assistant.run()
    except Exception:
        assistant.stop()

if __name__ == "__main__":
    main()