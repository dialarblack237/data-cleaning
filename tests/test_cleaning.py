import pandas as pd
import pytest

from datacleaning.cleaning import (
    OUTPUT_COLUMNS, REQUIRED_COLUMNS, clean_city, clean_date, clean_dataframe, clean_email,
    clean_money, clean_name, clean_payment, clean_phone, clean_quantity, normalize_text, parse_date,
)


# ---- cell level ---------------------------------------------------------------
@pytest.mark.parametrize("raw", [
    "677123456", "+237677123456", "+237 677 12 34 56", "00237 677-123-456",
    "237677123456", "677 12 34 56", " +237 6 77 12 34 56 ", "(237) 677 123 456",
])
def test_phone_formats_normalise_to_one_shape(raw):
    assert clean_phone(raw) == "+237 6 77 12 34 56"


@pytest.mark.parametrize("raw", [None, "", "N/A", "12345", "abc", "+33 6 12 34 56 78", "577123456", float("nan")])
def test_phone_invalid_or_missing_is_none(raw):
    assert clean_phone(raw) is None


@pytest.mark.parametrize("raw,expected", [
    ("Douala", "Douala"), ("Duala", "Douala"), ("DOUALA ", "Douala"), ("Dla", "Douala"),
    ("Yaounde", "Yaoundé"), ("Yaoundé", "Yaoundé"), ("Yde", "Yaoundé"), ("Yaondé", "Yaoundé"),
    ("Bafousam", "Bafoussam"), ("ngaoundere", "Ngaoundéré"),
])
def test_city_variants(raw, expected):
    assert clean_city(raw) == expected


@pytest.mark.parametrize("raw", ["Paris", "", None, "N/A", "Xyz"])
def test_city_unknown_is_none(raw):
    assert clean_city(raw) is None


@pytest.mark.parametrize("raw,expected", [
    ("2025-03-04", "2025-03-04"), ("04/03/2025", "2025-03-04"), ("2025/03/04", "2025-03-04"),
    ("04-Mar-2025", "2025-03-04"), ("March 4, 2025", "2025-03-04"), ("04.03.2025", "2025-03-04"),
])
def test_dates_parse_day_first(raw, expected):
    assert clean_date(raw).strftime("%Y-%m-%d") == expected


@pytest.mark.parametrize("raw", ["31/02/2025", "not a date", "1999-05-01", "2031-01-01", "", None])
def test_dates_invalid(raw):
    assert clean_date(raw) is None
    assert parse_date(raw) == (None, None)


@pytest.mark.parametrize("raw,expected", [
    ("14500", 14500), ("14 500", 14500), ("14,500", 14500), ("14.500", 14500),
    ("14500 FCFA", 14500), ("14500 xaf", 14500), ("12.5", 12.5), ("-500", -500),
])
def test_money(raw, expected):
    assert clean_money(raw) == expected


@pytest.mark.parametrize("raw", ["free", "", None, "abc", "5kg"])
def test_money_invalid(raw):
    assert clean_money(raw) is None


def test_quantity_rejects_fractions_and_words():
    assert clean_quantity("3") == 3
    assert clean_quantity("1.5") is None
    assert clean_quantity("two") is None


def test_text_helpers():
    assert normalize_text("  a   b  ") == "a b"
    assert normalize_text("N/A") is None
    assert clean_name("  jean   MBARGA ") == "Jean Mbarga"
    assert clean_email(" Jean@Example.COM ") == "jean@example.com"
    assert clean_email("jean.example.com") is None
    assert clean_payment("OM") == "Orange Money"
    assert clean_payment("espèces") == "Cash"
    assert clean_payment("bitcoin") is None


# ---- table level --------------------------------------------------------------
def _row(**over):
    base = {
        "order_id": "ORD-000001", "customer_name": "jean mbarga", "phone": "677123456",
        "email": "j@example.com", "city": "Duala", "order_date": "04/03/2025",
        "product": "rice 25kg", "quantity": "2", "unit_price": "14 500", "total": "29 000",
        "payment_method": "OM",
    }
    base.update(over)
    return base


def _frame(*rows):
    return pd.DataFrame(list(rows), columns=list(REQUIRED_COLUMNS))


def test_clean_dataframe_basic_row():
    res = clean_dataframe(_frame(_row()))
    assert list(res.clean.columns) == OUTPUT_COLUMNS
    r = res.clean.iloc[0]
    assert (r["city"], r["phone"], r["product"]) == ("Douala", "+237 6 77 12 34 56", "Rice 25kg")
    assert r.order_date == pd.Timestamp("2025-03-04")
    assert r.total == 29000 and not r.total_mismatch
    assert r.source_line == 2


def test_total_mismatch_is_recomputed_and_flagged():
    res = clean_dataframe(_frame(_row(total="1 000")))
    assert res.clean.iloc[0].total == 29000
    assert bool(res.clean.iloc[0].total_mismatch)
    assert res.stats["total_mismatch_rows"] == 1


def test_missing_total_is_filled_not_flagged():
    res = clean_dataframe(_frame(_row(total="N/A")))
    assert res.clean.iloc[0].total == 29000
    assert not res.clean.iloc[0].total_mismatch


def test_duplicates_after_normalisation_are_removed():
    res = clean_dataframe(_frame(_row(), _row(phone="+237 677 12 34 56", customer_name="JEAN MBARGA")))
    assert len(res.clean) == 1 and res.stats["duplicates_removed"] == 1


def test_conflicting_order_id_rejected():
    res = clean_dataframe(_frame(_row(), _row(quantity="3")))
    assert len(res.clean) == 1
    assert "duplicate order_id" in res.rejected.iloc[0].reject_reason


@pytest.mark.parametrize("field,value,reason", [
    ("order_date", "N/A", "missing order_date"), ("order_date", "31/02/2025", "invalid order_date"),
    ("quantity", "0", "out of range"), ("quantity", "999", "out of range"), ("quantity", "two", "invalid quantity"),
    ("unit_price", "-5", "non-positive"), ("unit_price", "free", "invalid unit_price"),
    ("product", "", "missing product"),
])
def test_rejections(field, value, reason):
    res = clean_dataframe(_frame(_row(**{field: value})))
    assert len(res.clean) == 0 and len(res.rejected) == 1
    assert reason in res.rejected.iloc[0].reject_reason


def test_unfixable_optional_fields_do_not_reject():
    res = clean_dataframe(_frame(_row(phone="123", city="Paris", email="bad", customer_name="")))
    assert len(res.clean) == 1
    r = res.clean.iloc[0]
    assert pd.isna(r.phone) and pd.isna(r.city) and pd.isna(r.email) and pd.isna(r.customer_name)


def test_outlier_flagged_not_dropped():
    rows = [_row(order_id=f"ORD-{i:06d}", order_date=f"{i % 28 + 1:02d}/03/2025",
                 unit_price=str(14400 + (i % 5) * 50), total="") for i in range(1, 21)]
    rows.append(_row(order_id="ORD-000099", order_date="05/04/2025", unit_price="1450000", total=""))
    res = clean_dataframe(_frame(*rows))
    assert len(res.clean) == 21
    flagged = res.clean[res.clean.price_outlier]
    assert list(flagged.order_id) == ["ORD-000099"]


def test_missing_required_column_raises():
    with pytest.raises(ValueError, match="Missing required column"):
        clean_dataframe(pd.DataFrame({"order_id": ["1"]}))


def test_empty_frame():
    res = clean_dataframe(pd.DataFrame(columns=list(REQUIRED_COLUMNS)))
    assert res.stats["rows_in"] == 0 and len(res.clean) == 0 and len(res.rejected) == 0


def test_idempotent_on_its_own_output():
    from datacleaning.generate import generate
    first = clean_dataframe(generate(400, seed=3)).clean
    as_raw = first[list(REQUIRED_COLUMNS)].copy()
    as_raw["order_date"] = as_raw["order_date"].dt.strftime("%Y-%m-%d")
    as_raw = as_raw.astype(object).where(as_raw.notna(), "")
    second = clean_dataframe(as_raw.astype(str).replace({"<NA>": ""}))
    a = first.drop(columns="source_line").reset_index(drop=True)
    b = second.clean.drop(columns="source_line").reset_index(drop=True)
    # total_mismatch resets because totals are now consistent; compare the data columns
    cols = [c for c in a.columns if c not in ("total_mismatch", "price_outlier")]
    pd.testing.assert_frame_equal(a[cols], b[cols], check_dtype=False)
    assert len(second.rejected) == 0
