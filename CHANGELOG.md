# Changelog

## [Unreleased]

### Added

eproducible_econ.emitters.parity`): compare an output tree against a reference tree file by file (sha256 identity, per-cell absolute/relative tolerance for CSV and parquet, missing-file detection), write `parity_report.json`, publish a `parity_results` DataFrame, and record counts in `run_manifest.json["parity"]`.
ducible_econ.pipeline.command`): run an external program as a stage; the manifest records argv, cwd, exit code, version and output tails. Stages may implement `BaseStage.skip_reason(config)`; `CommandStage` skips with `binary_missing: <name>` when the binary is not on `PATH`, so a reference run is never recorded as passed on a machine without the tool. Non-zero exit raises `RuntimeError`.

## [0.1.0] - 2026-11-24

Initial public release (beta)

- Config-driven stage runner with parquet caching and `run_manifest.json`
- LaTeX table, macro and figure emitters, declarative claim checks
- Applied projects: Nakamura and Steinsson (2018), Bauer and Swanson (2023), Gertler and Karadi (2015)
