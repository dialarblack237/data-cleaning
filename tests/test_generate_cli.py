import pandas as pd
import pytest

from datacleaning.cleaning import REQUIRED_COLUMNS, clean_dataframe
from datacleaning.cli import main
from datacleaning.generate import generate


def test_generator_is_deterministic_and_schema_ok():
    a, b, c = generate(300, seed=1), generate(300, seed=1), generate(300, seed=2)
    assert list(a.columns) == list(REQUIRED_COLUMNS)
    pd.testing.assert_frame_equal(a, b)
    assert not a.equals(c)
    assert len(a) > 300  # duplicates are appended


def test_generated_data_is_actually_messy():
    df = generate(1000, seed=42)
    assert df["order_date"].str.contains("/").any() and df["order_date"].str.contains(r"\.").any()
    assert df["phone"].str.startswith("+237").any() and df["phone"].str.startswith("00237").any()
    assert {"Duala", "Yaounde"} <= set(df["city"])
    assert df["order_id"].duplicated().any()
    assert (df == "").any().any()


def test_generated_data_cleans_with_reasonable_yield():
    res = clean_dataframe(generate(1000, seed=42))
    assert 0.80 < res.stats["rows_clean"] / res.stats["rows_in"] < 0.97
    assert res.clean["city"].dropna().nunique() <= 10
    assert res.clean["phone"].dropna().str.match(r"^\+237 6 \d\d \d\d \d\d \d\d$").all()
    assert res.clean["order_id"].is_unique


def test_cli_end_to_end(tmp_path):
    raw = tmp_path / "raw.csv"
    assert main(["generate", "--rows", "200", "--seed", "5", "--out", str(raw)]) == 0
    out = tmp_path / "out"
    rep = tmp_path / "report.md"
    assert main(["clean", str(raw), "--out-dir", str(out), "--report", str(rep), "--synthetic"]) == 0
    clean = pd.read_csv(out / "clean_orders.csv")
    assert len(clean) > 100 and (out / "rejected_orders.csv").exists()
    text = rep.read_text(encoding="utf-8")
    assert "Synthetic data" in text and "## Summary" in text
    first = (out / "clean_orders.csv").read_bytes()
    assert main(["clean", str(raw), "--out-dir", str(out), "--no-report"]) == 0
    assert (out / "clean_orders.csv").read_bytes() == first  # deterministic / idempotent run


def test_cli_errors(tmp_path, capsys):
    assert main(["clean", str(tmp_path / "nope.csv")]) == 2
    bad = tmp_path / "bad.csv"
    bad.write_text("a,b\n1,2\n")
    assert main(["clean", str(bad), "--out-dir", str(tmp_path)]) == 2
    empty = tmp_path / "empty.csv"
    empty.write_text("")
    assert main(["clean", str(empty), "--out-dir", str(tmp_path)]) == 2
    assert main(["generate", "--rows", "0", "--out", str(tmp_path / "x.csv")]) == 2
    assert "error" in capsys.readouterr().err


def test_cli_via_python_dash_m(tmp_path):
    import subprocess, sys
    r = subprocess.run([sys.executable, "-m", "datacleaning", "--help"], capture_output=True, text=True)
    assert r.returncode == 0 and "generate" in r.stdout
