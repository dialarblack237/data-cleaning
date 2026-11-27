"""Markdown before/after report built from a real cleaning run."""

from __future__ import annotations

import pandas as pd

from .cleaning import CleaningResult, normalize_text


def _md_table(headers: list[str], rows: list[list]) -> str:
    esc = lambda v: str(v).replace("|", "\\|").replace("\n", " ")  # noqa: E731
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    lines += ["| " + " | ".join(esc(v) for v in r) + " |" for r in rows]
    return "\n".join(lines)


def _missing(series: pd.Series) -> int:
    return int(series.map(lambda v: normalize_text(v) is None).sum())


def build_report(raw: pd.DataFrame, result: CleaningResult, source: str = "input.csv",
                 synthetic: bool = False) -> str:
    s, clean = result.stats, result.clean
    raw = raw.reset_index(drop=True)
    out = ["# Cleaning report", ""]
    if synthetic:
        out += ["> **Synthetic data.** The input was produced by `python -m datacleaning generate` "
                "(random, seeded). No real customers or orders are described here.", ""]
    out += [f"Source file: `{source}`", "", "## Summary", ""]
    kept = s["rows_clean"] / s["rows_in"] * 100 if s["rows_in"] else 0.0
    out.append(_md_table(["Metric", "Value"], [
        ["Rows in", s["rows_in"]],
        ["Rows kept (clean)", f"{s['rows_clean']} ({kept:.1f}%)"],
        ["Rows rejected (unrepairable)", s["rows_rejected"]],
        ["Duplicates removed", s["duplicates_removed"]],
        ["Rows where stated total != quantity x unit price (total recomputed)", s["total_mismatch_rows"]],
        ["Rows flagged as unit-price outliers (kept, flagged)", s["price_outlier_rows"]],
    ]))

    out += ["", "## Rejected rows by reason", ""]
    out.append(_md_table(["Reason", "Rows"], [[k, v] for k, v in s["reject_reasons"].items()]) 
               if s["reject_reasons"] else "_None._")
    out.append("")
    out.append("A row can have several reasons, so the reason counts may add up to more than the rejected total.")

    out += ["", "## Per-column changes", ""]
    out.append(_md_table(
        ["Column", "Missing before", "Values rewritten", "Values invalidated (-> empty)"],
        [[r.column, r.missing_before, r.changed, r.invalidated] for r in result.column_log.itertuples()]))
    out += ["", "_Counts are over all input rows, before duplicate removal and rejection._"]

    out += ["", "## Date formats found", ""]
    out.append(_md_table(["Format", "Rows"], [[k, v] for k, v in s["date_formats_found"].items()]))
    out += ["", "All parsed dates are written as `YYYY-MM-DD`. Slash dates are read day-first."]

    # distinct spellings
    def distinct(series):
        return int(series.map(normalize_text).dropna().nunique())

    out += ["", "## Before / after: distinct values", ""]
    phones_raw = raw["phone"].map(normalize_text).dropna()
    shape = lambda v: "".join("9" if c.isdigit() else c for c in v)  # noqa: E731
    out.append(_md_table(["Column", "Distinct before", "Distinct after (clean rows)"], [
        ["city", distinct(raw["city"]), int(clean["city"].nunique())],
        ["payment_method", distinct(raw["payment_method"]), int(clean["payment_method"].nunique())],
        ["product", distinct(raw["product"]), int(clean["product"].nunique())],
        ["phone formats (digit-pattern)", int(phones_raw.map(shape).nunique()),
         int(clean["phone"].dropna().map(shape).nunique())],
    ]))

    out += ["", "## Missing values before / after", ""]
    rows = []
    for col in ("customer_name", "phone", "email", "city", "payment_method", "total"):
        rows.append([col, _missing(raw[col]), int(clean[col].isna().sum())])
    out.append(_md_table(["Column", "Missing before (all raw rows)", "Missing after (clean rows)"], rows))
    out += ["", "Missing optional fields are left empty rather than guessed, and values that could not be repaired "
            "(for example an unrecognised city or a non-Cameroonian phone number) are emptied too, "
            "so a column can have more missing values after cleaning than before. "
            "`total` is always filled after cleaning because it is recomputed as quantity x unit price."]

    out += ["", "## Example rows (raw -> clean)", ""]
    shown = 0
    examples = []
    for r in clean.itertuples():
        src = raw.iloc[r.source_line - 2]
        if pd.notna(r.city) and normalize_text(src["city"]) not in (None, r.city) and normalize_text(src["phone"]) != r.phone:
            examples.append((src, r))
            shown += 1
        if shown == 6:
            break
    rows = []
    for src, r in examples:
        rows.append([r.source_line, f"{src['order_date']} | {src['city']} | {src['phone']} | {src['unit_price']}",
                     f"{r.order_date:%Y-%m-%d} | {r.city} | {r.phone} | {r.unit_price}"])
    out.append(_md_table(["CSV line", "Raw (date, city, phone, unit_price)", "Clean"], rows) if rows else "_No examples._")

    out += ["", "## Rules applied", "",
            "- Whitespace trimmed; placeholders such as `N/A`, `null`, `-` treated as missing.",
            "- Phones normalised to `+237 6 XX XX XX XX`; anything that is not a Cameroonian mobile number is emptied.",
            "- Cities mapped to a canonical list (accents/case ignored, close typos matched, `Dla`/`Yde` aliases).",
            "- Dates parsed from six known formats, range-checked, written ISO.",
            "- Money amounts parsed from spaces, commas, dots and FCFA/XAF suffixes.",
            "- Rows missing date, product, quantity or unit price (or with out-of-range quantity) are rejected, not guessed.",
            "- Duplicates are detected on the cleaned business key; a reused `order_id` with different content is rejected.",
            "- Unit-price outliers per product are flagged with an IQR rule (not deleted).", ""]
    return "\n".join(out)
