"""Command line interface: ``python -m datacleaning``."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

from .cleaning import clean_dataframe
from .generate import generate
from .report import build_report


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="python -m datacleaning",
        description="Clean a messy retail-orders CSV (Cameroon context). Demo data is SYNTHETIC.",
    )
    sub = p.add_subparsers(dest="command", required=True)

    g = sub.add_parser("generate", help="write a seeded, SYNTHETIC messy CSV")
    g.add_argument("--rows", type=int, default=1500)
    g.add_argument("--seed", type=int, default=42)
    g.add_argument("--out", default="data/raw_orders.csv")

    c = sub.add_parser("clean", help="clean a CSV and write clean/rejected CSVs and a report")
    c.add_argument("input")
    c.add_argument("--out-dir", default="data")
    c.add_argument("--report", default="docs/cleaning_report.md")
    c.add_argument("--no-report", action="store_true")
    c.add_argument("--min-date", default="2020-01-01")
    c.add_argument("--max-date", default="2026-12-31")
    c.add_argument("--synthetic", action="store_true",
                   help="label the report as based on synthetic data")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.command == "generate":
        if args.rows < 1:
            print("error: --rows must be >= 1", file=sys.stderr)
            return 2
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        df = generate(args.rows, args.seed)
        df.to_csv(out, index=False)
        print(f"Wrote {len(df)} SYNTHETIC raw rows to {out} (seed={args.seed})")
        return 0

    path = Path(args.input)
    if not path.is_file():
        print(f"error: input file not found: {path}", file=sys.stderr)
        return 2
    try:
        raw = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
        result = clean_dataframe(raw, min_date=args.min_date, max_date=args.max_date)
    except (ValueError, pd.errors.ParserError, pd.errors.EmptyDataError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    result.clean.to_csv(out_dir / "clean_orders.csv", index=False)
    result.rejected.to_csv(out_dir / "rejected_orders.csv", index=False)
    print(f"{result.stats['rows_in']} rows in -> {result.stats['rows_clean']} clean, "
          f"{result.stats['rows_rejected']} rejected, {result.stats['duplicates_removed']} duplicates removed")
    if not args.no_report:
        report = Path(args.report)
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text(build_report(raw, result, source=path.name, synthetic=args.synthetic),
                          encoding="utf-8")
        print(f"Report: {report}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
