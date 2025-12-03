"""
Модуль для работы с хранилищем данных пользователей
"""
import json
import os
from typing import Optional

USER_DATA_FILE = "user_data.json"


def _load_all_data() -> dict:
    """Загружает все данные из файла"""
    try:
        if os.path.exists(USER_DATA_FILE):
            with open(USER_DATA_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
    except (json.JSONDecodeError, IOError) as e:
        print(f"⚠️ Ошибка загрузки данных: {e}")
    return {}


def _save_all_data(data: dict) -> None:
    """Сохраняет все данные в файл"""
    try:
        with open(USER_DATA_FILE, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except IOError as e:
        print(f"⚠️ Ошибка сохранения данных: {e}")


def load_user(user_id: int) -> dict:
    """
    Загружает данные пользователя
    
    Args:
        user_id: ID пользователя Telegram
        
    Returns:
        Словарь с данными пользователя или пустой словарь, если данных нет
    """
    all_data = _load_all_data()
    user_id_str = str(user_id)
    
    if user_id_str not in all_data:
        # Возвращаем структуру по умолчанию
        return {
            "city": None,
            "lat": None,
            "lon": None,
            "notifications": {
                "enabled": False,
                "interval_h": 2
            }
        }
    
    return all_data[user_id_str]


def save_user(user_id: int, data: dict) -> None:
    """
    Сохраняет данные пользователя
    
    Args:
        user_id: ID пользователя Telegram
        data: Данные для сохранения
    """
    all_data = _load_all_data()
    user_id_str = str(user_id)
    all_data[user_id_str] = data
    _save_all_data(all_data)


def get_all_users_with_notifications() -> list:
    """
    Возвращает список пользователей с включенными уведомлениями
    
    Returns:
        Список кортежей (user_id, user_data)
    """
    all_data = _load_all_data()
    result = []
    
    for user_id, data in all_data.items():
        if data.get('notifications', {}).get('enabled', False):
            result.append((int(user_id), data))
    
    return result

