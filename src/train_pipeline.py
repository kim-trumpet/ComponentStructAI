"""Тренировка: LoRA, AMP, Early Stopping, метрики валидации."""
import os
import json
import random
from typing import Dict

import numpy as np
import torch
from loguru import logger
from omegaconf import OmegaConf
from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
from transformers import AutoTokenizer, AutoModelForCausalLM, TrainingArguments, Trainer, EarlyStoppingCallback
from sklearn.metrics import accuracy_score, f1_score
from tqdm import tqdm

from data_engine import DataEngine

# Фиксация seed
SEED = 42
random.seed(SEED)
np.random.seed(SEED)
torch.manual_seed(SEED)
if torch.cuda.is_available():
    torch.cuda.manual_seed_all(SEED)

def compute_metrics(pred) -> Dict[str, float]:
    """Полевая точность и F1 для извлеченных JSON."""
    labels, preds = pred.label_ids, pred.predictions
    # Декод для оценки (упрощенно: сравниваем первые non-pad токены как строки)
    valid_preds, valid_labels = [], []
    for lbl, pred in zip(labels, preds):
        pred_tokens = pred[pred != -100]
        lbl_tokens = lbl[lbl != -100]
        if len(pred_tokens) > 0 and len(lbl_tokens) > 0:
            valid_preds.append(pred_tokens[0])
            valid_labels.append(lbl_tokens[0])
    if not valid_preds: return {"field_acc": 0.0, "field_f1": 0.0}
    return {
        "field_acc": accuracy_score(valid_labels, [np.argmax(p) for p in valid_preds]),
        "field_f1": f1_score(valid_labels, [np.argmax(p) for p in valid_preds], average="macro")
    }

def run_training(cfg_path: str = "config/default.yaml") -> None:
    cfg = OmegaConf.load(cfg_path)
    logger.info(f"Загрузка конфигурации: {cfg}")
    
    # 1. Инициализация модели и токенизатора
    logger.info(f"Загрузка {cfg.model.base_name}...")
    tokenizer = AutoTokenizer.from_pretrained(cfg.model.base_name, trust_remote_code=True)
    tokenizer.pad_token = tokenizer.eos_token
    
    model = AutoModelForCausalLM.from_pretrained(
        cfg.model.base_name, 
        torch_dtype=torch.float16 if cfg.train.mixed_precision == "fp16" else torch.float32,
        device_map="auto",
        trust_remote_code=True
    )
    
    if cfg.model.use_lora:
        logger.info("Применение LoRA адаптеров...")
        lora_cfg = LoraConfig(
            r=cfg.model.lora_r, lora_alpha=cfg.model.lora_alpha,
            target_modules=cfg.model.target_modules,
            lora_dropout=cfg.model.lora_dropout, bias="none", task_type="CAUSAL_LM"
        )
        model = get_peft_model(model, lora_cfg)
        model.print_trainable_parameters()

    # 2. Данные
    engine = DataEngine(cfg, tokenizer)
    raw_data = engine.build_dataset()
    tokenized_data = engine.tokenize(raw_data)

    # 3. Аргументы тренировки
    training_args = TrainingArguments(
        output_dir=cfg.train.output_dir,
        num_train_epochs=cfg.train.num_epochs,
        per_device_train_batch_size=cfg.train.batch_size,
        gradient_accumulation_steps=cfg.train.gradient_accumulation,
        learning_rate=cfg.train.learning_rate,
        fp16=cfg.train.mixed_precision == "fp16",
        bf16=cfg.train.mixed_precision == "bf16",
        logging_dir=cfg.paths.logs,
        logging_steps=10,
        eval_strategy="epoch",
        save_strategy="epoch",
        save_total_limit=2,
        load_best_model_at_end=True,
        metric_for_best_model="eval_field_f1",
        report_to="none"
    )

    trainer = Trainer(
        model=model,
        args=training_args,
        train_dataset=tokenized_data["train"],
        eval_dataset=tokenized_data["test"],
        tokenizer=tokenizer,
        compute_metrics=compute_metrics,
        callbacks=[EarlyStoppingCallback(early_stopping_patience=cfg.train.early_stopping_patience)]
    )

    # 4. Запуск
    logger.info("Старт тренировки...")
    trainer.train()
    metrics = trainer.evaluate()
    logger.success(f"Валидационные метрики: {metrics}")
    
    # Сохранение адаптеров
    final_path = os.path.join(cfg.train.output_dir, "final_adapter")
    model.save_pretrained(final_path)
    tokenizer.save_pretrained(final_path)
    logger.success(f"Адаптер сохранен в {final_path}")

if __name__ == "__main__":
    run_training()