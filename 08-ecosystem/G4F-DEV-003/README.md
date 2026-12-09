# G4F-DEV-003: Containerised G4F-WM-010 benchmark

This folder packages the G4F-WM-010 scenario prediction and calibration evaluator. By default, the image generates a small synthetic dataset with fixed seeds, evaluates it, and writes CSV inputs and JSON/Markdown reports. No cloud account, API key, or external model service is used. The benchmark itself uses simulated outcomes and does not establish real-world model validity.

## Build

Run from the repository root with Docker or Podman:

```sh
docker build -f 08-ecosystem/G4F-DEV-003/Dockerfile -t g4f-wm010:local .
```

For Podman, pass the Dockerfile-specific context filter explicitly:

```sh
podman build --ignorefile 08-ecosystem/G4F-DEV-003/Dockerfile.dockerignore \
  -f 08-ecosystem/G4F-DEV-003/Dockerfile -t g4f-wm010:local .
```

The image uses Python 3.12, installs the pinned runtime dependencies from `requirements-container.txt`, and runs as UID/GID 10001 by default. The context filter limits the build context to the Dockerfile's required runtime files.

## Run the synthetic example

Create an output folder and let the container write the default seeded sample and report there:

```sh
mkdir -p container-output
docker run --rm --read-only --tmpfs /tmp:rw,noexec,nosuid,size=64m \
  --network none --cap-drop=ALL \
  --user "$(id -u):$(id -g)" \
  --mount type=bind,src="$(pwd)/container-output",dst=/output \
  g4f-wm010:local
```

On Windows PowerShell with Docker Desktop, create the output folder and mount it:

```powershell
New-Item -ItemType Directory -Force container-output | Out-Null
docker run --rm --read-only --network none --cap-drop=ALL --tmpfs /tmp:rw,noexec,nosuid,size=64m --mount "type=bind,source=$((Resolve-Path container-output).Path),target=/output" g4f-wm010:local
```

The container uses `/input` for optional input CSVs and `/output` for writable results. The default run writes:

- `container-output/input/predictions.csv`
- `container-output/input/outcomes.csv`
- `container-output/reports/benchmark-report.json`
- `container-output/reports/benchmark-report.md`

The default data uses seed 7 and 25 entities per scenario; evaluation uses seed 0, 500 bootstrap resamples, and 10 bins. To reproduce a run, use the same image, mounts, and environment values. You can override these values with `DATA_SEED`, `ENTITIES_PER_SCENARIO`, `EVALUATION_SEED`, `N_BOOT`, and `N_BINS`.

## Evaluate mounted CSV inputs

Place `predictions.csv` and `outcomes.csv` together in an input folder. Mount that folder read-only and mount a separate output folder writable:

```sh
mkdir -p input-data container-output
docker run --rm --read-only --tmpfs /tmp:rw,noexec,nosuid,size=64m \
  --network none --cap-drop=ALL \
  --user "$(id -u):$(id -g)" \
  --mount type=bind,src="$(pwd)/input-data",dst=/input,readonly \
  --mount type=bind,src="$(pwd)/container-output",dst=/output \
  g4f-wm010:local
```

When both input files are present, the runner evaluates them and writes only the report files under `/output/reports/`. If either file is missing, the run stops with an error instead of silently generating synthetic input. The same input contract and command options as G4F-WM-010 apply; see that benchmark's README for CSV columns and validation rules.

For Podman on Linux, substitute `podman` for `docker` and add `--userns=keep-id` before `--user "$(id -u):$(id -g)"` so the unprivileged host user can write to the bind-mounted output folder. The image itself also declares a non-root default user. Docker Desktop on Windows can run with the image's default user.

## Smoke test

After building the image, run the portable smoke check from this folder:

```sh
python smoke-test.py g4f-wm010:local
```

It runs the container twice with a read-only root filesystem, verifies the image uses a non-root user, confirms all four expected files exist, and compares their SHA-256 hashes across runs. Set `CONTAINER_ENGINE=podman` or pass `--engine podman` to test with Podman.
