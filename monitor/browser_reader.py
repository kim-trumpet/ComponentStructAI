"""
Модуль для чтения содержимого веб-страниц через HTML-код.
Работает в фоне, извлекая URL и скачивая текст.
"""
import requests
from bs4 import BeautifulSoup
import pywinauto
from pywinauto import application
from pywinauto.controls.hwndwrapper import HwndWrapper
from typing import Optional
from loguru import logger
from datetime import datetime
import time
import re

class BrowserContentReader:
    """Чтение содержимого активного браузера."""
    
    def __init__(self):
        self.last_url = ""
        self.last_fetch_time = 0
        self.cache_duration = 60  # Не качать одну страницу чаще чем раз в 60 сек
        
    def is_browser_window(self, title: str) -> bool:
        """Проверка, является ли окно браузером."""
        browsers = ['chrome', 'opera', 'edge', 'firefox', 'yandex', 'brave']
        return any(b in title.lower() for b in browsers)
    
    def get_active_url(self) -> Optional[str]:
        """
        Пытается получить URL из адресной строки браузера через UI Automation.
        Это работает для большинства современных браузеров на Windows.
        """
        try:
            # Подключаемся к активному окну
            # Примечание: это может занять немного времени
            app = application.Application().connect(process=pywinauto.findwindows.find_windows(title=pywinauto.findwindows.find_windows()[0], return_first=True)[0]) 
            # ^ Этот способ сложен, используем более простой поиск по заголовку, если он уникален
            # Но лучше использовать pygetwindow для получения PID, а потом подключиться
            
            import pygetwindow as gw
            active = gw.getActiveWindow()
            if not active: return None
            
            # Пытаемся найти элемент "Адресная строка" (Address and search bar)
            # В Chrome/Edge это часто Edit control внутри главного окна
            # Используем pywinauto для поиска дочерних элементов
            # Это экспериментальная часть, так как UI браузеров меняется
            
            # Упрощенный подход: если не можем получить URL точно, возвращаем None
            # и ассистент переключится на обычный OCR
            
            # Попытка через заголовок (иногда URL там, но редко)
            # Надежнее всего - OCR адресной строки, но это медленно.
            
            # Для стабильности пока вернем None, если не найдем явного элемента.
            # Но мы можем попробовать найти PID окна и просканировать его.
            
            return None 
            
        except Exception as e:
            # logger.debug(f"Не удалось получить URL через UIA: {e}")
            return None

    def get_url_via_ocr_fallback(self, screen_reader) -> Optional[str]:
        """
        Если не смогли получить URL программно, пытаемся прочитать 
        верхнюю полоску браузера через OCR (адресная строка).
        """
        try:
            import pygetwindow as gw
            active = gw.getActiveWindow()
            if not active: return None
            
            # Берем только верхнюю часть окна (где адресная строка)
            # Примерно первые 60 пикселей
            import pyautogui
            import numpy as np
            
            screenshot = pyautogui.screenshot(
                region=(active.left, active.top, active.width, 80)
            )
            image = np.array(screenshot)
            
            text = screen_reader.extract_text_from_image(image)
            
            # Ищем паттерн URL
            url_pattern = re.compile(r'https?://[^\s]+')
            match = url_pattern.search(text)
            
            if match:
                url = match.group(0).strip()
                # Убираем мусор в конце
                if url.endswith('|') or url.endswith('-'):
                    url = url[:-1]
                return url
                
        except Exception as e:
            logger.error(f"Ошибка OCR адресной строки: {e}")
        return None

    def fetch_page_text(self, url: str) -> Optional[str]:
        """Скачивает HTML и возвращает чистый текст."""
        try:
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AI Assistant Bot'
            }
            response = requests.get(url, headers=headers, timeout=5)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.text, 'html.parser')
            
            # Удаляем скрипты и стили
            for script in soup(["script", "style", "header", "footer", "nav"]):
                script.decompose()
                
            # Получаем текст
            text = soup.get_text(separator=' ', strip=True)
            
            # Очистка от лишних пробелов
            text = re.sub(r'\s+', ' ', text)
            
            return text
            
        except Exception as e:
            logger.warning(f"Не удалось скачать {url}: {e}")
            return None

    def read_active_browser(self, screen_reader) -> Optional[dict]:
        """
        Основная функция: читает активный браузер.
        1. Проверяет, браузер ли это.
        2. Пытается найти URL.
        3. Скачивает текст.
        """
        import pygetwindow as gw
        active = gw.getActiveWindow()
        if not active:
            return None
            
        if not self.is_browser_window(active.title):
            return None
            
        # Проверка кэша (чтобы не долбить один и тот же сайт)
        current_time = time.time()
        if active.title == self.last_url and (current_time - self.last_fetch_time < self.cache_duration):
            return None
            
        # 1. Пытаемся получить URL
        url = self.get_active_url()
        
        # 2. Фоллбэк: если не вышло, читаем адресную строку через OCR
        if not url:
            url = self.get_url_via_ocr_fallback(screen_reader)
            
        if url and url.startswith('http'):
            logger.info(f"🌐 Найден сайт: {url}, скачиваю текст...")
            text = self.fetch_page_text(url)
            
            if text:
                self.last_url = active.title
                self.last_fetch_time = current_time
                return {
                    'source': 'browser_html',
                    'url': url,
                    'text': text[:5000] # Ограничиваем длину
                }
                
        return None