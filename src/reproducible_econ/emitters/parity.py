import hashlib
import json
import logging
from pathlib import Path

import numpy as np
import pandas as pd

from reproducible_econ.emitters import record_emitted_file
from reproducible_econ.pipeline.executor import PARITY_SUMMARY_KEY
from reproducible_econ.pipeline.stage import BaseStage

logger = logging.getLogger(__name__)

DEFAULT_INCLUDE = ["**/*.csv", "**/*.parquet"]
TABULAR_SUFFIXES = {".csv", ".parquet"}


def sha256_file(path, chunk_size=1 << 20):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


def compare_frames(ours, reference, abs_tol, rel_tol):
    """Compare two DataFrames cell by cell; return a dict of counts and the worst deviation."""
    if ours.shape != reference.shape:
        return {"cells_compared": 0, "max_abs": None, "max_rel": None, "reason": f"shape {ours.shape} vs {reference.shape}"}
    if list(ours.columns) != list(reference.columns):
        return {"cells_compared": 0, "max_abs": None, "max_rel": None, "reason": "column labels differ"}

    max_abs = 0.0
    max_rel = 0.0
    worst = None
    cells = 0
    string_mismatches = 0
    for col in ours.columns:
        a = ours[col].to_numpy()
        b = reference[col].to_numpy()
        if not (np.issubdtype(a.dtype, np.number) and np.issubdtype(b.dtype, np.number)):
            string_mismatches += int(np.sum(a.astype(str) != b.astype(str)))
            continue
        abs_diff = np.abs(a.astype(float) - b.astype(float))
        denom = np.maximum(np.abs(a.astype(float)), np.abs(b.astype(float)))
        with np.errstate(divide="ignore", invalid="ignore"):
            rel_diff = np.where(denom > 0, abs_diff / denom, 0.0)
        both_nan = np.isnan(a) & np.isnan(b)
        abs_diff = np.where(both_nan, 0.0, abs_diff)
        nan_mismatch = np.isnan(a) != np.isnan(b)
        cells += int(a.size)
        if a.size and abs_diff.max() > max_abs:
            max_abs = float(abs_diff.max())
        if a.size and np.nanmax(rel_diff) > max_rel:
            max_rel = float(np.nanmax(rel_diff))
        if a.size:
            idx = int(np.nanargmax(np.where(nan_mismatch, np.inf, abs_diff))) if nan_mismatch.any() else int(np.argmax(abs_diff))
            if worst is None or abs_diff[idx] > worst["abs_diff"]:
                worst = {"column": str(col), "row": int(idx), "ours": _scalar(a[idx]), "reference": _scalar(b[idx]), "abs_diff": float(abs_diff[idx])}
        string_mismatches += int(np.sum(nan_mismatch))
    return {"cells_compared": cells, "max_abs": max_abs if cells else None, "max_rel": max_rel if cells else None, "string_mismatches": string_mismatches, "worst_cell": worst}


def _scalar(value):
    return None if pd.isna(value) else value.item() if hasattr(value, "item") else value


def load_table(path):
    if path.suffix == ".parquet":
        return pd.read_parquet(path)
    return pd.read_csv(path)


def compare_file(ours_path, reference_path, abs_tol, rel_tol):
    ours_hash = sha256_file(ours_path)
    ref_hash = sha256_file(reference_path)
    if ours_hash == ref_hash:
        return {"status": "identical", "sha256": ours_hash}
    if ours_path.suffix not in TABULAR_SUFFIXES:
        return {"status": "failed", "reason": "bytes differ", "ours_sha256": ours_hash, "reference_sha256": ref_hash}

    ours = load_table(ours_path)
    reference = load_table(reference_path)
    result = compare_frames(ours, reference, abs_tol, rel_tol)
    result["ours_sha256"] = ours_hash
    result["reference_sha256"] = ref_hash
    if "reason" in result:
        result["status"] = "failed"
    elif result["string_mismatches"]:
        result["status"] = "failed"
        result["reason"] = f"{result['string_mismatches']} string or NaN cells differ"
    else:
        ok_abs = result["max_abs"] is not None and result["max_abs"] <= abs_tol
        ok_rel = result["max_rel"] is not None and result["max_rel"] <= rel_tol
        result["status"] = "within_tolerance" if (ok_abs or ok_rel) else "failed"
        if result["status"] == "failed":
            result["reason"] = f"max abs {result['max_abs']:.3g} > {abs_tol:.3g} and max rel {result['max_rel']:.3g} > {rel_tol:.3g}"
    return result


class ParityCheck:
    """Compare an output tree against a reference tree file by file."""

    def __init__(self, abs_tol=1e-8, rel_tol=1e-6, include=None):
        self.abs_tol = float(abs_tol)
        self.rel_tol = float(rel_tol)
        self.include = list(include or DEFAULT_INCLUDE)

    def discover(self, root):
        root = Path(root)
        found = {}
        for pattern in self.include:
            for path in sorted(root.glob(pattern)):
                if path.is_file():
                    found[path.relative_to(root).as_posix()] = path
        return found

    def verify(self, ours_dir, reference_dir):
        ours = self.discover(ours_dir)
        reference = self.discover(reference_dir)
        files = []
        for rel in sorted(set(ours) | set(reference)):
            if rel not in reference:
                files.append({"path": rel, "status": "missing", "side": "reference"})
                continue
            if rel not in ours:
                files.append({"path": rel, "status": "missing", "side": "ours"})
                continue
            files.append({"path": rel, **compare_file(ours[rel], reference[rel], self.abs_tol, self.rel_tol)})
        summary = self.summarize(files)
        return files, summary

    @staticmethod
    def summarize(files):
        counts = {"identical": 0, "within_tolerance": 0, "failed": 0, "missing": 0}
        for item in files:
            counts[item["status"]] += 1
        numeric = [f for f in files if f.get("cells_compared")]
        return {
            "total": len(files),
            **counts,
            "cells_compared": sum(f["cells_compared"] for f in numeric),
            "max_abs": max((f["max_abs"] for f in numeric), default=None),
            "max_rel": max((f["max_rel"] for f in numeric), default=None),
        }


class ParityCheckStage(BaseStage):
    """Compare outputs against a reference tree, write parity_report.json, and record manifest summary."""

    def run(self, data, config):
        parity_cfg = dict(config.get("parity") or {})
        ours_dir = Path(parity_cfg.get("ours_dir", "reports/tables"))
        reference_dir = Path(parity_cfg["reference_dir"])
        fail_on_error = bool(parity_cfg.get("fail_on_error", False))
        checker = ParityCheck(abs_tol=parity_cfg.get("abs_tol", 1e-8), rel_tol=parity_cfg.get("rel_tol", 1e-6), include=parity_cfg.get("include"))
        files, summary = checker.verify(ours_dir, reference_dir)

        for item in files:
            if item["status"] in ("failed", "missing"):
                logger.warning("Parity %s: %s (%s)", item["path"], item["status"], item.get("reason", item.get("side", "")))

        output_cfg = config.get("output") or {}
        reports_dir = Path(output_cfg.get("reports_dir", "reports"))
        out_path = Path(parity_cfg.get("report_path") or output_cfg.get("parity_path") or (reports_dir / "parity_report.json"))
        out_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"summary": summary, "ours_dir": str(ours_dir), "reference_dir": str(reference_dir), "abs_tol": checker.abs_tol, "rel_tol": checker.rel_tol, "files": files}
        out_path.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
        record_emitted_file(data, out_path)
        logger.info("Wrote parity report: %s (%d/%d identical or within tolerance)", out_path, summary["identical"] + summary["within_tolerance"], summary["total"])

        try:
            report_rel = out_path.resolve().relative_to(reports_dir.resolve()).as_posix()
        except ValueError:
            report_rel = str(out_path)
        data[PARITY_SUMMARY_KEY] = {**summary, "report_path": report_rel}
        frame = pd.json_normalize(files)
        data["parity_results"] = frame.reindex(columns=["path", "status", "side", "reason", "cells_compared", "max_abs", "max_rel"])

        if fail_on_error and (summary["failed"] or summary["missing"]):
            raise ValueError(f"Parity check failed: {summary['failed']} failed, {summary['missing']} missing")
        return data
