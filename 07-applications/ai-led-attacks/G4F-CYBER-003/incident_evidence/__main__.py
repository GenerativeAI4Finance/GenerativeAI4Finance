"""Command line interface: python -m incident_evidence {export|validate}."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .bundle import export_bundle, validate_bundle


def main() -> None:
    parser = argparse.ArgumentParser(description="Export or validate a local incident evidence bundle.")
    commands = parser.add_subparsers(dest="command", required=True)
    export = commands.add_parser("export", help="copy artefacts and write a manifest")
    export.add_argument("--record", required=True, type=Path)
    export.add_argument("--artefact", action="append", default=[], metavar="BUNDLE_PATH=SOURCE_FILE")
    export.add_argument("--output", required=True, type=Path)
    validate = commands.add_parser("validate", help="verify manifest and artefact hashes")
    validate.add_argument("bundle", type=Path)
    args = parser.parse_args()

    if args.command == "export":
        mapping: dict[str, Path] = {}
        for value in args.artefact:
            if "=" not in value:
                parser.error("--artefact must use BUNDLE_PATH=SOURCE_FILE")
            name, source = value.split("=", 1)
            if name in mapping:
                parser.error(f"duplicate bundle artefact path: {name}")
            mapping[name] = Path(source)
        record = json.loads(args.record.read_text(encoding="utf-8"))
        print(export_bundle(record, mapping, args.output))
    else:
        print(json.dumps(validate_bundle(args.bundle), sort_keys=True))


if __name__ == "__main__":
    main()
