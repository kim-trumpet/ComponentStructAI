"""
Модуль мониторинга активных окон и приложений.
Использует psutil и pygetwindow для отслеживания активности.
"""
import psutil
import pygetwindow as gw
import pyautogui
from PIL import Image
import numpy as np
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass, asdict
from datetime import datetime
import time
from pathlib import Path
import joblib
from loguru import logger
from collections import deque

from config import config


@dataclass
class WindowInfo:
    """Информация об окне."""
    title: str
    app_name: str
    pid: int
    is_active: bool
    left: int
    top: int
    width: int
    height: int
    timestamp: datetime
    
    def to_dict(self) -> Dict:
        return asdict(self)


@dataclass
class ActivitySession:
    """Сессия активности пользователя."""
    start_time: datetime
    windows: List[WindowInfo]
    active_app: str
    duration_seconds: float = 0.0


class WindowMonitor:
    """Монитор активных окон."""
    
    def __init__(self):
        self.current_windows: List[WindowInfo] = []
        self.window_history: deque = deque(maxlen=config.max_windows_history)
        self.current_session: Optional[ActivitySession] = None
        self.session_start_time: Optional[datetime] = None
        
        # Статистика использования приложений
        self.app_usage: Dict[str, float] = {}  # app_name -> total_seconds
        
    def get_active_window(self) -> Optional[WindowInfo]:
        """Получить информацию об активном окне."""
        try:
            active = gw.getActiveWindow()
            if active is None:
                return None
                
            # Получаем процесс
            pid = None
            for proc in psutil.process_iter(['pid', 'name']):
                try:
                    if proc.info['name'] and active.title.lower() in proc.info['name'].lower():
                        pid = proc.info['pid']
                        break
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue
            
            window_info = WindowInfo(
                title=active.title,
                app_name=active.title.split(" - ")[-1] if " - " in active.title else active.title,
                pid=pid or 0,
                is_active=True,
                left=active.left,
                top=active.top,
                width=active.width,
                height=active.height,
                timestamp=datetime.now()
            )
            
            return window_info
            
        except Exception as e:
            logger.error(f"Error getting active window: {e}")
            return None
    
    def get_all_windows(self) -> List[WindowInfo]:
        """Получить все открытые окна."""
        windows = []
        try:
            all_windows = gw.getAllWindows()
            for win in all_windows:
                try:
                    window_info = WindowInfo(
                        title=win.title,
                        app_name=win.title.split(" - ")[-1] if " - " in win.title else win.title,
                        pid=0,
                        is_active=(win == gw.getActiveWindow()),
                        left=win.left,
                        top=win.top,
                        width=win.width,
                        height=win.height,
                        timestamp=datetime.now()
                    )
                    windows.append(window_info)
                except:
                    continue
        except Exception as e:
            logger.error(f"Error getting all windows: {e}")
            
        return windows
    
    def capture_window_content(self, window: Optional[WindowInfo] = None
                              ) -> Optional[Dict]:
        """Захватить содержимое окна (скриншот + текст если возможно)."""
        if window is None:
            window = self.get_active_window()
            
        if window is None:
            return None
            
        try:
            # Скриншот окна
            screenshot = pyautogui.screenshot(
                region=(window.left, window.top, window.width, window.height)
            )
            
            # Конвертация в numpy array для анализа
            screenshot_array = np.array(screenshot)
            
            # Простой анализ: преобладающие цвета, яркость
            mean_brightness = np.mean(screenshot_array)
            
            return {
                'window_info': window.to_dict(),
                'screenshot_size': screenshot.size,
                'mean_brightness': float(mean_brightness),
                'has_content': window.width > 0 and window.height > 0,
                'timestamp': datetime.now().isoformat()
            }
            
        except Exception as e:
            logger.error(f"Error capturing window content: {e}")
            return None
    
    def analyze_window_context(self, window: WindowInfo) -> Dict:
        """Анализировать контекст окна (тип приложения, активность)."""
        context = {
            'app_name': window.app_name,
            'title': window.title,
            'category': self._categorize_app(window.app_name),
            'is_productive': self._is_productive_app(window.app_name),
            'window_size': f"{window.width}x{window.height}",
            'is_maximized': window.width > 1000 and window.height > 700,
        }
        
        return context
    
    def _categorize_app(self, app_name: str) -> str:
        """Категоризировать приложение."""
        app_name_lower = app_name.lower()
        
        categories = {
            'browser': ['chrome', 'firefox', 'edge', 'browser', 'yandex'],
            'editor': ['notepad', 'word', 'writer', 'text', 'edit'],
            'ide': ['pycharm', 'vscode', 'visual studio', 'idea', 'eclipse'],
            'terminal': ['cmd', 'powershell', 'terminal', 'console', 'bash'],
            'media': ['vlc', 'media player', 'spotify', 'youtube'],
            'file_manager': ['explorer', 'files', 'total commander'],
            'communication': ['telegram', 'skype', 'zoom', 'discord', 'slack'],
        }
        
        for category, keywords in categories.items():
            if any(keyword in app_name_lower for keyword in keywords):
                return category
                
        return 'other'
    
    def _is_productive_app(self, app_name: str) -> bool:
        """Определить, является ли приложение продуктивным."""
        productive_keywords = [
            'word', 'excel', 'powerpoint', 'pycharm', 'vscode', 
            'visual studio', 'notepad', 'terminal', 'cmd', 'powershell',
            'chrome', 'firefox', 'edge'  # Браузеры могут быть как продуктивными, так и нет
        ]
        
        non_productive = ['game', 'steam', 'vlc', 'spotify', 'telegram', 'discord']
        
        app_lower = app_name.lower()
        
        if any(kw in app_lower for kw in non_productive):
            return False
        if any(kw in app_lower for kw in productive_keywords):
            return True
            
        return True  # По умолчанию считаем продуктивным
    
    def start_session(self) -> None:
        """Начать новую сессию отслеживания."""
        self.session_start_time = datetime.now()
        self.current_session = ActivitySession(
            start_time=self.session_start_time,
            windows=[],
            active_app=""
        )
        logger.info(f"Начата новая сессия: {self.session_start_time}")
    
    def update_session(self) -> None:
        """Обновить текущую сессию."""
        if self.current_session is None:
            self.start_session()
            return
            
        active_window = self.get_active_window()
        if active_window:
            self.current_session.windows.append(active_window)
            self.current_session.active_app = active_window.app_name
            
            # Обновление статистики
            if active_window.app_name in self.app_usage:
                self.app_usage[active_window.app_name] += config.window_check_interval
            else:
                self.app_usage[active_window.app_name] = config.window_check_interval
    
    def get_session_stats(self) -> Dict:
        """Получить статистику сессии."""
        if self.current_session is None:
            return {}
            
        duration = (datetime.now() - self.current_session.start_time).total_seconds()
        
        # Топ приложений
        top_apps = sorted(self.app_usage.items(), key=lambda x: x[1], reverse=True)[:5]
        
        # Категории приложений
        categories = {}
        for app_name in self.app_usage.keys():
            category = self._categorize_app(app_name)
            if category not in categories:
                categories[category] = 0
            categories[category] += self.app_usage[app_name]
        
        return {
            'duration_seconds': duration,
            'duration_formatted': self._format_duration(duration),
            'total_windows_tracked': len(self.current_session.windows),
            'top_apps': top_apps,
            'categories': categories,
            'productive_time': sum(
                time for app, time in self.app_usage.items() 
                if self._is_productive_app(app)
            )
        }
    
    @staticmethod
    def _format_duration(seconds: float) -> str:
        """Форматировать длительность."""
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        secs = int(seconds % 60)
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    
    def save_session(self, path: Optional[Path] = None) -> None:
        """Сохранить сессию."""
        if path is None:
            path = config.data_dir / f"session_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pkl"
            
        if self.current_session:
            self.current_session.duration_seconds = (
                datetime.now() - self.current_session.start_time
            ).total_seconds()
            
            joblib.dump({
                'session': self.current_session,
                'app_usage': self.app_usage,
            }, path)
            logger.info(f"Сессия сохранена: {path}")
    
    def get_productivity_report(self) -> str:
        """Сгенерировать отчет о продуктивности."""
        stats = self.get_session_stats()
        
        if not stats:
            return "Нет данных о сессии"
            
        productive_time = stats.get('productive_time', 0)
        total_time = stats['duration_seconds']
        productivity_ratio = (productive_time / total_time * 100) if total_time > 0 else 0
        
        report = f"""
=== Отчет о продуктивности ===
Время сессии: {stats['duration_formatted']}
Продуктивное время: {self._format_duration(productive_time)}
Уровень продуктивности: {productivity_ratio:.1f}%

Топ приложений:
"""
        for app, time in stats['top_apps']:
            report += f"  - {app}: {self._format_duration(time)}\n"
            
        report += "\nРаспределение по категориям:\n"
        for category, time in stats.get('categories', {}).items():
            report += f"  - {category}: {self._format_duration(time)}\n"
            
        return report


class WindowManager:
    """Управление окнами (минимизация, переключение и т.д.)."""
    
    @staticmethod
    def minimize_all_except(except_titles: List[str] = None) -> int:
        """Минимизировать все окна кроме указанных."""
        except_titles = except_titles or []
        minimized = 0
        
        for window in gw.getAllWindows():
            if not any(title.lower() in window.title.lower() for title in except_titles):
                try:
                    window.minimize()
                    minimized += 1
                except:
                    continue
                    
        return minimized
    
    @staticmethod
    def focus_window(title_contains: str) -> bool:
        """Сфокусировать окно по заголовку."""
        try:
            windows = gw.getWindowsWithTitle(title_contains)
            if windows:
                windows[0].activate()
                return True
        except:
            pass
        return False
    
    @staticmethod
    def get_window_list() -> List[str]:
        """Получить список всех окон."""
        return [w.title for w in gw.getAllWindows() if w.title]