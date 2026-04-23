"""
Модуль для чтения текста с экрана и из окон.
Использует OCR для распознавания текста на изображениях.
"""
import pytesseract
import cv2
import numpy as np
from PIL import Image
import pygetwindow as gw
import pyautogui
import mss
from pathlib import Path
from typing import Optional, Dict, List, Tuple
from datetime import datetime
from loguru import logger
import re

try:
    import easyocr
    EASYOCR_AVAILABLE = True
except ImportError:
    EASYOCR_AVAILABLE = False
    logger.warning("EasyOCR не установлен. Используем только pytesseract.")

from config import config


class ScreenTextReader:
    """Чтение текста с экрана и окон."""
    
    def __init__(self):
        self.pytesseract_cmd = r'C:\Program Files\Tesseract-OCR\tesseract.exe'
        pytesseract.pytesseract.tesseract_cmd = self.pytesseract_cmd
        
        if EASYOCR_AVAILABLE:
            try:
                self.easyocr_reader = easyocr.Reader(['ru', 'en'], gpu=False)
            except:
                self.easyocr_reader = None
        else:
            self.easyocr_reader = None
            
        self.extracted_texts: List[Dict] = []
        
    def capture_window_screenshot(self, window_title: Optional[str] = None) -> Optional[np.ndarray]:
        """Сделать скриншот окна."""
        try:
            if window_title:
                windows = gw.getWindowsWithTitle(window_title)
                if windows:
                    window = windows[0]
                    screenshot = pyautogui.screenshot(
                        region=(window.left, window.top, window.width, window.height)
                    )
                    return np.array(screenshot)
            else:
                # Скриншот всего экрана
                screenshot = pyautogui.screenshot()
                return np.array(screenshot)
        except Exception as e:
            logger.error(f"Ошибка при создании скриншота: {e}")
            return None
    
    def extract_text_from_image(self, image: np.ndarray, use_easyocr: bool = True) -> str:
        """Извлечь текст из изображения."""
        try:
            # Конвертация в PIL
            pil_image = Image.fromarray(image)
            
            text = ""
            
            # Попробуем EasyOCR (лучше качество)
            if use_easyocr and self.easyocr_reader:
                try:
                    results = self.easyocr_reader.readtext(image)
                    text = " ".join([result[1] for result in results])
                except Exception as e:
                    logger.warning(f"EasyOCR ошибка: {e}, используем pytesseract")
            
            # Fallback на pytesseract
            if not text:
                # Конвертация в grayscale для лучшей точности
                if len(image.shape) == 3:
                    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
                else:
                    gray = image
                
                # Бинаризация
                _, thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
                
                # Распознавание
                text = pytesseract.image_to_string(thresh, lang='rus+eng')
            
            return text.strip()
            
        except Exception as e:
            logger.error(f"Ошибка OCR: {e}")
            return ""
    
    def extract_text_from_active_window(self) -> Optional[Dict]:
        """Извлечь текст из активного окна."""
        try:
            active_window = gw.getActiveWindow()
            if not active_window:
                return None
            
            # Скриншот окна
            screenshot = pyautogui.screenshot(
                region=(active_window.left, active_window.top, 
                       active_window.width, active_window.height)
            )
            image = np.array(screenshot)
            
            # Извлечение текста
            text = self.extract_text_from_image(image)
            
            if text:
                result = {
                    'window_title': active_window.title,
                    'text': text,
                    'timestamp': datetime.now(),
                    'source': 'window'
                }
                self.extracted_texts.append(result)
                
                # Сохранение последних 100 записей
                if len(self.extracted_texts) > 100:
                    self.extracted_texts.pop(0)
                
                return result
            
            return None
            
        except Exception as e:
            logger.error(f"Ошибка извлечения текста из окна: {e}")
            return None
    
    def extract_text_from_region(self, left: int, top: int, width: int, height: int) -> str:
        """Извлечь текст из области экрана."""
        try:
            screenshot = pyautogui.screenshot(region=(left, top, width, height))
            image = np.array(screenshot)
            return self.extract_text_from_image(image)
        except Exception as e:
            logger.error(f"Ошибка извлечения текста из области: {e}")
            return ""
    
    def save_screenshot(self, path: Optional[Path] = None) -> Optional[Path]:
        """Сохранить скриншот экрана."""
        try:
            if path is None:
                path = config.data_dir / f"screenshot_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
            
            screenshot = pyautogui.screenshot()
            screenshot.save(path)
            logger.info(f"Скриншот сохранен: {path}")
            return path
        except Exception as e:
            logger.error(f"Ошибка сохранения скриншота: {e}")
            return None
    
    def get_learning_candidates(self) -> List[Dict]:
        """Получить кандидаты на обучение (текст из окон)."""
        candidates = []
        
        for item in self.extracted_texts[-10:]:  # Последние 10 записей
            text = item['text']
            
            # Ищем паттерны вопрос-ответ
            # Например: "Вопрос: ... Ответ: ..." или "Q: ... A: ..."
            patterns = [
                r'(?:вопрос|вопрос|q|q)[:\s]+(.+?)(?:ответ|ответ|a|a)[:\s]+(.+?)(?=\n\n|\Z)',
                r'([А-Яа-яA-Za-z0-9\s]{10,100}\?)\s*([А-Яа-яA-Za-z0-9\s]{10,500})',
            ]
            
            for pattern in patterns:
                matches = re.findall(pattern, text, re.IGNORECASE | re.DOTALL)
                for match in matches:
                    if isinstance(match, tuple) and len(match) == 2:
                        question, answer = match
                        candidates.append({
                            'question': question.strip(),
                            'answer': answer.strip(),
                            'source': item['window_title'],
                            'timestamp': item['timestamp']
                        })
        
        return candidates
    
    def extract_code_from_window(self) -> Optional[str]:
        """Извлечь код из окна (для IDE и редакторов)."""
        try:
            active_window = gw.getActiveWindow()
            if not active_window:
                return None
            
            # Проверяем, это IDE или редактор
            ide_keywords = ['visual studio', 'pycharm', 'vscode', 'notepad', 'editor']
            window_title = active_window.title.lower()
            
            if not any(kw in window_title for kw in ide_keywords):
                return None
            
            screenshot = pyautogui.screenshot(
                region=(active_window.left, active_window.top,
                       active_window.width, active_window.height)
            )
            image = np.array(screenshot)
            
            # Извлечение текста
            text = self.extract_text_from_image(image, use_easyocr=False)
            
            # Фильтрация - оставляем только строки похожие на код
            code_lines = []
            for line in text.split('\n'):
                line = line.strip()
                if line and (any(c in line for c in '{}[]();=') or 
                            line.startswith(('def ', 'class ', 'import ', 'from ', '#', '//'))):
                    code_lines.append(line)
            
            return '\n'.join(code_lines) if code_lines else None
            
        except Exception as e:
            logger.error(f"Ошибка извлечения кода: {e}")
            return None


class WindowTextExtractor:
    """Извлечение текста из окон Windows (более продвинутый метод)."""
    
    @staticmethod
    def get_window_text(window_title: str) -> Optional[str]:
        """Получить текст из окна (работает не для всех приложений)."""
        try:
            import pywinauto
            from pywinauto import application
            
            app = application.Application().connect(title_re=window_title)
            window = app.top_window()
            
            # Пробуем разные методы получения текста
            try:
                text = window.window_text()
                if text and len(text) > 10:
                    return text
            except:
                pass
            
            # Для текстовых полей
            try:
                texts = []
                for child in window.children():
                    try:
                        child_text = child.window_text()
                        if child_text and len(child_text) > 5:
                            texts.append(child_text)
                    except:
                        continue
                
                if texts:
                    return '\n'.join(texts)
            except:
                pass
                
            return None
            
        except ImportError:
            logger.warning("pywinauto не установлен")
            return None
        except Exception as e:
            logger.error(f"Ошибка получения текста окна: {e}")
            return None