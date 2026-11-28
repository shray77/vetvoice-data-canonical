# VetVoice canonical data report

Records: **3838**
Schema version: `1`

## Status

- unknown: 2572
- ok: 1246
- conflict: 20

## Dose kinds

- mg: 2233
- fixed: 1496
- iu: 62
- ml: 44
- mcg: 2
- unknown: 1

## Concentration kinds

- mg_per_ml: 2119
- unknown: 1634
- iu_per_ml: 56
- conflict: 17
- percent: 12

## Species doses

- records with species doses: 2231
- species dose rows total: 5125

## Gate issues

- ERROR: 20
- WARN: 65

- `ambiguous_composition`: 26
- `iu_dose_without_iu_concentration`: 18
- `iu_unit_with_mg_value`: 17
- `dose_unit_from_notes`: 15
- `implausible_dose`: 5
- `implausible_volume`: 3
- `unknown_dose_kind`: 1

## Unresolved INNs

(registry mining runs only for per-kg dose kinds with a real INN; placeholder INNs are reported as no_inn)

- `ретинол, кальциферол, токоферол`: 1
- `ретинол, холекальциферол, альфа-токоферола ацетат`: 1
- `авермектин В, 3'-хлор-4'-(п-хлорфенокси)-3-5-дийодсалициланилид`: 1
- `марганца сульфат, меди сульфат, кобальта сульфат, магния сульфат, калия хлорид, кальция хлорид, натрия хлорид`: 1
- `BIFEZH`: 1

Examples:
- #1575 Триспазвит — `ретинол, кальциферол, токоферол`
- #1905 AD3Евит раствор для перорального применения — `ретинол, холекальциферол, альфа-токоферола ацетат`
- #2165 Армацид — `авермектин В, 3'-хлор-4'-(п-хлорфенокси)-3-5-дийодсалициланилид`
- #2196 Электро-Декс — `марганца сульфат, меди сульфат, кобальта сульфат, магния сульфат, калия хлорид, кальция хлорид, натрия хлорид`
- #2379 Бифеж — `BIFEZH`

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
- #1565 Оридэрмил®: concentration_unit_iu_but_kind_mg
- #1661 Пульмокит®: concentration_unit_iu_but_kind_mg
- #2048 Авидокс: concentration_unit_iu_but_kind_mg
