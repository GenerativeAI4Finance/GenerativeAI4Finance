# G4F-DEV-005: Reproducible benchmark CLI

`g4f-bench` is a small, installable, local-first benchmark runner. Its reference benchmark validates labeled CSV data, uses a seeded stratified holdout, applies a registered model adapter, evaluates predictions, and exports a checksummed run manifest. The example is entirely synthetic and makes no model-service calls.

The CLI separates dataset loading (`datasets.py`), model adapters (`adapters.py`), benchmark definitions (`benchmarks.py`), manifest handling (`manifests.py`), and command parsing (`cli.py`). Add new adapters through the adapter registry and new scoring definitions through the benchmark registry; the command handlers continue to call those interfaces.

## Quick start

From this folder, create a virtual environment and install the CLI with its test extra:

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
```

In Windows PowerShell, activate with `.\.venv\Scripts\Activate.ps1` and use the same install command. Then run the example sequence:

```sh
python -m g4f_bench dataset validate examples/synthetic_credit_risk.csv
python -m g4f_bench run \
  --dataset examples/synthetic_credit_risk.csv \
  --dataset-version synthetic-credit-risk-1.0.0 \
  --synthetic \
  --seed 7 \
  --test-fraction 0.25 \
  --output-dir runs/example
python -m g4f_bench evaluate --predictions runs/example/predictions.csv
python -m g4f_bench manifest export --run-dir runs/example
python -m g4f_bench manifest validate runs/example/run_manifest.json
```

If the package is installed as an executable, the equivalent command prefix is `g4f-bench` rather than `python -m g4f_bench`.

## Commands and generated files

- `dataset validate PATH` checks the CSV header, numeric values, labels, score range, class counts, and optional unique `record_id` values. Data rows and record IDs are not copied into the run metadata.
- `run` selects a deterministic stratified test split with the provided seed and writes `predictions.csv` plus `run_metadata.json`. The default `linear-sigmoid` adapter applies a documented sigmoid to the numeric `feature` column. `--model precomputed-score` uses a validated `score` column instead.
- `evaluate --predictions PATH` writes `metrics.json` beside the predictions. Metrics include the thresholded confusion matrix, accuracy, precision, recall, F1, Brier score, and ROC AUC when both labels are present.
- `manifest export --run-dir DIR` hashes `predictions.csv` and `metrics.json` and writes `run_manifest.json`.
- `manifest validate PATH` checks the manifest schema and whether its Git revision and clean-tree metadata support a reproducible claim.

The dataset contract requires `label` values of 0 or 1 and at least two rows per class. A dataset must also have `feature` or `score`; both may be present. Scores must be finite and in [0, 1]. `record_id` is optional and is used only to catch duplicate input rows.

The manifest stores only a dataset SHA-256 reference and output artifact hashes, not raw input records. By default the CLI records the G4F-DEV-005 Git revision and whether its source folder is clean. Commit the CLI code before a run you intend to mark reproducible. If the source is dirty or no Git revision is available, export still succeeds with `reproducible: false`; validation then exits with code 4. `--code-revision` accepts a full Git commit ID override but does not make a dirty source tree clean.

## Configuration and adapters

The `linear-sigmoid` adapter accepts `--coefficient` and `--intercept`, for example:

```sh
python -m g4f_bench run --dataset examples/synthetic_credit_risk.csv \
  --dataset-version synthetic-credit-risk-1.0.0 --synthetic \
  --coefficient 1.4 --intercept -0.2 --seed 19 --output-dir runs/linear-14
```

The precomputed-score adapter requires a `score` column and takes no model parameters:

```sh
python -m g4f_bench run --dataset path/to/scored.csv \
  --dataset-version customer-score-v3 --model precomputed-score \
  --seed 19 --output-dir runs/scored
```

The adapter interface is in `src/g4f_bench/adapters.py`; benchmark definitions implement the interface in `src/g4f_bench/benchmarks.py`. The reference adapters are local and deterministic. They do not train a model or contact a model provider.

## Exit codes

- `0` — command succeeded. A manifest export may still report `reproducible: false` when code metadata is unavailable or dirty.
- `2` — invalid command arguments, dataset, or benchmark configuration.
- `3` — run/output I/O failure or incomplete run directory.
- `4` — manifest is invalid or is valid but cannot be claimed reproducible.

## Tests

Run the CLI tests from this folder after installing the development extra:

```sh
python -m pytest -q
```
