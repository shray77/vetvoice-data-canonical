# vetvoice-data-canonical

Канонический слой данных для [VetVoice](https://github.com/shray77/vetvoice).

**Зачем.** Сейчас приложение само догадывается, единица дозы МЕ или мг, по свободному тексту состава. Это регулярно даёт передозы в тысячи раз. Здесь данные один раз приводятся к явной схеме на этапе CI, а приложение читает готовый `drugs_canonical.json` и не угадывает.

## Принципы

1. **Fail closed.** Если единица не определена однозначно — `unknown` и «по инструкции», а не число.
2. **Никаких догадок по чужому веществу.** МЕ-число соседнего компонента никогда не приписывается целевому МНН; при неоднозначности — `unknown` + issue.
3. **Value gates.** CI проверяет не только «не упало», а что расчёт даёт осмысленный объём (например, 500 000 мл на корову = `ERROR`).
4. **Детерминизм.** В файле нет таймстемпов; есть только `schema_version` и SHA-256 исходных JSON. `check` в CI ловит расхождение с закоммиченным каноном.

## Схема канонической записи

```json
{
  "id": 768,
  "name": "Интроцил Памп",
  "inn": "спектиномицин, колистин",
  "dose_kind": "iu",
  "dose_value": 50000,
  "dose_basis": "per_kg",
  "concentration_kind": "iu_per_ml",
  "concentration_value": 50,
  "concentration_source": "calc",
  "admin_unit": "мл",
  "volume_10kg": 10000,
  "status": "conflict",
  "issues": ["b4_unit_transfer", "implausible_volume"]
}
```

`dose_kind`: `mg | mcg | iu | ml | count | fixed | unknown`.
`dose_basis`: `per_kg | per_animal | per_feed` — кормовые (ppm) и «на животное» дозы не масштабируются весом.
`concentration_kind`: `mg_per_ml | mcg_per_ml | iu_per_ml | iu_per_g | mg_per_tab | percent | none | unknown | conflict`.

## CLI

```bash
python -m pip install -e '.[dev]'

# Перегенерировать канон из сырых ассетов VetVoice
vetvoice-canon normalize --source-dir ../vetvoice/assets/data --out-dir out

# Проверить, что закоммиченный канон актуален (в CI)
vetvoice-canon check --source-dir ../vetvoice/assets/data --canonical assets/data/drugs_canonical.json

# Семантические гейты
vetvoice-canon validate --canonical out/drugs_canonical.json

# Разбор конкретной записи
vetvoice-canon explain --canonical out/drugs_canonical.json --id 768

# Human-readable отчёт по всему файлу (Markdown)
vetvoice-canon report --canonical out/drugs_canonical.json --out report.md

# Сверка с расчётом приложения: порт CalcDrug.calculateDose + B-4.
# Расхождение чисел = баг одной из сторон (код возврата 1).
vetvoice-canon compare --calc ../vetvoice/assets/data/drugs_calc.json --canonical out/drugs_canonical.json
```

Источники можно задать переменной `VETVOICE_SOURCE`.

## Интеграция в VetVoice

1. Добавить этот репозиторий как подмодуль/зависимость или генерировать канон в CI VetVoice.
2. Закоммитить `assets/data/drugs_canonical.json` в VetVoice.
3. В Dart-коде читать канон вместо прямого парсинга `drugs_calc.json` + `drugs_registry.json` в расчётных путях.
4. В `ci.yml` VetVoice добавить шаг `vetvoice-canon check` — расхождение или `ERROR` в гейте должен краснить PR.

## Текущий статус (v0.3.0 + Task 264)

Третий виток (Task 264, 28.11.2026): **источники вычищены** — 16 мг-чисел под
МЕ-лейблом, проценты в числовом поле, гиганты мг/мл, массы упаковок и МЕ-числа
в `concentration` починены в `drugs_calc.json` VetVoice (fail-closed:
неустановленное → `null`). Реальный прогон (3837 записей, минус удалённый
дубль Окситоцина):

- **Статусы: ok 1266 / unknown 2568 / conflict 3.** Конфликты — только
  3 старых `implausible_volume` (#444, #780, #1222 — чинить в источниках).
- **Паритет с приложением** (`vetvoice-canon compare`): **divergent 0,
  app-only 0**, canon-only 16 — 15 старых «майнинг реестра спасает МЕ-дозу»
  (колистин-класс) плюс #1059 Мультивит (масс-концентрация снята, канон
  майнит витамин А из состава). Каждый canon-only — осознанный.
- **Концентрации:** mg_per_ml 2100 / unknown 1690 / iu_per_ml 41 /
  iu_per_g 6; `percent` и `conflict`-классы в концентрациях — 0
  (проценты и МЕ-лейблы вычищены в источнике, Task 264).
- **Гейты: 3 ERROR + 103 WARN.** `ambiguous_composition` 41,
  `iu_dose_without_iu_concentration` 26, `dose_unit_from_notes` 14,
  `concentration_without_basis` 10, `feed_basis_dose` 6,
  `implausible_dose` 4, `implausible_volume` 3, `b4_unit_transfer` 1,
  `unknown_dose_kind` 1.
- **Энричеры:** побочные эффекты (286 записей), неофициальные протоколы
  (2054), каренции (1067); видовые дозы: 2230 записей / 5123 строки.
- **CI (Task 264):** `check` и `compare` гоняются на живых ассетах
  shray77/vetvoice против закоммиченного канона (раньше `check` сравнивал
  /tmp/canon с самим собой); `compare` с реальными данными обязателен.
- **Детерминизм:** SHA-256 канона одинаков при PYTHONHASHSEED=1 и 42.
- Тесты: 52.

Свежий снимок канона, отчёт и сверка лежат в `assets/data/`
(перегенерация: `vetvoice-canon normalize --source-dir ../vetvoice/assets/data
--out-dir out`, затем `compare --calc ../vetvoice/assets/data/drugs_calc.json
--canonical assets/data/drugs_canonical.json`).

Что осталось на следующий проход:

- выправить 3 `implausible_volume` в самих источниках (#444, #780, #1222);
- гейты на правдоподобные диапазоны по виду животного и длительности курса;
- миграция Dart-кода VetVoice на чтение канона вместо прямого парсинга
  (id-джойн calc↔реестр — по новому полю `calc_id` в drugs_registry.json,
  Task 264: сырые id файлов НЕ связаны).

Лицензия: MIT.
