"""Command-line interface for reproducible local benchmark runs."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import platform
import subprocess
import sys
import tempfile
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

from . import __version__
from .adapters import build_adapter
from .benchmarks import BENCHMARKS, get_benchmark
from .datasets import DatasetError, load_dataset, load_predictions
from .manifests import build_manifest, validate_local_artifacts, validate_manifest

PACKAGE_ROOT = Path(__file__).resolve().parents[2]


def nonnegative_int(text: str) -> int:
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError("must be an integer") from None
    if value < 0:
        raise argparse.ArgumentTypeError("must be zero or greater")
    return value


def finite_float(text: str) -> float:
    try:
        value = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError("must be a number") from None
    if not math.isfinite(value):
        raise argparse.ArgumentTypeError("must be finite")
    return value


def fraction(text: str) -> float:
    value = finite_float(text)
    if not 0 < value < 1:
        raise argparse.ArgumentTypeError("must be greater than 0 and less than 1")
    return value


def probability(text: str) -> float:
    value = finite_float(text)
    if not 0 <= value <= 1:
        raise argparse.ArgumentTypeError("must be between 0 and 1")
    return value


def full_commit_id(text: str) -> str:
    if len(text) not in {40, 64} or any(char not in "0123456789abcdef" for char in text):
        raise argparse.ArgumentTypeError("must be a full lowercase Git commit ID (40 or 64 hex characters)")
    return text


def git_source_state(override: str | None) -> tuple[str | None, bool]:
    """Read the CLI package's commit and working-tree status without recording paths."""
    candidates = (PACKAGE_ROOT, Path.cwd()) if override else (PACKAGE_ROOT,)
    for candidate in candidates:
        try:
            root = subprocess.run(
                ["git", "-C", str(candidate), "rev-parse", "--show-toplevel"],
                capture_output=True,
                text=True,
                check=False,
            )
        except OSError:
            return override, False
        if root.returncode != 0:
            continue
        repo_root = Path(root.stdout.strip()).resolve()
        package_path = PACKAGE_ROOT.resolve()
        try:
            relative_package = package_path.relative_to(repo_root).as_posix()
        except ValueError:
            relative_package = "."
        status = subprocess.run(
            ["git", "-C", str(repo_root), "status", "--porcelain", "--untracked-files=all", "--", relative_package],
            capture_output=True,
            text=True,
            check=False,
        )
        head = subprocess.run(
            ["git", "-C", str(repo_root), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            check=False,
        )
        revision = override or (head.stdout.strip() if head.returncode == 0 else None)
        return revision, status.returncode == 0 and not status.stdout.strip()
    return override, False


def environment_record() -> dict[str, Any]:
    try:
        jsonschema_version = version("jsonschema")
    except PackageNotFoundError:
        jsonschema_version = "unknown"
    return {
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "dependencies": {"g4f-bench": __version__, "jsonschema": jsonschema_version},
    }


def _write_json(path: Path, value: Any, *, force: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and not force:
        raise FileExistsError(f"refusing to overwrite existing file: {path} (pass --force to replace it)")
    payload = json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    temp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="\n", dir=path.parent, delete=False
        ) as stream:
            stream.write(payload)
            temp_path = Path(stream.name)
        if path.exists() and not force:
            raise FileExistsError(f"refusing to overwrite existing file: {path} (pass --force to replace it)")
        os.replace(temp_path, path)
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)


def _write_predictions(path: Path, rows: list[tuple[int, int, float]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["row_number", "label", "score"])
        for row_number, label, score in rows:
            writer.writerow([row_number, label, format(score, ".17g")])


def _run(args: argparse.Namespace) -> int:
    dataset = load_dataset(args.dataset)
    benchmark = get_benchmark(args.benchmark)
    adapter = build_adapter(
        args.model,
        coefficient=args.coefficient,
        intercept=args.intercept,
    )
    required_column = "feature" if args.model == "linear-sigmoid" else "score"
    if required_column not in dataset.columns:
        raise DatasetError(f"model adapter {args.model!r} requires dataset column {required_column!r}")

    labels = [int(row["label"]) for row in dataset.rows]
    held_out = benchmark.split(labels, seed=args.seed, test_fraction=args.test_fraction)
    held_out_rows = [dataset.rows[index] for index in held_out]
    scores = adapter.predict(held_out_rows)
    if any(not math.isfinite(score) or not 0 <= score <= 1 for score in scores):
        raise ValueError(f"model adapter {adapter.identifier!r} returned a score outside [0, 1]")

    revision, clean = git_source_state(args.code_revision)
    configuration = {
        "benchmark": benchmark.identifier,
        "adapter": adapter.configuration(),
        "test_fraction": args.test_fraction,
        "split_strategy": "stratified-shuffle-v1",
    }
    dataset_reference = {
        "uri": f"dataset://sha256/{dataset.sha256}",
        "sha256": dataset.sha256,
        "synthetic": args.synthetic,
    }
    identity = {
        "dataset_reference": dataset_reference,
        "dataset_version": args.dataset_version,
        "benchmark_version": benchmark.version,
        "model_identifier": adapter.identifier,
        "configuration": configuration,
        "code_revision": revision,
        "working_tree_clean": clean,
        "seed": args.seed,
    }
    run_id = hashlib.sha256(
        json.dumps(identity, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()[:20]
    metadata = {
        "run_id": run_id,
        "dataset_version": args.dataset_version,
        "dataset_reference": dataset_reference,
        "benchmark_version": benchmark.version,
        "model_identifier": adapter.identifier,
        "configuration": configuration,
        "code_revision": revision,
        "working_tree_clean": clean,
        "seed": args.seed,
        "environment": environment_record(),
    }

    output_dir = args.output_dir
    output_dir.parent.mkdir(parents=True, exist_ok=True)
    if output_dir.exists():
        raise FileExistsError(f"run output directory already exists: {output_dir}")
    stage = Path(tempfile.mkdtemp(prefix=f".{output_dir.name}.tmp-", dir=output_dir.parent))
    try:
        prediction_rows = [
            (index + 1, labels[index], score)
            for index, score in zip(held_out, scores)
        ]
        _write_predictions(stage / "predictions.csv", prediction_rows)
        _write_json(stage / "run_metadata.json", metadata)
        stage.rename(output_dir)
    finally:
        if stage.exists():
            import shutil

            shutil.rmtree(stage)

    print(f"Run {run_id} wrote {len(prediction_rows)} held-out predictions to {output_dir}")
    if not clean or not revision:
        print("Run metadata records a dirty or unavailable source revision; its manifest will not be reproducible.")
    return 0


def _evaluate(args: argparse.Namespace) -> int:
    labels, scores = load_predictions(args.predictions)
    run_metadata_path = args.predictions.parent / "run_metadata.json"
    run_metadata: dict[str, Any] = {}
    if run_metadata_path.is_file():
        run_metadata = json.loads(run_metadata_path.read_text(encoding="utf-8"))
    benchmark_name = run_metadata.get("configuration", {}).get("benchmark", "binary-classification")
    benchmark = get_benchmark(benchmark_name)
    metrics = benchmark.evaluate(labels, scores, threshold=args.threshold)
    if run_metadata:
        metrics["run_id"] = run_metadata.get("run_id")
        metrics["benchmark_version"] = run_metadata.get("benchmark_version")
        metrics["model_identifier"] = run_metadata.get("model_identifier")
    metrics_path = args.output or args.predictions.parent / "metrics.json"
    _write_json(metrics_path, metrics, force=args.force)
    print(f"Evaluation wrote {metrics_path}")
    return 0


def _manifest_export(args: argparse.Namespace) -> int:
    run_dir = args.run_dir
    metadata_path = run_dir / "run_metadata.json"
    if not metadata_path.is_file():
        raise FileNotFoundError(f"run metadata not found: {metadata_path}; run the benchmark first")
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    manifest = build_manifest(metadata, run_dir)
    issues, reproducible = validate_manifest(manifest)
    if issues:
        print("Cannot export an invalid manifest:", file=sys.stderr)
        for issue in issues:
            print(f"- {issue}", file=sys.stderr)
        return 4
    output = args.output or Path("run_manifest.json")
    if not output.is_absolute():
        output = run_dir / output
    if output.parent.resolve() != run_dir.resolve():
        print("Manifest output must be saved inside --run-dir so artifact references remain relative.", file=sys.stderr)
        return 4
    _write_json(output, manifest, force=args.force)
    print(f"Manifest exported to {output}")
    if reproducible:
        print("Reproducible: yes")
    else:
        print("Reproducible: no (source revision is dirty or unavailable)")
    return 0


def _manifest_validate(args: argparse.Namespace) -> int:
    try:
        manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"Cannot read manifest: {exc}", file=sys.stderr)
        return 4
    issues, reproducible = validate_manifest(manifest)
    if isinstance(manifest, dict) and not issues:
        issues.extend(validate_local_artifacts(manifest, args.manifest.resolve().parent))
        issues = sorted(set(issues))
    if issues:
        print("Manifest is invalid:", file=sys.stderr)
        for issue in issues:
            print(f"- {issue}", file=sys.stderr)
        return 4
    if not reproducible:
        print("Manifest is valid but not reproducible:")
        for reason in (
            "a full Git commit ID is not available" if not manifest.get("code_revision") else None,
            "the benchmark source tree was dirty" if manifest.get("working_tree_clean") is not True else None,
        ):
            if reason:
                print(f"- {reason}")
        return 4
    print("Manifest is valid and reproducible.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="g4f-bench",
        description="Validate data, run a local benchmark, evaluate outputs, and export a run manifest.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    dataset_parser = subparsers.add_parser("dataset", help="dataset operations")
    dataset_subparsers = dataset_parser.add_subparsers(dest="dataset_command", required=True)
    validate_parser = dataset_subparsers.add_parser("validate", help="validate a benchmark CSV")
    validate_parser.add_argument("path", type=Path)

    run_parser = subparsers.add_parser("run", help="run the reference binary-classification benchmark")
    run_parser.add_argument("--dataset", required=True, type=Path)
    run_parser.add_argument("--dataset-version", required=True)
    run_parser.add_argument("--output-dir", required=True, type=Path)
    run_parser.add_argument("--benchmark", choices=tuple(BENCHMARKS), default="binary-classification")
    run_parser.add_argument("--model", choices=("linear-sigmoid", "precomputed-score"), default="linear-sigmoid")
    run_parser.add_argument("--coefficient", type=finite_float)
    run_parser.add_argument("--intercept", type=finite_float)
    run_parser.add_argument("--seed", type=nonnegative_int, default=7)
    run_parser.add_argument("--test-fraction", type=fraction, default=0.25)
    run_parser.add_argument("--code-revision", type=full_commit_id, help="optional full Git commit ID override")
    run_parser.add_argument("--synthetic", action="store_true", help="mark the dataset as synthetic in the manifest")

    evaluate_parser = subparsers.add_parser("evaluate", help="evaluate a label/score CSV")
    evaluate_parser.add_argument("--predictions", required=True, type=Path)
    evaluate_parser.add_argument("--output", type=Path, help="metrics JSON path (default: next to predictions)")
    evaluate_parser.add_argument("--threshold", type=probability, default=0.5)
    evaluate_parser.add_argument("--force", action="store_true", help="replace an existing metrics file")

    manifest_parser = subparsers.add_parser("manifest", help="run manifest operations")
    manifest_subparsers = manifest_parser.add_subparsers(dest="manifest_command", required=True)
    export_parser = manifest_subparsers.add_parser("export", help="hash outputs and export the run manifest")
    export_parser.add_argument("--run-dir", required=True, type=Path)
    export_parser.add_argument("--output", type=Path, help="manifest path (default: run-dir/run_manifest.json)")
    export_parser.add_argument("--force", action="store_true", help="replace an existing manifest")
    manifest_validate_parser = manifest_subparsers.add_parser("validate", help="validate a manifest JSON file")
    manifest_validate_parser.add_argument("manifest", type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "dataset" and args.dataset_command == "validate":
            dataset = load_dataset(args.path)
            print(
                f"Dataset is valid: {len(dataset.rows)} rows, labels 0/1 present, "
                f"sha256={dataset.sha256}"
            )
            return 0
        if args.command == "run":
            return _run(args)
        if args.command == "evaluate":
            return _evaluate(args)
        if args.command == "manifest" and args.manifest_command == "export":
            return _manifest_export(args)
        if args.command == "manifest" and args.manifest_command == "validate":
            return _manifest_validate(args)
    except DatasetError as exc:
        print(f"Invalid input: {exc}", file=sys.stderr)
        return 2
    except (OSError, json.JSONDecodeError, subprocess.SubprocessError) as exc:
        print(f"Run failed: {exc}", file=sys.stderr)
        return 3
    except (ValueError, KeyError) as exc:
        print(f"Invalid configuration: {exc}", file=sys.stderr)
        return 2
    parser.error("unsupported command")
    return 2


def entrypoint() -> None:
    raise SystemExit(main())
