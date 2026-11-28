# VetVoice canonical data report

Records: **3838**
Schema version: `1`

## Status

- unknown: 2549
- ok: 1270
- conflict: 19

## Dose kinds

- mg: 2231
- fixed: 1496
- iu: 62
- ml: 46
- mcg: 2
- unknown: 1

## Dose basis

- per_kg: 2336
- per_animal: 1496
- per_feed: 6

## Concentration kinds

- mg_per_ml: 2103
- unknown: 1656
- iu_per_ml: 45
- conflict: 16
- percent: 12
- iu_per_g: 6

## Species doses

- records with species doses: 2231
- species dose rows total: 5125

## Enrichment

- records with side effects: 286
- records with unofficial protocols: 2055
- records with withdrawal data: 1068

## Gate issues

- ERROR: 19
- WARN: 94

- `ambiguous_composition`: 35
- `iu_dose_without_iu_concentration`: 23
- `iu_unit_with_mg_value`: 16
- `dose_unit_from_notes`: 15
- `concentration_without_basis`: 9
- `feed_basis_dose`: 6
- `implausible_dose`: 4
- `implausible_volume`: 3
- `b4_unit_transfer`: 1
- `unknown_dose_kind`: 1

## Unresolved INNs

(registry mining runs only for per-kg dose kinds with a real INN; placeholder INNs are reported as no_inn)

- `чемерица (Veratrum album)`: 2
- `камфора`: 1
- `не указано (крем для суставов)`: 1
- `авермектин В, 3'-хлор-4'-(п-хлорфенокси)-3-5-дийодсалициланилид`: 1
- `марганца сульфат, меди сульфат, кобальта сульфат, магния сульфат, калия хлорид, кальция хлорид, натрия хлорид`: 1
- `BIFEZH`: 1

Examples:
- #1064 Мазь камфорная-Вет — `камфора`
- #1217 Алезан крем для суставов — `не указано (крем для суставов)`
- #1605 Настойка чемерицы — `чемерица (Veratrum album)`
- #2165 Армацид — `авермектин В, 3'-хлор-4'-(п-хлорфенокси)-3-5-дийодсалициланилид`
- #2196 Электро-Декс — `марганца сульфат, меди сульфат, кобальта сульфат, магния сульфат, калия хлорид, кальция хлорид, натрия хлорид`

## Conflict records

- #63 ОФТАЛЬМИКА® мазь глазная: concentration_unit_iu_but_kind_mg
- #201 Димоксан WS: concentration_unit_iu_but_kind_mg
- #293 Витроцил: concentration_unit_iu_but_kind_mg
- #406 Неокальф: concentration_unit_iu_but_kind_mg
- #444 Таблетки кобальта хлорида: implausible_volume
- #481 Солютистин®: concentration_unit_iu_but_kind_mg
- #598 Бактимаг®-О: concentration_unit_iu_but_kind_mg
- #608 Метрамаг®: concentration_unit_iu_but_kind_mg
- #657 КОЛИФЛОКС® оральный: concentration_unit_iu_but_kind_mg
- #768 Интроцил Памп: concentration_unit_iu_but_kind_mg
- #780 ДИРОНЕТ® суспензия: implausible_volume
- #1059 Мультивит: concentration_unit_iu_but_kind_mg
- #1222 Форвет® капли глазные 0,004%: implausible_volume
- #1223 Энрофлон®-К: concentration_unit_iu_but_kind_mg
- #1244 Энроколи инъекционный: concentration_unit_iu_but_kind_mg
- #1247 Энроколи 10%: concentration_unit_iu_but_kind_mg
- #1449 Энростин®: concentration_unit_iu_but_kind_mg
- #1661 Пульмокит®: concentration_unit_iu_but_kind_mg
- #2048 Авидокс: concentration_unit_iu_but_kind_mg
