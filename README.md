# Moscow Time Map

Историческая карта Москвы: каждый дом и улица с историей, слайдер
времени с точностью до месяца, наложение старых карт (retromap.ru) и
ретро-фотографии (PastVu).

## Архитектура

```
┌────────────┐   MVT    ┌─────────┐        ┌──────────────────────┐
│  Frontend  │ ◄─────── │ Martin  │ ◄───── │ PostGIS              │
│ MapLibre GL│          │ (tiles) │        │ buildings            │
│            │          └─────────┘        │ building_versions    │
│ time slider│  client-side filter         │ streets/street_names │
│ (YYYYMM)   │  on built_min/              │ building_addresses   │
│            │  demolished_max             │ photos, map_layers   │
└────────────┘                             └──────────────────────┘
      ▲                                            ▲
      │ PastVu API (photos)              etl/ (Python: OSM,
      └─────────────────────             data.mos.ru, manual)
```

Ключевые решения:

- **Версии, а не колонка `year_built`**: перестроенный дом — две
  геометрии с двумя интервалами жизни; слайдер показывает нужную.
- **Даты — интервалы неопределённости** (`daterange`, точность до
  месяца). «1905» → `[1905-01, 1905-12]`. Исходная строка источника
  хранится в `*_raw` для показа в попапе.
- **Слайдер ничего не запрашивает**: все годы закодированы в тайлах
  (`built_min`, `demolished_max` как YYYYMM int), фильтр — на клиенте.
- **`confidence`** (`exact / approximate / district_estimate`) —
  честность по умолчанию, стилизуется цветом.
- **Имя улицы не дублируется в адресах**: адрес ссылается на `streets`,
  имя на дату T резолвится через `street_names.valid_during` —
  переименования улиц «бесплатны».

## Запуск

Быстрый старт без бэкенда (демо-режим, статичный `frontend/demo.geojson`):

```bash
cd frontend && python -m http.server 8080   # → http://localhost:8080
```

Фронтенд сам определяет, доступен ли Martin (`/catalog`), и при его
отсутствии переключается на демо-данные.

Полный стек — нужен Docker (или любой PostGIS 16 + Martin 1.x):

```bash
docker compose up -d          # PostGIS (схема + демо-данные), Martin, фронтенд
open http://localhost:8080    # карта
```

Демо-данные (`db/seed.sql`): 4 дома у Красной площади, включая один
снесённый — на нём видно смену версий на слайдере (~1931–1934).

## ETL

```bash
cd etl
pip install -r requirements.txt
export DATABASE_URL=postgresql://postgres:postgres@localhost:5432/moscow_hist

# 1. OSM: скачать выгрузку Geofabrik, см. команды в import_osm.py, затем
python import_osm.py

# 2. data.mos.ru (нужен бесплатный API-ключ с портала):
export DATA_MOS_API_KEY=... DATA_MOS_DATASET_ID=...
python import_data_mos.py     # несматченное падает в таблицу match_review
```

## Наложение исторических карт

1. Договориться с авторами retromap.ru об использовании тайлов
   (или геопривязать сканы самостоятельно через MapWarper → свои тайлы).
2. Вписать реальный URL-шаблон в `frontend/layers.json` и в таблицу
   `map_layers`.

## Роадмап

- [x] Схема БД с версиями, интервалами дат, историей адресов
- [x] MVP-фронтенд: слайдер (месяц), 3D-экструзия, PastVu-панель
- [ ] Реальная геометрия OSM + годы из data.mos.ru
- [ ] Админ-форма ручного ввода (источник обязателен)
- [ ] Подсветка появляющихся/сносящихся зданий при проигрывании
- [ ] Поиск «что было по адресу X в году Y»
- [ ] Попап здания с таймлайном версий и адресов
