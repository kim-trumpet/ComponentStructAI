"""
Конфигурация AI Assistant для системы с ограниченными ресурсами.
Optimized for: Intel i3-8100, 8GB RAM, Intel UHD 630
"""
from dataclasses import dataclass
from pathlib import Path
import torch
from typing import Optional


@dataclass
class SystemConfig:
    """Конфигурация системы."""
    
    # Пути
    base_dir: Path = Path(__file__).parent
    data_dir: Path = base_dir / "data"
    models_dir: Path = base_dir / "models"
    logs_dir: Path = base_dir / "logs"
    
    # Параметры обучения
    random_state: int = 42
    max_memory_mb: int = 6000  # Оставляем 2GB для системы
    batch_size: int = 16
    learning_rate: float = 1e-4
    max_epochs: int = 50
    early_stopping_patience: int = 5
    
    # Параметры устройства
    @property
    def device(self) -> torch.device:
        """Автоматический выбор устройства."""
        if torch.cuda.is_available():
            return torch.device("cuda")
        elif torch.backends.mps.is_available():
            return torch.device("mps")
        return torch.device("cpu")
    
    # Параметры модели
    embedding_dim: int = 128  # Уменьшено для экономии памяти
    hidden_dim: int = 256
    max_seq_length: int = 128
    
    # Параметры окон
    window_check_interval: float = 2.0  # секунды
    max_windows_history: int = 100
    
    # Параметры обучения с подкреплением
    learning_rate_rl: float = 0.01
    discount_factor: float = 0.95
    
    def __post_init__(self):
        """Создание директорий."""
        for dir_path in [self.data_dir, self.models_dir, self.logs_dir]:
            dir_path.mkdir(parents=True, exist_ok=True)


# Глобальная конфигурация
config = SystemConfig()