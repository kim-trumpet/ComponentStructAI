import tkinter as tk
from tkinter import ttk, scrolledtext
import threading
from datetime import datetime
from loguru import logger
from config import config

class AssistantWindow:
    def __init__(self, assistant):
        self.assistant = assistant
        self.root = tk.Tk()
        self.root.title("AI Assistant")
        
        # 📐 Альбомное положение
        self.root.geometry("900x550")
        self.root.minsize(750, 450)
        self.root.attributes('-topmost', False)
        
        # 🪟 Стиль Windows 7
        style = ttk.Style()
        # Используем нативную тему Windows (vista/winnative)
        available = style.theme_names()
        if 'vista' in available:
            style.theme_use('vista')
        elif 'winnative' in available:
            style.theme_use('winnative')
        else:
            style.theme_use('default')
            
        # Системные цвета Win7 Dialog
        bg_color = "#F0F0F0"
        self.root.configure(bg=bg_color)
        style.configure("TFrame", background=bg_color)
        style.configure("TLabel", background=bg_color, font=("Segoe UI", 10))
        style.configure("TButton", font=("Segoe UI", 9), padding=4)
        style.configure("Header.TLabel", font=("Segoe UI", 11, "bold"), background=bg_color)
        
        self._create_widgets()
        self._create_menu()
        self._setup_shortcuts()
        
    def _create_widgets(self):
        # Заголовок
        header_frame = ttk.Frame(self.root, padding="12 10 12 5")
        header_frame.pack(fill=tk.X)
        
        self.status_label = ttk.Label(
            header_frame, 
            text="AI Assistant - Готов к работе",
            style="Header.TLabel"
        )
        self.status_label.pack(side=tk.LEFT)
        
        self.time_label = ttk.Label(
            header_frame,
            text=datetime.now().strftime("%H:%M"),
            font=("Segoe UI", 10)
        )
        self.time_label.pack(side=tk.RIGHT)
        
        # 📜 Область диалога (растянута по ширине)
        dialog_frame = ttk.Frame(self.root, padding="12 5 12 10")
        dialog_frame.pack(fill=tk.BOTH, expand=True)
        
        self.chat_display = scrolledtext.ScrolledText(
            dialog_frame,
            wrap=tk.WORD,
            width=95,  # Шире для альбомного режима
            height=22,
            font=("Consolas", 10),  # Моноширинный для читаемости логов
            bg="#FFFFFF",
            fg="#000000",
            selectbackground="#0078D7",
            selectforeground="#FFFFFF",
            state=tk.DISABLED
        )
        self.chat_display.pack(fill=tk.BOTH, expand=True)
        
        # Область ввода
        input_frame = ttk.Frame(self.root, padding="12 5 12 10")
        input_frame.pack(fill=tk.X)
        
        ttk.Label(input_frame, text="💬 Сообщение:", font=("Segoe UI", 9, "bold")).pack(anchor=tk.W, pady=(0, 4))
        
        input_row = ttk.Frame(input_frame)
        input_row.pack(fill=tk.X)
        
        self.input_field = ttk.Entry(
            input_row,
            font=("Segoe UI", 10),
            width=75
        )
        self.input_field.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8))
        self.input_field.bind('<Return>', self._on_send)
        
        send_button = ttk.Button(
            input_row,
            text="Отправить ↵",
            command=self._send_message,
            width=12
        )
        send_button.pack(side=tk.RIGHT)
        
        # Панель действий
        actions_frame = ttk.Frame(self.root, padding="12 5 12 12")
        actions_frame.pack(fill=tk.X, side=tk.BOTTOM)
        
        btn_style = {"width": 16}
        ttk.Button(actions_frame, text="📊 Продуктивность", command=self._show_productivity, **btn_style).pack(side=tk.LEFT, padx=2)
        ttk.Button(actions_frame, text="🖥️ Окна", command=self._show_windows, **btn_style).pack(side=tk.LEFT, padx=2)
        ttk.Button(actions_frame, text="📖 Читать экран", command=self._read_screen, **btn_style).pack(side=tk.LEFT, padx=2)
        ttk.Button(actions_frame, text="📚 Обучить", command=self._train_mode, **btn_style).pack(side=tk.LEFT, padx=2)
        ttk.Button(actions_frame, text="📋 Копировать чат", command=self._copy_chat, **btn_style).pack(side=tk.LEFT, padx=2)
        ttk.Button(actions_frame, text="⚙️ Настройки", command=self._show_settings, **btn_style).pack(side=tk.LEFT, padx=2)
        
        self.progress = ttk.Progressbar(self.root, mode='indeterminate', length=900)
        self.progress.pack(fill=tk.X, side=tk.BOTTOM)
        
    def _setup_shortcuts(self):
        """Настройка горячих клавиш Ctrl+C / Ctrl+V для поля ввода."""
        self.input_field.bind("<Control-v>", self._paste_text)
        self.input_field.bind("<Control-c>", lambda e: self.input_field.event_generate("<<Copy>>"))
        self.input_field.focus_set()
        
    def _paste_text(self, event):
        """Безопасная вставка из буфера обмена."""
        try:
            clipboard = self.root.clipboard_get()
            # Вставляем в позицию курсора
            self.input_field.insert(tk.INSERT, clipboard)
        except tk.TclError:
            pass  # Буфер пуст или содержит не текст
        return "break"  # Предотвращаем двойную вставку
        
    def _create_menu(self):
        menubar = tk.Menu(self.root)
        self.root.config(menu=menubar)
        
        file_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="Файл", menu=file_menu)
        file_menu.add_command(label="Сохранить диалог", command=self._save_chat)
        file_menu.add_separator()
        file_menu.add_command(label="Выход", command=self.root.quit)
        
        help_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="Помощь", menu=help_menu)
        help_menu.add_command(label="Как использовать", command=self._show_help)
        help_menu.add_command(label="О программе", command=self._show_about)
        
    def _on_send(self, event=None):
        self._send_message()
        
    def _send_message(self):
        user_input = self.input_field.get().strip()
        if not user_input:
            return
        self.input_field.delete(0, tk.END)
        self._add_to_chat("Вы", user_input, "#0055A4")  # Синий Win7
        self.progress.start()
        self.status_label.config(text="Думаю...")
        
        def process_message():
            try:
                response = self.assistant.process_user_input(user_input)
                self.root.after(0, lambda: self._add_to_chat("Assistant", response, "#008000"))
            except Exception as e:
                logger.error(f"Error processing message: {e}")
                self.root.after(0, lambda: self._add_to_chat("Assistant", 
                    f"Произошла ошибка: {str(e)}", "#CC0000"))
            finally:
                self.root.after(0, self._reset_status)
                
        thread = threading.Thread(target=process_message, daemon=True)
        thread.start()
        
    def _add_to_chat(self, sender: str, message: str, color: str):
        self.chat_display.config(state=tk.NORMAL)
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.chat_display.insert(tk.END, f"[{timestamp}] {sender}: {message}\n\n", (sender,))
        self.chat_display.tag_config(sender, foreground=color)
        self.chat_display.see(tk.END)
        self.chat_display.config(state=tk.DISABLED)
        
    def _reset_status(self):
        self.progress.stop()
        self.status_label.config(text="AI Assistant - Готов к работе")
        self.time_label.config(text=datetime.now().strftime("%H:%M"))
        
    def _copy_chat(self):
        """Копирование всего содержимого чата в буфер обмена."""
        try:
            chat_text = self.chat_display.get("1.0", tk.END).strip()
            if chat_text:
                self.root.clipboard_clear()
                self.root.clipboard_append(chat_text)
                self.root.update()  # Фиксируем в буфере
                self._add_to_chat("System", "✅ Весь диалог скопирован в буфер обмена (Ctrl+V)", "#0066CC")
            else:
                self._add_to_chat("System", "⚠️ Чат пуст", "#CC6600")
        except Exception as e:
            self._add_to_chat("System", f"❌ Ошибка копирования: {e}", "#CC0000")
        
    def _show_productivity(self):
        try:
            if hasattr(self.assistant, 'window_monitor'):
                report = self.assistant.window_monitor.get_productivity_report()
                self._add_to_chat("System", report, "#660099")
        except Exception as e:
            self._add_to_chat("System", f"Ошибка: {e}", "#CC0000")

    def _show_windows(self):
        try:
            from monitor.window_monitor import WindowManager
            windows = WindowManager.get_window_list()
            if not windows:
                self._add_to_chat("System", "Не удалось получить список окон", "#CC6600")
                return
            windows_text = "🖥️ Открытые окна:\n" + "\n".join(
                f"  {i+1}. {w}" for i, w in enumerate(windows[:15])
            )
            if len(windows) > 15:
                windows_text += f"\n  ... и ещё {len(windows) - 15}"
            self._add_to_chat("System", windows_text, "#0066CC")
        except Exception as e:
            self._add_to_chat("System", f"Ошибка: {e}", "#CC0000")

    def _read_screen(self):
        try:
            self.progress.start()
            self.status_label.config(text="Читаю экран...")
            if hasattr(self.assistant, 'screen_reader'):
                result = self.assistant.screen_reader.extract_text_from_active_window()
                if result and result['text']:
                    text_preview = result['text'][:500]
                    msg = f"📖 Текст из '{result['window_title']}':\n\n{text_preview}"
                    if len(result['text']) > 500:
                        msg += f"\n\n... (всего {len(result['text'])} символов)"
                    self._add_to_chat("System", msg, "#660099")
                    self._add_to_chat("System", "💡 Для обучения введите: обучить: вопрос: ответ", "#006666")
                else:
                    self._add_to_chat("System", "Не удалось извлечь текст", "#CC6600")
        except Exception as e:
            self._add_to_chat("System", f"Ошибка: {e}", "#CC0000")
        finally:
            self._reset_status()

    def _train_mode(self):
        self._add_to_chat("System", 
            "📚 Режим обучения\n\n"
            "Введите команду в формате:\n"
            "обучить: ваш вопрос: правильный ответ\n\n"
            "Пример:\n"
            "обучить: какой у меня процессор: Intel Core i3-8100", 
            "#006666")

    def _show_settings(self):
        settings_window = tk.Toplevel(self.root)
        settings_window.title("Настройки")
        settings_window.geometry("350x250")
        settings_window.configure(bg="#F0F0F0")
        
        ttk.Label(settings_window, text="⚙️ Настройки AI Assistant", font=("Segoe UI", 11, "bold")).pack(pady=10)
        settings_frame = ttk.Frame(settings_window, padding="15")
        settings_frame.pack(fill=tk.BOTH, expand=True)
        ttk.Label(settings_frame, text="Интервал обновления (сек):").pack(anchor=tk.W)
        interval_var = tk.StringVar(value="2.0")
        ttk.Entry(settings_frame, textvariable=interval_var).pack(fill=tk.X, pady=(0, 10))
        ttk.Button(settings_window, text="Сохранить", command=settings_window.destroy).pack(pady=10)
        
    def _save_chat(self):
        try:
            chat_text = self.chat_display.get("1.0", tk.END)
            save_path = config.data_dir / f"chat_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
            save_path.write_text(chat_text, encoding='utf-8')
            self._add_to_chat("System", f"✅ Чат сохранён: {save_path}", "#008000")
        except Exception as e:
            self._add_to_chat("System", f"❌ Ошибка сохранения: {e}", "#CC0000")
        
    def _show_help(self):
        help_text = """
🤖 AI Assistant - ваш персональный помощник

📌 Основные команды:
• "покажи окна" - показать открытые окна
• "продуктивность" - отчет о продуктивности
• "прочитай экран" - извлечь текст из окна
• "1С анализ" - прочитать числа/таблицы с экрана
• "сумма / среднее / разница" - вычислить по прочитанным числам
• "обучить: вопрос: ответ" - добавить знание
• "помощь" - показать эту справку

💡 Работает Ctrl+C / Ctrl+V в поле ввода.
📋 Кнопка "Копировать чат" сохраняет весь диалог.
"""
        self._add_to_chat("System", help_text, "#0055A4")
        
    def _show_about(self):
        about_text = """
AI Assistant v2.0 (Human-like Dialog)

🎯 Оптимизирован для:
• Intel Core i3-8100
• 8GB RAM
• Windows 7/10/11

🔧 Технологии:
• PyTorch (диалоговая модель)
• Q-learning (адаптивные рекомендации)
• Tesseract OCR + EasyOCR
• Парсер чисел для 1С/Excel
"""
        self._add_to_chat("System", about_text, "#660099")
        
    def run(self):
        self.root.mainloop()

class MinimalTrayApp:
    def __init__(self, assistant):
        self.assistant = assistant
        self.window = AssistantWindow(assistant)
    def start(self):
        self.window.run()