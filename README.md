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
  "concentration_kind": "conflict",
  "concentration_value": 50,
  "concentration_source": "calc",
  "admin_unit": "мл",
  "volume_10kg": null,
  "status": "conflict",
  "issues": ["concentration_unit_iu_but_kind_mg"]
}
```

`dose_kind`: `mg | mcg | iu | ml | count | fixed | unknown`.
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
```

Источники можно задать переменной `VETVOICE_SOURCE`.

## Интеграция в VetVoice

1. Добавить этот репозиторий как подмодуль/зависимость или генерировать канон в CI VetVoice.
2. Закоммитить `assets/data/drugs_canonical.json` в VetVoice.
3. В Dart-коде читать канон вместо прямого парсинга `drugs_calc.json` + `drugs_registry.json` в расчётных путях.
4. В `ci.yml` VetVoice добавить шаг `vetvoice-canon check` — расхождение или `ERROR` в гейте должен краснить PR.

## Текущий статус

Это **скелет**: покрыты ключевые ловушки (B-4, NBSP, «10, 30, 60 мг», чужое МЕ, МЕ/г, IU-дозы в `dose_mg_kg` с note-маркером). Ожидаемые расширения второго прохода:

- гейты на правдоподобные диапазоны по виду животного и длительности курса;
- enricer для `unofficial_protocols`, `side_effects` (каренции из `advanced/withdrawal_by_product.json` уже подключены);
- улучшение поиска составов для ~1319 записей с `inn_not_found` (в основном химические названия вместо витаминных/торговых — нужен словарь алиасов);
- value-сравнение с реальным прогоном Flutter-тестов VetVoice;
- экспорт human-readable отчёта по каждому препарату (`explain` уже есть).

Лицензия: MIT.
