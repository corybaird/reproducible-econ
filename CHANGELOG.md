# Changelog

## [Unreleased]

### Added

- **`ParityCheckStage`** (`reproducible_econ.emitters.parity`): compare an output tree against a reference tree file by file (sha256 identity, per-cell absolute/relative tolerance for CSV and parquet, missing-file detection), write `parity_report.json`, publish a `parity_results` DataFrame, and record counts in `run_manifest.json["parity"]`.

## [0.1.0] - 2026-11-24

Initial public release (beta)

- Config-driven stage runner with parquet caching and `run_manifest.json`
- LaTeX table, macro and figure emitters, declarative claim checks
- Applied projects: Nakamura and Steinsson (2018), Bauer and Swanson (2023), Gertler and Karadi (2015)
