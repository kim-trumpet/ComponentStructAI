# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    datas=[('C:\\Users\\Niko\\ai_assistant\\models', 'models'), ('C:\\Users\\Niko\\ai_assistant\\monitor', 'monitor'), ('C:\\Users\\Niko\\ai_assistant\\gui', 'gui'), ('C:\\Users\\Niko\\ai_assistant\\learning', 'learning'), ('C:\\Users\\Niko\\ai_assistant\\core', 'core'), ('C:\\Users\\Niko\\ai_assistant\\config.py', '.')],
    hiddenimports=['tkinter', 'loguru', 'tqdm', 'psutil', 'pygetwindow', 'pyautogui', 'PIL', 'cv2', 'pytesseract', 'easyocr', 'bs4', 'requests', 'torch'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='AI_Assistant',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon='NONE',
)
