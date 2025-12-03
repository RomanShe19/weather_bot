import telebot
import os
import threading
import time
from datetime import datetime, timedelta
from dotenv import load_dotenv
from telebot import types
from weather_app import (
    get_current_weather,
    get_coordinates_with_retry,
    get_hourly_weather,
    get_air_pollution,
    API_KEY
)
from storage import load_user, save_user, get_all_users_with_notifications

load_dotenv()
BOT_TOKEN = os.getenv('BOT_TOKEN')
if not BOT_TOKEN:
    raise ValueError("BOT_TOKEN не задан в файле .env")

bot = telebot.TeleBot(BOT_TOKEN)

# Функция для форматирования погоды
def format_weather(weather):
    if not weather:
        return "❌ Не удалось получить данные о погоде"
    
    city_name = weather.get('name', 'Неизвестно')
    temp = weather.get('main', {}).get('temp', 'N/A')
    feels_like = weather.get('main', {}).get('feels_like', 'N/A')
    description = weather.get('weather', [{}])[0].get('description', 'N/A')
    humidity = weather.get('main', {}).get('humidity', 'N/A')
    wind_speed = weather.get('wind', {}).get('speed', 'N/A')
    pressure = weather.get('main', {}).get('pressure', 'N/A')
    
    text = f"🌍 <b>{city_name}</b>\n\n"
    text += f"🌡️ Температура: <b>{temp}°C</b>\n"
    text += f"🤔 Ощущается как: <b>{feels_like}°C</b>\n"
    text += f"☁️ {description.capitalize()}\n"
    text += f"💧 Влажность: <b>{humidity}%</b>\n"
    text += f"💨 Ветер: <b>{wind_speed} м/с</b>\n"
    text += f"🔽 Давление: <b>{pressure} гПа</b>"
    
    return text

# Функция для расширенных данных
def format_extended_weather(weather, air_data=None):
    text = format_weather(weather)
    
    if weather:
        # Добавляем дополнительную информацию
        clouds = weather.get('clouds', {}).get('all', 'N/A')
        visibility = weather.get('visibility', 'N/A')
        if visibility != 'N/A':
            visibility = visibility / 1000  # Конвертируем в км
        
        sunrise = weather.get('sys', {}).get('sunrise', None)
        sunset = weather.get('sys', {}).get('sunset', None)
        
        text += f"\n\n📊 <b>Расширенные данные:</b>\n"
        text += f"☁️ Облачность: <b>{clouds}%</b>\n"
        text += f"👁️ Видимость: <b>{visibility} км</b>\n"
        
        if sunrise:
            sunrise_time = datetime.fromtimestamp(sunrise).strftime('%H:%M')
            text += f"🌅 Восход: <b>{sunrise_time}</b>\n"
        
        if sunset:
            sunset_time = datetime.fromtimestamp(sunset).strftime('%H:%M')
            text += f"🌇 Закат: <b>{sunset_time}</b>\n"
    
    # Добавляем информацию о качестве воздуха
    if air_data:
        try:
            components = air_data.get('list', [{}])[0].get('components', {})
            aqi = air_data.get('list', [{}])[0].get('main', {}).get('aqi', 'N/A')
            
            quality_names = {
                1: "🟢 Хорошее",
                2: "🟡 Удовлетворительное",
                3: "🟠 Умеренное",
                4: "🔴 Плохое",
                5: "🟣 Очень плохое"
            }
            
            text += f"\n🌫️ <b>Качество воздуха:</b> {quality_names.get(aqi, '❓ Неизвестно')}\n"
            text += f"PM2.5: <b>{components.get('pm2_5', 'N/A')}</b> µg/m³\n"
            text += f"PM10: <b>{components.get('pm10', 'N/A')}</b> µg/m³\n"
            text += f"CO: <b>{components.get('co', 'N/A')}</b> µg/m³\n"
            text += f"NO₂: <b>{components.get('no2', 'N/A')}</b> µg/m³\n"
            text += f"O₃: <b>{components.get('o3', 'N/A')}</b> µg/m³"
        except Exception as e:
            text += f"\n⚠️ Ошибка при получении данных о воздухе"
    
    return text

# Главное меню
def create_main_menu():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    btn1 = types.KeyboardButton("🌤️ Погода по городу")
    btn2 = types.KeyboardButton("📅 Прогноз на 5 дней")
    btn3 = types.KeyboardButton("📍 Отправить местоположение")
    btn4 = types.KeyboardButton("🔔 Погодные уведомления")
    btn5 = types.KeyboardButton("⚖️ Сравнение городов")
    btn6 = types.KeyboardButton("📊 Расширенные данные")
    markup.add(btn1, btn2, btn3, btn4, btn5, btn6)
    return markup

@bot.message_handler(commands=['start'])
def send_welcome(message):
    user_id = message.from_user.id
    # Загружаем данные пользователя (или создаем новые)
    load_user(user_id)
    
    welcome_text = (
        "👋 <b>Привет! Я бот погоды!</b>\n\n"
        "Я могу:\n"
        "🌤️ Показать текущую погоду\n"
        "📅 Дать прогноз на 5 дней\n"
        "📍 Работать с геолокацией\n"
        "🔔 Отправлять уведомления о погоде\n"
        "⚖️ Сравнивать погоду в городах\n"
        "📊 Показывать расширенные данные\n\n"
        "Выберите действие:"
    )
    
    bot.send_message(
        message.chat.id,
        welcome_text,
        parse_mode='HTML',
        reply_markup=create_main_menu()
    )

@bot.message_handler(commands=['help'])
def send_help(message):
    help_text = (
        "📖 <b>Помощь по боту:</b>\n\n"
        "🌤️ <b>Погода по городу</b> - введите название города\n"
        "📅 <b>Прогноз на 5 дней</b> - прогноз по городу или геолокации\n"
        "📍 <b>Отправить местоположение</b> - отправьте геолокацию\n"
        "🔔 <b>Погодные уведомления</b> - включить/выключить уведомления\n"
        "⚖️ <b>Сравнение городов</b> - сравнить погоду в двух городах\n"
        "📊 <b>Расширенные данные</b> - полная информация о погоде"
    )
    bot.send_message(message.chat.id, help_text, parse_mode='HTML')

# 1. Функция: Прогноз погоды по городу
@bot.message_handler(func=lambda message: message.text == "🌤️ Погода по городу")
def weather_by_city_request(message):
    msg = bot.send_message(
        message.chat.id,
        "📍 Введите название города:"
    )
    bot.register_next_step_handler(msg, process_city_weather)

def process_city_weather(message):
    city = message.text.strip()
    if not city:
        bot.send_message(message.chat.id, "❌ Название города не может быть пустым")
        return
    
    bot.send_chat_action(message.chat.id, 'typing')
    
    # Получаем координаты
    lat, lon = get_coordinates_with_retry(city)
    if not lat or not lon:
        # Город не найден - предлагаем повторить
        markup = types.ReplyKeyboardMarkup(resize_keyboard=True, one_time_keyboard=True)
        markup.add(types.KeyboardButton("🔄 Повторить ввод"))
        markup.add(types.KeyboardButton("❌ Отмена"))
        
        msg = bot.send_message(
            message.chat.id,
            "❌ Извините, такой город не найден.\n\n"
            "Пожалуйста, проверьте правильность написания и попробуйте снова:",
            reply_markup=markup
        )
        bot.register_next_step_handler(msg, handle_city_retry)
        return
    
    # Получаем погоду
    weather = get_current_weather(latitude=lat, longitude=lon)
    
    if weather:
        # Сохраняем координаты для будущего использования
        user_id = message.from_user.id
        user_data = load_user(user_id)
        user_data['city'] = city
        user_data['lat'] = lat
        user_data['lon'] = lon
        save_user(user_id, user_data)
        
        text = format_weather(weather)
        bot.send_message(message.chat.id, text, parse_mode='HTML', reply_markup=create_main_menu())
    else:
        bot.send_message(
            message.chat.id,
            "❌ Не удалось получить погоду. Попробуйте позже.",
            reply_markup=create_main_menu()
        )

def handle_city_retry(message):
    """Обработка повторной попытки ввода города"""
    if message.text == "🔄 Повторить ввод":
        msg = bot.send_message(
            message.chat.id,
            "📍 Введите название города:",
            reply_markup=types.ReplyKeyboardRemove()
        )
        bot.register_next_step_handler(msg, process_city_weather)
    else:
        bot.send_message(
            message.chat.id,
            "❌ Действие отменено",
            reply_markup=create_main_menu()
        )

# Функция для определения эмодзи погоды
def get_weather_emoji(weather_main, weather_id):
    """Возвращает эмодзи в зависимости от типа погоды"""
    if weather_main == 'Clear':
        return '☀️'
    elif weather_main == 'Clouds':
        if weather_id == 801:
            return '🌤️'
        elif weather_id == 802:
            return '⛅'
        else:
            return '☁️'
    elif weather_main == 'Rain':
        if weather_id >= 500 and weather_id < 505:
            return '🌧️'
        elif weather_id >= 520:
            return '🌦️'
        else:
            return '🌧️'
    elif weather_main == 'Drizzle':
        return '🌦️'
    elif weather_main == 'Thunderstorm':
        return '⛈️'
    elif weather_main == 'Snow':
        return '❄️'
    elif weather_main == 'Mist' or weather_main == 'Fog':
        return '🌫️'
    elif weather_main in ['Smoke', 'Haze', 'Dust', 'Sand', 'Ash']:
        return '🌫️'
    elif weather_main == 'Tornado':
        return '🌪️'
    else:
        return '🌤️'

# Функция для получения русского названия дня недели
def get_russian_weekday(dt):
    """Возвращает название дня недели на русском"""
    weekdays = {
        0: 'Понедельник',
        1: 'Вторник',
        2: 'Среда',
        3: 'Четверг',
        4: 'Пятница',
        5: 'Суббота',
        6: 'Воскресенье'
    }
    return weekdays[dt.weekday()]

# 2. Функция: Прогноз на 5 дней
@bot.message_handler(func=lambda message: message.text == "📅 Прогноз на 5 дней")
def forecast_5_days(message):
    markup = types.InlineKeyboardMarkup(row_width=1)
    markup.add(
        types.InlineKeyboardButton("🏙️ Ввести город", callback_data="forecast_city"),
        types.InlineKeyboardButton("📍 Отправить геолокацию", callback_data="forecast_geo")
    )
    
    bot.send_message(
        message.chat.id,
        "📅 <b>Прогноз на 5 дней</b>\n\nВыберите способ:",
        parse_mode='HTML',
        reply_markup=markup
    )

@bot.callback_query_handler(func=lambda call: call.data == 'forecast_city')
def forecast_city_request(call):
    msg = bot.send_message(call.message.chat.id, "📍 Введите название города:")
    bot.register_next_step_handler(msg, process_forecast_city)
    bot.answer_callback_query(call.id)

def process_forecast_city(message):
    city = message.text.strip()
    if not city:
        bot.send_message(message.chat.id, "❌ Название города не может быть пустым")
        return
    
    bot.send_chat_action(message.chat.id, 'typing')
    
    # Получаем координаты
    lat, lon = get_coordinates_with_retry(city)
    if not lat or not lon:
        # Город не найден - предлагаем повторить
        markup = types.ReplyKeyboardMarkup(resize_keyboard=True, one_time_keyboard=True)
        markup.add(types.KeyboardButton("🔄 Повторить ввод"))
        markup.add(types.KeyboardButton("❌ Отмена"))
        
        msg = bot.send_message(
            message.chat.id,
            "❌ Извините, такой город не найден.\n\n"
            "Пожалуйста, проверьте правильность написания и попробуйте снова:",
            reply_markup=markup
        )
        bot.register_next_step_handler(msg, handle_forecast_city_retry)
        return
    
    show_5_day_forecast(message.chat.id, message.from_user.id, lat, lon, city)

def handle_forecast_city_retry(message):
    """Обработка повторной попытки ввода города для прогноза"""
    if message.text == "🔄 Повторить ввод":
        msg = bot.send_message(
            message.chat.id,
            "📍 Введите название города:",
            reply_markup=types.ReplyKeyboardRemove()
        )
        bot.register_next_step_handler(msg, process_forecast_city)
    else:
        bot.send_message(
            message.chat.id,
            "❌ Действие отменено",
            reply_markup=create_main_menu()
        )

@bot.callback_query_handler(func=lambda call: call.data == 'forecast_geo')
def forecast_geo_request(call):
    user_id = call.from_user.id
    user_data = load_user(user_id)
    
    if not user_data['lat'] or not user_data['lon']:
        # Устанавливаем флаг, что ждем локацию для прогноза
        user_data['waiting_for_forecast_location'] = True
        save_user(user_id, user_data)
        
        markup = types.ReplyKeyboardMarkup(resize_keyboard=True, one_time_keyboard=True)
        button = types.KeyboardButton("📍 Отправить местоположение", request_location=True)
        markup.add(button)
        markup.add(types.KeyboardButton("❌ Отмена"))
        
        bot.send_message(
            call.message.chat.id,
            "📍 Нажмите на кнопку ниже, чтобы отправить свое местоположение:",
            reply_markup=markup
        )
        bot.answer_callback_query(call.id)
        return
    
    lat = user_data['lat']
    lon = user_data['lon']
    city_name = user_data.get('city', 'вашей локации')
    
    show_5_day_forecast(call.message.chat.id, call.from_user.id, lat, lon, city_name)
    bot.answer_callback_query(call.id)

def show_5_day_forecast(chat_id, user_id, lat, lon, city_name):
    """Показывает прогноз на 5 дней"""
    bot.send_chat_action(chat_id, 'typing')
    forecast_data = get_hourly_weather(lat, lon)
    
    if not forecast_data:
        bot.send_message(chat_id, "❌ Не удалось получить прогноз")
        return
    
    # Группируем по дням
    daily_forecast = {}
    for item in forecast_data.get('list', [])[:40]:
        dt = datetime.fromtimestamp(item['dt'])
        date_key = dt.strftime('%Y-%m-%d')
        
        if date_key not in daily_forecast:
            daily_forecast[date_key] = {
                'dt': dt,
                'temps': [],
                'weather_items': [],
                'data': []
            }
        
        daily_forecast[date_key]['temps'].append(item['main']['temp'])
        daily_forecast[date_key]['weather_items'].append(item['weather'][0])
        daily_forecast[date_key]['data'].append(item)
    
    # Создаем inline клавиатуру
    markup = types.InlineKeyboardMarkup(row_width=1)
    for date_key, data in list(daily_forecast.items())[:5]:
        avg_temp = sum(data['temps']) / len(data['temps'])
        
        # Определяем наиболее частую погоду за день
        weather_counter = {}
        for w_item in data['weather_items']:
            key = w_item['main']
            weather_counter[key] = weather_counter.get(key, 0) + 1
        
        most_common_weather = max(weather_counter.items(), key=lambda x: x[1])[0]
        weather_id = data['weather_items'][0]['id']
        
        # Получаем эмодзи и русский день недели
        emoji = get_weather_emoji(most_common_weather, weather_id)
        weekday = get_russian_weekday(data['dt'])
        date_str = data['dt'].strftime('%d.%m')
        
        # Формат: Эмодзи День_недели Дата Температура
        btn_text = f"{emoji} {weekday} {date_str} | {avg_temp:.1f}°C"
        callback_data = f"day_{date_key}"
        markup.add(types.InlineKeyboardButton(btn_text, callback_data=callback_data))
    
    bot.send_message(
        chat_id,
        f"📅 <b>Прогноз на 5 дней для {city_name}</b>\n\nВыберите день для подробностей:",
        parse_mode='HTML',
        reply_markup=markup
    )
    
    # Сохраняем данные прогноза для callback
    serializable_forecast = {}
    for date_key, data in daily_forecast.items():
        serializable_forecast[date_key] = {
            'day_name': f"{get_russian_weekday(data['dt'])}, {data['dt'].strftime('%d.%m')}",
            'data': data['data']
        }
    
    user_data = load_user(user_id)
    user_data['forecast_data'] = serializable_forecast
    save_user(user_id, user_data)

@bot.callback_query_handler(func=lambda call: call.data.startswith('day_'))
def show_day_details(call):
    user_id = call.from_user.id
    date_key = call.data.replace('day_', '')
    
    user_data = load_user(user_id)
    forecast_data = user_data.get('forecast_data', {})
    day_data = forecast_data.get(date_key)
    
    if not day_data:
        bot.answer_callback_query(call.id, "❌ Данные не найдены")
        return
    
    # Формируем детальную информацию
    text = f"📅 <b>{day_data['day_name']}</b>\n\n"
    
    for item in day_data['data']:
        dt = datetime.fromtimestamp(item['dt'])
        time_str = dt.strftime('%H:%M')
        temp = item['main']['temp']
        desc = item['weather'][0]['description']
        humidity = item['main']['humidity']
        wind = item['wind']['speed']
        
        text += f"🕐 <b>{time_str}</b>: {temp}°C, {desc}\n"
        text += f"   💧 {humidity}% | 💨 {wind} м/с\n\n"
    
    # Кнопка "Назад"
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("◀️ Назад к прогнозу", callback_data="back_to_forecast"))
    
    # Обновляем сообщение
    try:
        bot.edit_message_text(
            text,
            call.message.chat.id,
            call.message.message_id,
            parse_mode='HTML',
            reply_markup=markup
        )
    except:
        pass
    
    bot.answer_callback_query(call.id)

@bot.callback_query_handler(func=lambda call: call.data == 'back_to_forecast')
def back_to_forecast(call):
    user_id = call.from_user.id
    user_data = load_user(user_id)
    forecast_data = user_data.get('forecast_data', {})
    
    # Создаем клавиатуру заново
    markup = types.InlineKeyboardMarkup(row_width=1)
    for date_key, data in list(forecast_data.items())[:5]:
        # Вычисляем среднюю температуру из данных
        temps = [item['main']['temp'] for item in data['data']]
        avg_temp = sum(temps) / len(temps)
        
        # Определяем наиболее частую погоду
        weather_counter = {}
        for item in data['data']:
            weather_main = item['weather'][0]['main']
            weather_counter[weather_main] = weather_counter.get(weather_main, 0) + 1
        
        most_common_weather = max(weather_counter.items(), key=lambda x: x[1])[0]
        weather_id = data['data'][0]['weather'][0]['id']
        
        # Получаем эмодзи
        emoji = get_weather_emoji(most_common_weather, weather_id)
        
        # Формат: Эмодзи День_недели Дата Температура
        btn_text = f"{emoji} {data['day_name']} | {avg_temp:.1f}°C"
        callback_data = f"day_{date_key}"
        markup.add(types.InlineKeyboardButton(btn_text, callback_data=callback_data))
    
    city_name = user_data.get('city', 'вашей локации')
    
    try:
        bot.edit_message_text(
            f"📅 <b>Прогноз на 5 дней для {city_name}</b>\n\nВыберите день для подробностей:",
            call.message.chat.id,
            call.message.message_id,
            parse_mode='HTML',
            reply_markup=markup
        )
    except:
        pass
    
    bot.answer_callback_query(call.id)

# 3. Функция: Поиск по геолокации
@bot.message_handler(func=lambda message: message.text == "📍 Отправить местоположение")
def request_location(message):
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, one_time_keyboard=True)
    button = types.KeyboardButton("📍 Отправить местоположение", request_location=True)
    markup.add(button)
    markup.add(types.KeyboardButton("❌ Отмена"))
    
    bot.send_message(
        message.chat.id,
        "📍 Нажмите на кнопку ниже, чтобы отправить свое местоположение:",
        reply_markup=markup
    )

@bot.message_handler(content_types=['location'])
def handle_location(message):
    lat = message.location.latitude
    lon = message.location.longitude
    
    user_id = message.from_user.id
    user_data = load_user(user_id)
    
    bot.send_chat_action(message.chat.id, 'typing')
    weather = get_current_weather(latitude=lat, longitude=lon)
    
    if weather:
        # Сохраняем локацию
        city_name = weather.get('name', 'Неизвестно')
        user_data['city'] = city_name
        user_data['lat'] = lat
        user_data['lon'] = lon
        
        # Проверяем, ожидали ли мы локацию для прогноза
        waiting_for_forecast = user_data.get('waiting_for_forecast_location', False)
        if waiting_for_forecast:
            user_data['waiting_for_forecast_location'] = False
            save_user(user_id, user_data)
            
            # Показываем прогноз на 5 дней
            show_5_day_forecast(message.chat.id, message.from_user.id, lat, lon, city_name)
        else:
            save_user(user_id, user_data)
            
            text = f"✅ Локация сохранена!\n\n{format_weather(weather)}"
            bot.send_message(
                message.chat.id,
                text,
                parse_mode='HTML',
                reply_markup=create_main_menu()
            )
    else:
        user_data['waiting_for_forecast_location'] = False
        save_user(user_id, user_data)
        
        bot.send_message(
            message.chat.id,
            "❌ Не удалось получить погоду для этой локации",
            reply_markup=create_main_menu()
        )

# 4. Функция: Погодные уведомления
@bot.message_handler(func=lambda message: message.text == "🔔 Погодные уведомления")
def weather_notifications(message):
    user_id = message.from_user.id
    user_data = load_user(user_id)
    
    current_status = user_data.get('notifications', {}).get('enabled', False)
    
    markup = types.InlineKeyboardMarkup()
    if current_status:
        markup.add(types.InlineKeyboardButton("❌ Выключить уведомления", callback_data="notif_off"))
        status_text = "✅ Уведомления <b>включены</b>"
    else:
        markup.add(types.InlineKeyboardButton("✅ Включить уведомления", callback_data="notif_on"))
        status_text = "❌ Уведомления <b>выключены</b>"
    
    bot.send_message(
        message.chat.id,
        f"🔔 <b>Погодные уведомления</b>\n\n{status_text}\n\n"
        "При включении вы будете получать уведомления каждые 2 часа о значительных изменениях погоды.",
        parse_mode='HTML',
        reply_markup=markup
    )

@bot.callback_query_handler(func=lambda call: call.data.startswith('notif_'))
def toggle_notifications(call):
    user_id = call.from_user.id
    user_data = load_user(user_id)
    
    if call.data == 'notif_on':
        user_data['notifications']['enabled'] = True
        status_text = "✅ Уведомления включены!"
        new_button = types.InlineKeyboardButton("❌ Выключить уведомления", callback_data="notif_off")
    else:
        user_data['notifications']['enabled'] = False
        status_text = "❌ Уведомления выключены!"
        new_button = types.InlineKeyboardButton("✅ Включить уведомления", callback_data="notif_on")
    
    save_user(user_id, user_data)
    
    markup = types.InlineKeyboardMarkup()
    markup.add(new_button)
    
    try:
        bot.edit_message_text(
            f"🔔 <b>Погодные уведомления</b>\n\n{status_text}",
            call.message.chat.id,
            call.message.message_id,
            parse_mode='HTML',
            reply_markup=markup
        )
    except:
        pass
    
    bot.answer_callback_query(call.id, status_text)

# 5. Функция: Сравнение городов
@bot.message_handler(func=lambda message: message.text == "⚖️ Сравнение городов")
def compare_cities_request(message):
    msg = bot.send_message(
        message.chat.id,
        "⚖️ Введите два города через запятую\n\nНапример: <code>Москва, Санкт-Петербург</code>",
        parse_mode='HTML'
    )
    bot.register_next_step_handler(msg, process_city_comparison)

def process_city_comparison(message):
    cities_text = message.text.strip()
    cities = [city.strip() for city in cities_text.split(',')]
    
    if len(cities) != 2:
        bot.send_message(
            message.chat.id,
            "❌ Пожалуйста, введите ровно два города через запятую"
        )
        return
    
    bot.send_chat_action(message.chat.id, 'typing')
    
    city1, city2 = cities
    weather1 = get_current_weather(city=city1)
    weather2 = get_current_weather(city=city2)
    
    if not weather1 or not weather2:
        bot.send_message(message.chat.id, "❌ Не удалось получить данные для одного или обоих городов")
        return
    
    # Создаем сравнительную таблицу
    name1 = weather1.get('name', city1)
    name2 = weather2.get('name', city2)
    
    temp1 = weather1.get('main', {}).get('temp', 'N/A')
    temp2 = weather2.get('main', {}).get('temp', 'N/A')
    
    feels1 = weather1.get('main', {}).get('feels_like', 'N/A')
    feels2 = weather2.get('main', {}).get('feels_like', 'N/A')
    
    humidity1 = weather1.get('main', {}).get('humidity', 'N/A')
    humidity2 = weather2.get('main', {}).get('humidity', 'N/A')
    
    wind1 = weather1.get('wind', {}).get('speed', 'N/A')
    wind2 = weather2.get('wind', {}).get('speed', 'N/A')
    
    pressure1 = weather1.get('main', {}).get('pressure', 'N/A')
    pressure2 = weather2.get('main', {}).get('pressure', 'N/A')
    
    desc1 = weather1.get('weather', [{}])[0].get('description', 'N/A')
    desc2 = weather2.get('weather', [{}])[0].get('description', 'N/A')
    
    # Определяем где теплее
    if temp1 != 'N/A' and temp2 != 'N/A':
        if temp1 > temp2:
            temp_diff = f"🔥 В {name1} теплее на {temp1 - temp2:.1f}°C"
        elif temp2 > temp1:
            temp_diff = f"🔥 В {name2} теплее на {temp2 - temp1:.1f}°C"
        else:
            temp_diff = "⚖️ Температура одинаковая"
    else:
        temp_diff = ""
    
    text = f"⚖️ <b>Сравнение городов</b>\n\n"
    text += f"<b>{name1}</b> vs <b>{name2}</b>\n\n"
    text += f"┌─────────────────────────┐\n"
    text += f"│ 🌡️ <b>Температура</b>         │\n"
    text += f"├─────────────────────────┤\n"
    text += f"│ {name1}: <b>{temp1}°C</b>\n"
    text += f"│ {name2}: <b>{temp2}°C</b>\n"
    text += f"└─────────────────────────┘\n\n"
    
    text += f"{temp_diff}\n\n"
    
    text += f"🤔 <b>Ощущается:</b>\n"
    text += f"  {name1}: {feels1}°C\n"
    text += f"  {name2}: {feels2}°C\n\n"
    
    text += f"💧 <b>Влажность:</b>\n"
    text += f"  {name1}: {humidity1}%\n"
    text += f"  {name2}: {humidity2}%\n\n"
    
    text += f"💨 <b>Ветер:</b>\n"
    text += f"  {name1}: {wind1} м/с\n"
    text += f"  {name2}: {wind2} м/с\n\n"
    
    text += f"🔽 <b>Давление:</b>\n"
    text += f"  {name1}: {pressure1} гПа\n"
    text += f"  {name2}: {pressure2} гПа\n\n"
    
    text += f"☁️ <b>Описание:</b>\n"
    text += f"  {name1}: {desc1}\n"
    text += f"  {name2}: {desc2}"
    
    bot.send_message(message.chat.id, text, parse_mode='HTML')

# 6. Функция: Расширенные данные
@bot.message_handler(func=lambda message: message.text == "📊 Расширенные данные")
def extended_data_request(message):
    markup = types.InlineKeyboardMarkup(row_width=1)
    markup.add(
        types.InlineKeyboardButton("🏙️ По городу", callback_data="ext_city"),
        types.InlineKeyboardButton("📍 По геолокации", callback_data="ext_geo")
    )
    
    bot.send_message(
        message.chat.id,
        "📊 <b>Расширенные данные о погоде</b>\n\nВыберите способ:",
        parse_mode='HTML',
        reply_markup=markup
    )

@bot.callback_query_handler(func=lambda call: call.data == 'ext_city')
def extended_by_city(call):
    msg = bot.send_message(call.message.chat.id, "📍 Введите название города:")
    bot.register_next_step_handler(msg, process_extended_city)
    bot.answer_callback_query(call.id)

def process_extended_city(message):
    city = message.text.strip()
    if not city:
        bot.send_message(message.chat.id, "❌ Название города не может быть пустым")
        return
    
    bot.send_chat_action(message.chat.id, 'typing')
    
    # Получаем координаты
    lat, lon = get_coordinates_with_retry(city)
    if not lat or not lon:
        # Город не найден - предлагаем повторить
        markup = types.ReplyKeyboardMarkup(resize_keyboard=True, one_time_keyboard=True)
        markup.add(types.KeyboardButton("🔄 Повторить ввод"))
        markup.add(types.KeyboardButton("❌ Отмена"))
        
        msg = bot.send_message(
            message.chat.id,
            "❌ Извините, такой город не найден.\n\n"
            "Пожалуйста, проверьте правильность написания и попробуйте снова:",
            reply_markup=markup
        )
        bot.register_next_step_handler(msg, handle_extended_city_retry)
        return
    
    # Получаем погоду и качество воздуха
    weather = get_current_weather(latitude=lat, longitude=lon)
    air_data = get_air_pollution(lat, lon)
    
    if weather:
        text = format_extended_weather(weather, air_data)
        bot.send_message(message.chat.id, text, parse_mode='HTML', reply_markup=create_main_menu())
    else:
        bot.send_message(message.chat.id, "❌ Не удалось получить данные", reply_markup=create_main_menu())

def handle_extended_city_retry(message):
    """Обработка повторной попытки ввода города для расширенных данных"""
    if message.text == "🔄 Повторить ввод":
        msg = bot.send_message(
            message.chat.id,
            "📍 Введите название города:",
            reply_markup=types.ReplyKeyboardRemove()
        )
        bot.register_next_step_handler(msg, process_extended_city)
    else:
        bot.send_message(
            message.chat.id,
            "❌ Действие отменено",
            reply_markup=create_main_menu()
        )

@bot.callback_query_handler(func=lambda call: call.data == 'ext_geo')
def extended_by_geo(call):
    user_id = call.from_user.id
    user_data = load_user(user_id)
    
    if not user_data['lat'] or not user_data['lon']:
        bot.answer_callback_query(
            call.id,
            "❌ Сначала отправьте местоположение!",
            show_alert=True
        )
        return
    
    bot.send_chat_action(call.message.chat.id, 'typing')
    
    lat = user_data['lat']
    lon = user_data['lon']
    
    # Получаем погоду и качество воздуха
    weather = get_current_weather(latitude=lat, longitude=lon)
    air_data = get_air_pollution(lat, lon)
    
    if weather:
        text = format_extended_weather(weather, air_data)
        bot.send_message(call.message.chat.id, text, parse_mode='HTML')
    else:
        bot.send_message(call.message.chat.id, "❌ Не удалось получить данные")
    
    bot.answer_callback_query(call.id)

# Обработка отмены
@bot.message_handler(func=lambda message: message.text == "❌ Отмена")
def cancel_action(message):
    bot.send_message(
        message.chat.id,
        "❌ Действие отменено",
        reply_markup=create_main_menu()
    )

# Система уведомлений (фоновая задача)
def notification_worker():
    """Проверяет погоду каждые 2 часа и отправляет уведомления"""
    while True:
        try:
            time.sleep(7200)  # 2 часа
            
            # Получаем всех пользователей с включенными уведомлениями
            users_with_notifications = get_all_users_with_notifications()
            
            for user_id, user_data in users_with_notifications:
                if not user_data['lat'] or not user_data['lon']:
                    continue
                
                lat = user_data['lat']
                lon = user_data['lon']
                
                # Получаем текущую погоду
                weather = get_current_weather(latitude=lat, longitude=lon)
                if not weather:
                    continue
                
                # Получаем прогноз
                forecast = get_hourly_weather(lat, lon)
                if not forecast:
                    continue
                
                # Проверяем изменения
                notifications = []
                
                # Проверка на дождь в ближайшие 24 часа
                for item in forecast.get('list', [])[:8]:
                    weather_main = item['weather'][0]['main']
                    if weather_main in ['Rain', 'Drizzle', 'Thunderstorm']:
                        dt = datetime.fromtimestamp(item['dt'])
                        notifications.append(f"🌧️ Ожидается дождь: {dt.strftime('%d.%m в %H:%M')}")
                        break
                
                # Проверка на снег
                for item in forecast.get('list', [])[:8]:
                    weather_main = item['weather'][0]['main']
                    if weather_main == 'Snow':
                        dt = datetime.fromtimestamp(item['dt'])
                        notifications.append(f"❄️ Ожидается снег: {dt.strftime('%d.%m в %H:%M')}")
                        break
                
                # Проверка на сильный ветер
                wind_speed = weather.get('wind', {}).get('speed', 0)
                if wind_speed > 10:
                    notifications.append(f"💨 Сильный ветер: {wind_speed} м/с")
                
                # Отправляем уведомления
                if notifications:
                    city_name = user_data.get('city', 'вашей локации')
                    text = f"🔔 <b>Погодное уведомление для {city_name}</b>\n\n"
                    text += "\n".join(notifications)
                    
                    try:
                        bot.send_message(user_id, text, parse_mode='HTML')
                    except Exception as e:
                        print(f"Ошибка отправки уведомления пользователю {user_id}: {e}")
        
        except Exception as e:
            print(f"Ошибка в notification_worker: {e}")

# Запуск фонового потока для уведомлений
def start_notification_thread():
    thread = threading.Thread(target=notification_worker, daemon=True)
    thread.start()

# Обработка всех остальных текстовых сообщений
@bot.message_handler(func=lambda message: True)
def handle_all_messages(message):
    bot.send_message(
        message.chat.id,
        "❓ Я не понимаю эту команду. Используйте меню ниже:",
        reply_markup=create_main_menu()
    )

if __name__ == '__main__':
    print("🤖 Бот запущен...")
    start_notification_thread()
    
    try:
        bot.infinity_polling(timeout=60, long_polling_timeout=60)
    except Exception as e:
        print(f"Ошибка: {e}")
        time.sleep(5)
