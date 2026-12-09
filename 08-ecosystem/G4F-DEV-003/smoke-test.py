"""Build-independent smoke test for a locally built G4F-WM-010 image."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path


def run(engine: str, image: str, output: Path, inputs: Path | None = None) -> None:
    output.mkdir(parents=True, exist_ok=True)
    command = [
        engine,
        "run",
        "--rm",
        "--read-only",
        "--network",
        "none",
        "--cap-drop=ALL",
        "--tmpfs",
        "/tmp:rw,noexec,nosuid,size=64m",
    ]
    if hasattr(os, "getuid"):
        if engine == "podman":
            command.append("--userns=keep-id")
        command.extend(["--user", f"{os.getuid()}:{os.getgid()}"])
    if inputs is not None:
        command.extend(["--mount", f"type=bind,src={inputs.resolve()},dst=/input,readonly"])
    command.extend(["--mount", f"type=bind,src={output.resolve()},dst=/output", image])
    subprocess.run(command, check=True)


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", nargs="?", default="g4f-wm010:local")
    parser.add_argument(
        "--engine",
        default=os.environ.get("CONTAINER_ENGINE")
        or ("docker" if shutil.which("docker") else "podman"),
        choices=("docker", "podman"),
    )
    args = parser.parse_args()
    if not shutil.which(args.engine):
        raise SystemExit(f"Container engine not found: {args.engine}")

    with tempfile.TemporaryDirectory(prefix="g4f-wm010-smoke-") as temp:
        root = Path(temp)
        first, second, mounted = root / "first", root / "second", root / "mounted-input"
        for output in (first, second):
            run(args.engine, args.image, output)

        relative_outputs = (
            Path("input/predictions.csv"),
            Path("input/outcomes.csv"),
            Path("reports/benchmark-report.json"),
            Path("reports/benchmark-report.md"),
        )
        for relative in relative_outputs:
            left, right = first / relative, second / relative
            if not left.is_file() or left.stat().st_size == 0:
                raise SystemExit(f"Expected non-empty output was not created: {left}")
            if digest(left) != digest(right):
                raise SystemExit(f"Output was not byte-for-byte reproducible: {relative}")

        report = json.loads((first / "reports/benchmark-report.json").read_text(encoding="utf-8"))
        if not report:
            raise SystemExit("Benchmark report JSON is empty")

        run(args.engine, args.image, mounted, first / "input")
        mounted_report = mounted / "reports/benchmark-report.json"
        if not mounted_report.is_file() or digest(mounted_report) != digest(
            first / "reports/benchmark-report.json"
        ):
            raise SystemExit("Mounted-input evaluation did not reproduce the default report")
        if (mounted / "input").exists():
            raise SystemExit("Mounted-input evaluation unexpectedly generated synthetic inputs")

        uid = subprocess.check_output(
            [
                args.engine,
                "run",
                "--rm",
                "--network",
                "none",
                "--cap-drop=ALL",
                "--entrypoint",
                "id",
                args.image,
                "-u",
            ],
            text=True,
        ).strip()
        if uid == "0":
            raise SystemExit("Image runs as root")

    print(f"Smoke test passed: {args.image} is non-root and supports reproducible synthetic and mounted-input runs.")


if __name__ == "__main__":
    main()
