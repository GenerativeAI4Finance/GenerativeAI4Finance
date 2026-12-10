# G4F-DEV-004: Benchmark run manifest

This folder defines a small JSON contract for recording benchmark-run metadata. A manifest is valid and can be marked reproducible only when it identifies the dataset and its checksum, benchmark and model versions, run configuration, a full clean Git revision, seed, software environment, and checksummed output artifacts.

## Files

- `schema/run_manifest.schema.json` — JSON Schema Draft 2020-12 contract.
- `examples/sample_manifest.json` — complete synthetic example. Artifact references and hashes are illustrative and do not point to bundled data.
- `manifest_validator.py` — schema and sensitive-content validator; the CLI reports each problem and returns a nonzero exit status for invalid manifests.
- `tests/test_manifest_validator.py` — tests for valid metadata, missing fields, artifact hashes, dirty revisions, and common secret/raw-input indicators.
- `requirements.txt` — validator and test dependencies.

## Validate a manifest

From this folder, install the dependencies and validate the example:

```sh
python -m pip install -r requirements.txt
python manifest_validator.py examples/sample_manifest.json
python -m pytest -q
```

PowerShell uses the same commands. A valid manifest prints `Manifest is valid and reproducible.` Missing fields and invalid values are reported with their JSON path; invalid manifests exit with status 1. A file that cannot be read or parsed exits with status 2.

## Populate a real run manifest

Copy the sample and replace every illustrative value with run-specific metadata. Record version identifiers rather than embedding dataset rows or model inputs. Use a dataset URI plus SHA-256 digest to identify inputs without copying them into the manifest. Record package versions and the exact seed/configuration used. Use the full commit ID and set `working_tree_clean` to `true` only when the run used that exact committed tree; otherwise validation will fail, so commit the code and rerun.

List each output by a stable URI/path and its SHA-256 checksum. Do not put credentials, bearer tokens, personal details, prompts, or raw records in configuration, artifact references, or arbitrary notes. The validator rejects common secret-looking field names, common token formats, and email addresses, but this is a guardrail rather than a complete data-loss-prevention scanner. Review metadata before sharing it.

The manifest records claims about a run; it does not independently prove that the referenced dataset, code, environment, model, or artifacts were actually used. The artifact checksums help detect changes when a separate verification process hashes those files.
