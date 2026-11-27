"""Seeded generator of a SYNTHETIC, deliberately messy retail-orders CSV.

Everything produced here is fake: names, phones, e-mails and orders are random
and do not describe real people or a real shop. The point is to have a
reproducible dataset with known kinds of defects to clean.
"""

from __future__ import annotations

import random
from datetime import date, timedelta

import pandas as pd

from .cleaning import CANONICAL_CITIES, CATALOGUE, REQUIRED_COLUMNS

FIRST = ["Alain", "Brice", "Carine", "Danielle", "Eric", "Flore", "Gilbert", "Honorine",
         "Ivan", "Julienne", "Kevin", "Larissa", "Martial", "Nadine", "Olivier", "Prisca",
         "Rodrigue", "Sandrine", "Thierry", "Ursule", "Valerie", "Yannick", "Zita"]
LAST = ["Mbarga", "Nkoulou", "Fotso", "Tchamba", "Kamga", "Essomba", "Ngono", "Abega",
        "Tagne", "Mvondo", "Njoya", "Atangana", "Biyiha", "Kouam", "Ewane", "Mballa"]
BASE_PRICE = {  # XAF, typical unit prices (synthetic)
    "Rice 25kg": 14500, "Cooking oil 5L": 7500, "Sugar 1kg": 900, "Tomato paste": 500,
    "Smartphone case": 2500, "Phone charger": 3500, "Bluetooth speaker": 12000,
    "Notebook A4": 600, "School bag": 8000, "LED bulb": 1200,
}
CITY_WEIGHTS = [30, 28, 8, 7, 7, 5, 5, 4, 3, 3]
PAYMENTS = ["Orange Money", "MTN MoMo", "Cash", "Card"]
PAYMENT_VARIANTS = {
    "Orange Money": ["Orange Money", "OM", "orange money", "Orange-Money", "ORANGE"],
    "MTN MoMo": ["MTN MoMo", "MoMo", "mtn", "MTN Mobile Money", "momo"],
    "Cash": ["Cash", "cash", "Espèces", "especes", "Liquide"],
    "Card": ["Card", "Carte", "VISA", "carte"],
}
DATE_STYLES = ["%Y-%m-%d", "%d/%m/%Y", "%Y/%m/%d", "%d-%b-%Y", "%B %d, %Y", "%d.%m.%Y"]
MISSING = ["", "N/A", "null", "-", "NaN", "?"]
CITY_TYPOS = {
    "Douala": ["Duala", "Doula", "DOUALA", "douala ", "Dla", "Douala"],
    "Yaoundé": ["Yaounde", "Yaoundé", "YAOUNDE", "Yaondé", "Yde", "yaounde "],
    "Bafoussam": ["Bafousam", "Bafoussam", "BAFOUSSAM"],
    "Garoua": ["Garoua", "Garowa"],
    "Bamenda": ["Bamenda", "Bamnda"],
}


def _phone(rng: random.Random) -> str:
    return rng.choice(["65", "67", "68", "69", "66"]) + "".join(rng.choice("0123456789") for _ in range(7))


def _fmt_phone(rng: random.Random, p: str) -> str:
    style = rng.randrange(7)
    return [
        p,
        f"+237{p}",
        f"+237 {p[:3]} {p[3:5]} {p[5:7]} {p[7:]}",
        f"+237 {p[0]} {p[1:3]} {p[3:5]} {p[5:7]} {p[7:]}",
        f"00237 {p[:3]}-{p[3:6]}-{p[6:]}",
        f"237{p}",
        f"{p[:3]} {p[3:5]} {p[5:7]} {p[7:]}",
    ][style]


def _money_text(rng: random.Random, value: float) -> str:
    n = int(value)
    style = rng.randrange(6)
    if style == 0:
        return str(n)
    if style == 1:
        return f"{n:,}".replace(",", " ")
    if style == 2:
        return f"{n:,}"
    if style == 3:
        return f"{n:,}".replace(",", ".")
    if style == 4:
        return f"{n} FCFA"
    return f"{n} XAF"


def generate(n_rows: int = 1500, seed: int = 42) -> pd.DataFrame:
    """Return a raw (all-text) messy order table of about ``n_rows`` rows (SYNTHETIC)."""
    rng = random.Random(seed)
    start, span = date(2024, 1, 1), 730
    rows: list[dict] = []
    customers = []
    for _ in range(max(60, n_rows // 6)):
        first, last = rng.choice(FIRST), rng.choice(LAST)
        customers.append((f"{first} {last}", _phone(rng), f"{first}.{last}{rng.randrange(100)}@example.com".lower(),
                          rng.choices(CANONICAL_CITIES, CITY_WEIGHTS)[0]))

    for i in range(1, n_rows + 1):
        name, phone, email, city = rng.choice(customers)
        product = rng.choice(CATALOGUE)
        qty = rng.choices(range(1, 11), weights=[30, 22, 14, 10, 8, 5, 4, 3, 2, 2])[0]
        price = round(BASE_PRICE[product] * rng.uniform(0.92, 1.08) / 50) * 50
        d = start + timedelta(days=rng.randrange(span))
        pay = rng.choices(PAYMENTS, [40, 35, 18, 7])[0]
        total = qty * price

        rec = {
            "order_id": f"ORD-{i:06d}", "customer_name": name, "phone": _fmt_phone(rng, phone),
            "email": email, "city": city, "order_date": d.strftime(rng.choice(DATE_STYLES)),
            "product": product, "quantity": str(qty), "unit_price": _money_text(rng, price),
            "total": _money_text(rng, total), "payment_method": rng.choice(PAYMENT_VARIANTS[pay]),
        }
        # --- typos / casing / whitespace -----------------------------------
        if rng.random() < 0.35:
            rec["city"] = rng.choice(CITY_TYPOS.get(city, [city, city.upper(), city + " "]))
        if rng.random() < 0.12:
            rec["customer_name"] = rng.choice([name.upper(), name.lower(), f"  {name}  ", name.replace(" ", "  ")])
        if rng.random() < 0.08:
            rec["product"] = rng.choice([product.lower(), product.upper(), product + " "])
        if rng.random() < 0.05:
            rec["email"] = rng.choice([email.upper(), email.replace("@", ""), email.replace(".com", ""), " " + email])
        # --- wrong total ----------------------------------------------------
        if rng.random() < 0.03:
            rec["total"] = _money_text(rng, total + rng.choice([-1000, 500, 2500, 10000]))
        # --- missing values -------------------------------------------------
        for col, p in [("phone", 0.07), ("email", 0.10), ("city", 0.04), ("customer_name", 0.02),
                       ("payment_method", 0.03), ("total", 0.04), ("order_date", 0.015),
                       ("quantity", 0.01), ("unit_price", 0.01), ("product", 0.005)]:
            if rng.random() < p:
                rec[col] = rng.choice(MISSING)
        if rng.random() < 0.02:
            rec["phone"] = rng.choice(["12345", "6 77", "abc", "+33 6 12 34 56 78"])
        if rng.random() < 0.01:
            rec["order_date"] = rng.choice(["31/02/2025", "not a date", "1999-05-01", "2031-01-01"])
        # --- outliers -------------------------------------------------------
        r = rng.random()
        if r < 0.012:
            rec["unit_price"] = _money_text(rng, price * rng.choice([10, 25, 100]))
        elif r < 0.020:
            rec["unit_price"] = _money_text(rng, max(50, price // rng.choice([10, 20])))
        elif r < 0.026:
            rec["quantity"] = rng.choice(["999", "-3", "0", "250"])
        elif r < 0.029:
            rec["quantity"] = rng.choice(["two", "1.5", "5kg"])
        elif r < 0.032:
            rec["unit_price"] = rng.choice(["-500", "free", "0"])
        rows.append(rec)

    # --- duplicates: re-formatted copies of existing rows ----------------------
    for idx in rng.sample(range(len(rows)), max(1, int(n_rows * 0.05))):
        copy = dict(rows[idx])
        copy["phone"] = _fmt_phone(rng, "".join(c for c in copy["phone"] if c.isdigit())[-9:]) \
            if len("".join(c for c in copy["phone"] if c.isdigit())) >= 9 else copy["phone"]
        if rng.random() < 0.4:
            copy["customer_name"] = copy["customer_name"].upper()
        rows.append(copy)
    # --- reused order_id with different content --------------------------------
    for idx in rng.sample(range(len(rows) - 1), max(1, int(n_rows * 0.004))):
        clash = dict(rows[rng.randrange(len(rows))])
        clash["order_id"] = rows[idx]["order_id"]
        rows.append(clash)

    rng.shuffle(rows)
    return pd.DataFrame(rows, columns=list(REQUIRED_COLUMNS))
