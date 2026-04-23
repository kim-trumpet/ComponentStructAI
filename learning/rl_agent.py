"""
Простой RL-агент для обучения на действиях пользователя.
Использует Q-learning для запоминания полезных действий.
"""
import numpy as np
from typing import Dict, List, Tuple, Optional
from collections import defaultdict
import joblib
from pathlib import Path
from loguru import logger
from dataclasses import dataclass
from enum import Enum

from config import config


class ActionType(Enum):
    """Типы действий."""
    OPEN_APP = "open_app"
    CLOSE_WINDOW = "close_window"
    MINIMIZE_WINDOW = "minimize_window"
    SWITCH_WINDOW = "switch_window"
    TAKE_BREAK = "take_break"
    ORGANIZE_WINDOWS = "organize_windows"
    SUGGEST_APP = "suggest_app"


@dataclass
class State:
    """Состояние системы."""
    active_app: str
    time_of_day: str  # morning, afternoon, evening, night
    day_of_week: str
    session_duration: float
    productivity_score: float
    
    def to_tuple(self) -> Tuple:
        return (
            self.active_app,
            self.time_of_day,
            self.day_of_week,
            int(self.session_duration // 600),  # Группируем по 10 минут
            int(self.productivity_score // 20)   # Группируем по 20%
        )


class QLearningAgent:
    """Q-learning агент для обучения помощника."""
    
    def __init__(self, learning_rate: float = 0.1, discount_factor: float = 0.95,
                 epsilon: float = 0.1):
        self.q_table: Dict[Tuple, Dict[ActionType, float]] = defaultdict(
            lambda: defaultdict(float)
        )
        self.learning_rate = learning_rate
        self.discount_factor = discount_factor
        self.epsilon = epsilon  # Exploration rate
        
        self.actions_taken: List[Tuple[State, ActionType, float, State]] = []
        
    def get_action(self, state: State, available_actions: List[ActionType]
                  ) -> ActionType:
        """Выбрать действие (epsilon-greedy)."""
        if np.random.random() < self.epsilon:
            # Exploration: случайное действие
            return np.random.choice(available_actions)
        else:
            # Exploitation: лучшее действие из Q-table
            state_key = state.to_tuple()
            q_values = self.q_table[state_key]
            
            if not q_values:
                return np.random.choice(available_actions)
                
            # Возвращаем действие с максимальным Q-value из доступных
            available_q = {
                action: q_values.get(action, 0.0) 
                for action in available_actions
            }
            return max(available_q, key=available_q.get)
    
    def update(self, state: State, action: ActionType, reward: float, 
               next_state: State) -> None:
        """Обновить Q-table."""
        state_key = state.to_tuple()
        next_state_key = next_state.to_tuple()
        
        # Текущее Q-value
        current_q = self.q_table[state_key][action]
        
        # Максимальное Q-value для следующего состояния
        next_max_q = max(self.q_table[next_state_key].values(), default=0.0)
        
        # Q-learning update
        new_q = current_q + self.learning_rate * (
            reward + self.discount_factor * next_max_q - current_q
        )
        
        self.q_table[state_key][action] = new_q
        
        # Сохранение опыта
        self.actions_taken.append((state, action, reward, next_state))
        
    def get_reward(self, action: ActionType, context: Dict) -> float:
        """Вычислить награду за действие."""
        reward = 0.0
        
        # Положительная награда за продуктивные действия
        if action == ActionType.OPEN_APP and context.get('is_productive_app', False):
            reward += 1.0
            
        if action == ActionType.SWITCH_WINDOW and context.get('switched_to_productive', False):
            reward += 0.5
            
        if action == ActionType.TAKE_BREAK and context.get('user_was_tired', False):
            reward += 2.0
            
        # Отрицательная награда за отвлекающие действия в рабочее время
        if action == ActionType.OPEN_APP and not context.get('is_productive_app', True):
            if context.get('is_work_hours', True):
                reward -= 0.5
                
        # Награда за организацию окон
        if action == ActionType.ORGANIZE_WINDOWS:
            reward += 0.3
            
        return reward
    
    def save(self, path: Path) -> None:
        """Сохранить агента."""
        joblib.dump({
            'q_table': dict(self.q_table),
            'actions_taken': self.actions_taken,
        }, path)
        logger.info(f"RL агент сохранен: {path}")
        
    def load(self, path: Path) -> None:
        """Загрузить агента."""
        if path.exists():
            data = joblib.load(path)
            self.q_table = defaultdict(lambda: defaultdict(float), data['q_table'])
            self.actions_taken = data['actions_taken']
            logger.info(f"RL агент загружен: {path}")


class ActionRecommender:
    """Рекомендатель действий на основе контекста."""
    
    def __init__(self, agent: QLearningAgent):
        self.agent = agent
        
    def get_recommendations(self, state: State, context: Dict
                           ) -> List[Tuple[ActionType, float, str]]:
        """Получить рекомендации действий."""
        available_actions = self._get_available_actions(context)
        
        recommendations = []
        for action in available_actions:
            state_key = state.to_tuple()
            q_value = self.agent.q_table[state_key].get(action, 0.0)
            explanation = self._explain_action(action, context)
            recommendations.append((action, q_value, explanation))
            
        # Сортировка по Q-value
        recommendations.sort(key=lambda x: x[1], reverse=True)
        return recommendations[:3]  # Топ-3 рекомендации
    
    def _get_available_actions(self, context: Dict) -> List[ActionType]:
        """Определить доступные действия."""
        actions = [ActionType.SWITCH_WINDOW, ActionType.MINIMIZE_WINDOW]
        
        if context.get('session_duration', 0) > 3600:  # Больше часа
            actions.append(ActionType.TAKE_BREAK)
            
        if context.get('many_windows_open', False):
            actions.append(ActionType.ORGANIZE_WINDOWS)
            
        if context.get('suggested_apps'):
            actions.append(ActionType.SUGGEST_APP)
            
        return actions
    
    def _explain_action(self, action: ActionType, context: Dict) -> str:
        """Объяснить почему рекомендуется действие."""
        explanations = {
            ActionType.OPEN_APP: "Открыть приложение для работы",
            ActionType.CLOSE_WINDOW: "Закрыть ненужное окно",
            ActionType.MINIMIZE_WINDOW: "Минимизировать окно для фокуса",
            ActionType.SWITCH_WINDOW: "Переключиться на другое окно",
            ActionType.TAKE_BREAK: "Сделать перерыв (вы работаете давно)",
            ActionType.ORGANIZE_WINDOWS: "Организовать окна на рабочем столе",
            ActionType.SUGGEST_APP: "Предложить приложение для текущей задачи"
        }
        return explanations.get(action, "Выполнить действие")


class ProductivityAnalyzer:
    """Анализ продуктивности пользователя."""
    
    def __init__(self):
        self.productivity_patterns: Dict[str, List[float]] = defaultdict(list)
        
    def analyze_session(self, window_history: List, app_usage: Dict
                       ) -> Dict:
        """Анализировать сессию."""
        total_time = sum(app_usage.values())
        if total_time == 0:
            return {'productivity_score': 0, 'insights': []}
            
        # Подсчет продуктивного времени
        productive_time = sum(
            time for app, time in app_usage.items()
            if self._is_productive_app(app)
        )
        
        productivity_score = (productive_time / total_time) * 100
        
        # Инсайты
        insights = []
        
        if productivity_score < 50:
            insights.append("Низкая продуктивность. Рекомендуется минимизировать отвлекающие приложения.")
            
        top_distracting = self._get_top_distracting_apps(app_usage)
        if top_distracting:
            insights.append(f"Основные отвлекающие факторы: {', '.join(top_distracting[:3])}")
            
        # Сохранение паттерна
        hour = window_history[-1].timestamp.hour if window_history else 12
        self.productivity_patterns[f"hour_{hour}"].append(productivity_score)
        
        return {
            'productivity_score': productivity_score,
            'productive_time': productive_time,
            'total_time': total_time,
            'insights': insights,
            'top_apps': sorted(app_usage.items(), key=lambda x: x[1], reverse=True)[:5]
        }
    
    @staticmethod
    def _is_productive_app(app_name: str) -> bool:
        """Проверить, продуктивное ли приложение."""
        productive = [
            'pycharm', 'vscode', 'visual studio', 'word', 'excel', 
            'powerpoint', 'notepad', 'terminal', 'cmd', 'powershell'
        ]
        distracting = [
            'game', 'steam', 'vlc', 'spotify', 'telegram', 'discord', 
            'youtube', 'facebook', 'instagram'
        ]
        
        app_lower = app_name.lower()
        
        if any(d in app_lower for d in distracting):
            return False
        if any(p in app_lower for p in productive):
            return True
        return True  # По умолчанию считаем продуктивным
    
    @staticmethod
    def _get_top_distracting_apps(app_usage: Dict) -> List[str]:
        """Получить топ отвлекающих приложений."""
        distracting_apps = [
            app for app in app_usage.keys()
            if not ProductivityAnalyzer._is_productive_app(app)
        ]
        
        return sorted(
            distracting_apps,
            key=lambda x: app_usage.get(x, 0),
            reverse=True
        )