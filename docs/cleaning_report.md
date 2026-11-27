# Cleaning report

> **Synthetic data.** The input was produced by `python -m datacleaning generate` (random, seeded). No real customers or orders are described here.

Source file: `raw_orders.csv`

## Summary

| Metric | Value |
|---|---|
| Rows in | 1581 |
| Rows kept (clean) | 1398 (88.4%) |
| Rows rejected (unrepairable) | 112 |
| Duplicates removed | 71 |
| Rows where stated total != quantity x unit price (total recomputed) | 76 |
| Rows flagged as unit-price outliers (kept, flagged) | 19 |

## Rejected rows by reason

| Reason | Rows |
|---|---|
| missing order_date | 23 |
| missing quantity | 21 |
| invalid order_date | 18 |
| missing unit_price | 16 |
| quantity out of range | 14 |
| missing product | 8 |
| duplicate order_id with different content | 6 |
| invalid quantity | 5 |
| non-positive unit_price | 3 |
| invalid unit_price | 1 |

A row can have several reasons, so the reason counts may add up to more than the rejected total.

## Per-column changes

| Column | Missing before | Values rewritten | Values invalidated (-> empty) |
|---|---|---|---|
| order_id | 0 | 0 | 0 |
| order_date | 23 | 1290 | 18 |
| customer_name | 38 | 128 | 0 |
| phone | 102 | 1237 | 43 |
| email | 154 | 24 | 35 |
| city | 61 | 357 | 0 |
| product | 8 | 80 | 0 |
| quantity | 21 | 0 | 5 |
| unit_price | 16 | 1050 | 1 |
| total | 50 | 1181 | 0 |
| payment_method | 45 | 1224 | 0 |

_Counts are over all input rows, before duplicate removal and rejection._

## Date formats found

| Format | Rows |
|---|---|
| YYYY/MM/DD | 278 |
| DD/MM/YYYY | 259 |
| DD.MM.YYYY | 255 |
| DD-Mon-YYYY | 253 |
| YYYY-MM-DD | 250 |
| Month D, YYYY | 245 |

All parsed dates are written as `YYYY-MM-DD`. Slash dates are read day-first.

## Before / after: distinct values

| Column | Distinct before | Distinct after (clean rows) |
|---|---|---|
| city | 29 | 10 |
| payment_method | 19 | 4 |
| product | 29 | 10 |
| phone formats (digit-pattern) | 11 | 1 |

## Missing values before / after

| Column | Missing before (all raw rows) | Missing after (clean rows) |
|---|---|---|
| customer_name | 38 | 31 |
| phone | 102 | 129 |
| email | 154 | 167 |
| city | 61 | 53 |
| payment_method | 45 | 43 |
| total | 50 | 0 |

Missing optional fields are left empty rather than guessed, and values that could not be repaired (for example an unrecognised city or a non-Cameroonian phone number) are emptied too, so a column can have more missing values after cleaning than before. `total` is always filled after cleaning because it is recomputed as quantity x unit price.

## Example rows (raw -> clean)

| CSV line | Raw (date, city, phone, unit_price) | Clean |
|---|---|---|
| 8 | August 17, 2025 \| YAOUNDE \| +237697065405 \| 950 | 2025-08-17 \| Yaoundé \| +237 6 97 06 54 05 \| 950 |
| 11 | 02-Jan-2025 \| Yaounde \| 237652838578 \| 12250 XAF | 2025-01-02 \| Yaoundé \| +237 6 52 83 85 78 \| 12250 |
| 14 | 19-Jul-2025 \| Garowa \| +237 692 86 79 08 \| 3 500 | 2025-07-19 \| Garoua \| +237 6 92 86 79 08 \| 3500 |
| 26 | 28.01.2024 \| BERTOUA \| 237680165820 \| 12600 FCFA | 2024-01-28 \| Bertoua \| +237 6 80 16 58 20 \| 12600 |
| 30 | 16.05.2024 \| Duala \| 00237 692-980-699 \| 7 150 | 2024-05-16 \| Douala \| +237 6 92 98 06 99 \| 7150 |
| 32 | 02/11/2024 \| Dla \| 667 43 15 27 \| 7350 XAF | 2024-11-02 \| Douala \| +237 6 67 43 15 27 \| 7350 |

## Rules applied

- Whitespace trimmed; placeholders such as `N/A`, `null`, `-` treated as missing.
- Phones normalised to `+237 6 XX XX XX XX`; anything that is not a Cameroonian mobile number is emptied.
- Cities mapped to a canonical list (accents/case ignored, close typos matched, `Dla`/`Yde` aliases).
- Dates parsed from six known formats, range-checked, written ISO.
- Money amounts parsed from spaces, commas, dots and FCFA/XAF suffixes.
- Rows missing date, product, quantity or unit price (or with out-of-range quantity) are rejected, not guessed.
- Duplicates are detected on the cleaned business key; a reused `order_id` with different content is rejected.
- Unit-price outliers per product are flagged with an IQR rule (not deleted).
