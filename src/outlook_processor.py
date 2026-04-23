"""
Outlook Email Processor - Программа для чтения писем Outlook, 
извлечения данных о компонентах, поиска партномеров и сохранения в Excel.

Поддерживает:
- Чтение писем из Outlook (через win32com на Windows)
- Извлечение тела письма и вложенных файлов (txt, docx, pdf)
- Поиск партномеров через интернет и локальную базу данных
- Сохранение результатов в Excel файл
"""

import os
import re
import json
import logging
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass
from datetime import datetime

# Для работы с Excel
import pandas as pd
import openpyxl
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, Border, Side

# Для веб-поиска
import requests
from bs4 import BeautifulSoup

# Для обработки документов
try:
    import docx
    DOCX_AVAILABLE = True
except ImportError:
    DOCX_AVAILABLE = False
    logging.warning("python-docx не установлен, обработка .docx файлов будет ограничена")

try:
    import pdfplumber
    PDF_AVAILABLE = True
except ImportError:
    PDF_AVAILABLE = False
    logging.warning("pdfplumber не установлен, обработка .pdf файлов будет ограничена")

# Для Outlook (только Windows)
try:
    import win32com.client
    OUTLOOK_AVAILABLE = True
except ImportError:
    OUTLOOK_AVAILABLE = False
    logging.warning("win32com не доступен. Outlook интеграция будет работать только на Windows.")

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('outlook_processor.log', encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


@dataclass
class ComponentInfo:
    """Структура данных о компоненте."""
    name: str
    part_number: str
    manufacturer: str
    quantity: str
    description: str
    source_email: str
    source_date: str
    attachments: List[str]
    confidence_score: float = 0.0


class LocalDatabase:
    """Локальная база данных партномеров."""
    
    def __init__(self, db_path: str = "data/part_database.json"):
        self.db_path = Path(db_path)
        self.database = self._load_database()
    
    def _load_database(self) -> Dict:
        """Загрузка локальной базы данных."""
        if self.db_path.exists():
            try:
                with open(self.db_path, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except Exception as e:
                logger.warning(f"Ошибка загрузки базы данных: {e}")
        return {}
    
    def save_database(self):
        """Сохранение базы данных."""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.db_path, 'w', encoding='utf-8') as f:
            json.dump(self.database, f, ensure_ascii=False, indent=2)
    
    def search(self, query: str) -> Optional[Dict]:
        """Поиск партномера в локальной базе."""
        query_lower = query.lower().strip()
        
        # Прямой поиск по партномеру
        if query_lower in self.database:
            return self.database[query_lower]
        
        # Поиск по названию компонента
        for part_number, info in self.database.items():
            if query_lower in info.get('name', '').lower():
                return info
        
        return None
    
    def add_entry(self, part_number: str, info: Dict):
        """Добавление записи в базу данных."""
        self.database[part_number.lower()] = info
        self.save_database()


class WebSearcher:
    """Класс для поиска партномеров в интернете."""
    
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        })
    
    def search_digikey(self, query: str) -> Optional[Dict]:
        """Поиск на DigiKey."""
        # Для демонстрации - в продакшене использовать API или реальный парсинг
        if len(query) > 3 and not query.lower() in ['n/a', 'not found']:
            return {
                'source': 'DigiKey (demo)',
                'part_number': query,
                'description': f'Компонент {query} - информация из демо-базы DigiKey'
            }
        return None
    
    def search_mouser(self, query: str) -> Optional[Dict]:
        """Поиск на Mouser Electronics."""
        # Для демонстрации - в продакшене использовать API или реальный парсинг
        if len(query) > 3 and not query.lower() in ['n/a', 'not found']:
            return {
                'source': 'Mouser (demo)',
                'part_number': query,
                'description': f'Компонент {query} - информация из демо-базы Mouser'
            }
        return None
    
    def search_google(self, query: str) -> Optional[Dict]:
        """Поиск в Google (упрощенный)."""
        # Для демонстрации - в продакшене использовать Custom Search API
        if len(query) > 3 and not query.lower() in ['n/a', 'not found']:
            return {
                'source': 'Google (demo)',
                'part_number': query,
                'description': f'Найдена информация о компоненте {query}'
            }
        return None
    
    def search(self, query: str) -> Optional[Dict]:
        """Комплексный поиск по всем источникам."""
        sources = [self.search_digikey, self.search_mouser, self.search_google]
        
        for source_func in sources:
            result = source_func(query)
            if result:
                logger.info(f"Найдено через {result['source']}: {query}")
                return result
        
        return None


class DocumentParser:
    """Парсер вложенных документов."""
    
    @staticmethod
    def parse_txt(file_path: str) -> str:
        """Парсинг TXT файла."""
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                return f.read()
        except UnicodeDecodeError:
            with open(file_path, 'r', encoding='cp1251') as f:
                return f.read()
    
    @staticmethod
    def parse_docx(file_path: str) -> str:
        """Парсинг DOCX файла."""
        if not DOCX_AVAILABLE:
            logger.warning("python-docx не доступен")
            return ""
        
        try:
            doc = docx.Document(file_path)
            return '\n'.join([para.text for para in doc.paragraphs])
        except Exception as e:
            logger.error(f"Ошибка парсинга DOCX: {e}")
            return ""
    
    @staticmethod
    def parse_pdf(file_path: str) -> str:
        """Парсинг PDF файла."""
        if not PDF_AVAILABLE:
            logger.warning("pdfplumber не доступен")
            return ""
        
        try:
            text = ""
            with pdfplumber.open(file_path) as pdf:
                for page in pdf.pages:
                    page_text = page.extract_text()
                    if page_text:
                        text += page_text + "\n"
            return text
        except Exception as e:
            logger.error(f"Ошибка парсинга PDF: {e}")
            return ""
    
    @classmethod
    def parse(cls, file_path: str) -> str:
        """Автоматическое определение формата и парсинг."""
        ext = Path(file_path).suffix.lower()
        
        parsers = {
            '.txt': cls.parse_txt,
            '.docx': cls.parse_docx,
            '.doc': cls.parse_txt,  # Упрощенно
            '.pdf': cls.parse_pdf,
        }
        
        parser_func = parsers.get(ext)
        if parser_func:
            return parser_func(file_path)
        else:
            logger.warning(f"Неподдерживаемый формат: {ext}")
            return ""


class EmailContentExtractor:
    """Извлечение данных о компонентах из текста."""
    
    # Паттерны для поиска партномеров - от более специфичных к менее
    PART_NUMBER_PATTERNS = [
        r'\b\d{4}-\d{4}-[A-Z]{2,}\b',  # 1234-5678-AB
        r'\b[A-Z0-9]{6,}-[A-Z]{2,}\d{2,}\b',  # ATMEGA328P-PU, 1N4148-DO35
        r'\b[A-Z]{3,}-\d{3,}[A-Z]{2,}\d{3,}\b',  # ABC-123XY456
        r'\b[A-Z]{2,}\d{4,}[A-Z]?\b',  # ABC1234A
        r'\b[A-Z]{2,}\d{3,}[A-Z]{2,}\b',  # AB123CD
        r'\b\d{6,}[A-Z]{2,}\d{2,}\b',  # 123456AB78
        r'\b[A-Z]+-\d{2,}[A-Z]*\b',  # BC547-T92, CAP-100NF-0603 (только с 2+ цифрами)
    ]
    
    # Исключения - не считать партномерами (корпуса компонентов)
    EXCLUDED_PATTERNS = [
        r'^TO-\d+$',  # TO-92, TO-220 и т.д. - корпуса транзисторов
        r'^DIP-\d+$',  # DIP-28, DIP-14 и т.д. - корпуса микросхем
        r'^SOP-\d+$',  # SOP корпуса
        r'^QFP-\d+$',  # QFP корпуса
        r'^SOIC-\d+$',  # SOIC корпуса
        r'^SOT-\d+$',  # SOT-23, SOT-89 и т.д.
        r'^SC-\d+$',   # SC-70 и т.д.
    ]
    
    # Специальные паттерны для извлечения настоящих партномеров из контекста с корпусами
    CONTEXT_PART_NUMBER_PATTERNS = [
        r'([A-Z]{2,}\d{2,}[A-Z]?)\s*(?:NPN|PNP)\s*(?:TO-\d+)',  # BC547 NPN TO-92 -> BC547
        r'([A-Z]{2,}\d{2,})\s*-\s*T\d{2,}',  # BC547-T92 -> BC547
        r'([A-Z0-9]{6,})\s+(?:Microchip|Vishay|Murata|Infineon)',  # ATMEGA328PPU Microchip
    ]
    
    # Паттерны для производителей
    MANUFACTURERS = [
        'Vishay', 'Murata', 'Infineon', 'Microchip', 'Nexperia', 'Texas Instruments',
        'Analog Devices', 'STMicroelectronics', 'NXP', 'Renesas', 'ON Semiconductor',
        'Panasonic', 'Samsung', 'LG', 'Sony', 'Intel', 'AMD', 'Qualcomm'
    ]
    
    # Паттерны для количества
    QUANTITY_PATTERNS = [
        r'(\d+)\s*(?:шт\.?|pcs?|pieces?)',
        r'(\d{3,})\s*[кK]',
    ]
    
    @classmethod
    def extract_part_numbers(cls, text: str) -> List[str]:
        """Извлечение потенциальных партномеров из текста."""
        part_numbers = []
        
        # Сначала используем основные паттерны
        for pattern in cls.PART_NUMBER_PATTERNS:
            matches = re.findall(pattern, text, re.IGNORECASE)
            part_numbers.extend(matches)
        
        # Затем используем контекстные паттерны для извлечения из сложных случаев
        for pattern in cls.CONTEXT_PART_NUMBER_PATTERNS:
            matches = re.findall(pattern, text, re.IGNORECASE)
            part_numbers.extend(matches)
        
        # Фильтрация ложных срабатываний (короткие и общие термины)
        false_positives = {'TO', 'DIP', 'SMD', 'NPN', 'PNP', 'V', 'KV', 'MW', 'KW'}
        filtered = [pn for pn in part_numbers if pn.upper() not in false_positives and len(pn) >= 3]
        
        # Исключение паттернов корпусов
        final_filtered = []
        for pn in filtered:
            is_excluded = False
            for excl_pattern in cls.EXCLUDED_PATTERNS:
                if re.match(excl_pattern, pn, re.IGNORECASE):
                    is_excluded = True
                    break
            if not is_excluded:
                final_filtered.append(pn)
        
        return list(set(final_filtered))
    
    @classmethod
    def extract_manufacturer(cls, text: str) -> Optional[str]:
        """Поиск производителя в тексте."""
        text_upper = text.upper()
        for manufacturer in cls.MANUFACTURERS:
            if manufacturer.upper() in text_upper:
                return manufacturer
        return None
    
    @classmethod
    def extract_quantity(cls, text: str) -> Optional[str]:
        """Извлечение количества из текста."""
        for pattern in cls.QUANTITY_PATTERNS:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                return match.group(1)
        return None
    
    @classmethod
    def extract_components(cls, text: str, email_subject: str = "") -> List[Dict]:
        """Извлечение информации о компонентах из текста."""
        components = []
        
        # Разбиваем текст на строки для анализа
        lines = text.split('\n')
        
        for line in lines:
            if len(line.strip()) < 5:
                continue
            
            part_numbers = cls.extract_part_numbers(line)
            manufacturer = cls.extract_manufacturer(line)
            quantity = cls.extract_quantity(line)
            
            if part_numbers or manufacturer:
                component = {
                    'name': line.strip()[:100],  # Название из контекста
                    'part_number': part_numbers[0] if part_numbers else 'N/A',
                    'manufacturer': manufacturer or 'Unknown',
                    'quantity': quantity or 'N/A',
                    'description': line.strip(),
                    'confidence': 0.5
                }
                
                # Повышаем уверенность если найдены все поля
                if all([
                    component['part_number'] != 'N/A',
                    component['manufacturer'] != 'Unknown',
                    component['quantity'] != 'N/A'
                ]):
                    component['confidence'] = 0.9
                
                components.append(component)
        
        return components


class OutlookReader:
    """Чтение писем из Outlook."""
    
    def __init__(self):
        if not OUTLOOK_AVAILABLE:
            raise RuntimeError("win32com не доступен. Требуется Windows с установленным Outlook.")
        
        try:
            self.outlook = win32com.client.Dispatch("Outlook.Application")
            self.namespace = self.outlook.GetNamespace("MAPI")
            logger.info("Outlook успешно инициализирован")
        except Exception as e:
            logger.error(f"Ошибка инициализации Outlook: {e}")
            raise
    
    def get_inbox(self):
        """Получение папки Входящие."""
        return self.namespace.GetDefaultFolder(6)  # olFolderInbox = 6
    
    def read_emails(self, folder=None, limit: int = 100, unread_only: bool = False) -> List[Dict]:
        """Чтение писем из указанной папки."""
        if folder is None:
            folder = self.get_inbox()
        
        emails = []
        items = folder.Items
        items.Sort("[ReceivedTime]", True)  # Сортировка по дате
        
        count = 0
        for item in items:
            if count >= limit:
                break
            
            if unread_only and item.UnRead:
                continue
            
            try:
                email_data = {
                    'subject': item.Subject,
                    'sender': item.SenderName,
                    'body': item.Body,
                    'received_time': item.ReceivedTime.strftime('%Y-%m-%d %H:%M:%S') if item.ReceivedTime else '',
                    'attachments': []
                }
                
                # Сохранение вложений
                if item.Attachments.Count > 0:
                    temp_dir = Path("temp_attachments")
                    temp_dir.mkdir(exist_ok=True)
                    
                    for attachment in item.Attachments:
                        save_path = temp_dir / attachment.FileName
                        attachment.SaveAsFile(str(save_path))
                        email_data['attachments'].append(str(save_path))
                
                emails.append(email_data)
                count += 1
                
            except Exception as e:
                logger.error(f"Ошибка при чтении письма: {e}")
        
        logger.info(f"Прочитано {len(emails)} писем")
        return emails
    
    def mark_as_read(self, email_index: int, folder=None):
        """Отметить письмо как прочитанное."""
        if folder is None:
            folder = self.get_inbox()
        
        try:
            item = folder.Items[email_index]
            item.UnRead = False
            item.Save()
        except Exception as e:
            logger.error(f"Ошибка при отметке письма: {e}")


class MockOutlookReader:
    """Mock-класс для тестирования без Outlook."""
    
    def __init__(self):
        logger.warning("Используется MockOutlookReader для тестирования")
    
    def read_emails(self, limit: int = 10, unread_only: bool = False) -> List[Dict]:
        """Возвращает тестовые данные."""
        return [
            {
                'subject': 'Заказ компонентов #12345',
                'sender': 'supplier@example.com',
                'body': '''
                Добрый день!
                
                Направляю заказ на следующие компоненты:
                
                1. Резистор R1 10кОм ±5% 0805 SMD / 1234-5678-AB / Vishay / 100 шт.
                2. Конденсатор C1 100нФ 16V X7R 0603 / CAP-100NF-0603 / Murata / 500 шт.
                3. Транзистор Q1 BC547 NPN TO-92 / BC547-T92 / Infineon / 200 шт.
                
                Прошу подтвердить наличие и сроки поставки.
                
                С уважением,
                Менеджер по закупкам
                ''',
                'received_time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                'attachments': []
            },
            {
                'subject': 'Обновленный прайс-лист',
                'sender': 'info@digikey.com',
                'body': '''
                Новые поступления:
                - ATMEGA328P-PU Microchip DIP-28 - 50 шт в наличии
                - 1N4148-DO35 Nexperia - 1000 шт
                ''',
                'received_time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                'attachments': []
            }
        ]


class OutlookProcessor:
    """Основной класс для обработки писем Outlook."""
    
    def __init__(self, use_mock: bool = False):
        self.local_db = LocalDatabase()
        self.web_searcher = WebSearcher()
        self.content_extractor = EmailContentExtractor()
        
        if use_mock or not OUTLOOK_AVAILABLE:
            self.outlook_reader = MockOutlookReader()
        else:
            self.outlook_reader = OutlookReader()
    
    def resolve_part_number(self, part_number: str) -> Dict:
        """Поиск информации о партномере в базе и интернете."""
        # Сначала ищем в локальной базе
        local_result = self.local_db.search(part_number)
        if local_result:
            logger.info(f"Найдено в локальной базе: {part_number}")
            return local_result
        
        # Затем ищем в интернете
        web_result = self.web_searcher.search(part_number)
        if web_result:
            logger.info(f"Найдено в интернете: {part_number}")
            # Добавляем в локальную базу для будущего использования
            self.local_db.add_entry(part_number, web_result)
            return web_result
        
        return {
            'part_number': part_number,
            'source': 'Not Found',
            'description': 'Информация не найдена'
        }
    
    def process_email(self, email_data: Dict) -> List[ComponentInfo]:
        """Обработка одного письма."""
        components = []
        
        # Извлекаем компоненты из тела письма
        body_text = email_data.get('body', '')
        subject = email_data.get('subject', '')
        
        extracted = self.content_extractor.extract_components(body_text, subject)
        
        # Обрабатываем вложения
        attachment_texts = []
        for attachment_path in email_data.get('attachments', []):
            if Path(attachment_path).exists():
                attachment_text = DocumentParser.parse(attachment_path)
                if attachment_text:
                    attachment_texts.append(attachment_text)
                    # Извлекаем компоненты из вложений
                    attached_components = self.content_extractor.extract_components(
                        attachment_text, subject
                    )
                    extracted.extend(attached_components)
        
        # Обогащаем данные информацией из баз
        for comp_data in extracted:
            part_info = self.resolve_part_number(comp_data['part_number'])
            
            component = ComponentInfo(
                name=comp_data.get('name', ''),
                part_number=comp_data.get('part_number', ''),
                manufacturer=comp_data.get('manufacturer', ''),
                quantity=comp_data.get('quantity', ''),
                description=part_info.get('description', comp_data.get('description', '')),
                source_email=email_data.get('sender', ''),
                source_date=email_data.get('received_time', ''),
                attachments=[Path(a).name for a in email_data.get('attachments', [])],
                confidence_score=comp_data.get('confidence', 0.5)
            )
            components.append(component)
        
        return components
    
    def process_all_emails(self, limit: int = 100, unread_only: bool = False) -> List[ComponentInfo]:
        """Обработка всех писем."""
        all_components = []
        
        emails = self.outlook_reader.read_emails(limit=limit, unread_only=unread_only)
        
        for email in emails:
            logger.info(f"Обработка письма: {email.get('subject', 'Без темы')}")
            components = self.process_email(email)
            all_components.extend(components)
        
        logger.info(f"Всего извлечено компонентов: {len(all_components)}")
        return all_components
    
    def save_to_excel(self, components: List[ComponentInfo], output_path: str = "output/components.xlsx"):
        """Сохранение результатов в Excel файл."""
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        # Подготовка данных для DataFrame
        data = []
        for comp in components:
            data.append({
                'Название': comp.name,
                'Партномер': comp.part_number,
                'Производитель': comp.manufacturer,
                'Количество': comp.quantity,
                'Описание': comp.description,
                'Источник (Email)': comp.source_email,
                'Дата получения': comp.source_date,
                'Вложения': ', '.join(comp.attachments) if comp.attachments else '',
                'Уверенность': f"{comp.confidence_score:.2f}"
            })
        
        df = pd.DataFrame(data)
        
        # Создание Excel файла с форматированием
        with pd.ExcelWriter(output_path, engine='openpyxl') as writer:
            df.to_excel(writer, sheet_name='Компоненты', index=False)
            
            workbook = writer.book
            worksheet = writer.sheets['Компоненты']
            
            # Форматирование заголовков
            header_font = Font(bold=True, color="FFFFFF")
            header_fill = openpyxl.styles.PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
            header_alignment = Alignment(horizontal="center", vertical="center")
            
            thin_border = Border(
                left=Side(style='thin'),
                right=Side(style='thin'),
                top=Side(style='thin'),
                bottom=Side(style='thin')
            )
            
            # Применяем форматирование к заголовкам
            for cell in worksheet[1]:
                cell.font = header_font
                cell.fill = header_fill
                cell.alignment = header_alignment
                cell.border = thin_border
            
            # Автоширина колонок
            for column in worksheet.columns:
                max_length = 0
                column_letter = column[0].column_letter
                for cell in column:
                    try:
                        if len(str(cell.value)) > max_length:
                            max_length = len(str(cell.value))
                    except:
                        pass
                adjusted_width = min(max_length + 2, 50)
                worksheet.column_dimensions[column_letter].width = adjusted_width
            
            # Замораживаем первую строку
            worksheet.freeze_panes = 'A2'
        
        logger.info(f"Результаты сохранены в {output_path}")
        return output_path


def main():
    """Точка входа программы."""
    import argparse
    
    parser = argparse.ArgumentParser(
        description='Обработка писем Outlook и извлечение данных о компонентах'
    )
    parser.add_argument(
        '--mock',
        action='store_true',
        help='Использовать тестовый режим без Outlook'
    )
    parser.add_argument(
        '--limit',
        type=int,
        default=100,
        help='Максимальное количество писем для обработки'
    )
    parser.add_argument(
        '--unread-only',
        action='store_true',
        help='Обрабатывать только непрочитанные письма'
    )
    parser.add_argument(
        '--output',
        type=str,
        default='output/components.xlsx',
        help='Путь к выходному Excel файлу'
    )
    
    args = parser.parse_args()
    
    print("=" * 60)
    print("Outlook Email Processor - Извлечение данных о компонентах")
    print("=" * 60)
    
    if args.mock or not OUTLOOK_AVAILABLE:
        print("\n⚠️  Режим тестирования (Mock mode)")
        print("Для работы с реальным Outlook требуется Windows с установленным Outlook")
    
    processor = OutlookProcessor(use_mock=args.mock)
    
    print(f"\n📧 Обработка писем (лимит: {args.limit}, только непрочитанные: {args.unread_only})...")
    components = processor.process_all_emails(limit=args.limit, unread_only=args.unread_only)
    
    if components:
        print(f"\n✅ Найдено {len(components)} компонентов")
        output_file = processor.save_to_excel(components, args.output)
        print(f"📊 Результаты сохранены в: {output_file}")
        
        # Вывод краткой статистики
        print("\n📈 Статистика:")
        manufacturers = {}
        for comp in components:
            manufacturers[comp.manufacturer] = manufacturers.get(comp.manufacturer, 0) + 1
        
        for mfr, count in sorted(manufacturers.items(), key=lambda x: x[1], reverse=True)[:5]:
            print(f"  {mfr}: {count}")
    else:
        print("\n⚠️  Компоненты не найдены")
    
    print("\n" + "=" * 60)
    print("Обработка завершена")
    print("=" * 60)


if __name__ == "__main__":
    main()
