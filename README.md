# Real Estate Data Tools

An open-source, offline Python toolkit for cleaning and analyzing real-estate inventory exported as CSV. It is designed for analysts, real-estate professionals and developers who need transparent calculations without connecting to a proprietary CRM or data provider.

This standalone project grew out of practical work on private real-estate inventory automation. It implements general-purpose data quality and analysis features; the original application, provider integrations, credentials, private datasets and business-specific rules are not included. It does not scrape websites, log in to external platforms, or provide or require access to third-party data.

## Features

- Validate required fields, positive prices and private floor areas.
- Normalize identifiers with Unicode, whitespace, case and accent handling.
- Detect exact duplicates; isolate conflicting price or area records instead of silently deciding which one is correct.
- Calculate property-level price per square meter and city-level statistics using decimal arithmetic.
- Export spreadsheet-compatible CSV reports, with formula-injection precautions for text fields.
- Process Brazilian-formatted numbers without assuming that ambiguous punctuation represents a decimal point.

## Quick start

Requires Python 3.10 or later. No third-party runtime dependencies or network access.

From the repository root:

```sh
python -m real_estate_data_tools examples/synthetic_inventory.csv --out out
```

Optional local installation:

```sh
python -m pip install .
real-estate-data-tools examples/synthetic_inventory.csv --out out
```

The example dataset is entirely synthetic. Its eight records produce three accepted properties and five reported issues (including one duplicate, two conflicting rows and two invalid rows).

## Input format

UTF-8 CSV with a header. The five required columns can be in any order. The optional source describes the origin of a record; unrelated columns are ignored.

| Field | Example | Meaning |
| --- | --- | --- |
| city | Demo Coast | City or municipality |
| project | Example Residence | Development or building |
| unit | 101 | Unit identifier, treated as text |
| price | R$ 800.000,00 | Positive total price in Brazilian reais |
| area_m2 | 80,00 | Positive private floor area in square meters |
| source | synthetic-a | Optional provenance label |

Use the default semicolon-separated format for Brazilian exports. If the input uses an ungrouped decimal point, select the format explicitly:

```sh
python -m real_estate_data_tools my_export.csv --number-format decimal --delimiter comma --out out
```

**Provide one harmonized snapshot at a time**, using data you are entitled to process. Keep currency and area definitions consistent. This tool does not convert currencies or verify that listings exist.

## Output

| File | Contents |
| --- | --- |
| `clean_inventory.csv` | Accepted listing rows, normalized number fields, price per m² and logical input row number |
| `analysis_issues.csv` | Validation failures, duplicate records and conflicting identities, with row references |
| `city_summary.csv` | Number of distinct valid listings, average price, average area, median price per m² and weighted price per m² |

The exports use UTF-8 with a BOM, commas as delimiters and decimal points in numerical columns. Open or import them in Excel, LibreOffice or other tabular tools. If your spreadsheet is set to a comma-decimal locale, choose comma as the field separator and a decimal-point numeric format when importing. Existing output files are preserved unless `--overwrite` is passed. Issue-related row numbers refer to logical CSV records (header = 1).

### How duplicate detection works

The normalized combination of city, project and unit forms a candidate identity. Unit identifiers are preserved as text; the program does not guess that different units refer to the same property. Accent/case variants and whitespace are normalized. If price and area are both equal across records of the same identity, the first valid record is retained. If either number differs, every record in that identity group is excluded from analysis and reported for human review.

The method is intentionally conservative and appropriate only where these three fields identify a unit reliably. It cannot distinguish phases, towers or different listings with coinciding identifiers unless they are represented in the project or unit field.

### Summary calculations

Only accepted, deduplicated records contribute to statistics:

- Average price and area: arithmetic means.
- Median price per m²: median of individual price-to-area ratios.
- Weighted price per m²: total price divided by total area.

The ratio and summary displays are rounded to two decimal places using round-half-up. No missing values are estimated. A row with a malformed, absent or non-positive required field is not included. This is an inventory data-quality utility, not a market valuation model; prices can be asking prices rather than transaction prices.

## Tests

```sh
python -m unittest discover -s tests -v
```

The included tests exercise parsing, duplicate/conflict handling, summary calculations, CLI execution, CSV exports, malformed input and spreadsheet-safe text.

## Privacy and contributions

Use files you are authorized to process. Keep actual property exports, customer details, login tokens, provider data and confidential files outside this repository; use synthetic fixtures for issues and pull requests. The optional `local_data/` and `out/` folders are ignored by Git.

Ideas, bug reports and contributions are welcome. Please explain the use case and include a reproducible synthetic example or test whenever possible.

## License

MIT. See [LICENSE](LICENSE). Code is open source; no license is granted over third-party datasets or external services.
