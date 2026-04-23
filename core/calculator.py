"""
Движок арифметики и анализа данных.
"""
import re
from typing import List, Optional
from loguru import logger

class Calculator:
    def __init__(self):
        self.intents = {
            'sum': ['сумма', 'посчитай', 'сколько всего', 'итого', 'сложи', 'общая сумма'],
            'diff': ['разница', 'разность', 'на сколько', 'сколько больше', 'дельта'],
            'avg': ['среднее', 'в среднем', 'средняя'],
            'count': ['сколько чисел', 'количество', 'сколько строк'],
            'max': ['максимум', 'наибольшее', 'макс', 'самое большое'],
            'min': ['минимум', 'наименьшее', 'мин', 'самое маленькое'],
            'percent': ['процент', 'доля', 'какая часть']
        }

    def detect_intent(self, query: str) -> Optional[str]:
        q = query.lower()
        for intent, words in self.intents.items():
            if any(w in q for w in words):
                return intent
        return None

    def compute(self, intent: str, numbers: List[float], query: str = "") -> str:
        if not numbers:
            return "Я не нашёл чисел для вычислений. Попробуйте: 'прочитай экран' или '1С анализ'."

        try:
            if intent == 'sum':
                res = sum(numbers)
            elif intent == 'diff':
                res = max(numbers) - min(numbers) if len(numbers) >= 2 else numbers[0]
            elif intent == 'avg':
                res = sum(numbers) / len(numbers)
            elif intent == 'count':
                res = len(numbers)
            elif intent == 'max':
                res = max(numbers)
            elif intent == 'min':
                res = min(numbers)
            elif intent == 'percent':
                match = re.search(r'(\d[\d\s.,]*)\s*(?:процент|%)?\s*(?:от|из)\s*(\d[\d\s.,]*)', query.lower())
                if match:
                    p = self._parse_num(match.group(1))
                    total = self._parse_num(match.group(2))
                    res = (p / total * 100) if total else 0
                else:
                    res = (numbers[0] / sum(numbers) * 100) if sum(numbers) else 0
            else:
                return "🤔 Не понял задачу. Попробуйте: сумма, разница, среднее, максимум, минимум, процент."

            # Форматирование под русский стандарт
            formatted = f"{res:,.2f}".replace(',', ' ').replace('.', ',')
            if formatted.endswith(',00'):
                formatted = formatted[:-3]
                
            labels = {
                'sum': 'Сумма', 'diff': 'Разница', 'avg': 'Среднее', 
                'count': 'Количество', 'max': 'Максимум', 'min': 'Минимум', 'percent': 'Доля'
            }
            return f"📊 {labels.get(intent, 'Результат')}: {formatted}"
            
        except Exception as e:
            logger.error(f"Calc error: {e}")
            return "⚠️ Ошибка вычисления. Проверьте корректность данных."

    def _parse_num(self, txt: str) -> float:
        return float(txt.replace(' ', '').replace(',', '.'))