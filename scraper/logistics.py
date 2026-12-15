# -*- coding: utf-8 -*-
"""
STORM PRINT RADAR - End-to-End Russian Logistics & Landed Cost Engine
Calculates origin hub, road/air distance, item gross weight, carrier tariffs,
transit days, ETA dates, and multi-carrier quotes for any settlement in Russia.
"""

from datetime import datetime, timedelta
import json
import math
import os
import re
import threading
from typing import Any, Dict, List, Optional, Tuple
import urllib.parse

import requests
from core.config import DATA_DIR

CUSTOM_SETTLEMENTS_FILE = os.path.join(DATA_DIR, "custom_settlements.json")

_CUSTOM_LOCK = threading.Lock()
_ROUTE_CACHE: Dict[Tuple[str, str, int, int], Dict[str, Any]] = {}

RU_MONTHS_SHORT = (
    "", "янв", "фев", "мар", "апр", "мая", "июн",
    "июл", "авг", "сен", "окт", "ноя", "дек",
)

# Built-in directory of Russian cities & towns:
# (id, name, region, federal_district, lat, lon, tier)
# tier: "macro" (federal fulfillment hub), "regional" (regional capital / major hub),
#       "city" (industrial city with TK terminals), "town" (small town / CDEK + Post),
#       "air" (isolated / aviation / ferry zone: Kaliningrad, Norilsk, Kamchatka, Sakhalin, Yakutsk, Magadan, Anadyr)
BUILTIN_SETTLEMENTS_RAW: List[Tuple[str, str, str, str, float, float, str]] = [
    # Центральный ФО
    ("msk", "Москва", "Москва и МО", "ЦФО", 55.7558, 37.6173, "macro"),
    ("balashikha", "Балашиха", "Московская область", "ЦФО", 55.7963, 37.9382, "city"),
    ("khimki", "Химки", "Московская область", "ЦФО", 55.8970, 37.4297, "city"),
    ("podolsk", "Подольск", "Московская область", "ЦФО", 55.4312, 37.5447, "city"),
    ("korolev", "Королев", "Московская область", "ЦФО", 55.9226, 37.8549, "city"),
    ("mytishchi", "Мытищи", "Московская область", "ЦФО", 55.9116, 37.7308, "city"),
    ("lyubertsy", "Люберцы", "Московская область", "ЦФО", 55.6758, 37.8939, "city"),
    ("krasnogorsk", "Красногорск", "Московская область", "ЦФО", 55.8310, 37.3302, "city"),
    ("elektrostal", "Электросталь", "Московская область", "ЦФО", 55.7896, 38.4466, "city"),
    ("kolomna", "Коломна", "Московская область", "ЦФО", 55.0794, 38.7783, "city"),
    ("odintsovo", "Одинцово", "Московская область", "ЦФО", 55.6789, 37.2639, "city"),
    ("serpukhov", "Серпухов", "Московская область", "ЦФО", 54.9139, 37.4169, "city"),
    ("voronezh", "Воронеж", "Воронежская область", "ЦФО", 51.6720, 39.1843, "regional"),
    ("yaroslavl", "Ярославль", "Ярославская область", "ЦФО", 57.6261, 39.8845, "regional"),
    ("rybinsk", "Рыбинск", "Ярославская область", "ЦФО", 58.0485, 38.8583, "city"),
    ("ryazan", "Рязань", "Рязанская область", "ЦФО", 54.6269, 39.6916, "regional"),
    ("lipetsk", "Липецк", "Липецкая область", "ЦФО", 52.6088, 39.5992, "regional"),
    ("tula", "Тула", "Тульская область", "ЦФО", 54.1961, 37.6182, "regional"),
    ("novomoskovsk", "Новомосковск", "Тульская область", "ЦФО", 54.0108, 38.2917, "city"),
    ("kursk", "Курск", "Курская область", "ЦФО", 51.7373, 36.1873, "regional"),
    ("tver", "Тверь", "Тверская область", "ЦФО", 56.8587, 35.9176, "regional"),
    ("ivanovo", "Иваново", "Ивановская область", "ЦФО", 57.0004, 40.9739, "regional"),
    ("bryansk", "Брянск", "Брянская область", "ЦФО", 53.2521, 34.3717, "regional"),
    ("belgorod", "Белгород", "Белгородская область", "ЦФО", 50.5954, 36.5873, "regional"),
    ("stary_oskol", "Старый Оскол", "Белгородская область", "ЦФО", 51.2967, 37.8417, "city"),
    ("vladimir", "Владимир", "Владимирская область", "ЦФО", 56.1290, 40.4066, "regional"),
    ("kovrov", "Ковров", "Владимирская область", "ЦФО", 56.3572, 41.3192, "city"),
    ("murom", "Муром", "Владимирская область", "ЦФО", 55.5750, 42.0525, "city"),
    ("kaluga", "Калуга", "Калужская область", "ЦФО", 54.5293, 36.2754, "regional"),
    ("obninsk", "Обнинск", "Калужская область", "ЦФО", 55.0968, 36.6101, "city"),
    ("smolensk", "Смоленск", "Смоленская область", "ЦФО", 54.7818, 32.0401, "regional"),
    ("orel", "Орел", "Орловская область", "ЦФО", 52.9651, 36.0785, "regional"),
    ("tambov", "Тамбов", "Тамбовская область", "ЦФО", 52.7212, 41.4523, "regional"),
    ("kostroma", "Кострома", "Костромская область", "ЦФО", 57.7679, 40.9269, "regional"),
    # Северо-Западный ФО
    ("spb", "Санкт-Петербург", "Санкт-Петербург и ЛО", "СЗФО", 59.9343, 30.3351, "macro"),
    ("gatchina", "Гатчина", "Ленинградская область", "СЗФО", 59.5663, 30.1282, "city"),
    ("vyborg", "Выборг", "Ленинградская область", "СЗФО", 60.7135, 28.7497, "city"),
    ("kaliningrad", "Калининград", "Калининградская область", "СЗФО", 54.7104, 20.4522, "air"),
    ("arkhangelsk", "Архангельск", "Архангельская область", "СЗФО", 64.5399, 40.5158, "regional"),
    ("severodvinsk", "Северодвинск", "Архангельская область", "СЗФО", 64.5635, 39.8302, "city"),
    ("cherepovets", "Череповец", "Вологодская область", "СЗФО", 59.1323, 37.9092, "city"),
    ("vologda", "Вологда", "Вологодская область", "СЗФО", 59.2205, 39.8915, "regional"),
    ("murmansk", "Мурманск", "Мурманская область", "СЗФО", 68.9585, 33.0827, "regional"),
    ("apatity", "Апатиты", "Мурманская область", "СЗФО", 67.5641, 33.4031, "town"),
    ("petrozavodsk", "Петрозаводск", "Республика Карелия", "СЗФО", 61.7849, 34.3469, "regional"),
    ("syktyvkar", "Сыктывкар", "Республика Коми", "СЗФО", 61.6688, 50.8364, "regional"),
    ("ukhta", "Ухта", "Республика Коми", "СЗФО", 63.5667, 53.6833, "city"),
    ("vorkuta", "Воркута", "Республика Коми", "СЗФО", 67.4988, 64.0525, "air"),
    ("veliky_novgorod", "Великий Новгород", "Новгородская область", "СЗФО", 58.5228, 31.2699, "regional"),
    ("pskov", "Псков", "Псковская область", "СЗФО", 57.8194, 28.3318, "regional"),
    ("naryan_mar", "Нарьян-Мар", "Ненецкий АО", "СЗФО", 67.6387, 53.0037, "air"),
    # Приволжский ФО
    ("kazan", "Казань", "Республика Татарстан", "ПФО", 55.7961, 49.1064, "macro"),
    ("nab_chelny", "Набережные Челны", "Республика Татарстан", "ПФО", 55.7436, 52.3958, "city"),
    ("nizhnekamsk", "Нижнекамск", "Республика Татарстан", "ПФО", 55.6366, 51.8245, "city"),
    ("almetyevsk", "Альметьевск", "Республика Татарстан", "ПФО", 54.9014, 52.2971, "city"),
    ("zelenodolsk", "Зеленодольск", "Республика Татарстан", "ПФО", 55.8465, 48.5179, "city"),
    ("nn", "Нижний Новгород", "Нижегородская область", "ПФО", 56.2965, 43.9361, "regional"),
    ("dzerzhinsk", "Дзержинск", "Нижегородская область", "ПФО", 56.2389, 43.4631, "city"),
    ("arzamas", "Арзамас", "Нижегородская область", "ПФО", 55.3948, 43.8399, "city"),
    ("sarov", "Саров", "Нижегородская область", "ПФО", 54.9358, 43.3235, "town"),
    ("samara", "Самара", "Самарская область", "ПФО", 53.1959, 50.1002, "macro"),
    ("tolyatti", "Тольятти", "Самарская область", "ПФО", 53.5078, 49.4204, "city"),
    ("syzran", "Сызрань", "Самарская область", "ПФО", 53.1558, 48.4696, "city"),
    ("ufa", "Уфа", "Республика Башкортостан", "ПФО", 54.7388, 55.9721, "regional"),
    ("sterlitamak", "Стерлитамак", "Республика Башкортостан", "ПФО", 53.6304, 55.9308, "city"),
    ("salavat", "Салават", "Республика Башкортостан", "ПФО", 53.3616, 55.9246, "city"),
    ("neftekamsk", "Нефтекамск", "Республика Башкортостан", "ПФО", 56.0884, 54.2483, "city"),
    ("oktyabrsky", "Октябрьский", "Республика Башкортостан", "ПФО", 54.4815, 53.4710, "city"),
    ("beloretsk", "Белорецк", "Республика Башкортостан", "ПФО", 53.9675, 58.3994, "town"),
    ("perm", "Пермь", "Пермский край", "ПФО", 58.0105, 56.2502, "regional"),
    ("berezniki", "Березники", "Пермский край", "ПФО", 59.4079, 56.8204, "city"),
    ("solikamsk", "Соликамск", "Пермский край", "ПФО", 59.6442, 56.7689, "city"),
    ("chaikovsky", "Чайковский", "Пермский край", "ПФО", 56.7686, 54.1148, "city"),
    ("saratov", "Саратов", "Саратовская область", "ПФО", 51.5336, 46.0343, "regional"),
    ("engels", "Энгельс", "Саратовская область", "ПФО", 51.4855, 46.1267, "city"),
    ("balakovo", "Балаково", "Саратовская область", "ПФО", 52.0384, 47.7836, "city"),
    ("izhevsk", "Ижевск", "Удмуртская Республика", "ПФО", 56.8527, 53.2045, "regional"),
    ("votkinsk", "Воткинск", "Удмуртская Республика", "ПФО", 57.0519, 53.9872, "city"),
    ("glazov", "Глазов", "Удмуртская Республика", "ПФО", 58.1394, 52.6583, "city"),
    ("ulyanovsk", "Ульяновск", "Ульяновская область", "ПФО", 54.3142, 48.4031, "regional"),
    ("dimitrovgrad", "Димитровград", "Ульяновская область", "ПФО", 54.2139, 49.6184, "city"),
    ("orenburg", "Оренбург", "Оренбургская область", "ПФО", 51.7682, 55.0970, "regional"),
    ("orsk", "Орск", "Оренбургская область", "ПФО", 51.2294, 58.4752, "city"),
    ("buzuluk", "Бузулук", "Оренбургская область", "ПФО", 52.7881, 52.2625, "city"),
    ("penza", "Пенза", "Пензенская область", "ПФО", 53.1950, 45.0183, "regional"),
    ("kirov", "Киров", "Кировская область", "ПФО", 58.6036, 49.6680, "regional"),
    ("cheboksary", "Чебоксары", "Чувашская Республика", "ПФО", 56.1463, 47.2511, "regional"),
    ("saransk", "Саранск", "Республика Мордовия", "ПФО", 54.1874, 45.1839, "regional"),
    ("yoshkar_ola", "Йошкар-Ола", "Республика Марий Эл", "ПФО", 56.6316, 47.8862, "regional"),
    # Южный и Северо-Кавказский ФО
    ("krasnodar", "Краснодар", "Краснодарский край", "ЮФО", 45.0355, 38.9753, "macro"),
    ("sochi", "Сочи", "Краснодарский край", "ЮФО", 43.5855, 39.7231, "city"),
    ("novorossiysk", "Новороссийск", "Краснодарский край", "ЮФО", 44.7239, 37.7688, "city"),
    ("armavir", "Армавир", "Краснодарский край", "ЮФО", 44.9969, 41.1278, "city"),
    ("anapa", "Анапа", "Краснодарский край", "ЮФО", 44.8949, 37.3162, "city"),
    ("rostov", "Ростов-на-Дону", "Ростовская область", "ЮФО", 47.2357, 39.7015, "macro"),
    ("taganrog", "Таганрог", "Ростовская область", "ЮФО", 47.2362, 38.8969, "city"),
    ("shakhty", "Шахты", "Ростовская область", "ЮФО", 47.7096, 40.2154, "city"),
    ("volgodonsk", "Волгодонск", "Ростовская область", "ЮФО", 47.5147, 42.1531, "city"),
    ("novocherkassk", "Новочеркасск", "Ростовская область", "ЮФО", 47.4222, 40.0939, "city"),
    ("volgograd", "Волгоград", "Волгоградская область", "ЮФО", 48.7080, 44.5133, "regional"),
    ("volzhsky", "Волжский", "Волгоградская область", "ЮФО", 48.7858, 44.7797, "city"),
    ("astrakhan", "Астрахань", "Астраханская область", "ЮФО", 46.3477, 48.0302, "regional"),
    ("simferopol", "Симферополь", "Республика Крым", "ЮФО", 44.9521, 34.1024, "regional"),
    ("sevastopol", "Севастополь", "Севастополь", "ЮФО", 44.6166, 33.5254, "regional"),
    ("elista", "Элиста", "Республика Калмыкия", "ЮФО", 46.3078, 44.2698, "regional"),
    ("maykop", "Майкоп", "Республика Адыгея", "ЮФО", 44.6098, 40.1006, "regional"),
    ("stavropol", "Ставрополь", "Ставропольский край", "СКФО", 45.0445, 41.9691, "regional"),
    ("pyatigorsk", "Пятигорск", "Ставропольский край", "СКФО", 44.0486, 43.0594, "city"),
    ("kislovodsk", "Кисловодск", "Ставропольский край", "СКФО", 43.9052, 42.7168, "city"),
    ("nevinnomyssk", "Невинномысск", "Ставропольский край", "СКФО", 44.6335, 41.9429, "city"),
    ("makhachkala", "Махачкала", "Республика Дагестан", "СКФО", 42.9849, 47.5047, "regional"),
    ("vladikavkaz", "Владикавказ", "Республика Северная Осетия", "СКФО", 43.0252, 44.6820, "regional"),
    ("grozny", "Грозный", "Чеченская Республика", "СКФО", 43.3180, 45.6981, "regional"),
    ("nalchik", "Нальчик", "Кабардино-Балкарская Республика", "СКФО", 43.4853, 43.6071, "regional"),
    ("cherkessk", "Черкесск", "Карачаево-Черкесская Республика", "СКФО", 44.2269, 42.0468, "regional"),
    # Уральский ФО (расширенное покрытие Урала, Челябинской, Свердловской, Тюменской обл., ХМАО, ЯНАО, Кургана)
    ("ekb", "Екатеринбург", "Свердловская область", "УФО", 56.8389, 60.6057, "macro"),
    ("nizhny_tagil", "Нижний Тагил", "Свердловская область", "УФО", 57.9101, 59.9813, "city"),
    ("kamensk_uralsky", "Каменск-Уральский", "Свердловская область", "УФО", 56.4153, 61.9189, "city"),
    ("pervouralsk", "Первоуральск", "Свердловская область", "УФО", 56.9081, 59.9429, "city"),
    ("serov", "Серов", "Свердловская область", "УФО", 59.6033, 60.5787, "city"),
    ("novouralsk", "Новоуральск", "Свердловская область", "УФО", 57.2439, 60.0839, "town"),
    ("verkhnyaya_pyshma", "Верхняя Пышма", "Свердловская область", "УФО", 56.9744, 60.5808, "city"),
    ("asbest", "Асбест", "Свердловская область", "УФО", 57.0097, 61.4586, "town"),
    ("revda", "Ревда", "Свердловская область", "УФО", 56.8000, 59.9167, "town"),
    ("polevskoy", "Полевской", "Свердловская область", "УФО", 56.4428, 60.1878, "town"),
    ("krasnoturyinsk", "Краснотурьинск", "Свердловская область", "УФО", 59.7667, 60.1833, "town"),
    ("chelyabinsk", "Челябинск", "Челябинская область", "УФО", 55.1644, 61.4368, "regional"),
    ("magnitogorsk", "Магнитогорск", "Челябинская область", "УФО", 53.4072, 58.9791, "city"),
    ("zlatoust", "Златоуст", "Челябинская область", "УФО", 55.1711, 59.6508, "city"),
    ("miass", "Миасс", "Челябинская область", "УФО", 55.0450, 60.1083, "city"),
    ("kopeysk", "Копейск", "Челябинская область", "УФО", 55.1167, 61.6167, "city"),
    ("ozersk", "Озерск", "Челябинская область", "УФО", 55.7556, 60.7028, "town"),
    ("troitsk_chel", "Троицк (Челябинская обл.)", "Челябинская область", "УФО", 54.0978, 61.5722, "town"),
    ("snezhinsk", "Снежинск", "Челябинская область", "УФО", 56.0850, 60.7306, "town"),
    ("satka", "Сатка", "Челябинская область", "УФО", 55.0425, 59.0419, "town"),
    ("chebarkul", "Чебаркуль", "Челябинская область", "УФО", 54.9778, 60.3700, "town"),
    ("kyshtym", "Кыштым", "Челябинская область", "УФО", 55.7061, 60.5519, "town"),
    ("yuzhnouralsk", "Южноуральск", "Челябинская область", "УФО", 54.4425, 61.2536, "town"),
    ("korkino", "Коркино", "Челябинская область", "УФО", 54.8914, 61.3969, "town"),
    ("trekhgorny", "Трехгорный", "Челябинская область", "УФО", 54.8122, 58.4525, "town"),
    ("asha", "Аша", "Челябинская область", "УФО", 54.9947, 57.2722, "town"),
    ("kartaly", "Карталы", "Челябинская область", "УФО", 53.0539, 60.6542, "town"),
    ("verkhny_ufaley", "Верхний Уфалей", "Челябинская область", "УФО", 56.0558, 60.2303, "town"),
    ("ust_katav", "Усть-Катав", "Челябинская область", "УФО", 54.9317, 58.1656, "town"),
    ("emanzhelinsk", "Еманжелинск", "Челябинская область", "УФО", 54.7547, 61.3208, "town"),
    ("plast", "Пласт", "Челябинская область", "УФО", 54.3683, 60.8125, "town"),
    ("kasli", "Касли", "Челябинская область", "УФО", 55.8894, 60.7606, "town"),
    ("katav_ivanovsk", "Катав-Ивановск", "Челябинская область", "УФО", 54.7533, 58.1956, "town"),
    ("kusino", "Куса", "Челябинская область", "УФО", 55.3358, 59.4397, "town"),
    ("argayash", "Аргаяш", "Челябинская область", "УФО", 55.4858, 60.8758, "town"),
    ("tyumen", "Тюмень", "Тюменская область", "УФО", 57.1522, 65.5272, "regional"),
    ("tobolsk", "Тобольск", "Тюменская область", "УФО", 58.1985, 68.2546, "city"),
    ("ishim", "Ишим", "Тюменская область", "УФО", 56.1128, 69.4902, "town"),
    ("surgut", "Сургут", "ХМАО - Югра", "УФО", 61.2540, 73.3962, "city"),
    ("nizhnevartovsk", "Нижневартовск", "ХМАО - Югра", "УФО", 60.9344, 76.5531, "city"),
    ("khanty_mansiysk", "Ханты-Мансийск", "ХМАО - Югра", "УФО", 61.0042, 69.0019, "regional"),
    ("nefteyugansk", "Нефтеюганск", "ХМАО - Югра", "УФО", 61.0998, 72.6035, "city"),
    ("kogalym", "Когалым", "ХМАО - Югра", "УФО", 62.2654, 74.4791, "town"),
    ("nyagan", "Нягань", "ХМАО - Югра", "УФО", 62.1406, 65.3936, "town"),
    ("novy_urengoy", "Новый Уренгой", "ЯНАО", "УФО", 66.0833, 76.6333, "city"),
    ("noyabrsk", "Ноябрьск", "ЯНАО", "УФО", 63.1994, 75.4500, "city"),
    ("salekhard", "Салехард", "ЯНАО", "УФО", 66.5300, 66.6019, "air"),
    ("nadym", "Надым", "ЯНАО", "УФО", 65.5333, 72.5167, "town"),
    ("kurgan", "Курган", "Курганская область", "УФО", 55.4500, 65.3333, "regional"),
    ("shadrinsk", "Шадринск", "Курганская область", "УФО", 56.0852, 63.6335, "town"),
    # Сибирский ФО
    ("nsk", "Новосибирск", "Новосибирская область", "СФО", 55.0084, 82.9357, "macro"),
    ("berdsk", "Бердск", "Новосибирская область", "СФО", 54.7585, 83.1068, "city"),
    ("krasnoyarsk", "Красноярск", "Красноярский край", "СФО", 56.0153, 92.8932, "regional"),
    ("achinsk", "Ачинск", "Красноярский край", "СФО", 56.2694, 90.4993, "city"),
    ("kansksib", "Канск", "Красноярский край", "СФО", 56.2014, 95.7175, "town"),
    ("norilsk", "Норильск", "Красноярский край", "СФО", 69.3558, 88.1893, "air"),
    ("omsk", "Омск", "Омская область", "СФО", 54.9885, 73.3242, "regional"),
    ("barnaul", "Барнаул", "Алтайский край", "СФО", 53.3481, 83.7798, "regional"),
    ("biysk", "Бийск", "Алтайский край", "СФО", 52.5396, 85.2072, "city"),
    ("rubtsovsk", "Рубцовск", "Алтайский край", "СФО", 51.5012, 81.2076, "city"),
    ("irkutsk", "Иркутск", "Иркутская область", "СФО", 52.2869, 104.3050, "regional"),
    ("bratsk", "Братск", "Иркутская область", "СФО", 56.1514, 101.6342, "city"),
    ("angarsk", "Ангарск", "Иркутская область", "СФО", 52.5447, 103.8885, "city"),
    ("ust_ilimsk", "Усть-Илимск", "Иркутская область", "СФО", 58.0006, 102.6619, "town"),
    ("tomsk", "Томск", "Томская область", "СФО", 56.4846, 84.9476, "regional"),
    ("seversk", "Северск", "Томская область", "СФО", 56.6000, 84.8833, "town"),
    ("kemerovo", "Кемерово", "Кемеровская область - Кузбасс", "СФО", 55.3547, 86.0868, "regional"),
    ("novokuznetsk", "Новокузнецк", "Кемеровская область - Кузбасс", "СФО", 53.7596, 87.1216, "city"),
    ("prokopyevsk", "Прокопьевск", "Кемеровская область - Кузбасс", "СФО", 53.9059, 86.7190, "city"),
    ("abakan", "Абакан", "Республика Хакасия", "СФО", 53.7156, 91.4292, "regional"),
    ("gorno_altaysk", "Горно-Алтайск", "Республика Алтай", "СФО", 51.9581, 85.9603, "regional"),
    ("kyzyl", "Кызыл", "Республика Тыва", "СФО", 51.7197, 94.4378, "regional"),
    # Дальневосточный ФО
    ("khabarovsk", "Хабаровск", "Хабаровский край", "ДФО", 48.4802, 135.0719, "macro"),
    ("komsomolsk", "Комсомольск-на-Амуре", "Хабаровский край", "ДФО", 50.5499, 137.0079, "city"),
    ("vladivostok", "Владивосток", "Приморский край", "ДФО", 43.1155, 131.8855, "regional"),
    ("ussuriysk", "Уссурийск", "Приморский край", "ДФО", 43.7972, 131.9517, "city"),
    ("nakhodka", "Находка", "Приморский край", "ДФО", 42.8138, 132.8735, "city"),
    ("ulan_ude", "Улан-Удэ", "Республика Бурятия", "ДФО", 51.8335, 107.5841, "regional"),
    ("chita", "Чита", "Забайкальский край", "ДФО", 52.0339, 113.4994, "regional"),
    ("blagoveshchensk", "Благовещенск", "Амурская область", "ДФО", 50.2907, 127.5272, "regional"),
    ("birobidzhan", "Биробиджан", "Еврейская АО", "ДФО", 48.7928, 132.9239, "regional"),
    ("yakutsk", "Якутск", "Республика Саха (Якутия)", "ДФО", 62.0355, 129.6755, "air"),
    ("nerungri", "Нерюнгри", "Республика Саха (Якутия)", "ДФО", 56.6583, 124.7250, "town"),
    ("yuzhno_sakhalinsk", "Южно-Сахалинск", "Сахалинская область", "ДФО", 46.9591, 142.7380, "air"),
    ("petropavlovsk", "Петропавловск-Камчатский", "Камчатский край", "ДФО", 53.0370, 158.6559, "air"),
    ("magadan", "Магадан", "Магаданская область", "ДФО", 59.5612, 150.8301, "air"),
    ("anadyr", "Анадырь", "Чукотский АО", "ДФО", 64.7337, 177.5089, "air"),
]

SETTLEMENTS_BY_ID: Dict[str, Dict[str, Any]] = {}
SETTLEMENTS_BY_NAME_LOWER: Dict[str, Dict[str, Any]] = {}

for sid, sname, sreg, sfd, slat, slon, stier in BUILTIN_SETTLEMENTS_RAW:
    rec = {
        "id": sid,
        "name": sname,
        "region": sreg,
        "fd": sfd,
        "lat": slat,
        "lon": slon,
        "tier": stier,
        "has_tk_terminal": stier in ("macro", "regional", "city", "air"),
        "has_cdek_pvz": stier in ("macro", "regional", "city", "town", "air"),
    }
    SETTLEMENTS_BY_ID[sid] = rec
    SETTLEMENTS_BY_NAME_LOWER[sname.lower().replace("ё", "е")] = rec


def _load_custom_settlements():
    if not os.path.exists(CUSTOM_SETTLEMENTS_FILE):
        return
    try:
        with open(CUSTOM_SETTLEMENTS_FILE, "r", encoding="utf-8") as f:
            items = json.load(f)
        if isinstance(items, list):
            for rec in items:
                if isinstance(rec, dict) and rec.get("id") and rec.get("name"):
                    SETTLEMENTS_BY_ID[rec["id"]] = rec
                    SETTLEMENTS_BY_NAME_LOWER[rec["name"].lower().replace("ё", "е")] = rec
    except Exception:
        pass


_load_custom_settlements()

# Multi-hub supplier warehouse topology in Russia
# Maps supplier_id -> list of hub city IDs from which this supplier dispatches orders
MARKETPLACE_FULFILLMENT_IDS = {
    "ozon_retail", "ozon_business",
    "wildberries",
    "yandex_market_retail", "yandex_market_business",
    "megamarket", "avito_delivery", "aliexpress_ru",
}

FEDERAL_RETAIL_HUBS = ["msk", "spb", "ekb", "kazan", "nsk", "krasnodar", "rostov", "samara", "chelyabinsk", "ufa", "perm", "voronezh", "krasnoyarsk", "khabarovsk", "vladivostok"]

SUPPLIER_HUBS_MAP: Dict[str, List[str]] = {
    # Маркетплейсы (региональные фулфилмент-центры по РФ)
    "ozon_retail": ["msk", "spb", "ekb", "kazan", "nsk", "krasnodar", "rostov", "samara", "khabarovsk"],
    "ozon_business": ["msk", "spb", "ekb", "kazan", "nsk", "krasnodar", "rostov", "samara", "khabarovsk"],
    "wildberries": ["msk", "spb", "ekb", "kazan", "nsk", "krasnodar", "rostov", "samara", "khabarovsk"],
    "yandex_market_retail": ["msk", "spb", "ekb", "kazan", "nsk", "rostov", "samara"],
    "yandex_market_business": ["msk", "spb", "ekb", "kazan", "nsk", "rostov", "samara"],
    "megamarket": ["msk", "spb", "ekb", "kazan", "nsk", "rostov", "samara"],
    # Федеральные сети и дистрибьюторы с региональными складами
    "dns": FEDERAL_RETAIL_HUBS,
    "dns_retail": FEDERAL_RETAIL_HUBS,
    "citilink": ["msk", "spb", "ekb", "kazan", "nsk", "krasnodar", "rostov", "samara", "chelyabinsk", "voronezh", "nn", "perm", "ufa"],
    "citilink_retail": ["msk", "spb", "ekb", "kazan", "nsk", "krasnodar", "rostov", "samara", "chelyabinsk", "voronezh", "nn", "perm", "ufa"],
    "arsplus": ["rostov", "msk", "krasnodar"],
    "liberti": ["msk", "spb", "ekb", "nsk", "krasnodar", "rostov"],
    "nag_shop": ["ekb", "msk", "nsk", "spb"],
    "etm": FEDERAL_RETAIL_HUBS,
    "zenonline": ["msk", "spb", "ekb", "nsk", "kazan", "rostov", "krasnodar", "samara"],
    "doublev": ["msk", "spb", "ekb", "kazan"],
    "samsonopt": ["voronezh", "msk", "ekb", "nsk", "kazan", "rostov", "samara"],
    "relefopt": ["msk", "spb", "kazan", "ekb", "nsk"],
    "softline": ["msk", "spb", "ekb", "nsk", "kazan"],
    "kotofoto": ["spb", "msk"],
    "vseinstrumenti": ["msk", "spb", "ekb", "kazan", "nsk", "krasnodar", "rostov", "samara", "chelyabinsk", "nn", "voronezh"],
    "mvideo": FEDERAL_RETAIL_HUBS,
    "eldorado": FEDERAL_RETAIL_HUBS,
    "rbt": ["chelyabinsk", "ekb", "nsk", "krasnoyarsk", "omsk", "ufa", "tyumen", "magnitogorsk", "kurgan", "perm", "samara"],
    "holodilnik": ["msk", "spb", "nn", "voronezh", "volgograd", "samara", "tula", "kaluga", "tver"],
    "promelec": ["ekb", "msk"],
    "chipdip": ["msk", "spb", "ekb", "nsk", "kazan", "samara", "nn", "chelyabinsk", "rostov", "krasnodar", "voronezh", "perm", "ufa"],
    "positronica": ["msk", "spb", "krasnodar", "rostov", "kazan", "samara", "ekb", "voronezh"],
    "e2e4": ["nsk", "msk", "barnaul", "tomsk", "kemerovo", "krasnoyarsk", "irkutsk", "ekb"],
    "komus": ["msk", "spb", "ekb", "kazan", "nsk", "rostov", "samara", "nn", "voronezh", "chelyabinsk", "ufa", "perm"],
    "officemag": ["voronezh", "msk", "spb", "rostov", "krasnodar", "kazan", "samara", "nn", "ekb"],
    "vtt": ["msk", "spb", "ekb", "nsk", "rostov", "kazan", "samara"],
    "merlion": ["msk", "spb", "ekb", "nsk", "rostov", "samara"],
    "ocs": ["msk", "spb", "ekb", "nsk", "kazan", "rostov", "khabarovsk"],
    "treolan": ["msk", "spb", "ekb", "nsk"],
    "resource_media": ["msk", "spb", "ekb", "nsk", "kazan", "rostov"],
    "pantum_shop": ["nsk", "msk"],
    "printmall": ["msk"],
    "rapid": ["msk"],
    "rm_company": ["msk"],
    "inksystem": ["spb", "msk"],
}


def _norm_key(s: str) -> str:
    s = (s or "").strip().lower().replace("ё", "е")
    s = re.sub(r"^(г\.|город|пгт|поселок|посёлок|село|с\.|дер\.|деревня|ст\.|станица)\s+", "", s)
    return s.strip()


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r_earth = 6371.0
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2) ** 2
    )
    return 2 * r_earth * math.asin(min(1.0, math.sqrt(a)))


def search_settlements(query: str = "", limit: int = 30) -> List[Dict[str, Any]]:
    """Search built-in + cached custom Russian settlements with instant prefix/substring ranking."""
    q = _norm_key(query)
    all_items = list(SETTLEMENTS_BY_ID.values())
    if not q:
        # Return major & popular industrial hubs first
        priority_ids = [
            "msk", "spb", "ekb", "chelyabinsk", "nsk", "kazan", "nn", "krasnodar",
            "rostov", "samara", "ufa", "krasnoyarsk", "perm", "voronezh", "volgograd",
            "tyumen", "saratov", "tolyatti", "izhevsk", "barnaul", "irkutsk", "khabarovsk",
            "vladivostok", "yaroslavl", "tomsk", "orenburg", "kemerovo", "magnitogorsk",
            "surgut", "kaliningrad",
        ]
        out = [SETTLEMENTS_BY_ID[pid] for pid in priority_ids if pid in SETTLEMENTS_BY_ID]
        return out[:limit]

    scored: List[Tuple[int, str, Dict[str, Any]]] = []
    for rec in all_items:
        nl = rec["name"].lower().replace("ё", "е")
        rl = rec.get("region", "").lower().replace("ё", "е")
        if nl == q:
            scored.append((0, rec["name"], rec))
        elif nl.startswith(q):
            scored.append((1, rec["name"], rec))
        elif q in nl:
            scored.append((2, rec["name"], rec))
        elif q in rl:
            scored.append((3, rec["name"], rec))

    scored.sort(key=lambda x: (x[0], 0 if x[2]["tier"] in ("macro", "regional") else 1, x[1]))
    return [x[2] for x in scored[:limit]]


def resolve_settlement(dest_query: str) -> Optional[Dict[str, Any]]:
    """
    Resolve a settlement ID or free-text Russian settlement name ('Миасс', 'пгт Аргаяш', 'с. Долгодеревенское').
    Falls back to OpenStreetMap Nominatim (RU) and caches custom settlements on disk.
    """
    raw = (dest_query or "").strip()
    if not raw or raw.lower() in ("none", "all", "null"):
        return None

    if raw in SETTLEMENTS_BY_ID:
        return SETTLEMENTS_BY_ID[raw]

    nk = _norm_key(raw)
    if nk in SETTLEMENTS_BY_NAME_LOWER:
        return SETTLEMENTS_BY_NAME_LOWER[nk]

    # Prefix match on built-in cities if >= 3 chars
    if len(nk) >= 3:
        for name_l, rec in SETTLEMENTS_BY_NAME_LOWER.items():
            if name_l == nk or name_l.startswith(nk + " ("):
                return rec

    # Live OpenStreetMap Nominatim geocode for any Russian town / ПГТ / село / деревня
    try:
        url = (
            "https://nominatim.openstreetmap.org/search?"
            + urllib.parse.urlencode({
                "q": f"{raw}, Россия",
                "format": "jsonv2",
                "countrycodes": "ru",
                "addressdetails": "1",
                "limit": "3",
                "accept-language": "ru",
            })
        )
        try:
            r = requests.get(
                url,
                headers={"User-Agent": "StormPrintRadar/1.0 (Logistics Resolver RU)"},
                timeout=3.5,
                proxies={"http": None, "https": None},
            )
        except Exception:
            r = requests.get(
                url,
                headers={"User-Agent": "StormPrintRadar/1.0 (Logistics Resolver RU)"},
                timeout=3.5,
            )
        if r.status_code == 200:
            arr = r.json()
            if isinstance(arr, list) and arr:
                hit = arr[0]
                lat = float(hit.get("lat", 55.7558))
                lon = float(hit.get("lon", 37.6173))
                addr = hit.get("address") or {}
                city_name = (
                    addr.get("city")
                    or addr.get("town")
                    or addr.get("village")
                    or addr.get("hamlet")
                    or addr.get("municipality")
                    or hit.get("name")
                    or raw
                )
                region_name = addr.get("state") or addr.get("region") or addr.get("county") or "Россия"
                addresstype = (hit.get("addresstype") or hit.get("type") or "").lower()
                is_rural = addresstype in ("village", "hamlet", "isolated_dwelling", "allotments", "suburb")
                tier = "rural" if is_rural else ("town" if addresstype in ("town", "municipality") else "city")
                cid = "custom_" + re.sub(r"[^a-z0-9_]", "", f"{lat:.3f}_{lon:.3f}".replace(".", "_").replace("-", "m"))
                rec = {
                    "id": cid,
                    "name": city_name,
                    "region": region_name,
                    "fd": "РФ",
                    "lat": lat,
                    "lon": lon,
                    "tier": tier,
                    "has_tk_terminal": tier == "city",
                    "has_cdek_pvz": tier in ("city", "town"),
                }
                with _CUSTOM_LOCK:
                    SETTLEMENTS_BY_ID[cid] = rec
                    SETTLEMENTS_BY_NAME_LOWER[city_name.lower().replace("ё", "е")] = rec
                    SETTLEMENTS_BY_NAME_LOWER[nk] = rec
                    try:
                        os.makedirs(DATA_DIR, exist_ok=True)
                        custom_list = [v for k, v in SETTLEMENTS_BY_ID.items() if k.startswith("custom_")]
                        with open(CUSTOM_SETTLEMENTS_FILE, "w", encoding="utf-8") as f:
                            json.dump(custom_list[-300:], f, ensure_ascii=False, indent=2)
                    except Exception:
                        pass
                with _CUSTOM_LOCK:
                    _ROUTE_CACHE.clear()
                return rec
    except Exception:
        pass

    return None


def estimate_item_weight_and_class(item: Dict[str, Any]) -> Tuple[float, str, bool]:
    """
    Estimate gross shipping weight (kg), cargo class label, and fragile/crate flag.
    """
    title_l = str(item.get("title") or "").lower()
    sub_l = str(item.get("subcategory") or "").lower()
    cat_l = str(item.get("category") or "").lower()

    # Check explicit weight in title (e.g. "1 кг", "10 кг", "500 г", "750г")
    m_kg = re.search(r"\b(\d+(?:[\.,]\d+)?)\s*кг\b", title_l)
    if m_kg:
        try:
            w = float(m_kg.group(1).replace(",", "."))
            if 0.05 <= w <= 250:
                gross = round(w * 1.12 + 0.15, 2)
                return gross, ("Крупногабарит / паллет" if gross >= 20 else "Короб стандарт"), gross >= 20
        except Exception:
            pass
    m_gr = re.search(r"\b(\d{2,4})\s*(?:г|гр)\b", title_l)
    if m_gr and any(k in title_l for k in ("тонер", "чернил", "смазк", "порошок", "девелопер")):
        try:
            w = float(m_gr.group(1)) / 1000.0
            if 0.02 <= w <= 15:
                return round(w + 0.18, 2), "Малогабарит / пакет", False
        except Exception:
            pass

    if "плоттер" in sub_l or "широкоформат" in sub_l or "плоттер" in title_l:
        return 42.0, "Крупногабарит (обрешетка ТК)", True
    if "сервер" in sub_l or "схд" in sub_l:
        return 19.5, "Серверный короб (страхование)", True
    if "мфу" in sub_l or "мфу" in title_l:
        if any(k in title_l for k in ("a3", "а3", "taskalfa", "imagerunner", "versalink c7", "bizhub")):
            return 46.0, "Паллетный борт / обрешетка A3", True
        return 14.5, "Короб оргтехники (хрупкий груз)", True
    if "принтер" in sub_l:
        if "этикет" in sub_l or "чек" in sub_l:
            return 2.6, "Короб стандарт", False
        return 8.8, "Короб оргтехники", True
    if "сканер" in sub_l:
        return 4.2, "Короб стандарт", True
    if "монитор" in sub_l or ("монитор" in title_l and cat_l == "computers_laptops"):
        return 5.8, "Короб с защитой экрана", True
    if "моноблок" in sub_l:
        return 8.4, "Короб с защитой экрана", True
    if "системные блоки" in sub_l or ("компьютер" in title_l and cat_l == "computers_laptops"):
        return 9.2, "Короб ПК (хрупкий груз)", True
    if "ноутбук" in sub_l or "ультрабук" in sub_l:
        return 2.7, "Короб с пломбой (ценный груз)", True
    if "ибп" in sub_l or "бесперебой" in title_l:
        return 10.5, "Тяжелый короб (АКБ)", False

    if cat_l == "pc_components":
        if "корпус" in sub_l:
            return 6.8, "Объемный короб", True
        if "видеокарт" in sub_l:
            return 1.7, "Короб стандарт (ценный груз)", True
        if "блок" in sub_l and "питан" in sub_l:
            return 2.1, "Короб стандарт", False
        if "материнск" in sub_l:
            return 1.4, "Короб стандарт", False
        if "охлажден" in sub_l or "кулер" in title_l or "вентилятор" in sub_l:
            return 0.85, "Малый короб", False
        if "жестк" in sub_l or "hdd" in title_l:
            return 0.75, "Антишоковый пакет", True
        if "ssd" in sub_l or "памяти" in sub_l or "процессор" in sub_l:
            return 0.25, "Сейф-пакет / малый короб", False
        return 1.1, "Короб стандарт", False

    if cat_l == "consumables":
        if "бумаг" in sub_l:
            return 2.5, "Пачка / короб", False
        if "драм" in sub_l or "фотобарабан" in sub_l:
            return 1.5, "Короб с защитой от света", False
        if "картридж" in sub_l:
            return 0.95, "Короб картриджа", False
        return 0.65, "Малый короб", False

    if cat_l == "parts_zip":
        if "чип" in sub_l or "шлейф" in sub_l or "датчик" in sub_l or "шестерн" in sub_l:
            return 0.12, "Бандероль / сейф-пакет", False
        if "термопленк" in sub_l or "ролик" in sub_l:
            return 0.30, "Тубус / малый короб", False
        if "термоуз" in sub_l or "печк" in sub_l:
            return 2.4, "Короб ЗИП", True
        if "плат" in sub_l or "головк" in sub_l:
            return 0.55, "Антистатический короб", True
        return 0.45, "Малый короб ЗИП", False

    return 1.2, "Короб стандарт", False


def _resolve_supplier_origin_hub(supplier: Dict[str, Any], item_warehouse: str, dest: Dict[str, Any]) -> Tuple[Dict[str, Any], str]:
    """
    Pick the realistic dispatch hub for a supplier given the destination settlement.
    Returns (origin_settlement_dict, hub_type_label).
    """
    sup_id = str(supplier.get("id") or "")
    hub_ids = SUPPLIER_HUBS_MAP.get(sup_id)

    if hub_ids:
        best_hub = None
        best_dist = 1e9
        for hid in hub_ids:
            hrec = SETTLEMENTS_BY_ID.get(hid)
            if not hrec:
                continue
            if hrec["id"] == dest["id"]:
                if sup_id in MARKETPLACE_FULFILLMENT_IDS:
                    return hrec, "Локальный РЦ / ПВЗ в городе"
                return hrec, "Наличие на складе филиала в городе"
            d = haversine_km(hrec["lat"], hrec["lon"], dest["lat"], dest["lon"])
            if d < best_dist:
                best_dist = d
                best_hub = hrec
        if best_hub is not None:
            if sup_id in MARKETPLACE_FULFILLMENT_IDS:
                return best_hub, f"Ближайший фулфилмент-хаб ({best_hub['name']})"
            return best_hub, f"Региональный склад ({best_hub['name']})"

    # Single or multi-city supplier string (e.g. "Екатеринбург / Москва / РФ"): pick nearest matching hub
    raw_field = str(item_warehouse or supplier.get("city") or "Москва")
    city_candidates = [p.strip() for p in re.split(r"[/,;]+", raw_field) if p.strip()]
    matched_hubs = []
    for cand in city_candidates:
        clean_c = cand.split("(")[0].strip()
        ck = _norm_key(clean_c)
        if ck in SETTLEMENTS_BY_NAME_LOWER:
            matched_hubs.append(SETTLEMENTS_BY_NAME_LOWER[ck])
    if matched_hubs:
        best_o = None
        best_d = 1e9
        for orec in matched_hubs:
            if orec["id"] == dest["id"]:
                return orec, "Центральный склад в вашем городе"
            d = haversine_km(orec["lat"], orec["lon"], dest["lat"], dest["lon"])
            if d < best_d:
                best_d = d
                best_o = orec
        if best_o is not None:
            return best_o, f"Склад отгрузки ({best_o['name']})"

    msk = SETTLEMENTS_BY_ID["msk"]
    if msk["id"] == dest["id"]:
        return msk, "Центральный склад (Москва)"
    return msk, "Центральный склад (Москва)"


def parse_deadline_days(deadline_str: str) -> Optional[int]:
    """
    Parse target deadline date ('YYYY-MM-DD' or 'DD.MM.YYYY') into integer days from today (>= 0).
    Returns None if empty or invalid, or -1 if date is strictly in the past.
    """
    raw = (deadline_str or "").strip()
    if not raw or raw.lower() in ("all", "none", "null"):
        return None
    today = datetime.now().date()
    for fmt in ("%Y-%m-%d", "%d.%m.%Y"):
        try:
            target = datetime.strptime(raw[:10], fmt).date()
            return (target - today).days
        except Exception:
            continue
    return None


def calculate_item_logistics(
    item: Dict[str, Any],
    dest: Optional[Dict[str, Any]],
    include_quotes: bool = False,
    allowed_days: Optional[int] = None,
    allow_express: bool = False,
) -> Optional[Dict[str, Any]]:
    """
    Compute complete logistics breakdown for an item to `dest`.
    Uses O(1) route+weight bucket memoization for fast 32k-item catalog sorting,
    then applies item-specific price/insurance/free-shipping and deadline rules.
    """
    if not dest:
        return None

    sup = item.get("supplier") or {}
    sup_id = str(sup.get("id") or "custom")
    price = float(item.get("price_rub") or 0.0)
    weight_kg, cargo_class, is_fragile = estimate_item_weight_and_class(item)
    w_bucket = int(round(weight_kg * 10))
    frag_bit = 1 if is_fragile else 0

    wh_key = str(item.get("warehouse_city") or "")[:32]
    sup_hrs = int(sup.get("delivery_hours") or 24)
    cache_key = (sup_id, wh_key, sup_hrs, dest["id"], w_bucket, frag_bit)
    base = _ROUTE_CACHE.get(cache_key)

    if base is None:
        origin_rec, hub_label = _resolve_supplier_origin_hub(sup, str(item.get("warehouse_city") or ""), dest)
        same_city = (origin_rec["id"] == dest["id"])
        raw_km = 0.0 if same_city else haversine_km(origin_rec["lat"], origin_rec["lon"], dest["lat"], dest["lon"])
        is_air_zone = (dest.get("tier") == "air" or origin_rec.get("tier") == "air") and not same_city
        road_km = 0 if same_city else max(18, int(round(raw_km * (1.05 if is_air_zone else 1.26))))

        # Dispatch preparation hours (in stock vs backorder)
        sup_hours = int(sup.get("delivery_hours") or 24)
        prep_days = 0 if sup_hours <= 24 else (1 if sup_hours <= 48 else 2)
        rural_extra_days = 0 if dest.get("has_cdek_pvz", True) else 2
        rural_surcharge = 0.0 if dest.get("has_cdek_pvz", True) else 320.0

        is_mp = sup_id in MARKETPLACE_FULFILLMENT_IDS

        if same_city:
            cdek_pvz_rub = 0.0 if is_mp else round(190.0 + max(0.0, weight_kg - 2.0) * 24.0, 0)
            self_pickup_rub = 0.0
            courier_rub = 199.0 if is_mp else round(390.0 + max(0.0, weight_kg - 5.0) * 28.0, 0)
            tk_rub = round(450.0 + weight_kg * 14.0 + (350.0 if is_fragile and weight_kg >= 10 else 0.0), 0)
            d_min = 0 if sup_hours <= 24 else 1
            d_max = d_min + 1
            best_carrier = "ПВЗ маркетплейса (бесплатно)" if is_mp else "Самовывоз со склада в городе / Курьер"
            best_rub = 0.0
        elif is_air_zone:
            # Aviation / ferry zone (Norilsk, Kamchatka, Sakhalin, Yakutsk, Kaliningrad, etc.)
            zone_mult = 1.0 + min(2.2, raw_km / 3200.0)
            cdek_pvz_rub = round((690.0 + weight_kg * 210.0 * zone_mult) + rural_surcharge, 0)
            tk_rub = round((1150.0 + weight_kg * 145.0 * zone_mult) + (550.0 if is_fragile else 0.0), 0)
            courier_rub = round(cdek_pvz_rub + 420.0, 0)
            self_pickup_rub = None
            d_min = prep_days + max(3, int(round(2 + raw_km / 1800.0))) + rural_extra_days
            d_max = d_min + 3
            if is_mp:
                best_rub = 0.0 if weight_kg <= 5.0 else round(weight_kg * 85.0, 0)
                best_carrier = f"ПВЗ {sup.get('name', 'Маркетплейс').split()[0]} (межрегион авиа/море)"
            elif weight_kg <= 12.0:
                best_rub = cdek_pvz_rub
                best_carrier = "СДЭК Магистральный / Авиа (до ПВЗ)" if dest.get("has_cdek_pvz") else "Почта России EMS"
            else:
                best_rub = min(cdek_pvz_rub, tk_rub)
                best_carrier = "ТК Деловые Линии / Авиа-экспедирование"
        else:
            # Standard mainland Russian road/rail network
            dist_factor = road_km / 1000.0
            cdek_pvz_rub = round(
                260.0 + dist_factor * 135.0 + max(0.0, weight_kg - 1.0) * (38.0 + dist_factor * 19.0) + rural_surcharge,
                0,
            )
            crate_fee = 480.0 if (is_fragile and weight_kg >= 8.0) else 0.0
            tk_rub = round(
                520.0 + dist_factor * 110.0 + weight_kg * (9.5 + dist_factor * 6.8) + crate_fee + rural_surcharge,
                0,
            )
            courier_rub = round(cdek_pvz_rub + 290.0 + max(0.0, weight_kg - 10.0) * 12.0, 0)
            self_pickup_rub = None

            road_days = 1 if road_km <= 380 else (2 if road_km <= 1100 else (3 if road_km <= 2200 else (4 if road_km <= 3600 else (6 if road_km <= 5500 else 8))))
            d_min = max(1, prep_days + road_days + rural_extra_days)
            d_max = d_min + (1 if road_km <= 1500 else 2)

            if is_mp:
                best_rub = 0.0 if weight_kg <= 15.0 else round((weight_kg - 15.0) * 28.0, 0)
                best_carrier = f"Доставка в ПВЗ ({dest['name']})"
            elif not dest.get("has_cdek_pvz", True):
                best_rub = round(340.0 + dist_factor * 95.0 + weight_kg * 42.0, 0)
                best_carrier = "Почта России (отделение в населенном пункте)"
            elif weight_kg >= 12.0 and dest.get("has_tk_terminal", False):
                best_rub = min(tk_rub, cdek_pvz_rub)
                best_carrier = "Деловые Линии / ПЭК (терминал)"
            else:
                best_rub = cdek_pvz_rub
                best_carrier = "ТК СДЭК (склад - ПВЗ)"

        express_air_days = 1 if same_city else (2 if raw_km <= 2500 else 3)
        express_air_rub = round(max(courier_rub * 1.45, 790.0 + weight_kg * 195.0 + (raw_km / 1000.0) * 180.0), 0)

        base = {
            "origin_id": origin_rec["id"],
            "origin_city": origin_rec["name"],
            "origin_region": origin_rec["region"],
            "hub_label": hub_label,
            "same_city": same_city,
            "distance_km": road_km,
            "is_air_zone": is_air_zone,
            "weight_kg": weight_kg,
            "cargo_class": cargo_class,
            "is_fragile": is_fragile,
            "best_rub_base": best_rub,
            "best_carrier": best_carrier,
            "cdek_pvz_rub": cdek_pvz_rub,
            "tk_rub": tk_rub,
            "courier_rub": courier_rub,
            "express_air_rub": express_air_rub,
            "self_pickup_rub": self_pickup_rub,
            "d_min": d_min,
            "d_max": d_max,
            "express_air_days": express_air_days,
        }
        if len(_ROUTE_CACHE) < 60000:
            _ROUTE_CACHE[cache_key] = base

    # Apply cargo value insurance (0.35% over 15,000 RUB for non-marketplace TK shipments)
    ins_fee = 0.0
    if not base["same_city"] and sup_id not in MARKETPLACE_FULFILLMENT_IDS and price > 15000:
        ins_fee = round((price - 15000.0) * 0.0035, 0)

    st_l = str(item.get("stock_status") or "").lower()
    in_stock = bool(item.get("in_stock", True)) and (int(item.get("stock_qty") or 0) > 0) and ("заказ" not in st_l) and ("on_order" not in st_l) and ("out" not in st_l)
    backorder_days = 0 if in_stock else 3

    ship_rub = round(base["best_rub_base"] + (0.0 if base["best_rub_base"] == 0 else ins_fee), 0)
    # Free local/regional delivery threshold for major B2B retailers on orders >= 30,000 RUB in same city
    if base["same_city"] and price >= 30000:
        ship_rub = 0.0

    carrier_used = base["best_carrier"]
    d_min = base["d_min"] + backorder_days
    d_max = base["d_max"] + backorder_days
    express_days_total = base["express_air_days"] + backorder_days
    express_cost_total = round(base["express_air_rub"] + ins_fee, 0)

    meets_deadline = True
    deadline_mode = "standard"
    slack_days: Optional[int] = None

    if allowed_days is not None:
        if allowed_days < 0:
            meets_deadline = False
            deadline_mode = "missed"
        elif allowed_days == 0:
            if base["same_city"] and in_stock and d_min == 0:
                meets_deadline = True
                d_max = 0
                slack_days = 0
            else:
                meets_deadline = False
                deadline_mode = "missed"
        else:
            if d_max <= allowed_days:
                meets_deadline = True
                deadline_mode = "standard"
                slack_days = allowed_days - d_max
            elif allow_express and in_stock and not base["same_city"] and express_days_total <= allowed_days:
                meets_deadline = True
                deadline_mode = "express"
                ship_rub = express_cost_total
                carrier_used = "СДЭК Экспресс / Авиа (под плановую дату)"
                d_min = express_days_total
                d_max = express_days_total
                slack_days = allowed_days - express_days_total
            else:
                meets_deadline = False
                deadline_mode = "missed"
                slack_days = allowed_days - d_max

    now = datetime.now()
    eta_dt = now + timedelta(days=max(0, d_min))
    eta_max_dt = now + timedelta(days=max(0, d_max))
    if d_min == 0 and d_max == 0:
        transit_label = "Сегодня (самовывоз / курьер)"
        eta_label = f"сегодня, {now.day} {RU_MONTHS_SHORT[now.month]}"
    elif d_min == 0 and d_max <= 1:
        transit_label = "Сегодня - завтра"
        eta_label = f"{now.day}-{eta_max_dt.day} {RU_MONTHS_SHORT[eta_max_dt.month]}"
    elif d_min == d_max:
        transit_label = f"{d_min} дн." + (" (Авиа)" if deadline_mode == "express" else "")
        eta_label = f"к {eta_dt.day} {RU_MONTHS_SHORT[eta_dt.month]}"
    else:
        transit_label = f"{d_min}-{d_max} дн."
        if eta_dt.month == eta_max_dt.month:
            eta_label = f"{eta_dt.day}-{eta_max_dt.day} {RU_MONTHS_SHORT[eta_dt.month]}"
        else:
            eta_label = f"{eta_dt.day} {RU_MONTHS_SHORT[eta_dt.month]} - {eta_max_dt.day} {RU_MONTHS_SHORT[eta_max_dt.month]}"

    total_rub = round(price + ship_rub, 2)

    out: Dict[str, Any] = {
        "dest_id": dest["id"],
        "dest_city": dest["name"],
        "dest_region": dest.get("region", ""),
        "origin_city": base["origin_city"],
        "origin_hub_label": base["hub_label"],
        "same_city": base["same_city"],
        "distance_km": base["distance_km"],
        "distance_label": "В вашем городе" if base["same_city"] else f"~{base['distance_km']:,} км".replace(",", " "),
        "weight_kg": base["weight_kg"],
        "cargo_class": base["cargo_class"],
        "shipping_rub": ship_rub,
        "total_rub": total_rub,
        "carrier": carrier_used,
        "transit_days_min": d_min,
        "transit_days_max": d_max,
        "transit_label": transit_label,
        "eta_label": eta_label,
        "meets_deadline": meets_deadline,
        "deadline_mode": deadline_mode,
        "slack_days": slack_days,
    }

    if include_quotes:
        quotes = []
        if base["same_city"]:
            quotes.append({
                "name": "Самовывоз со склада / ПВЗ в городе",
                "cost_rub": 0.0,
                "days_label": "Сегодня - завтра" if in_stock else "3-4 дн. (под заказ)",
                "note": f"Склад отгрузки: {base['origin_city']}",
            })
            quotes.append({
                "name": "Курьерская доставка до офиса / двери",
                "cost_rub": round(base["courier_rub"], 0),
                "days_label": "1 раб. день" if in_stock else "4 дн.",
                "note": "С закрывающими документами УПД / чеком",
            })
        else:
            if sup_id in MARKETPLACE_FULFILLMENT_IDS:
                quotes.append({
                    "name": f"ПВЗ маркетплейса ({dest['name']})",
                    "cost_rub": ship_rub,
                    "days_label": transit_label,
                    "note": f"Отгрузка: {base['hub_label']}",
                })
            if dest.get("has_cdek_pvz", True):
                quotes.append({
                    "name": "ТК СДЭК (Склад - ПВЗ)",
                    "cost_rub": round(base["cdek_pvz_rub"] + ins_fee, 0),
                    "days_label": transit_label,
                    "note": f"Вес брутто ~{base['weight_kg']} кг, страховка включена",
                })
            else:
                quotes.append({
                    "name": "Почта России (Отделение связи)",
                    "cost_rub": ship_rub,
                    "days_label": transit_label,
                    "note": f"Доставка в н.п. {dest['name']} ({dest.get('region', '')})",
                })
            if dest.get("has_tk_terminal", False):
                quotes.append({
                    "name": "ТК Деловые Линии / ПЭК (Межтерминал B2B с НДС 20%)",
                    "cost_rub": round(base["tk_rub"] + ins_fee, 0),
                    "days_label": f"{max(1, d_min)}-{d_max + 1} дн.",
                    "note": "Жесткая упаковка включена" if base["is_fragile"] else "Стандартное грузоместо, ЭДО УПД",
                })
            quotes.append({
                "name": "Курьер B2B до двери / склада получателя",
                "cost_rub": round(base["courier_rub"] + ins_fee, 0),
                "days_label": f"{d_min}-{d_max} дн.",
                "note": f"Прямая доставка по адресу в {dest['name']}",
            })
            quotes.append({
                "name": "СДЭК Экспресс / Авиа (Срочная поставка)",
                "cost_rub": round(base["express_air_rub"] + ins_fee, 0),
                "days_label": f"{base['express_air_days'] + backorder_days} дн.",
                "note": "Приоритетная авиаотправка при аварийном простое",
            })
        out["quotes"] = quotes

    return out
