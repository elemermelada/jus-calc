"""CLI entry point: python -m jus_calculator <input.json> [--data-dir DIR] [-o output.json]"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .engine import run

DEFAULT_DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "countries"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Compute candidate nationality statuses for a child at birth.")
    parser.add_argument("input", type=Path, help="Path to an input JSON file (see schema/input.schema.json)")
    parser.add_argument("-o", "--output", type=Path, default=None, help="Write output JSON here instead of stdout")
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR, help="Directory of country rule JSON files")
    parser.add_argument("--pretty", action="store_true", default=True, help="Pretty-print JSON (default on)")
    args = parser.parse_args(argv)

    with args.input.open("r", encoding="utf-8") as f:
        input_doc = json.load(f)

    output_doc = run(input_doc, args.data_dir)
    text = json.dumps(output_doc, indent=2, ensure_ascii=False)

    if args.output:
        args.output.write_text(text, encoding="utf-8")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
