# STORM PRINT RADAR 2.4.0

**Агрегатор и B2B-мониторинг IT-оборудования, оргтехники, расходных материалов и ЗИП по 109 проверенным источникам РФ в фирменном стиле ЛантаСервис (10 тем оформления).**

Веб-приложение с локальным и публичным (внешняя сеть / Docker / VPS / GitHub Pages) режимами работы, SQLite WAL хранилищем, историей цен, сквозным расчетом логистики по городам РФ, экспортом спецификаций в `.XLSX` / `.CSV (1С)` и личным кабинетом закупщика.

- **Веб-версия на GitHub Pages:** https://lantaservice.github.io/STORM_PRINT_RADAR/
- **Репозиторий исходников:** https://github.com/LantaService/STORM_PRINT_RADAR

---

## Возможности

- **109 проверенных источников РФ**: ~45 живых HTTP-парсеров без логина (ZIPZIP, RAMIS, VTT, X-Com, INKMARKET, Pantum-Shop, Lazerka, ChipDip, Regard, KNS, PrintMall, OGO1, NBDoc, NAG, AND-Pro, Originalam, Scanberry, E2E4, Mertech, ServerMall, Quartz1, Smart-T, Toner-Pro, ITtelo, WestComp, PartsDirect, BigGeek, НИКС, ОЛДИ, CompDay, Форофис, Принтер-Плоттер, Профилайн, Булат, ИмПринтс, InkSystem, Онлайн-Касса, Полирам, Алларт, Сима-ленд и др.) + **вход в B2B-аккаунты и API поставщиков** (Merlion, OCS, Treolan, Marvel, NetLab, ЭТМ iPRO, Самсон-Опт, Ozon, Wildberries, Яндекс Маркет) с локальным шифрованием в `data/radar.db`.
- **Честные данные**: без выдуманных цен и фейковых остатков; каждый источник имеет прозрачный статус проверки (`live_ok`, `b2b_ready`, `waf`).
- **Каноническая таксономия**: 5 категорий и 40 русских подкатегорий без дублей и сырых английских ключей.
- **Кабинет закупщика**:
  - Регистрация и вход (PBKDF2-HMAC-SHA256, `HttpOnly` cookie + `Authorization: Bearer` для работы через GitHub Pages).
  - Избранные позиции, ценовые алерты с проверкой достижения целевой цены, сохраненные спецификации (BOM) и пресеты фильтров.
  - Реквизиты компании и ИНН с автоподстановкой в `.XLSX`.
- **Аналитика и логистика**:
  - Сравнение OEM-артикулов между поставщиками РФ с подсчетом экономии.
  - График истории изменения цены (SQLite `price_history`).
  - Расчет доставки до любого города РФ с подбором ближайшего склада, оценкой сроков и тарифов ТК (СДЭК, Деловые Линии, ПЭК, Авиа-экспресс) и фильтром по плановой дате заявки.
  - Экспорт спецификации в `.XLSX` (с формулами итогов) и `.CSV` (UTF-8-SIG, точка с запятой для 1С / Excel).
- **Готовность к внешней сети**:
  - Защита от SSRF на прокси изображений и загрузке удаленных фидов (блокировка loopback, LAN и cloud metadata IP с валидацией каждого HTTP-редиректа).
  - Опциональная защита административных эндпоинтов (`RADAR_ADMIN_TOKEN` / роль `admin`, первый зарегистрированный пользователь получает роль `admin`, локальный прямой доступ разрешен).
  - Проверка TLS по умолчанию (`RADAR_VERIFY_SSL=1`) с управляемым fallback для публичных магазинов РФ (`RADAR_SCRAPER_SSL_FALLBACK=1`).
  - Встроенный rate limiter на авторизацию, живой веб-поиск и принудительное обновление.
  - Автоматический флаг `Secure` у session cookie при работе за HTTPS reverse proxy (`X-Forwarded-Proto: https`).
  - Конфигурация через `.env` / переменные окружения, Docker, Caddy (авто-HTTPS), Nginx и systemd.

---

## Доступ через GitHub Pages

Страница **https://lantaservice.github.io/STORM_PRINT_RADAR/** поддерживает два режима:

1. **Автономный режим снапшота (работает сразу без сервера)**
   - Статический интерфейс из папки `docs/` загружает очищенный каталог `docs/snapshot.json` (без персональных данных и учетных записей).
   - Работают поиск, все фильтры, сравнение OEM, расчет логистики РФ, экспорт `.XLSX`/`.CSV` и локальное избранное/профиль в `localStorage`.
   - Снапшот обновляется автоматически по расписанию через GitHub Actions (`.github/workflows/refresh-snapshot.yml`).

2. **Гибридный живой режим (GitHub Pages + ваш сервер API)**
   - Откройте раздел **Кабинет -> Сеть и сервер API** (или нажмите «Настроить сервер API» в верхней панели) и укажите HTTPS-адрес вашего сервера, либо откройте ссылку вида:
     ```
     https://lantaservice.github.io/STORM_PRINT_RADAR/?api=https://radar.yourdomain.ru
     ```
   - Фронтенд остается на быстром CDN GitHub Pages, а живой веб-поиск, обновление 109 источников и общие профили сотрудников в SQLite работают напрямую через ваш сервер по `Authorization: Bearer`.

---

## Варианты запуска для внешней сети

### Вариант 1. Быстрый публичный HTTPS-доступ с вашего ПК (Cloudflare Tunnel)

Подходит, если нужен внешний доступ за 1 минуту без покупки VPS и без белого IP:

1. Установите `cloudflared`:
   ```powershell
   winget install --id Cloudflare.cloudflared
   ```
2. Запустите `START_PUBLIC_TUNNEL.bat` (или вручную):
   ```powershell
   python app.py
   cloudflared tunnel --url http://127.0.0.1:8765
   ```
3. Откройте выданную ссылку `https://xxxx.trycloudflare.com` напрямую или подключите ее к GitHub Pages:
   ```
   https://lantaservice.github.io/STORM_PRINT_RADAR/?api=https://xxxx.trycloudflare.com
   ```

### Вариант 2. Собственный VPS / сервер с Docker и авто-HTTPS (рекомендуется для команды)

1. Клонируйте репозиторий и создайте файл настроек:
   ```bash
   git clone https://github.com/LantaService/STORM_PRINT_RADAR.git
   cd STORM_PRINT_RADAR
   cp .env.example .env
   ```
2. Укажите ваш домен в `.env` (например `RADAR_DOMAIN=radar.yourdomain.ru` и `RADAR_PUBLIC_URL=https://radar.yourdomain.ru`).
3. Запустите контейнер:
   - Только приложение (порт `8765`, если уже есть свой Nginx - см. `deploy/nginx.conf`):
     ```bash
     docker compose up -d --build
     ```
   - Приложение + автоматический HTTPS (Let's Encrypt через Caddy):
     ```bash
     docker compose --profile https up -d --build
     ```

База SQLite WAL хранится в Docker volume `radar_data` (`/data/radar.db`). При первом запуске с пустой БД сервер автоматически запустит первичную синхронизацию живых источников РФ.

### Вариант 3. Linux VPS без Docker (systemd + Nginx)

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
# Отредактируйте .env, затем установите юнит deploy/storm-print-radar.service и deploy/nginx.conf
```

### Вариант 4. Облачный PaaS (Render)

В репозитории есть готовый `render.yaml` (Docker + persistent disk `/data` + healthcheck `/api/health`). Переменная `PORT` подхватывается автоматически.

### Локальный запуск (Windows / Linux / macOS)

```bash
pip install -r requirements.txt
python app.py
```

Приложение откроется по адресу `http://127.0.0.1:8765`.
На Windows можно запускать через `START_STORM_PRINT_RADAR.bat` (фоновый режим с `watchdog.py` и автовосстановлением) и останавливать через `STOP_STORM_PRINT_RADAR.bat`.

---

## Переменные окружения (`.env`)

Все параметры опциональны (пример в `.env.example`):

| Переменная | По умолчанию | Описание |
|---|---|---|
| `RADAR_HOST` | `0.0.0.0` | Адрес прослушивания HTTP-сервера |
| `RADAR_PORT` / `PORT` | `8765` | Порт HTTP-сервера (`PORT` имеет приоритет в облачных PaaS) |
| `RADAR_DATA_DIR` | `./data` | Каталог для `radar.db` и загружаемых B2B-фидов |
| `RADAR_PUBLIC_URL` | *(пусто)* | Публичный HTTPS URL (например `https://radar.example.ru`) |
| `RADAR_CORS_ORIGINS` | `*` | Разрешенные Origin через запятую (например `https://lantaservice.github.io`) |
| `RADAR_TRUST_PROXY` | `1` | Доверять `X-Forwarded-For` / `X-Forwarded-Proto` от reverse proxy |
| `RADAR_SECURE_COOKIES` | `auto` | `auto` (ставит `Secure` на HTTPS), `1` (всегда) или `0` |
| `RADAR_ALLOW_REGISTER` | `1` | `1` - открытая регистрация, `0` - запретить новые регистрации |
| `RADAR_RATE_LIMIT_AUTH` | `25` | Лимит попыток входа/регистрации с одного IP за 5 минут |
| `RADAR_RATE_LIMIT_EXPENSIVE` | `30` | Лимит живого поиска и ручных синхронизаций с одного IP в минуту |
| `RADAR_REFRESH_SEC` | `300` | Интервал фонового автообновления источников (сек.) |
| `RADAR_WORKERS` | `4` | Количество фоновых потоков парсеров (2-6, режим Low-CPU) |

---

## Структура проекта

```text
STORM_PRINT_RADAR/
├── app.py                      # HTTP/REST/SSE сервер (stdlib ThreadingHTTPServer, SSRF & rate-limit)
├── watchdog.py                 # Фоновый супервизор для Windows
├── core/
│   ├── config.py               # Конфигурация и загрузка .env
│   ├── ratelimit.py            # Sliding-window rate limiter и SSRF URL-фильтр
│   ├── taxonomy.py             # 5 категорий и 40 канонических подкатегорий
│   ├── storage.py              # SQLite WAL (каталог, история цен, пользователи, сессии)
│   ├── auth.py                 # PBKDF2-HMAC-SHA256 авторизация и рабочее пространство
│   ├── xlsx_export.py          # Генерация .XLSX и .CSV (1С) без внешних зависимостей
│   └── svg_thumb.py            # Резервные векторные превью
├── scraper/
│   ├── engine.py               # Оркестратор 109 источников, сравнение OEM, SSE
│   ├── suppliers_db.py         # База поставщиков РФ
│   ├── extra_suppliers.py      # Дополнительные проверенные поставщики РФ
│   ├── live_extractors.py      # Живые парсеры (DOM, JSON-LD, Microdata, Bitrix)
│   ├── feed_connector.py       # Импорт YML / XML / CSV / JSON и API маркетплейсов
│   ├── http_client.py          # HTTP-сессия, автоопределение кодировки, health-probe
│   └── logistics.py            # Справочник городов РФ и сквозной расчет доставки ТК
├── static/                     # Исходники веб-интерфейса (index.html, net_adapter.js, app.js, features.js, CSS)
├── docs/                       # Сборка для GitHub Pages (index.html + очищенный snapshot.json)
├── tools/
│   └── build_pages.py          # Скрипт сборки docs/ и санитизации snapshot.json
├── deploy/                     # Конфиги Caddy, Nginx и systemd
├── tests/
│   └── test_radar.py           # Автотесты таксономии, SQLite, auth, XLSX/CSV, SSRF и rate-limit
├── Dockerfile
├── docker-compose.yml
├── render.yaml
└── .env.example
```

---

## Безопасность и приватность

- Файлы `.env`, локальная база `data/radar.db`, кэш `data/catalog_cache.json`, пользовательские фиды `data/b2b_feeds.json`, логи и ключи строго исключены через `.gitignore`.
- Скрипт `tools/build_pages.py` экспортирует в `docs/snapshot.json` только публичные карточки товаров и каталог поставщиков; таблицы `users`, `sessions`, `user_alerts`, `user_specs` и API-ключи никогда не попадают в снапшот.
- Пароли пользователей хранятся исключительно в виде соленых хэшей `PBKDF2-HMAC-SHA256` (120 000 итераций).
- При публичном размещении рекомендуется использовать HTTPS (Caddy / Nginx + Let's Encrypt), ограничить `RADAR_CORS_ORIGINS` и при необходимости закрыть открытую регистрацию (`RADAR_ALLOW_REGISTER=0`).

---

## Проверка и сборка

```bash
# Запуск всех автотестов
python tests/test_radar.py

# Пересборка статической версии для GitHub Pages из локальной БД
python tools/build_pages.py

# Пересборка GitHub Pages с живым сбором данных (без локальной БД)
python tools/build_pages.py --scrape
```

## Лицензия

MIT License - см. файл [LICENSE](LICENSE).
