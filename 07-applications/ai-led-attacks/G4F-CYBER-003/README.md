# G4F-CYBER-003: Incident evidence bundle

## Purpose and relationship to earlier tasks

This package stores a reproducible record of one controlled incident-scenario run: scenario and run identifiers, configuration, start/end times, events, detections, response actions, limitations, and hashes for copied artefacts. It is designed to consume outputs from the local toy scenarios in [G4F-CYBER-002](../G4F-CYBER-002/README.md). It does not alter or execute scenarios and does not connect to external systems.

## Bundle layout

An exported bundle is a directory containing `manifest.json` and the requested artefacts at their declared relative paths. The manifest follows `schema/incident-evidence-bundle.schema.json`. Each artefact has a SHA-256 digest and byte length. Paths must remain inside the bundle; duplicate, missing, tampered, or out-of-bundle files fail validation.

The record input format is illustrated by `examples/run_record.json`. `examples/artefacts/toy-run.jsonl` is fictional sample log content. The example manifest records illustrative timestamps and hashes for that sample; run the exporter to regenerate the bundle.

## Export and validate

From this directory, install dependencies and run the tests:

```powershell
python -m pip install -r requirements.txt
python -m pytest -q
```

Export a bundle using the sample run record and artefact:

```powershell
python -m incident_evidence export --record examples/run_record.json --artefact logs/toy-run.jsonl=examples/artefacts/toy-run.jsonl --output .\out\demo-run-001
python -m incident_evidence validate .\out\demo-run-001
```

The output directory must not already exist. Add `--artefact` once per file, using a safe relative destination inside the bundle.

## Data minimization

Only the documented run fields are copied into the manifest; arbitrary fields in the input record are not forwarded. The exporter rejects field names that look like credentials, common email addresses, and bearer-token strings in metadata or UTF-8 artefacts. This is a conservative guardrail, not a complete secrets scanner or personal-data detector. Review all source logs, remove secrets and unnecessary personal data before export, and avoid bundling raw production logs. Binary artefacts cannot be scanned for sensitive content by this implementation.

## Limitations

Hashes help detect accidental or later byte changes to bundled artefacts. They do not establish who produced an artefact, when its source was created, whether the record is complete, or whether its contents are true. The manifest itself is not signed, and hashes are not an independent timestamp or chain of custody. A local validation pass confirms schema shape and file integrity only; it does not prove that detections or responses were correct. Preserve original records under the applicable retention and incident-response policy, and document any transformations performed before export.
