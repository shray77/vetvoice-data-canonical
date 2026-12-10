# VetVoice canonical data report

Records: **4132**
Schema version: `1`

## Status

- unknown: 2863
- ok: 1266
- conflict: 3

## Dose kinds

- mg: 2231
- fixed: 1785
- iu: 62
- ml: 46
- unknown: 6
- mcg: 2

## Dose basis

- per_kg: 2341
- per_animal: 1785
- per_feed: 6

## Concentration kinds

- mg_per_ml: 2100
- unknown: 1985
- iu_per_ml: 41
- iu_per_g: 6

## Species doses

- records with species doses: 2232
- species dose rows total: 5125

## Enrichment

- records with side effects: 288
- records with unofficial protocols: 2257
- records with withdrawal data: 1072

## Gate issues

- ERROR: 3
- WARN: 97

- `ambiguous_composition`: 41
- `iu_dose_without_iu_concentration`: 26
- `concentration_without_basis`: 10
- `feed_basis_dose`: 6
- `unknown_dose_kind`: 6
- `implausible_dose`: 4
- `dose_unit_from_notes`: 3
- `implausible_volume`: 3
- `b4_unit_transfer`: 1

## Unresolved INNs

(registry mining runs only for per-kg dose kinds with a real INN; placeholder INNs are reported as no_inn)

- `чемерица (Veratrum album)`: 2
- `не применимо`: 1
- `камфора`: 1
- `не указано (крем для суставов)`: 1
- `хлорамфеникол`: 1
- `сульфаниламид, диоксометилтетрагидропиримидин, трибромфенолят висмута основной с окисью висмута`: 1
- `декстроза, этанол`: 1
- `авермектин В, 3'-хлор-4'-(п-хлорфенокси)-3-5-дийодсалициланилид`: 1
- `марганца сульфат, меди сульфат, кобальта сульфат, магния сульфат, калия хлорид, кальция хлорид, натрия хлорид`: 1
- `плоды перца стручкового`: 1

Examples:
- #850 РАФАМИН®-ВЕТ — `не применимо`
- #1064 Мазь камфорная-Вет — `камфора`
- #1217 Алезан крем для суставов — `не указано (крем для суставов)`
- #1605 Настойка чемерицы — `чемерица (Veratrum album)`
- #1723 Линимент синтомицина 1%, 5%, 10% — `хлорамфеникол`

## Conflict records

- #444 Таблетки кобальта хлорида: implausible_volume
- #780 ДИРОНЕТ® суспензия: implausible_volume
- #1222 Форвет® капли глазные 0,004%: implausible_volume
