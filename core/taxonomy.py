# -*- coding: utf-8 -*-
"""
Canonical Category & Subcategory Taxonomy for STORM PRINT RADAR.
Eliminates raw English keys (office_paper, fuser_assemblies, etc.) and
collapses duplicate Russian subcategory synonyms into one clean hierarchy.
"""

from typing import Dict, Tuple

CATEGORIES: Dict[str, str] = {
    "computers_laptops": "ПК, Ноутбуки и Серверы",
    "pc_components": "Комплектующие ПК и ноутбуков",
    "printing_tech": "Печатающая техника",
    "consumables": "Расходные материалы",
    "parts_zip": "ЗИП печати и оргтехники",
}

# Explicit alias map (lowercase raw key/label -> (canonical_category_or_None, canonical_subcategory_ru))
SUBCATEGORY_ALIASES: Dict[str, Tuple[str, str]] = {
    # Printing tech (EN slugs & RU variants)
    "laser_mfu": ("printing_tech", "МФУ лазерные"),
    "mfu_laser": ("printing_tech", "МФУ лазерные"),
    "мфу лазерные": ("printing_tech", "МФУ лазерные"),
    "оргтехника и мфу": ("printing_tech", "МФУ лазерные"),
    "laser_printers": ("printing_tech", "Принтеры лазерные"),
    "laser_printer": ("printing_tech", "Принтеры лазерные"),
    "принтеры лазерные": ("printing_tech", "Принтеры лазерные"),
    "принтеры и мфу": ("printing_tech", "Принтеры лазерные"),
    "inkjet_mfu": ("printing_tech", "Струйные принтеры и МФУ"),
    "inkjet_printers": ("printing_tech", "Струйные принтеры и МФУ"),
    "струйные мфу / снпч": ("printing_tech", "Струйные принтеры и МФУ"),
    "струйные принтеры и мфу": ("printing_tech", "Струйные принтеры и МФУ"),
    "plotters": ("printing_tech", "Широкоформатные плоттеры"),
    "wide_format_plotters": ("printing_tech", "Широкоформатные плоттеры"),
    "широкоформатные плоттеры": ("printing_tech", "Широкоформатные плоттеры"),
    "label_printers": ("printing_tech", "Принтеры этикеток и чеков"),
    "thermal_printers": ("printing_tech", "Принтеры этикеток и чеков"),
    "термопринтеры этикеток": ("printing_tech", "Принтеры этикеток и чеков"),
    "принтеры этикеток и чеков": ("printing_tech", "Принтеры этикеток и чеков"),
    "scanners": ("printing_tech", "Сканеры документные"),
    "document_scanners": ("printing_tech", "Сканеры документные"),
    "сканеры документные": ("printing_tech", "Сканеры документные"),
    "сканеры": ("printing_tech", "Сканеры документные"),

    # Consumables (EN slugs & RU variants)
    "oem_cartridges": ("consumables", "Картриджи оригинальные"),
    "cartridges_oem": ("consumables", "Картриджи оригинальные"),
    "картриджи oem": ("consumables", "Картриджи оригинальные"),
    "картриджи оригинальные": ("consumables", "Картриджи оригинальные"),
    "compat_cartridges": ("consumables", "Картриджи совместимые"),
    "cartridges_compat": ("consumables", "Картриджи совместимые"),
    "картриджи совместимые": ("consumables", "Картриджи совместимые"),
    "картриджи": ("consumables", "Картриджи совместимые"),
    "drum_units": ("consumables", "Фотобарабаны и драм-юниты"),
    "драм-юниты и блоки барабана": ("consumables", "Фотобарабаны и драм-юниты"),
    "фотобарабаны, блоки проявки и ленты переноса": ("consumables", "Фотобарабаны и драм-юниты"),
    "фотобарабаны и драм-юниты": ("consumables", "Фотобарабаны и драм-юниты"),
    "toner_bottles": ("consumables", "Тонеры и фасованный тонер"),
    "toner": ("consumables", "Тонеры и фасованный тонер"),
    "фасованный тонер": ("consumables", "Тонеры и фасованный тонер"),
    "тонеры и чернила": ("consumables", "Тонеры и фасованный тонер"),
    "тонеры и фасованный тонер": ("consumables", "Тонеры и фасованный тонер"),
    "ink_bottles": ("consumables", "Чернила и СНПЧ"),
    "чернила и контейнеры снпч": ("consumables", "Чернила и СНПЧ"),
    "чернила и снпч": ("consumables", "Чернила и СНПЧ"),
    "office_paper": ("consumables", "Бумага, рулоны и этикетки"),
    "plotter_paper": ("consumables", "Бумага, рулоны и этикетки"),
    "thermal_labels": ("consumables", "Бумага, рулоны и этикетки"),
    "бумага и носители": ("consumables", "Бумага, рулоны и этикетки"),
    "бумага, рулоны и этикетки": ("consumables", "Бумага, рулоны и этикетки"),
    "расходные материалы": ("consumables", "Картриджи совместимые"),

    # Parts & ZIP (EN slugs & RU variants)
    "fuser_assemblies": ("parts_zip", "Термоузлы, печки и термопленки"),
    "fuser_films": ("parts_zip", "Термоузлы, печки и термопленки"),
    "термопленки и термоблоки": ("parts_zip", "Термоузлы, печки и термопленки"),
    "термопленки": ("parts_zip", "Термоузлы, печки и термопленки"),
    "термоузлы, печки и термопленки": ("parts_zip", "Термоузлы, печки и термопленки"),
    "pressure_rollers": ("parts_zip", "Валы, ролики и площадки отделения"),
    "pickup_rollers": ("parts_zip", "Валы, ролики и площадки отделения"),
    "ролики захвата бумаги": ("parts_zip", "Валы, ролики и площадки отделения"),
    "валы и ролики захвата": ("parts_zip", "Валы, ролики и площадки отделения"),
    "валы, ролики и площадки отделения": ("parts_zip", "Валы, ролики и площадки отделения"),
    "printheads": ("parts_zip", "Печатающие головки"),
    "печатающие головки": ("parts_zip", "Печатающие головки"),
    "formatter_boards": ("parts_zip", "Платы форматтеров и блоки питания"),
    "power_supply_boards": ("parts_zip", "Платы форматтеров и блоки питания"),
    "платы форматтеров и блоки питания": ("parts_zip", "Платы форматтеров и блоки питания"),
    "ffc_cables_gears": ("parts_zip", "Шлейфы, датчики, двигатели и лазеры"),
    "шлейфы, датчики, двигатели и лазеры": ("parts_zip", "Шлейфы, датчики, двигатели и лазеры"),
    "шестерни, бушинги, лотки и узлы корпуса": ("parts_zip", "Шестерни, бушинги и узлы корпуса"),
    "шестерни, бушинги и узлы корпуса": ("parts_zip", "Шестерни, бушинги и узлы корпуса"),
    "cartridge_chips": ("parts_zip", "Чипы картриджей и оргтехники"),
    "чипы картриджей": ("parts_zip", "Чипы картриджей и оргтехники"),
    "чипы картриджей и оргтехники": ("parts_zip", "Чипы картриджей и оргтехники"),
    "ремкомплекты (maintenance kit), бункеры и смазки": ("parts_zip", "Ремкомплекты, бункеры и смазки"),
    "ремкомплекты, бункеры и смазки": ("parts_zip", "Ремкомплекты, бункеры и смазки"),
    "сервисные узлы, ремкомплекты и зип оргтехники": ("parts_zip", "Сервисные узлы и ЗИП оргтехники"),
    "комплектующие и сервисный зип": ("parts_zip", "Сервисные узлы и ЗИП оргтехники"),
    "сервисные узлы и зип оргтехники": ("parts_zip", "Сервисные узлы и ЗИП оргтехники"),

    # Computers & Laptops
    "laptops": ("computers_laptops", "Ноутбуки и ультрабуки"),
    "ноутбуки и ультрабуки": ("computers_laptops", "Ноутбуки и ультрабуки"),
    "desktops": ("computers_laptops", "Настольные ПК и рабочие станции"),
    "настольные пк и рабочие станции": ("computers_laptops", "Настольные ПК и рабочие станции"),
    "monoblocks": ("computers_laptops", "Моноблоки и мини-ПК"),
    "моноблоки и мини-пк (неттопы)": ("computers_laptops", "Моноблоки и мини-ПК"),
    "моноблоки и мини-пк": ("computers_laptops", "Моноблоки и мини-ПК"),
    "servers": ("computers_laptops", "Серверы и системы хранения (СХД)"),
    "серверы и системы хранения (схд)": ("computers_laptops", "Серверы и системы хранения (СХД)"),
    "monitors": ("computers_laptops", "Мониторы и дисплеи"),
    "мониторы и дисплеи": ("computers_laptops", "Мониторы и дисплеи"),
    "ups_network": ("computers_laptops", "ИБП и сетевое оборудование"),
    "ибп (ups) и сетевое оборудование": ("computers_laptops", "ИБП и сетевое оборудование"),
    "ибп и сетевое оборудование": ("computers_laptops", "ИБП и сетевое оборудование"),

    # PC Components
    "cpus": ("pc_components", "Процессоры (CPU)"),
    "процессоры (cpu)": ("pc_components", "Процессоры (CPU)"),
    "motherboards": ("pc_components", "Материнские платы"),
    "материнские платы": ("pc_components", "Материнские платы"),
    "gpus": ("pc_components", "Видеокарты (GPU)"),
    "видеокарты (gpu)": ("pc_components", "Видеокарты (GPU)"),
    "ram": ("pc_components", "Оперативная память (RAM)"),
    "оперативная память (ram пк и so-dimm)": ("pc_components", "Оперативная память (RAM)"),
    "оперативная память (ram)": ("pc_components", "Оперативная память (RAM)"),
    "ssd": ("pc_components", "SSD-накопители"),
    "ssd-накопители (m.2 nvme / sata)": ("pc_components", "SSD-накопители"),
    "ssd-накопители": ("pc_components", "SSD-накопители"),
    "hdd": ("pc_components", "Жесткие диски (HDD)"),
    "жесткие диски (hdd 2.5\" / 3.5\" / серверные)": ("pc_components", "Жесткие диски (HDD)"),
    "жесткие диски (hdd)": ("pc_components", "Жесткие диски (HDD)"),
    "psu": ("pc_components", "Блоки питания (PSU)"),
    "блоки питания пк и серверов (psu)": ("pc_components", "Блоки питания (PSU)"),
    "блоки питания (psu)": ("pc_components", "Блоки питания (PSU)"),
    "cooling": ("pc_components", "Кулеры, вентиляторы и СЖО"),
    "кулеры, вентиляторы и сжо": ("pc_components", "Кулеры, вентиляторы и СЖО"),
    "cases": ("pc_components", "Корпуса и серверные шасси"),
    "корпуса пк и серверные шасси": ("pc_components", "Корпуса и серверные шасси"),
    "корпуса и серверные шасси": ("pc_components", "Корпуса и серверные шасси"),
    "laptop_parts": ("pc_components", "Матрицы, АКБ и запчасти ноутбуков"),
    "матрицы, акб, з/у и запчасти ноутбуков": ("pc_components", "Матрицы, АКБ и запчасти ноутбуков"),
    "матрицы, акб и запчасти ноутбуков": ("pc_components", "Матрицы, АКБ и запчасти ноутбуков"),
    "peripherals": ("pc_components", "Клавиатуры, мыши и периферия"),
    "клавиатуры, мыши и периферия пк": ("pc_components", "Клавиатуры, мыши и периферия"),
    "клавиатуры, мыши и периферия": ("pc_components", "Клавиатуры, мыши и периферия"),
    "cables": ("pc_components", "Кабели, переходники и патч-корды"),
    "кабели, переходники и патч-корды": ("pc_components", "Кабели, переходники и патч-корды"),
    "server_parts": ("pc_components", "Комплектующие для серверов и СХД"),
    "комплектующие для серверов и схд": ("pc_components", "Комплектующие для серверов и СХД"),
}


def classify_by_title(title: str, raw_cat: str = "", raw_sub: str = "") -> Tuple[str, str]:
    """Fallback keyword classifier returning (canonical_cat, canonical_sub_ru)."""
    t = f"{title} {raw_cat} {raw_sub}".lower()

    # Check PC / Laptops / Servers first when explicit hardware tokens appear
    if any(k in t for k in ("ноутбук", "ультрабук", "macbook", "thinkpad", "ideapad", "vivobook", "zenbook", "probook", "elitebook")):
        if not any(z in t for z in ("матриц", "клавиатур", "батаре", "акб", "зарядн", "блок питания для ноутбук", "шлейф матриц", "кулер для ноутбук", "вентилятор для ноутбук")):
            return "computers_laptops", "Ноутбуки и ультрабуки"
    if any(k in t for k in ("сервер ", "серверная платформа", "rack server", "poweredge", "proliant", "системы хранения", "схд ", "nas ")):
        if not any(z in t for z in ("контроллер", "корзина", "рельс", "блок питания", "память", "диск", "процессор", "радиатор", "кулер")):
            return "computers_laptops", "Серверы и системы хранения (СХД)"
    if any(k in t for k in ("моноблок", "неттоп", "мини-пк", "mini pc", "all-in-one pc")):
        return "computers_laptops", "Моноблоки и мини-ПК"
    if any(k in t for k in ("монитор ", "мониторы", "дисплей ")):
        if "матриц" not in t:
            return "computers_laptops", "Мониторы и дисплеи"
    if any(k in t for k in ("ибп ", "источник бесперебойного", "ups ", "коммутатор", "маршрутизатор", "роутер", "точка доступа", "mikrotik", "keenetic")):
        return "computers_laptops", "ИБП и сетевое оборудование"
    if any(k in t for k in ("системный блок", "настольный пк", "рабочая станция", "компьютер ")):
        return "computers_laptops", "Настольные ПК и рабочие станции"

    # PC components
    if any(k in t for k in ("матрица ", "матрицы", "аккумулятор для ноутбук", "батарея для ноутбук", "акб для ноутбук", "зарядное устройство для ноутбук")):
        return "pc_components", "Матрицы, АКБ и запчасти ноутбуков"
    if any(k in t for k in ("видеокарт", "geforce", "radeon", "rtx ", "gtx ", "rx 6", "rx 7")):
        return "pc_components", "Видеокарты (GPU)"
    if any(k in t for k in ("процессор ", "intel core", "amd ryzen", "xeon ", "epyc ")):
        return "pc_components", "Процессоры (CPU)"
    if any(k in t for k in ("материнская плата", "материнские платы", "motherboard")):
        return "pc_components", "Материнские платы"
    if any(k in t for k in ("оперативная память", "ddr4", "ddr5", "ddr3", "so-dimm", "dimm ")):
        return "pc_components", "Оперативная память (RAM)"
    if any(k in t for k in ("ssd", "накопитель nvme", "m.2 ", "твердотельный")):
        return "pc_components", "SSD-накопители"
    if any(k in t for k in ("жесткий диск", "hdd", "накопитель hdd", "barracuda", "ironwolf", "exos", "ultrastar")):
        return "pc_components", "Жесткие диски (HDD)"
    if any(k in t for k in ("кулер", "вентилятор", "система жидкостного", "сжо", "термопаст")):
        return "pc_components", "Кулеры, вентиляторы и СЖО"
    if any(k in t for k in ("корпус ", "корпуса ", "шасси ")):
        return "pc_components", "Корпуса и серверные шасси"
    if any(k in t for k in ("блок питания", "psu ")) and not any(p in t for p in ("принтер", "мфу", "kyocera", "hp laserjet", "xerox", "ricoh", "canon i-sensys")):
        return "pc_components", "Блоки питания (PSU)"
    if any(k in t for k in ("клавиатур", "мышь ", "мышка", "веб-камер", "гарнитур", "наушник", "коврик для мыши")):
        return "pc_components", "Клавиатуры, мыши и периферия"
    if any(k in t for k in ("кабель", "патч-корд", "переходник", "адаптер usb", "hdmi", "displayport")):
        return "pc_components", "Кабели, переходники и патч-корды"

    # Printing hardware
    if any(k in t for k in ("плоттер", "широкоформатн", "designjet", "imageprograf", "surecolor")):
        return "printing_tech", "Широкоформатные плоттеры"
    if any(k in t for k in ("принтер этикеток", "термопринтер", "принтер чеков", "tsc ", "zebra ", "godex", "mertech", "атол ")):
        return "printing_tech", "Принтеры этикеток и чеков"
    if any(k in t for k in ("сканер ", "сканеры", "документ-сканер", "сканер штрих")):
        return "printing_tech", "Сканеры документные"
    if any(k in t for k in ("мфу", "многофункциональн")):
        if any(i in t for i in ("струйн", "снпч", "фабрика печати", "ecotank", "pixma g")):
            return "printing_tech", "Струйные принтеры и МФУ"
        return "printing_tech", "МФУ лазерные"
    if any(k in t for k in ("принтер ", "принтеры ")) and not any(z in t for z in ("картридж", "тонер", "чип", "ролик", "термоплен", "вал ", "головк", "чернил", "плата", "шлейф", "шестерн", "ремкомплект", "драм", "фотобарабан")):
        if any(i in t for i in ("струйн", "снпч", "ecotank")):
            return "printing_tech", "Струйные принтеры и МФУ"
        return "printing_tech", "Принтеры лазерные"

    # Parts & ZIP
    if any(k in t for k in ("термоузел", "печка ", "печь ", "термоблок", "термопленк", "фьюзер", "fuser", "нагревательный элемент", "тэн ")):
        return "parts_zip", "Термоузлы, печки и термопленки"
    if any(k in t for k in ("ролик захвата", "ролик подачи", "ролик отделения", "резиновый вал", "тефлоновый вал", "прижимной вал", "вал заряда", "магнитный вал", "площадка отделения", "тормозная площадка", "бушинг вала")):
        return "parts_zip", "Валы, ролики и площадки отделения"
    if any(k in t for k in ("печатающая головка", "печатная головка", "printhead", "пг ")):
        return "parts_zip", "Печатающие головки"
    if any(k in t for k in ("плата форматер", "форматтер", "formatter", "плата питания", "блок питания мфу", "блок питания принтер", "плата управления", "dc controller")):
        return "parts_zip", "Платы форматтеров и блоки питания"
    if any(k in t for k in ("чип ", "чипы ", "микросхема чип", "chip ")):
        return "parts_zip", "Чипы картриджей и оргтехники"
    if any(k in t for k in ("шлейф", "датчик", "двигатель", "мотор ", "блок лазера", "лазер-сканер", "соленоид", "муфта")):
        return "parts_zip", "Шлейфы, датчики, двигатели и лазеры"
    if any(k in t for k in ("шестерн", "бушинг", "лоток ", "крышка ", "петля ", "направляющая", "узел корпус", "ракель", "дозирующее лезвие")):
        return "parts_zip", "Шестерни, бушинги и узлы корпуса"
    if any(k in t for k in ("ремкомплект", "maintenance kit", "mk-", "бункер отработ", "смазк", "термосмазк")):
        return "parts_zip", "Ремкомплекты, бункеры и смазки"

    # Consumables
    if any(k in t for k in ("драм-юнит", "драм юнит", "drum unit", "фотобарабан", "блок барабана", "блок фотобарабана", "блок проявки", "лента переноса", "дк-", "dk-", "dr-")):
        return "consumables", "Фотобарабаны и драм-юниты"
    if any(k in t for k in ("чернил", "снпч", "пзк", "емкость с чернилами")):
        return "consumables", "Чернила и СНПЧ"
    if any(k in t for k in ("тонер ", "тонер-", "туба с тонером", "фасованный тонер")):
        return "consumables", "Тонеры и фасованный тонер"
    if any(k in t for k in ("бумага", "фотобумага", "этикетк", "термоэтикетк", "рулон ", "калька", "пленка для печати")):
        return "consumables", "Бумага, рулоны и этикетки"
    if any(k in t for k in ("картридж", "cartridge")):
        if any(o in t for o in ("оригинальн", "original", "oem")):
            return "consumables", "Картриджи оригинальные"
        return "consumables", "Картриджи совместимые"

    # Respect valid incoming category if present
    if raw_cat in CATEGORIES:
        defaults = {
            "computers_laptops": "Настольные ПК и рабочие станции",
            "pc_components": "Комплектующие для серверов и СХД",
            "printing_tech": "МФУ лазерные",
            "consumables": "Картриджи совместимые",
            "parts_zip": "Сервисные узлы и ЗИП оргтехники",
        }
        return raw_cat, defaults[raw_cat]

    return "parts_zip", "Сервисные узлы и ЗИП оргтехники"


def normalize_category_and_sub(raw_cat: str, raw_sub: str, title: str = "", origin_type: str = "") -> Tuple[str, str, str]:
    """
    Returns (canonical_cat, canonical_cat_label, canonical_sub_ru).
    Guaranteed never to return an English slug or duplicate variant.
    """
    sub_key = (raw_sub or "").strip().lower()
    cat_key = (raw_cat or "").strip().lower()

    if sub_key in SUBCATEGORY_ALIASES:
        mapped_cat, mapped_sub = SUBCATEGORY_ALIASES[sub_key]
        # Preserve original vs compatible cartridge distinction if origin_type clarifies it
        if mapped_sub == "Картриджи совместимые" and origin_type == "oem":
            mapped_sub = "Картриджи оригинальные"
        elif mapped_sub == "Картриджи оригинальные" and origin_type == "compatible":
            mapped_sub = "Картриджи совместимые"
        return mapped_cat, CATEGORIES[mapped_cat], mapped_sub

    # Check if raw_sub is already a clean canonical Russian label
    for c_cat, c_sub in SUBCATEGORY_ALIASES.values():
        if sub_key == c_sub.lower():
            final_cat = cat_key if cat_key in CATEGORIES else c_cat
            return final_cat, CATEGORIES[final_cat], c_sub

    # Fallback to title + category analysis
    c_cat, c_sub = classify_by_title(title, cat_key, sub_key)
    if c_sub == "Картриджи совместимые" and origin_type == "oem":
        c_sub = "Картриджи оригинальные"
    return c_cat, CATEGORIES[c_cat], c_sub
