import requests
from dotenv import load_dotenv
import os
import sys
import json
import time
from datetime import datetime, timedelta

load_dotenv()
API_KEY = os.getenv("API_KEY")
CACHE_FILE = "weather_cache.json"
CACHE_EXPIRY_HOURS = 3
MAX_RETRIES = 3

def load_cache():
    """Загружает кэш из файла"""
    try:
        if os.path.exists(CACHE_FILE):
            with open(CACHE_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
    except (json.JSONDecodeError, IOError) as e:
        print(f"⚠️  Предупреждение: Не удалось загрузить кэш ({e})")
    return None


def save_cache(weather_data: dict, city: str = None, lat: float = None, lon: float = None):
    """Сохраняет данные о погоде в кэш"""
    cache_data = {
        "weather": weather_data,
        "city": city,
        "lat": lat,
        "lon": lon,
        "fetched_at": datetime.now().isoformat()
    }
    try:
        with open(CACHE_FILE, 'w', encoding='utf-8') as f:
            json.dump(cache_data, f, ensure_ascii=False, indent=2)
    except IOError as e:
        print(f"⚠️  Предупреждение: Не удалось сохранить кэш ({e})")


def is_cache_valid(cache_data: dict) -> bool:
    """Проверяет, актуален ли кэш (меньше 3 часов)"""
    if not cache_data or 'fetched_at' not in cache_data:
        return False
    
    try:
        fetched_at = datetime.fromisoformat(cache_data['fetched_at'])
        age = datetime.now() - fetched_at
        return age < timedelta(hours=CACHE_EXPIRY_HOURS)
    except (ValueError, TypeError):
        return False


def offer_cached_data():
    """Предлагает использовать кэшированные данные"""
    cache = load_cache()
    if cache and is_cache_valid(cache):
        age = datetime.now() - datetime.fromisoformat(cache['fetched_at'])
        minutes = int(age.total_seconds() / 60)
        
        print(f"\n💾 Доступны кэшированные данные (возраст: {minutes} мин)")
        print(f"   Город: {cache.get('city', 'N/A')}, Координаты: {cache.get('lat', 'N/A')}, {cache.get('lon', 'N/A')}")
        
        choice = input("Показать кэшированные данные? (да/нет): ").strip().lower()
        if choice in ['да', 'yes', 'y', 'д']:
            return cache['weather']
    else:
        print("\n⚠️  Актуальные кэшированные данные недоступны")
    
    return None


def get_current_weather(city: str=None, latitude: float=None, longitude: float=None) -> dict:
    if not API_KEY:
        print("❌ Ошибка: API ключ не найден. Проверьте файл .env")
        return None
    
    if city:
        print(f"Получаем погоду для города: {city}")
        latitude, longitude = get_coordinates_with_retry(city)
        if latitude is None or longitude is None:
            # Предлагаем кэш при ошибке
            cached = offer_cached_data()
            return cached
        
        weather = get_weather_by_coordinates_with_retry(latitude, longitude)
        if weather:
            save_cache(weather, city=city, lat=latitude, lon=longitude)
        else:
            # Предлагаем кэш при ошибке
            cached = offer_cached_data()
            return cached
        return weather 

    if latitude and longitude:
        print(f"Получаем погоду для координат: {latitude}, {longitude}")
        weather = get_weather_by_coordinates_with_retry(latitude, longitude)
        if weather:
            save_cache(weather, lat=latitude, lon=longitude)
        else:
            # Предлагаем кэш при ошибке
            cached = offer_cached_data()
            return cached
        return weather
    
    print("❌ Ошибка: Необходимо указать либо город, либо координаты")
    return None

def get_coordinates(city: str) -> tuple:
    """Получает координаты города через Geocoding API"""
    url = f"https://api.openweathermap.org/geo/1.0/direct?q={city}&appid={API_KEY}&limit=1&lang=ru"
    
    try:
        response = requests.get(url, timeout=10)
    except requests.exceptions.ConnectionError:
        raise ConnectionError("Не удалось подключиться к серверу")
    except requests.exceptions.Timeout:
        raise TimeoutError("Превышено время ожидания ответа от сервера")
    except requests.exceptions.RequestException as e:
        raise Exception(f"Ошибка при запросе: {e}")
    
    if response.status_code == 200:
        try:
            data = response.json()
        except ValueError:
            print("❌ Ошибка: Получен невалидный JSON-ответ от сервера")
            return None, None
        
        if data and len(data) > 0:
            return data[0]["lat"], data[0]["lon"]
        else:
            print(f"❌ Город '{city}' не найден. Проверьте правильность написания")
            return None, None
    elif response.status_code == 401:
        print("❌ Ошибка: Невалидный API ключ. Проверьте правильность ключа в файле .env")
        return None, None
    elif response.status_code == 404:
        print(f"❌ Город '{city}' не найден")
        return None, None
    elif response.status_code == 429:
        raise Exception("Rate limit exceeded")
    else:
        raise Exception(f"Server error: {response.status_code}")


def get_coordinates_with_retry(city: str) -> tuple:
    """Получает координаты с повторными попытками"""
    for attempt in range(MAX_RETRIES):
        try:
            return get_coordinates(city)
        except Exception as e:
            error_msg = str(e)
            
            if "Rate limit exceeded" in error_msg or "Server error" in error_msg:
                if attempt < MAX_RETRIES - 1:
                    delay = 2 ** attempt  # Экспоненциальная задержка: 1, 2, 4 секунды
                    print(f"⏳ Повторная попытка {attempt + 1}/{MAX_RETRIES} через {delay} сек...")
                    time.sleep(delay)
                else:
                    print(f"❌ Ошибка после {MAX_RETRIES} попыток: {error_msg}")
                    return None, None
            else:
                print(f"❌ Ошибка: {error_msg}")
                return None, None
    
    return None, None


def get_weather_by_coordinates(latitude: float, longitude: float) -> dict:
    """Получает данные о погоде по координатам через Weather API"""
    url = f"https://api.openweathermap.org/data/2.5/weather?lat={latitude}&lon={longitude}&appid={API_KEY}&units=metric&lang=ru"
    
    try:
        response = requests.get(url, timeout=10)
    except requests.exceptions.ConnectionError:
        raise ConnectionError("Не удалось подключиться к серверу")
    except requests.exceptions.Timeout:
        raise TimeoutError("Превышено время ожидания ответа от сервера")
    except requests.exceptions.RequestException as e:
        raise Exception(f"Ошибка при запросе: {e}")
    
    if response.status_code == 200:
        try:
            data = response.json()
            return data
        except ValueError:
            print("❌ Ошибка: Получен невалидный JSON-ответ от сервера")
            return None
    elif response.status_code == 401:
        print("❌ Ошибка: Невалидный API ключ. Проверьте правильность ключа в файле .env")
        return None
    elif response.status_code == 404:
        print("❌ Данные о погоде для указанных координат не найдены")
        return None
    elif response.status_code == 429:
        raise Exception("Rate limit exceeded")
    else:
        raise Exception(f"Server error: {response.status_code}")


def get_weather_by_coordinates_with_retry(latitude: float, longitude: float) -> dict:
    """Получает погоду с повторными попытками"""
    for attempt in range(MAX_RETRIES):
        try:
            return get_weather_by_coordinates(latitude, longitude)
        except Exception as e:
            error_msg = str(e)
            
            if "Rate limit exceeded" in error_msg or "Server error" in error_msg or \
               "Не удалось подключиться" in error_msg or "Превышено время ожидания" in error_msg:
                if attempt < MAX_RETRIES - 1:
                    delay = 2 ** attempt  # Экспоненциальная задержка: 1, 2, 4 секунды
                    print(f"⏳ Повторная попытка {attempt + 1}/{MAX_RETRIES} через {delay} сек...")
                    time.sleep(delay)
                else:
                    print(f"❌ Ошибка после {MAX_RETRIES} попыток: {error_msg}")
                    return None
            else:
                print(f"❌ Ошибка: {error_msg}")
                return None
    
    return None

def get_hourly_weather(latitude: float, longitude: float) -> dict:
    url = f"https://api.openweathermap.org/data/2.5/forecast?lat={latitude}&lon={longitude}&appid={API_KEY}&units=metric&lang=ru"
    print(url)
    response = requests.get(url, timeout=10)
    if response.status_code == 200:
        try:
            data = response.json()
            return data
        except ValueError:
            print("❌ Ошибка: Получен невалидный JSON-ответ от сервера")
            return None
    else:
        print(f"❌ Ошибка: {response.status_code}")
        return None

def get_air_pollution(latitude: float, longitude: float) -> dict:
    url = f"https://api.openweathermap.org/data/2.5/air_pollution?lat={latitude}&lon={longitude}&appid={API_KEY}"
    response = requests.get(url, timeout=10)
    if response.status_code == 200:
        try:
            data = response.json()
            return data
        except ValueError:
            print("❌ Ошибка: Получен невалидный JSON-ответ от сервера")
            return None
    else:
        print(f"❌ Ошибка: {response.status_code}")
        return None
    
def air_pollution_display(air_pollution: dict, extended: bool = False):
    """Анализирует и выводит информацию о качестве воздуха
    
    Args:
        air_pollution: Словарь с данными о загрязнении воздуха от API
        extended: Если True, выводит все компоненты воздуха, включая те, 
                  которые не входят в стандартную таблицу
    """
    if not air_pollution:
        print("❌ Нет данных о загрязнении воздуха")
        return
    
    try:
        # Извлекаем компоненты из ответа API
        components = air_pollution.get('list', [{}])[0].get('components', {})
        
        # Таблица стандартов качества воздуха (в µg/m³)
        # Формат: (good_max, fair_max, moderate_max, poor_max)
        standards = {
            'so2': (20, 80, 250, 350),      # SO2
            'no2': (40, 70, 150, 200),      # NO2
            'pm10': (20, 50, 100, 200),     # PM10
            'pm2_5': (10, 25, 50, 75),      # PM2.5
            'o3': (60, 100, 140, 180),      # O3
            'co': (4400, 9400, 12400, 15400) # CO
        }
        
        quality_names = {
            1: ("Good", "Хорошее", "🟢"),
            2: ("Fair", "Удовлетворительное", "🟡"),
            3: ("Moderate", "Умеренное", "🟠"),
            4: ("Poor", "Плохое", "🔴"),
            5: ("Very Poor", "Очень плохое", "🟣")
        }
        
        # Полные названия всех компонентов на русском языке
        all_pollutant_names = {
            'so2': 'SO₂ (Диоксид серы)',
            'no2': 'NO₂ (Диоксид азота)',
            'pm10': 'PM₁₀ (Твёрдые частицы ≤10 мкм)',
            'pm2_5': 'PM₂.₅ (Твёрдые частицы ≤2.5 мкм)',
            'o3': 'O₃ (Озон)',
            'co': 'CO (Угарный газ)',
            'no': 'NO (Оксид азота)',
            'nh3': 'NH₃ (Аммиак)'
        }
        
        def get_quality_index(pollutant: str, value: float) -> int:
            """Определяет индекс качества для конкретного загрязнителя"""
            if pollutant not in standards:
                return 0
            
            limits = standards[pollutant]
            if value <= limits[0]:
                return 1  # Good
            elif value <= limits[1]:
                return 2  # Fair
            elif value <= limits[2]:
                return 3  # Moderate
            elif value <= limits[3]:
                return 4  # Poor
            else:
                return 5  # Very Poor
        
        # Анализируем каждый компонент
        pollutants_analysis = {}
        for pollutant, value in components.items():
            if pollutant in standards:
                index = get_quality_index(pollutant, value)
                pollutants_analysis[pollutant] = {
                    'value': value,
                    'index': index,
                    'status': quality_names.get(index, (None, "Неизвестно", "❓"))[1]
                }
        
        # Определяем общий индекс (худший из всех)
        overall_index = max([p['index'] for p in pollutants_analysis.values()]) if pollutants_analysis else 1
        overall_status = quality_names.get(overall_index, (None, "Неизвестно", "❓"))
        
        # Выводим информацию
        print("\n" + "=" * 60)
        print("🌫️  КАЧЕСТВО ВОЗДУХА")
        print("=" * 60)
        print(f"{overall_status[2]} Общий статус: {overall_status[1]} (Индекс: {overall_index})")
        print("-" * 60)
        
        # Выводим детальную информацию по каждому загрязнителю
        print("\nДетальная информация:")
        
        above_norm = []
        below_norm = []
        
        # Выводим компоненты из стандартной таблицы
        for pollutant, data in pollutants_analysis.items():
            value = data['value']
            index = data['index']
            status = data['status']
            name = all_pollutant_names.get(pollutant, pollutant.upper())
            
            # Определяем, выше или ниже нормы
            good_limit = standards[pollutant][0]
            
            if index == 1:
                status_icon = "✅"
                below_norm.append(name)
            elif index == 2:
                status_icon = "⚠️"
                above_norm.append(f"{name} (слегка повышен)")
            else:
                status_icon = "❌"
                above_norm.append(f"{name} (значительно повышен)")
            
            print(f"  {status_icon} {name}: {value:.2f} µg/m³")
            print(f"     Статус: {status} | Норма: ≤{good_limit} µg/m³")
        
        # В расширенном режиме выводим все остальные компоненты
        if extended:
            print("\n" + "-" * 60)
            print("📊 РАСШИРЕННАЯ ИНФОРМАЦИЯ (дополнительные компоненты):")
            print("-" * 60)
            
            # Выводим все компоненты, которые не входят в стандартную таблицу
            additional_components = []
            for pollutant, value in components.items():
                if pollutant not in pollutants_analysis:
                    # Компонент не входит в стандартную таблицу
                    name = all_pollutant_names.get(pollutant, pollutant.upper())
                    additional_components.append((name, value))
            
            if additional_components:
                for name, value in additional_components:
                    print(f"  📌 {name}: {value:.2f} µg/m³")
                    print(f"     (Нормативы не установлены)")
            else:
                print("  ℹ️  Все компоненты уже отображены в стандартном режиме")
        
        # Итоговая информация
        print("\n" + "-" * 60)
        
        if above_norm:
            print("\n⚠️  ПРЕВЫШЕНИЕ НОРМЫ:")
            for item in above_norm:
                print(f"  • {item}")
        
        if below_norm:
            print("\n✅ В ПРЕДЕЛАХ НОРМЫ:")
            for item in below_norm:
                print(f"  • {item}")
        
        # Рекомендации
        print("\n" + "-" * 60)
        print("📋 РЕКОМЕНДАЦИИ:")
        
        if overall_index == 1:
            print("  ✅ Качество воздуха отличное. Безопасно для всех.")
        elif overall_index == 2:
            print("  ⚠️  Приемлемое качество. Чувствительные люди могут")
            print("     испытывать лёгкий дискомфорт.")
        elif overall_index == 3:
            print("  ⚠️  Чувствительные группы должны ограничить длительное")
            print("     пребывание на открытом воздухе.")
        elif overall_index == 4:
            print("  🔴 Вредно для чувствительных групп. Всем рекомендуется")
            print("     сократить активность на улице.")
        else:
            print("  🟣 ОПАСНО! Избегайте пребывания на открытом воздухе.")
            print("     Используйте маски и воздухоочистители.")
        
        print("=" * 60 + "\n")
        
    except (KeyError, IndexError, TypeError) as e:
        print(f"❌ Ошибка при обработке данных о загрязнении: {e}")

def display_weather(weather: dict):
    """Красиво выводит информацию о погоде"""
    if not weather:
        print("❌ Нет данных для отображения")
        return
    
    try:
        city_name = weather.get('name', 'Неизвестно')
        temp = weather.get('main', {}).get('temp', 'N/A')
        feels_like = weather.get('main', {}).get('feels_like', 'N/A')
        description = weather.get('weather', [{}])[0].get('description', 'N/A')
        humidity = weather.get('main', {}).get('humidity', 'N/A')
        wind_speed = weather.get('wind', {}).get('speed', 'N/A')
        pressure = weather.get('main', {}).get('pressure', 'N/A')
        
        print("\n" + "=" * 50)
        print(f"🌍 Город: {city_name}")
        print(f"🌡️  Температура: {temp}°C (ощущается как {feels_like}°C)")
        print(f"☁️  Описание: {description.capitalize()}")
        print(f"💧 Влажность: {humidity}%")
        print(f"💨 Скорость ветра: {wind_speed} м/с")
        print(f"🔽 Давление: {pressure} гПа")
        print("=" * 50 + "\n")
    except (KeyError, IndexError, TypeError) as e:
        print(f"❌ Ошибка при обработке данных о погоде: некорректный формат ответа")


def show_menu():
    """Отображает главное меню"""
    print("\n" + "=" * 50)
    print("🌤️  ПРИЛОЖЕНИЕ ПОГОДЫ")
    print("=" * 50)
    print("1 - Получить погоду по городу")
    print("2 - Получить погоду по координатам")
    print("3 - Проверить качество воздуха")
    print("0 - Выход")
    print("=" * 50)


def get_weather_by_city():
    """Режим получения погоды по городу"""
    city = input("\nВведите название города: ").strip()
    if not city:
        print("❌ Название города не может быть пустым")
        return
    
    weather = get_current_weather(city=city)
    display_weather(weather)


def get_weather_by_coords():
    """Режим получения погоды по координатам"""
    try:
        lat_input = input("\nВведите широту (latitude): ").strip()
        lon_input = input("Введите долготу (longitude): ").strip()
        
        latitude = float(lat_input)
        longitude = float(lon_input)
        
        if not (-90 <= latitude <= 90):
            print("❌ Широта должна быть в диапазоне от -90 до 90")
            return
        
        if not (-180 <= longitude <= 180):
            print("❌ Долгота должна быть в диапазоне от -180 до 180")
            return
        
        weather = get_current_weather(latitude=latitude, longitude=longitude)
        display_weather(weather)
        
    except ValueError:
        print("❌ Ошибка: Координаты должны быть числами")


def check_air_quality():
    """Режим проверки качества воздуха"""
    print("\n🌫️  ПРОВЕРКА КАЧЕСТВА ВОЗДУХА")
    print("Выберите способ:")
    print("1 - По названию города")
    print("2 - По координатам")
    
    choice = input("Ваш выбор (1-2): ").strip()
    
    latitude = None
    longitude = None
    
    if choice == "1":
        city = input("\nВведите название города: ").strip()
        if not city:
            print("❌ Название города не может быть пустым")
            return
        
        print(f"Получаем координаты города: {city}")
        latitude, longitude = get_coordinates_with_retry(city)
        
        if latitude is None or longitude is None:
            print("❌ Не удалось получить координаты города")
            return
    
    elif choice == "2":
        try:
            lat_input = input("\nВведите широту (latitude): ").strip()
            lon_input = input("Введите долготу (longitude): ").strip()
            
            latitude = float(lat_input)
            longitude = float(lon_input)
            
            if not (-90 <= latitude <= 90):
                print("❌ Широта должна быть в диапазоне от -90 до 90")
                return
            
            if not (-180 <= longitude <= 180):
                print("❌ Долгота должна быть в диапазоне от -180 до 180")
                return
        except ValueError:
            print("❌ Ошибка: Координаты должны быть числами")
            return
    else:
        print("❌ Неверный выбор")
        return
    
    # Получаем данные о качестве воздуха
    print(f"\nЗапрашиваем данные о качестве воздуха...")
    air_data = get_air_pollution(latitude, longitude)
    
    if air_data:
        # Спрашиваем о расширенном режиме
        extended_choice = input("\nПоказать расширенную информацию (все компоненты)? (да/нет): ").strip().lower()
        extended_mode = extended_choice in ['да', 'yes', 'y', 'д']
        
        air_pollution_display(air_data, extended=extended_mode)
    else:
        print("❌ Не удалось получить данные о качестве воздуха")


def main():
    """Главная функция CLI"""
    print("\n👋 Добро пожаловать в приложение погоды!")
    
    while True:
        show_menu()
        
        choice = input("Выберите действие (0-3): ").strip()
        
        if choice == "1":
            get_weather_by_city()
        elif choice == "2":
            get_weather_by_coords()
        elif choice == "3":
            check_air_quality()
        elif choice == "0":
            print("\n👋 До свидания!")
            break
        else:
            print("❌ Неверный выбор. Пожалуйста, выберите 0, 1, 2 или 3")


if __name__ == "__main__":
    main()
    