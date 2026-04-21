"""Пайплайн подготовки данных: очистка, разметка, токенизация, сплит."""
import re
import json
import random
from pathlib import Path
from typing import Dict, List, Tuple

import pandas as pd
from datasets import Dataset, DatasetDict
from loguru import logger
from omegaconf import OmegaConf
from transformers import AutoTokenizer

# Фиксация seed для воспроизводимости
SEED = 42
random.seed(SEED)

class DataEngine:
    """Класс для парсинга сырых текстов и создания Instruction-Tuning датасета."""
    
    def __init__(self, cfg: OmegaConf, tokenizer: AutoTokenizer) -> None:
        self.cfg = cfg
        self.tokenizer = tokenizer
        self.raw_path = Path(cfg.paths.raw_data)
        self.out_path = Path(cfg.paths.processed_data)

    @staticmethod
    def _clean_text(text: str) -> str:
        """Нормализация строки: удаление лишних пробелов и не-ASCII артефактов."""
        return re.sub(r'\s+', ' ', text).strip()

    def _parse_to_json(self, raw: str) -> Dict[str, str]:
        """Эвристический парсер для генерации Ground Truth. В продакшене заменяется на ручной лейблинг."""
        parts = [p.strip() for p in raw.split('/') if p.strip()]
        return {
            "name": parts[0] if len(parts) > 0 else "N/A",
            "part_number": parts[1] if len(parts) > 1 else "N/A",
            "manufacturer": parts[-1] if len(parts) > 2 else "Unknown",
            "quantity": parts[-2] if len(parts) > 3 else "0"
        }

    def build_dataset(self) -> DatasetDict:
        """Загрузка, очистка, форматирование и разделение на train/val."""
        logger.info("Инициализация пайплайна данных...")
        if not self.raw_path.exists():
            raise FileNotFoundError(f"Файл {self.raw_path} не найден. Создайте sample в data/raw_components.txt")

        records = []
        with open(self.raw_path, 'r', encoding='utf-8') as f:
            for line in f:
                cleaned = self._clean_text(line)
                if not cleaned: continue
                gt = self._parse_to_json(cleaned)
                records.append({
                    "instruction": "Извлеки структуру компонента из текста. Верни строго валидный JSON.",
                    "input": cleaned,
                    "output": json.dumps(gt, ensure_ascii=False, indent=2)
                })

        # Сохранение в JSONL для отладки
        with open(self.out_path, 'w', encoding='utf-8') as f:
            for rec in records:
                f.write(json.dumps(rec, ensure_ascii=False) + '\n')

        # Сплит 80/20
        hf_dataset = Dataset.from_pandas(pd.DataFrame(records))
        split = hf_dataset.train_test_split(test_size=0.2, seed=SEED)
        logger.success(f"Датасет создан: train={len(split['train'])}, val={len(split['test'])}")
        return split

    def tokenize(self, dataset: DatasetDict) -> DatasetDict:
        """Токенизация с masking labels для causal LM."""
        def format_sample(examples: Dict[str, List[str]]) -> Dict[str, List[int]]:
            prompts = [f"### Instruction:\n{i}\n### Input:\n{inp}\n### Response:\n" 
                       for i, inp in zip(examples['instruction'], examples['input'])]
            targets = [out for out in examples['output']]
            
            model_inputs = self.tokenizer(
                prompts, truncation=True, padding="max_length", 
                max_length=self.cfg.train.max_length, return_tensors=None
            )
            labels = self.tokenizer(
                targets, truncation=True, padding="max_length", 
                max_length=self.cfg.train.max_length, return_tensors=None
            )
            
            # Masking: игнорируем промпт при расчете loss
            prompt_ids = self.tokenizer(prompts, truncation=True, padding="max_length", max_length=self.cfg.train.max_length)["input_ids"]
            model_inputs["labels"] = []
            for lbl, pid in zip(labels["input_ids"], prompt_ids):
                masked = [-100 if pid[i] != self.tokenizer.pad_token_id else -100 for i in range(len(pid))]
                model_inputs["labels"].append(masked + lbl[len(pid):] if len(lbl) > len(pid) else lbl)
            return model_inputs

        return dataset.map(format_sample, batched=True, remove_columns=dataset["train"].column_names)