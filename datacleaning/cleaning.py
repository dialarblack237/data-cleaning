"""Cleaning rules for messy retail order data (Cameroon context).

Every public ``clean_*`` function takes one cell value and returns the cleaned
value, or ``None`` when the value is missing or cannot be repaired. They are
pure functions, so they are easy to test and to reuse.

``clean_dataframe`` applies them to a whole table and returns the clean rows,
the rejected rows (with a reason) and a log of what changed.
"""

from __future__ import annotations

import difflib
import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime

import pandas as pd

# --------------------------------------------------------------------------- #
# Reference data
# --------------------------------------------------------------------------- #
MISSING_TOKENS = frozenset({"", "n/a", "na", "null", "none", "nan", "-", "--", "?"})

CANONICAL_CITIES = (
    "Douala", "Yaoundé", "Bafoussam", "Garoua", "Bamenda",
    "Bertoua", "Maroua", "Kribi", "Limbe", "Ngaoundéré",
)
CITY_ALIASES = {"dla": "Douala", "yde": "Yaoundé"}

CATALOGUE = (
    "Rice 25kg", "Cooking oil 5L", "Sugar 1kg", "Tomato paste", "Smartphone case",
    "Phone charger", "Bluetooth speaker", "Notebook A4", "School bag", "LED bulb",
)

PAYMENT_ALIASES = {
    "Orange Money": {"om", "orange money", "orange", "orange-money", "o.m"},
    "MTN MoMo": {"momo", "mtn momo", "mtn", "mtn mobile money", "mtn-momo"},
    "Cash": {"cash", "espèces", "especes", "liquide"},
    "Card": {"card", "carte", "visa", "mastercard"},
}

DATE_FORMATS = (
    ("%Y-%m-%d", "YYYY-MM-DD"),
    ("%d/%m/%Y", "DD/MM/YYYY"),
    ("%Y/%m/%d", "YYYY/MM/DD"),
    ("%d-%b-%Y", "DD-Mon-YYYY"),
    ("%B %d, %Y", "Month D, YYYY"),
    ("%d.%m.%Y", "DD.MM.YYYY"),
)

REQUIRED_COLUMNS = (
    "order_id", "customer_name", "phone", "email", "city", "order_date",
    "product", "quantity", "unit_price", "total", "payment_method",
)
BUSINESS_KEY = ["customer_name", "phone", "order_date", "product", "quantity", "unit_price"]
OUTPUT_COLUMNS = [
    "source_line", "order_id", "order_date", "customer_name", "phone", "email", "city",
    "product", "quantity", "unit_price", "total", "payment_method",
    "total_mismatch", "price_outlier",
]

_WS = re.compile(r"\s+")
_EMAIL = re.compile(r"^[a-z0-9._%+\-]+@[a-z0-9\-]+(\.[a-z0-9\-]+)*\.[a-z]{2,}$")


# --------------------------------------------------------------------------- #
# Cell-level helpers
# --------------------------------------------------------------------------- #
def normalize_text(value) -> str | None:
    """Trim, collapse whitespace (incl. non-breaking spaces); missing tokens -> None."""
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    text = _WS.sub(" ", str(value).replace(" ", " ").replace(" ", " ")).strip()
    return None if text.casefold() in MISSING_TOKENS else text


def strip_accents(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


def clean_name(value) -> str | None:
    text = normalize_text(value)
    return text.title() if text else None


def clean_email(value) -> str | None:
    text = normalize_text(value)
    if not text:
        return None
    text = text.lower().replace(" ", "")
    return text if _EMAIL.match(text) else None


def clean_phone(value) -> str | None:
    """Cameroonian mobile number -> ``+237 6 XX XX XX XX``; anything else -> None."""
    text = normalize_text(value)
    if not text:
        return None
    digits = re.sub(r"\D", "", text)
    if digits.startswith("00237"):
        digits = digits[5:]
    elif digits.startswith("237") and len(digits) == 12:
        digits = digits[3:]
    if not re.fullmatch(r"6\d{8}", digits):
        return None
    return f"+237 {digits[0]} {digits[1:3]} {digits[3:5]} {digits[5:7]} {digits[7:9]}"


_CITY_KEYS = {strip_accents(c).casefold(): c for c in CANONICAL_CITIES}


def clean_city(value, cutoff: float = 0.8) -> str | None:
    """Map spelling variants and small typos onto the canonical city list."""
    text = normalize_text(value)
    if not text:
        return None
    key = strip_accents(text).casefold()
    if key in CITY_ALIASES:
        return CITY_ALIASES[key]
    if key in _CITY_KEYS:
        return _CITY_KEYS[key]
    close = difflib.get_close_matches(key, list(_CITY_KEYS), n=1, cutoff=cutoff)
    return _CITY_KEYS[close[0]] if close else None


def parse_date(value, min_date="2020-01-01", max_date="2026-12-31"):
    """Return ``(Timestamp, format_label)`` or ``(None, None)``.

    Slash dates are read day-first (DD/MM/YYYY), the Cameroonian convention.
    Dates outside ``[min_date, max_date]`` are treated as invalid.
    """
    text = normalize_text(value)
    if not text:
        return None, None
    lo, hi = pd.Timestamp(min_date), pd.Timestamp(max_date)
    for fmt, label in DATE_FORMATS:
        try:
            ts = pd.Timestamp(datetime.strptime(text, fmt))
        except ValueError:
            continue
        return (ts, label) if lo <= ts <= hi else (None, None)
    return None, None


def clean_date(value, min_date="2020-01-01", max_date="2026-12-31"):
    return parse_date(value, min_date, max_date)[0]


_THOUSANDS = re.compile(r"^-?\d{1,3}([.,]\d{3})+$")
_DECIMAL = re.compile(r"^-?\d+[.,]\d{1,2}$")


def clean_money(value) -> float | None:
    """Parse '14 500', '14,500', '14.500 XAF', '14500 FCFA', '-500' ... to a number."""
    text = normalize_text(value)
    if not text:
        return None
    text = re.sub(r"(?i)(fcfa|xaf|cfa)", "", text)  # currency words only
    text = re.sub(r"[\s  ]", "", text)
    if _THOUSANDS.match(text):
        return float(re.sub(r"[.,]", "", text))
    if _DECIMAL.match(text):
        return float(text.replace(",", "."))
    if re.fullmatch(r"-?\d+", text):
        return float(text)
    return None


def clean_quantity(value) -> int | None:
    number = clean_money(value)
    if number is None or number != int(number):
        return None
    return int(number)


def clean_product(value) -> str | None:
    text = normalize_text(value)
    if not text:
        return None
    for name in CATALOGUE:
        if name.casefold() == text.casefold():
            return name
    return text


def clean_payment(value) -> str | None:
    text = normalize_text(value)
    if not text:
        return None
    key = text.casefold()
    for canonical, aliases in PAYMENT_ALIASES.items():
        if key in aliases:
            return canonical
    return None


# --------------------------------------------------------------------------- #
# Table-level pipeline
# --------------------------------------------------------------------------- #
@dataclass
class CleaningResult:
    clean: pd.DataFrame
    rejected: pd.DataFrame
    stats: dict
    column_log: pd.DataFrame  # one row per column: missing_before, changed, invalidated


def _repr(value) -> str:
    """Comparable text form of a cleaned value (to count 'changed' cells)."""
    if value is None or (not isinstance(value, pd.Timestamp) and pd.isna(value)):
        return ""
    if isinstance(value, pd.Timestamp):
        return value.strftime("%Y-%m-%d")
    if isinstance(value, float) and value == int(value):
        return str(int(value))
    return str(value)


def _flag_outliers(df: pd.DataFrame, factor: float, min_group: int = 8) -> pd.Series:
    """Flag unit prices far outside the usual range of their product (IQR rule)."""
    flags = pd.Series(False, index=df.index)
    for _, group in df.groupby("product"):
        if len(group) < min_group:
            continue
        price = group["unit_price"].astype(float)
        q1, q3 = price.quantile(0.25), price.quantile(0.75)
        iqr = max(q3 - q1, 0.05 * price.median())  # floor avoids flagging tiny jitter
        flags.loc[group.index] = (price < q1 - factor * iqr) | (price > q3 + factor * iqr)
    return flags


def _tidy_number(series: pd.Series) -> pd.Series:
    values = pd.to_numeric(series, errors="coerce")
    if values.dropna().eq(values.dropna().round()).all():
        return values.round().astype("Int64")
    return values.astype(float)


def clean_dataframe(
    raw: pd.DataFrame,
    *,
    min_date: str = "2020-01-01",
    max_date: str = "2026-12-31",
    max_quantity: int = 100,
    outlier_factor: float = 3.0,
) -> CleaningResult:
    """Clean a raw order table. Returns clean rows, rejected rows and a change log."""
    absent = [c for c in REQUIRED_COLUMNS if c not in raw.columns]
    if absent:
        raise ValueError(f"Missing required column(s): {', '.join(absent)}")

    raw = raw.reset_index(drop=True)
    df = pd.DataFrame({"source_line": raw.index + 2})  # +2: CSV header is line 1
    log, date_formats = {}, {}

    def run(column, func):
        stripped = raw[column].map(normalize_text)
        out = stripped.map(lambda s: None if pd.isna(s) else func(s))
        had = stripped.notna()
        changed = had & out.notna() & (out.map(_repr) != stripped.fillna(""))
        log[column] = {
            "missing_before": int((~had).sum()),
            "changed": int(changed.sum()),
            "invalidated": int((had & out.isna()).sum()),
        }
        return out, stripped

    df["order_id"], _ = run("order_id", lambda s: s.upper())
    parsed, stripped_date = run("order_date", lambda s: parse_date(s, min_date, max_date)[0])
    df["order_date"] = pd.to_datetime(parsed)
    for s in stripped_date.dropna():
        label = parse_date(s, min_date, max_date)[1]
        if label:
            date_formats[label] = date_formats.get(label, 0) + 1
    df["customer_name"], _ = run("customer_name", clean_name)
    df["phone"], _ = run("phone", clean_phone)
    df["email"], _ = run("email", clean_email)
    df["city"], _ = run("city", clean_city)
    df["product"], _ = run("product", clean_product)
    qty, qty_text = run("quantity", clean_quantity)
    df["quantity"] = pd.to_numeric(qty, errors="coerce").astype("Int64")
    price, price_text = run("unit_price", clean_money)
    df["unit_price"] = pd.to_numeric(price, errors="coerce")
    total, _ = run("total", clean_money)
    df["total"] = pd.to_numeric(total, errors="coerce")
    df["payment_method"], _ = run("payment_method", clean_payment)

    # ---- validity rules -> rejected rows ----------------------------------
    reasons = [[] for _ in range(len(df))]

    def add(mask, text):
        for i in df.index[mask]:
            reasons[i].append(text)

    add(df["order_date"].isna() & stripped_date.isna(), "missing order_date")
    add(df["order_date"].isna() & stripped_date.notna(), "invalid order_date")
    add(df["product"].isna(), "missing product")
    add(df["quantity"].isna() & qty_text.isna(), "missing quantity")
    add(df["quantity"].isna() & qty_text.notna(), "invalid quantity")
    add(df["quantity"].notna() & ((df["quantity"] <= 0) | (df["quantity"] > max_quantity)),
        "quantity out of range")
    add(df["unit_price"].isna() & price_text.isna(), "missing unit_price")
    add(df["unit_price"].isna() & price_text.notna(), "invalid unit_price")
    add(df["unit_price"].notna() & (df["unit_price"] <= 0), "non-positive unit_price")

    df["reject_reason"] = ["; ".join(r) for r in reasons]
    rejected = df[df["reject_reason"] != ""].copy()
    valid = df[df["reject_reason"] == ""].drop(columns="reject_reason").copy()

    # ---- duplicates ---------------------------------------------------------
    dup_mask = valid.duplicated(subset=BUSINESS_KEY, keep="first")
    duplicates_removed = int(dup_mask.sum())
    valid = valid[~dup_mask]

    conflict = valid["order_id"].notna() & valid.duplicated(subset="order_id", keep="first")
    conflicting = valid[conflict].copy()
    conflicting["reject_reason"] = "duplicate order_id with different content"
    rejected = pd.concat([rejected, conflicting]).sort_values("source_line")
    valid = valid[~conflict].copy()

    # ---- derived columns ----------------------------------------------------
    calc_total = valid["quantity"].astype(float) * valid["unit_price"].astype(float)
    given_total = valid["total"].astype(float)
    valid["total_mismatch"] = given_total.notna() & ((given_total - calc_total).abs() > 0.5)
    valid["total"] = calc_total
    valid["unit_price"] = _tidy_number(valid["unit_price"])
    valid["total"] = _tidy_number(valid["total"])
    valid["price_outlier"] = _flag_outliers(valid, outlier_factor)

    clean = valid[OUTPUT_COLUMNS].sort_values("source_line").reset_index(drop=True)
    rejected = rejected[["source_line", "reject_reason"] + [c for c in REQUIRED_COLUMNS]]
    rejected = rejected.reset_index(drop=True)
    # rejected rows keep cleaned values where possible; make dates plain text for CSV
    rejected["order_date"] = pd.to_datetime(rejected["order_date"]).dt.strftime("%Y-%m-%d")

    reason_counts: dict[str, int] = {}
    for text in rejected["reject_reason"]:
        for part in text.split("; "):
            reason_counts[part] = reason_counts.get(part, 0) + 1

    stats = {
        "rows_in": len(raw),
        "rows_clean": len(clean),
        "rows_rejected": len(rejected),
        "duplicates_removed": duplicates_removed,
        "reject_reasons": dict(sorted(reason_counts.items(), key=lambda kv: -kv[1])),
        "total_mismatch_rows": int(clean["total_mismatch"].sum()),
        "price_outlier_rows": int(clean["price_outlier"].sum()),
        "date_formats_found": dict(sorted(date_formats.items(), key=lambda kv: -kv[1])),
    }
    column_log = pd.DataFrame(log).T.rename_axis("column").reset_index()
    return CleaningResult(clean=clean, rejected=rejected, stats=stats, column_log=column_log)
