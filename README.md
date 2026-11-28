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

## Текущий статус (v0.3.0)

Второй виток докрутки: **сверка с расчётом приложения** (`vetvoice-canon
compare`) доведена до полного паритета — **0 расхождений в числах, 0
«приложение считает / канон молчит»**. Реальный прогон (3838 записей):

- **Статусы: ok 1269 / unknown 2549 / conflict 20.** `dose_basis`
  (`per_kg | per_animal | per_feed`) теперь в схеме: кормовые дозы (ppm)
  и «на животное» не масштабируются весом — как ветвится приложение.
- **Паритет с приложением** (`vetvoice-canon compare --calc … --canonical …`):
  симулятор `appsim` портирует `CalcDrug.calculateDose` + B-4-перенос и
  сравнивает объёмы на 10 кг. Гельминтал С/К (мл/кг-доза терялась в
  примечании про мг/кг) и Регостенол/Геставет (мкг/кг ÷ мг/мл без /1000)
  были багами канона — исправлены; Утеротон-класс (мг-доза ÷ МЕ-число),
  АвиБлю (17.8% как мг/мл) и Чистотел пудра (fixed + остаточный per_kg) —
  баги приложения, исправлены в VetVoice (VV-067).
- **B-4-перенос стал доказательным:** МЕ-лейбл при МЕ-дозе — перенос законен
  (`b4_unit_transfer`, units согласованы, Оридэрмил); при мг-дозе — конфликт
  без числа (16 записей, Димоксан-класс). Интроцил переносится, но даёт
  10 000 мл на 10 кг → `implausible_volume` конфликт в самой записи.
- **Майнинг реестра честнее:** join по торговому имени продукта, потом по
  МНН только при равном наборе веществ (Триспазвит больше не наследует
  состав Тривита через общий «ретинол»); количество без базиса («на
  ошейник», премикс без «в 1 г») концентрацией не считается
  (`no_volume_basis`, 9 записей).
- **Энричеры:** побочные эффекты (286 записей), неофициальные протоколы
  (2055 записей), каренции (1068). Витаминные МНН матчат инфлекции и
  опечатки реестра («витамина А», «витами Д3», «витамина О3»).
- Гейты: 19 ERROR + 94 WARN; `implausible_dose >100 мг/кг` больше не
  срабатывает на кормовых дозах (это отдельный `feed_basis_dose`).
- Тесты: 51 (было 26 у скелета), включая регресс на PYTHONHASHSEED и
  compare-паритет на фикстуре.

Свежий снимок канона, отчёт и сверка лежат в `assets/data/`
(перегенерация: `vetvoice-canon normalize --source-dir ../vetvoice/assets/data
--out-dir out`, затем `compare --calc ../vetvoice/assets/data/drugs_calc.json
--canonical assets/data/drugs_canonical.json`).

Что осталось на четвёртый проход:

- выправить 19 ERROR в самих источниках (16 мг-чисел под МЕ-лейблом — ошибки
  данных `drugs_calc.json`, канон их маркирует, чинить выше по течению);
- гейты на правдоподобные диапазоны по виду животного и длительности курса;
- миграция Dart-кода VetVoice на чтение канона вместо прямого парсинга.

Лицензия: MIT.
