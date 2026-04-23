"""
Парсер чисел и таблиц. Оптимизирован для финансовых интерфейсов (1С, Excel, отчёты).
"""
import re
from typing import List, Dict, Optional
from loguru import logger

class NumberParser:
    def __init__(self):  # ✅ Исправлено: добавлено 'self'
        # Числа с пробелами-разделителями тысяч и запятой/точкой как десятичным знаком
        self.num_pattern = re.compile(r'[-+]?\d[\d\s]*[.,]?\d*')
        self.currency_pattern = re.compile(r'(руб|₽|\$|€|USD|EUR|тенге)', re.IGNORECASE)

    def clean_number(self, text: str) -> Optional[float]:
        """Преобразует русскоформатированную строку в float."""
        if not text:
            return None
        cleaned = text.replace(' ', '').replace(',', '.')
        try:
            return float(cleaned)
        except ValueError:
            return None

    def extract_numbers(self, text: str) -> List[Dict]:
        """Извлекает все числа с контекстом."""
        results = []
        for match in self.num_pattern.finditer(text):
            raw = match.group(0).strip()
            val = self.clean_number(raw)
            if val is not None and abs(val) > 1e-9:  # Игнорируем нули
                start = max(0, match.start() - 20)
                end = min(len(text), match.end() + 20)
                context = text[start:end].strip()
                results.append({
                    'value': val,
                    'raw': raw,
                    'context': context,
                    'is_currency': bool(self.currency_pattern.search(context))
                })
        return results

    def extract_table_rows(self, text: str) -> List[List[float]]:
        """Парсит строки, похожие на таблицы (минимум 2 числа в строке)."""
        rows = []
        for line in text.split('\n'):
            # Находим все числа в строке
            nums = [self.clean_number(m.group(0)) for m in self.num_pattern.finditer(line)]
            # Убираем None
            nums = [n for n in nums if n is not None]
            # Оставляем только строки с 2+ числами
            if len(nums) >= 2:
                rows.append(nums)
        return rows