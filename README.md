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

## Текущий статус (v0.2.0)

Скелет докручен до рабочего конвейера. Реальный прогон на ассетах VetVoice
(3838 записей):

- **ok 1246 / unknown 2572 / conflict 20.** Unknown честно означает «по
  инструкции» (1496 fixed-доз, записи без вычисляемой концентрации); прежние
  ~860 «ok» были фантомами — доза `per_kg=0` считалась как объём 0.0 мл.
- Гейты: 20 ERROR (17 B-4-конфликтов «concentration_unit МЕ при мг-числе»,
  3 невозможных объёма — «Таблетки кобальта хлорида»: 20 000 мл на 10 кг)
  и 65 WARN. Невозможный объём теперь виден и в самой записи
  (`status=conflict` + `implausible_volume`), а не только в CI-логе.
- **Видовые дозы из `dosage_database` обогащают 2231 запись (5125 строк)** —
  энричер скелета был мёртв (обходчик отдавал «dosages» как МНН). Ловушки
  «мг-число с пометкой „Доза в МЕ!“» видны как `dose_unit_from_notes`
  (15 записей: колистин 50 000 МЕ/кг, окситоцин, инсулин, гепарин,
  пенициллины); конфликт доз между видами не сворачивается в одно число.
- **Детерминизм закреплён тестом на PYTHONHASHSEED**: итерации по сетам
  токенов отсортированы (АЙСИДИВИТ резолвился в разные вещества в
  зависимости от seed'а процесса — `check` флакал бы между машинами).
- Обогащение дозовой базой — только при совпадении ВСЕГО МНН: у
  комбинированного препарата один токен (токоферол с заметкой «10-20
  МЕ/кг») не перекрашивает собственную мг-дозу продукта в МЕ.
- **Unresolved INNs: 5 записей** (опечатки витамина D, авермектины, премиксы)
  вместо 1330 у скелета — фиксированные дозы и плейсхолдер-МНН больше не
  майнят составы в поисках концентрации, которая им не нужна.

Свежий снимок канона и отчёт лежат в `assets/data/` (перегенерация:
`vetvoice-canon normalize --source-dir ../vetvoice/assets/data --out-dir out`).

Что осталось на третий проход:

- выправить 20 ERROR в самих источниках (B-4-конфликты — ошибки данных
  `drugs_calc.json`; канон их честно маркирует, чинить надо выше по течению);
- гейты на правдоподобные диапазоны по виду животного и длительности курса
  (5 находок `implausible_dose >100 мг/кг` — кокцидиостатики на кг корма);
- enricher для `unofficial_protocols`, `side_effects`;
- value-сравнение с реальным прогоном Flutter-тестов VetVoice.

Лицензия: MIT.
