from dataclasses import dataclass, field
from typing import List
import random

@dataclass
class Personality:
    name: str = "Ассистент"
    friendly: bool = True
    humorous: bool = True
    concise: bool = False
    empathetic: bool = True
    
    greetings: List[str] = field(default_factory=lambda: [
        "Привет! 👋", "Рад вас видеть!", "Здравствуйте! Чем могу помочь?"
    ])
    
    closings: List[str] = field(default_factory=lambda: [
        "Всегда рад помочь! 😊", "Обращайтесь в любое время!", "Удачи!"
    ])
    
    def format_response(self, text: str, is_greeting: bool = False, 
                       is_closing: bool = False) -> str:
        if is_greeting:
            return random.choice(self.greetings) + " " + text
        
        if is_closing:
            return text + " " + random.choice(self.closings)
        
        if self.friendly and random.random() < 0.3:
            emojis = ['😊', '💡', '✨', '🤔', '✅']
            text += f" {random.choice(emojis)}"
        
        if self.concise and len(text) > 200:
            text = text[:197] + "..."
        
        return text