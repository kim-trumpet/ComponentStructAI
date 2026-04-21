"""Инференс: генерация, Pydantic валидация, экспорт в CSV."""
import json
import sys
from pathlib import Path
from typing import Dict, Optional

import pandas as pd
import torch
from loguru import logger
from pydantic import BaseModel, ValidationError
from transformers import AutoTokenizer, AutoModelForCausalLM, pipeline

class ComponentSchema(BaseModel):
    name: str
    part_number: str
    manufacturer: str
    quantity: str

class InferenceEngine:
    def __init__(self, adapter_path: str, base_model: str = "Qwen/Qwen2.5-7B-Instruct") -> None:
        # 1. Токенизатор загружаем из БАЗОВОЙ модели (она скачивается из интернета)
        logger.info(f"Загрузка токенизатора из {base_model}...")
        self.tokenizer = AutoTokenizer.from_pretrained(base_model, trust_remote_code=True)
        
        # 2. Загружаем базовую модель (веса Qwen)
        logger.info(f"Загрузка модели {base_model}...")
        self.model = AutoModelForCausalLM.from_pretrained(
            base_model, 
            torch_dtype=torch.float16, 
            device_map="auto", 
            trust_remote_code=True
        )
        
        # 3. Загружаем ТОЛЬКО обученные веса (LoRA адаптеры) поверх модели
        logger.info(f"Подгрузка адаптеров из {adapter_path}...")
        self.model.load_adapter(adapter_path)
        
        # 4. Создаем пайплайн
        self.pipe = pipeline(
            "text-generation", 
            model=self.model, 
            tokenizer=self.tokenizer,
            device_map="auto", 
            max_new_tokens=256, 
            temperature=0.1, 
            do_sample=False
        )
        
    def parse_line(self, text: str) -> Optional[Dict]:
        prompt = f"### Instruction:\nИзвлеки структуру компонента из текста. Верни только JSON.\n### Input:\n{text}\n### Response:\n"
        try:
            out = self.pipe(prompt)[0]["generated_text"]
            raw_json = out.split("### Response:")[-1].strip()
            # Очистка от markdown-оберток
            if raw_json.startswith("```"): raw_json = raw_json.split("```")[1].replace("json", "").strip()
            parsed = json.loads(raw_json)
            return ComponentSchema(**parsed).model_dump()
        except (json.JSONDecodeError, ValidationError) as e:
            logger.warning(f"Ошибка парсинга/валидации: {e} | Текст: {text[:50]}...")
            return {"error": str(e), "raw_input": text}

    def process_file(self, input_path: str, output_path: str) -> pd.DataFrame:
        logger.info(f"Обработка {input_path}...")
        results = []
        with open(input_path, 'r', encoding='utf-8') as f:
            for line in tqdm(f, desc="Парсинг"):
                if line.strip():
                    results.append(self.parse_line(line.strip()))
        df = pd.DataFrame(results)
        df.to_csv(output_path, index=False, encoding='utf-8-sig')
        logger.success(f"Результат сохранен: {output_path} ({len(df)} строк)")
        return df

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python src/inference_pipeline.py <input_txt> [output_csv]")
        sys.exit(1)
    
    inp = sys.argv[1]
    out = sys.argv[2] if len(sys.argv) > 2 else inp.replace(".txt", "_parsed.csv")
    engine = InferenceEngine(adapter_path="./output/component_parser_v1/final_adapter")
    engine.process_file(inp, out)