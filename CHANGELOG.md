# Changelog

## [Unreleased]

### Added

- **`ParityCheckStage`** (`reproducible_econ.emitters.parity`): compare an output tree against a reference tree file by file (sha256 identity, per-cell absolute/relative tolerance for CSV and parquet, missing-file detection), write `parity_report.json`, publish a `parity_results` DataFrame, and record counts in `run_manifest.json["parity"]`.
- **`CommandStage`** (`reproducible_econ.pipeline.command`): run an external program as a stage; the manifest records argv, cwd, exit code, version and output tails. Stages may implement `BaseStage.skip_reason(config)`; `CommandStage` skips with `binary_missing: <name>` when the binary is not on `PATH`, so a reference run is never recorded as passed on a machine without the tool. Non-zero exit raises `RuntimeError`.
- **Manifest provenance**: `run_manifest.json["environment"]` records the BLAS backend, numpy version and `OMP/OPENBLAS/MKL_NUM_THREADS`; an optional top-level `reference: {dir, source}` block hashes every file of a reference tree into `manifest["reference"]`; stage `artifacts:` globs hash non-DataFrame outputs into `outputs` under the stage name.

## [0.1.0] - 2026-11-24

Initial public release (beta)

- Config-driven stage runner with parquet caching and `run_manifest.json`
- LaTeX table, macro and figure emitters, declarative claim checks
- Applied projects: Nakamura and Steinsson (2018), Bauer and Swanson (2023), Gertler and Karadi (2015)
