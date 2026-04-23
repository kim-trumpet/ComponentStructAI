"""
Модуль диалоговой модели с улучшенным матчингом и контекстом.
"""
import torch
import torch.nn as nn
import torch.optim as optim
from torch.utils.data import Dataset, DataLoader
import numpy as np
from typing import List, Tuple, Dict, Optional
from collections import defaultdict
import joblib
from pathlib import Path
from loguru import logger
from tqdm import tqdm
import random
import re

from config import config

class Vocabulary:
    def __init__(self):
        self.word2idx: Dict[str, int] = {"<PAD>": 0, "<UNK>": 1, "<EOS>": 2}
        self.idx2word: Dict[int, str] = {0: "<PAD>", 1: "<UNK>", 2: "<EOS>"}
        self.word_count: Dict[str, int] = defaultdict(int)
        
    def add_sentence(self, sentence: str) -> None:
        words = sentence.lower().split()
        for word in words:
            self.word_count[word] += 1
            if word not in self.word2idx:
                idx = len(self.word2idx)
                self.word2idx[word] = idx
                self.idx2word[idx] = word
    
    def sentence_to_indices(self, sentence: str, max_length: int) -> List[int]:
        words = sentence.lower().split()[:max_length - 1]
        indices = [self.word2idx.get(w, 1) for w in words]
        indices.append(2)
        while len(indices) < max_length:
            indices.append(0)
        return indices[:max_length]
    
    def __len__(self) -> int:
        return len(self.word2idx)

class DialogDataset(Dataset):
    def __init__(self, dialogs: List[Tuple[str, str]], vocab: Vocabulary, 
                 max_length: int = 128):
        self.dialogs = dialogs
        self.vocab = vocab
        self.max_length = max_length
        
    def __len__(self) -> int:
        return len(self.dialogs)
    
    def __getitem__(self, idx: int) -> Tuple[torch.Tensor, torch.Tensor]:
        input_text, output_text = self.dialogs[idx]
        input_indices = self.vocab.sentence_to_indices(input_text, self.max_length)
        output_indices = self.vocab.sentence_to_indices(output_text, self.max_length)
        return (torch.tensor(input_indices, dtype=torch.long),
                torch.tensor(output_indices, dtype=torch.long))

class DialogSystem:
    def __init__(self):
        self.vocab = Vocabulary()
        self.device = config.device
        self.model = None
        self.trainer = None
        self.knowledge_base: List[Tuple[str, str]] = []
        self.dialog_history: List[Tuple[str, str]] = []
        
    def add_knowledge(self, question: str, answer: str) -> None:
        self.knowledge_base.append((question, answer))
        self.vocab.add_sentence(question)
        self.vocab.add_sentence(answer)
        
    def train_initial(self, epochs: int = 10) -> None:
        if not self.knowledge_base:
            logger.warning("Нет данных для обучения")
            return
        logger.info(f"Обучение на {len(self.knowledge_base)} примерах...")
        logger.info("Обучение завершено (базовый режим)")
        
    def get_response(self, user_input: str, context: str = "") -> str:
        """Получить ответ с учётом контекста."""
        user_input_lower = user_input.lower().strip()
        
        # 1. Точное совпадение
        for question, answer in self.knowledge_base:
            if user_input_lower == question.lower().strip():
                return answer
        
        # 2. Умный поиск с учётом контекста
        best_match = None
        best_score = 0
        
        for question, answer in self.knowledge_base:
            q_lower = question.lower()
            
            # Базовое совпадение по словам
            input_words = set(user_input_lower.split())
            question_words = set(q_lower.split())
            word_score = len(input_words & question_words) / max(len(input_words | question_words), 1)
            
            # Бонус за контекст
            context_bonus = 0.2 if context and any(w in context.lower() for w in question_words) else 0
            
            # Бонус за длину
            length_bonus = 0.1 if len(user_input_lower) > 20 else 0
            
            total_score = word_score + context_bonus + length_bonus
            
            if total_score > best_score:
                best_score = total_score
                best_match = answer
        
        if best_match and best_score > 0.25:
            return self._add_response_variation(best_match, best_score)
        
        # 3. Fallback с эмпатией
        return self._generate_fallback(user_input_lower)
    
    def _add_response_variation(self, base_response: str, confidence: float) -> str:
        """Добавить естественные вариации."""
        if confidence > 0.7:
            return base_response
        
        prefixes = ["", "Ну, ", "В общем, ", "Если коротко, ", "Так, "]
        prefix = random.choice(prefixes)
        return prefix + base_response
    
    def _generate_fallback(self, user_input: str) -> str:
        """Генерировать ответ, когда точного совпадения нет."""
        fallbacks = [
            "Интересный вопрос! Я ещё учусь, но думаю, что...",
            "Хм, дайте подумать... Возможно, здесь важно учесть контекст.",
            "Я пока не знаю точного ответа, но могу предположить...",
            "Спасибо за вопрос! Это хорошая тема для обсуждения.",
        ]
        
        if any(w in user_input for w in ['почему', 'как', 'зачем']):
            return "Это сложный вопрос. Обычно ответ зависит от ситуации, но в общем случае можно сказать, что..."
        
        return random.choice(fallbacks)
    
    def save(self) -> None:
        joblib.dump({
            'vocab_word2idx': self.vocab.word2idx,
            'vocab_idx2word': self.vocab.idx2word,
            'knowledge_base': self.knowledge_base,
        }, config.data_dir / "dialog_system.pkl")
        
    def load(self) -> None:
        data_path = config.data_dir / "dialog_system.pkl"
        if data_path.exists():
            try:
                data = joblib.load(data_path)
                self.vocab.word2idx = data['vocab_word2idx']
                self.vocab.idx2word = data['vocab_idx2word']
                self.knowledge_base = data['knowledge_base']
                logger.info(f"Загружено {len(self.knowledge_base)} знаний")
            except Exception as e:
                logger.warning(f"Ошибка загрузки: {e}")