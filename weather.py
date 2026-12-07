"""
Модуль получения актуальной погоды в г. Кемерово и подбора одежды для малыша на прогулку.
Использует бесплатный Open-Meteo API (без ключа) с резервным источником wttr.in и кэшированием на 10 минут.
"""

import logging
import time
from typing import Any, Dict, List, Optional, Tuple
import requests

import time_utils

logger = logging.getLogger("baby_tracker.weather")

# Координаты г. Кемерово
KEMEROVO_LAT = 55.3547
KEMEROVO_LON = 86.0873
KEMEROVO_CITY = "Кемерово"

# Кэш погоды в памяти (10 минут)
_CACHE_TTL_SEC = 600
_weather_cache: Dict[str, Any] = {
    "timestamp": 0.0,
    "data": None,
}

# Расшифровка WMO кодов погоды
WMO_WEATHER_MAP: Dict[int, Tuple[str, str]] = {
    0: ("Ясно", "☀️"),
    1: ("Преимущественно ясно", "🌤"),
    2: ("Переменная облачность", "⛅️"),
    3: ("Пасмурно", "☁️"),
    45: ("Туман", "🌫"),
    48: ("Изморозь / туман", "🌫"),
    51: ("Слабая морось", "🌦"),
    53: ("Умеренная морось", "🌦"),
    55: ("Сильная морось", "🌧"),
    56: ("Ледяная морось", "🌧"),
    57: ("Сильная ледяная морось", "🌧"),
    61: ("Небольшой дождь", "🌦"),
    63: ("Умеренный дождь", "🌧"),
    65: ("Сильный дождь", "🌧"),
    66: ("Ледяной дождь", "🌧"),
    67: ("Сильный ледяной дождь", "🌧"),
    71: ("Небольшой снег", "🌨"),
    73: ("Умеренный снег", "❄️"),
    75: ("Сильный снег", "❄️"),
    77: ("Снежная крупа", "🌨"),
    80: ("Ливневый дождь", "🌧"),
    81: ("Умеренный ливень", "🌧"),
    82: ("Сильный ливень", "⛈"),
    85: ("Снегопад", "❄️"),
    86: ("Сильный снегопад", "❄️"),
    95: ("Гроза", "⛈"),
    96: ("Гроза с градом", "⛈"),
    99: ("Сильная гроза с градом", "⛈"),
}


def _fetch_open_meteo() -> Dict[str, Any]:
    """Запрашивает текущую погоду в Кемерово через Open-Meteo."""
    url = "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": KEMEROVO_LAT,
        "longitude": KEMEROVO_LON,
        "current": "temperature_2m,apparent_temperature,relative_humidity_2m,wind_speed_10m,weather_code",
        "timezone": "Asia/Novosibirsk",
    }
    resp = requests.get(url, params=params, timeout=6)
    resp.raise_for_status()
    payload = resp.json()
    cur = payload["current"]

    code = int(cur.get("weather_code", 3))
    cond_text, cond_icon = WMO_WEATHER_MAP.get(code, ("Облачно", "☁️"))

    return {
        "city": KEMEROVO_CITY,
        "temp_c": round(float(cur["temperature_2m"]), 1),
        "feels_like_c": round(float(cur["apparent_temperature"]), 1),
        "humidity": int(cur.get("relative_humidity_2m", 0)),
        "wind_kmh": round(float(cur.get("wind_speed_10m", 0)), 1),
        "wind_ms": round(float(cur.get("wind_speed_10m", 0)) / 3.6, 1),
        "weather_code": code,
        "condition_text": cond_text,
        "condition_icon": cond_icon,
        "source": "Open-Meteo",
        "updated_at": time_utils.get_local_now().strftime("%H:%M"),
    }


def _fetch_wttr_fallback() -> Dict[str, Any]:
    """Резервный источник погоды для Кемерово через wttr.in."""
    url = "https://wttr.in/Kemerovo?format=j1"
    resp = requests.get(url, timeout=6)
    resp.raise_for_status()
    data = resp.json()["current_condition"][0]

    temp_c = round(float(data["temp_C"]), 1)
    feels_like_c = round(float(data["FeelsLikeC"]), 1)
    wind_kmh = round(float(data.get("windspeedKmph", 0)), 1)
    humidity = int(data.get("humidity", 0))
    desc = ""
    if data.get("lang_ru"):
        desc = data["lang_ru"][0].get("value", "")
    elif data.get("weatherDesc"):
        desc = data["weatherDesc"][0].get("value", "")

    return {
        "city": KEMEROVO_CITY,
        "temp_c": temp_c,
        "feels_like_c": feels_like_c,
        "humidity": humidity,
        "wind_kmh": wind_kmh,
        "wind_ms": round(wind_kmh / 3.6, 1),
        "weather_code": 3,
        "condition_text": desc or "Погода в Кемерово",
        "condition_icon": "🌡",
        "source": "wttr.in",
        "updated_at": time_utils.get_local_now().strftime("%H:%M"),
    }


def get_kemerovo_weather(force: bool = False) -> Dict[str, Any]:
    """Возвращает актуальную погоду в Кемерово (с кэшем на 10 минут)."""
    now = time.time()
    if not force and _weather_cache["data"] and (now - _weather_cache["timestamp"] < _CACHE_TTL_SEC):
        return _weather_cache["data"]

    try:
        data = _fetch_open_meteo()
        _weather_cache["data"] = data
        _weather_cache["timestamp"] = now
        return data
    except Exception as e:
        logger.warning(f"Open-Meteo weather fetch failed: {e}")

    try:
        data = _fetch_wttr_fallback()
        _weather_cache["data"] = data
        _weather_cache["timestamp"] = now
        return data
    except Exception as e:
        logger.error(f"Fallback wttr.in weather fetch failed: {e}")
        if _weather_cache["data"]:
            return _weather_cache["data"]
        raise RuntimeError("Не удалось получить данные о погоде в Кемерово")


def get_clothing_recommendation(
    temp_c: float,
    feels_like_c: float,
    wind_ms: float = 0.0,
    weather_code: int = 0,
    age_months: int = 3,
) -> Dict[str, Any]:
    """
    Подбирает список одежды для малыша с учетом ощущаемой температуры (feels_like_c),
    ветра, осадков и возраста (в коляске до ~12 мес действует правило +1 слой).
    """
    t = feels_like_c
    is_stroller_age = age_months < 12

    if t <= -25:
        regime = "extreme_cold"
        badge = "Сильный мороз"
        badge_color = "red"
        title = "Прогулка на улице не рекомендуется"
        walk_duration = "До 15–20 мин (только при необходимости) или сон на балконе"
        summary = (
            f"По ощущениям {t:+.0f}°C — слишком морозно для длительной прогулки. "
            "Малышу комфортнее подышать свежим воздухом у приоткрытого окна или на застеклённом балконе."
        )
        layers = [
            {"layer": "1 слой (база)", "item": "Х/б слип или боди + ползунки (плотный трикотаж)", "icon": "👕"},
            {"layer": "2 слой (тепло)", "item": "Тёплая флисовая или шерстяная поддёва (меринос)", "icon": "🧶"},
            {"layer": "3 слой (верх)", "item": "Зимний пуховый или мембранный комбинезон (300+ г)", "icon": "🧥"},
            {"layer": "Коляска", "item": "Тёплый зимний конверт на овчине/пуху + накидка на ножки", "icon": "🛌"},
            {"layer": "Голова и руки", "item": "Тонкий чепчик + тёплая шапка-шлем, шерстяные носки, варежки/пинетки", "icon": "🧤"},
        ]
    elif t <= -15:
        regime = "cold_winter"
        badge = "Морозная зима"
        badge_color = "sky"
        title = "Тёплая зимняя многослойность"
        walk_duration = "30–60 минут (следите, чтобы не задувал ветер)"
        summary = (
            f"По ощущениям {t:+.0f}°C — типичная сибирская зима. "
            "Обязательно 3 полноценных слоя одежды и утеплённый конверт в коляску."
        )
        layers = [
            {"layer": "1 слой (база)", "item": "Х/б слип с закрытыми ножками (или боди + колготки)", "icon": "👕"},
            {"layer": "2 слой (тепло)", "item": "Флисовый или вязаный комбинезон (поддёва)", "icon": "🧶"},
            {"layer": "3 слой (верх)", "item": "Зимний комбинезон (утеплитель 250–300 г или пух)", "icon": "🧥"},
            {"layer": "Коляска", "item": "Зимний конверт в коляску (или тёплое одеяло + накидка)", "icon": "🛌"},
            {"layer": "Голова и ноги", "item": "Тонкий чепчик + зимняя шапка-шлем, тёплые носочки, закрытые ручки", "icon": "🧢"},
        ]
    elif t <= -5:
        regime = "mild_winter"
        badge = "Зима"
        badge_color = "blue"
        title = "Комфортная зимняя прогулка"
        walk_duration = "1–1.5 часа"
        summary = (
            f"По ощущениям {t:+.0f}°C — комфортный зимний мороз. "
            "Подойдёт базовый слой, флис и зимний комбинезон без перегрева."
        )
        layers = [
            {"layer": "1 слой (база)", "item": "Х/б слип (или боди + штанишки/носочки)", "icon": "👕"},
            {"layer": "2 слой (тепло)", "item": "Тонкий флисовый комбинезон (поддёва)", "icon": "🧶"},
            {"layer": "3 слой (верх)", "item": "Зимний комбинезон (200–250 г)", "icon": "🧥"},
            {"layer": "Коляска", "item": "Флисовый плед или облегчённый конверт на случай сна", "icon": "🛌"},
            {"layer": "Голова и ноги", "item": "Зимняя шапка, тёплые носки, пинетки/отвороты на рукавах", "icon": "🧢"},
        ]
    elif t <= 5:
        regime = "chilly"
        badge = "Около нуля"
        badge_color = "indigo"
        title = "Демисезон с утеплением"
        walk_duration = "1.5–2 часа"
        summary = (
            f"По ощущениям {t:+.0f}°C — сыро и прохладно. "
            "Лучше надеть демисезонный комбинезон и взять плед в коляску."
        )
        layers = [
            {"layer": "1 слой (база)", "item": "Х/б слип или боди + ползунки", "icon": "👕"},
            {"layer": "2 слой (тепло)", "item": "Лёгкий флисовый или хлопковый начёс-костюмчик", "icon": "🧶"},
            {"layer": "3 слой (верх)", "item": "Демисезонный комбинезон (утеплитель 100–150 г)", "icon": "🧥"},
            {"layer": "Коляска", "item": "Вязаный или флисовый плед на ножки", "icon": "🛌"},
            {"layer": "Голова и ноги", "item": "Демисезонная шапка, носочки потеплее", "icon": "🧢"},
        ]
    elif t <= 12:
        regime = "cool"
        badge = "Прохладно"
        badge_color = "amber"
        title = "Лёгкий демисезон"
        walk_duration = "2+ часа"
        summary = (
            f"По ощущениям {t:+.0f}°C — свежая весна/осень. "
            "Достаточно базового слоя и облегчённого комбинезона с защитой от ветра."
        )
        layers = [
            {"layer": "1 слой (база)", "item": "Х/б боди с длинным рукавом + штанишки (или слип)", "icon": "👕"},
            {"layer": "2 слой (верх)", "item": "Комбинезон софтшелл / тонкий синтепон (80 г) или плотный флис", "icon": "🧥"},
            {"layer": "Коляска", "item": "Лёгкий хлопковый или муслиновый плед на сон", "icon": "🛌"},
            {"layer": "Голова и ноги", "item": "Тонкая трикотажная шапочка и носочки", "icon": "🧢"},
        ]
    elif t <= 18:
        regime = "mild"
        badge = "Свежо"
        badge_color = "emerald"
        title = "Трикотаж + ветрозащита"
        walk_duration = "Без ограничений"
        summary = (
            f"По ощущениям {t:+.0f}°C — приятно тепло, но возможен прохладный ветерок."
        )
        layers = [
            {"layer": "1 слой (база)", "item": "Х/б боди + штанишки (или лёгкий слип)", "icon": "👕"},
            {"layer": "2 слой (верх)", "item": "Вязаная кофточка, худи или лёгкий флисовый комбинезон", "icon": "🧥"},
            {"layer": "Голова и ноги", "item": "Тонкая шапочка/чепчик (при ветре), носочки, лёгкая пелёнка в коляску", "icon": "🧢"},
        ]
    elif t <= 24:
        regime = "warm"
        badge = "Тепло"
        badge_color = "emerald"
        title = "Лёгкая прогулочная одежда"
        walk_duration = "Без ограничений"
        summary = (
            f"По ощущениям {t:+.0f}°C — тепло и комфортно. Важно не кутать малыша!"
        )
        layers = [
            {"layer": "1 слой", "item": "Лёгкий х/б слип или боди + тонкие штанишки", "icon": "👕"},
            {"layer": "Дополнительно", "item": "Тонкие носочки и муслиновая пелёнка (прикрыть, если уснёт)", "icon": "🛌"},
            {"layer": "Голова", "item": "Лёгкая панамка или косынка на открытом солнце", "icon": "👒"},
        ]
    else:
        regime = "hot"
        badge = "Жарко"
        badge_color = "orange"
        title = "Минимум одежды, бережём от перегрева"
        walk_duration = "Утром и вечером, в тени"
        summary = (
            f"По ощущениям {t:+.0f}°C — жарко! На жаре малыши перегреваются гораздо быстрее взрослых."
        )
        layers = [
            {"layer": "Одежда", "item": "Тонкий х/б боди с коротким рукавом или песочник", "icon": "👕"},
            {"layer": "Голова", "item": "Лёгкая дышащая панамка от солнца", "icon": "👒"},
            {"layer": "Коляска", "item": "НЕ накрывайте коляску плотной пелёнкой (создаёт парник!)", "icon": "⛱"},
        ]

    # Дополнительные предупреждения (ветер, осадки)
    alerts: List[str] = []
    if wind_ms >= 6.0:
        alerts.append(f"💨 Ветер {wind_ms} м/с — поднимите капюшон коляски или используйте ветрозащиту.")
    if weather_code in (51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82):
        alerts.append("🌧 На улице дождь — обязательно возьмите дождевик на коляску.")
    elif weather_code in (71, 73, 75, 77, 85, 86):
        alerts.append("❄️ Идёт снег — прикройте коляску козырьком или накидкой от снега.")

    if is_stroller_age:
        age_rule = "👶 До 1 года малыш лежит в коляске неподвижно — действует правило «как на себя + 1 слой» (роль лишнего слоя часто выполняет конверт или плед)."
    else:
        age_rule = "🏃 Малыш уже активно двигается — не надевайте лишних слоёв, чтобы не вспотел."

    check_tip = "Проверяйте температуру по задней поверхности шеи или переносице (не по носику и ручкам): шея должна быть тёплой и сухой."

    return {
        "regime": regime,
        "badge": badge,
        "badge_color": badge_color,
        "title": title,
        "walk_duration": walk_duration,
        "summary": summary,
        "layers": layers,
        "alerts": alerts,
        "age_rule": age_rule,
        "check_tip": check_tip,
    }
