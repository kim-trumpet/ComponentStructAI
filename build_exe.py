"""
Скрипт для упаковки AI Assistant в .exe файл.
Запуск: python build_exe.py
"""
import os
import sys
from pathlib import Path

# Получаем абсолютный путь к директории проекта
PROJECT_DIR = Path(__file__).parent.absolute()

# Формируем команду для PyInstaller
cmd = [
    'pyinstaller',
    '--name=AI_Assistant',
    '--windowed',  # Без консольного окна (для GUI)
    '--onefile',   # Один файл .exe
    '--icon=NONE', # Можно заменить на путь к иконке: --icon=icon.ico
    f'--add-data={PROJECT_DIR / "models"}{os.pathsep}models',
    f'--add-data={PROJECT_DIR / "monitor"}{os.pathsep}monitor',
    f'--add-data={PROJECT_DIR / "gui"}{os.pathsep}gui',
    f'--add-data={PROJECT_DIR / "learning"}{os.pathsep}learning',
    f'--add-data={PROJECT_DIR / "core"}{os.pathsep}core',
    f'--add-data={PROJECT_DIR / "config.py"}{os.pathsep}.',
    f'--hidden-import=tkinter',
    f'--hidden-import=loguru',
    f'--hidden-import=tqdm',
    f'--hidden-import=psutil',
    f'--hidden-import=pygetwindow',
    f'--hidden-import=pyautogui',
    f'--hidden-import=PIL',
    f'--hidden-import=cv2',
    f'--hidden-import=pytesseract',
    f'--hidden-import=easyocr',
    f'--hidden-import=bs4',
    f'--hidden-import=requests',
    f'--hidden-import=torch',
    'main.py'
]

print("📦 Начинаю упаковку AI Assistant...")
print("Это может занять 5-15 минут в зависимости от скорости диска...")
os.system(' '.join(cmd))
print("\n✅ Готово! Файл находится в папке 'dist/AI_Assistant.exe'")