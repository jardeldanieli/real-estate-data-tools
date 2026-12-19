"""Command-line interface for the offline analysis utility."""

import argparse
import sys
from pathlib import Path

from .core import InputError, analyze_csv, export_analysis


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="real-estate-data-tools",
        description="Normalize and analyze locally supplied real-estate inventory data.",
    )
    parser.add_argument("input", type=Path, help="UTF-8 CSV input file")
    parser.add_argument("--out", type=Path, required=True, help="output directory")
    parser.add_argument("--number-format", choices=("br", "decimal"), default="br",
                        help="br: 1.234,56; decimal: 1234.56 (default: br)")
    parser.add_argument("--delimiter", choices=("semicolon", "comma", "tab"),
                        default="semicolon", help="input separator (default: semicolon)")
    parser.add_argument("--overwrite", action="store_true", help="allow replacing output files")
    args = parser.parse_args(argv)
    delimiters = {"semicolon": ";", "comma": ",", "tab": "\t"}
    try:
        analysis = analyze_csv(
            args.input,
            number_format=args.number_format, delimiter=delimiters[args.delimiter],
        )
        output_paths = (
            args.out / name for name in (
                "clean_inventory.csv", "analysis_issues.csv", "city_summary.csv"
            )
        )
        if any(args.input.resolve() == path.resolve() for path in output_paths):
            raise InputError("input must not be one of the output files")
        export_analysis(analysis, args.out, overwrite=args.overwrite)
    except (InputError, OSError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    print(f"Input records: {analysis.input_rows}")
    print(f"Accepted unique properties: {len(analysis.clean)}")
    print(f"Records with issues: {len(analysis.issues)}")
    print(f"Reports written to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
