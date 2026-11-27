# Methodology

**All data in this project is synthetic.** `datacleaning/generate.py` builds a seeded (default seed 42)
table of fake Cameroonian retail orders and then injects defects at fixed probabilities. Nothing
is copied from a real shop or real people. Numbers in the report therefore describe this
generator, not real-world error rates.

## Injected defects
Duplicates (re-formatted copies), reused order ids, six date formats plus invalid/out-of-range dates, seven
phone formats plus invalid numbers, city misspellings and aliases (`Duala`, `Yaounde`, `Dla`, `Yde`), five payment
spellings per method, money written with spaces/commas/dots/`FCFA`/`XAF`, missing-value placeholders, wrong totals,
extreme unit prices and impossible quantities.

## Cleaning design
1. **Cell-level pure functions** (`clean_phone`, `clean_city`, `clean_date`, `clean_money` ...) return a value or `None`.
   Unrepairable values become empty instead of being guessed.
2. **Reject vs. repair.** A row is rejected only if a field that the analysis cannot do without (date, product,
   quantity, unit price) is missing/invalid, or if it reuses an `order_id` with different content. Optional
   fields (phone, email, city, name, payment) stay empty.
3. **Duplicates** are found *after* normalisation on `customer_name, phone, order_date, product, quantity, unit_price`
   so that re-formatted copies match. Limitation: two genuine identical purchases by one customer on one day would be merged.
4. **Totals** are recomputed as quantity x unit price; rows whose stated total disagreed are flagged `total_mismatch`.
5. **Outliers** use a per-product IQR rule (factor 3, only for products with at least 8 rows). They are flagged
   (`price_outlier`), not deleted, because an unusual price is not necessarily an error.
6. **Dates** are read day-first for slash formats (DD/MM/YYYY). This is an assumption; month-first data would be mis-parsed silently
   whenever the day is 12 or less.
7. **City matching** uses `difflib` with cutoff 0.8 on accent-stripped lower-case text. Short unrelated names could
   in theory match; the canonical list is small and fixed.

## Idempotency
Cleaning the clean output again changes no data column (covered by a test). `total_mismatch`
and `price_outlier` are recomputed each run.
