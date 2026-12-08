# G4F-DEV-002: Python CI

The GitHub Actions workflow at `.github/workflows/python-ci.yml` runs on every pull request and on pushes to `main` or `master`. It runs pytest for each tracked Python project that has tests and a dependency file, then runs Ruff and a focused mypy check for `05-tools/token-roi`, the project with repository lint and type-check configuration. Each test project has an isolated matrix job, so one failure does not hide the results of the others.

The jobs use Python 3.11 and install dependencies from the selected project's own requirements file. `.github/constraints-ci.txt` keeps CI test and check tools within supported major versions and caps OpenTelemetry below 1.46 because token-roi treats its 1.46 deprecation warning as an error. Token-roi sets the pytest-asyncio fixture loop scope explicitly to avoid a configuration warning. Runtime dependencies remain governed by each project's dependency file. The workflow requests read-only repository contents permission and does not use secrets. The token-roi tokenizer test downloads a public vocabulary file on first use, so that test needs outbound internet access but no credentials.

## Reproduce a test failure locally

From the repository root, select the failing project path. For example, for the GNPA metrics suite on Linux/macOS:

```sh
PROJECT=07-applications/gnpa/G4F-GNPA-003
python3.11 -m venv "$PROJECT/.venv"
"$PROJECT/.venv/bin/python" -m pip install --constraint .github/constraints-ci.txt -r "$PROJECT/requirements.txt"
cd "$PROJECT"
.venv/bin/python -m pytest -p no:cacheprovider
```

On Windows PowerShell, use the project environment's Python directly:

```powershell
$project = '07-applications/gnpa/G4F-GNPA-003'
py -3.11 -m venv "$project\.venv"
& ".\$project\.venv\Scripts\python.exe" -m pip install --constraint .github\constraints-ci.txt -r "$project\requirements.txt"
Push-Location $project
try { & .\.venv\Scripts\python.exe -m pytest -p no:cacheprovider } finally { Pop-Location }
```

Replace the example path with the `project` value shown in the failed matrix job. Most projects use `requirements.txt`; `05-tools/token-roi` uses `requirements-dev.txt` and needs to be tested from its own folder because that file installs the local package in editable mode. Do not combine dependency files from different projects in one environment.

## Reproduce lint and type checks locally

Run these commands from the repository root on Linux/macOS:

```sh
cd 05-tools/token-roi
python3.11 -m venv .venv
.venv/bin/python -m pip install --constraint ../../.github/constraints-ci.txt -r requirements-dev.txt
.venv/bin/python -m ruff check .
.venv/bin/python -m mypy src/tokenmeter/counting.py src/tokenmeter/pricing.py src/tokenmeter/config.py
```

On Windows PowerShell:

```powershell
Set-Location 05-tools\token-roi
py -3.11 -m venv .venv
& .\.venv\Scripts\python.exe -m pip install --constraint ..\..\.github\constraints-ci.txt -r requirements-dev.txt
& .\.venv\Scripts\python.exe -m ruff check .
& .\.venv\Scripts\python.exe -m mypy src/tokenmeter/counting.py src/tokenmeter/pricing.py src/tokenmeter/config.py
```

If a check fails, first confirm the Python version and that commands use the project's `.venv`. Review the failing job log for the exact project path and command; reproduce that command from the same project directory before changing code or dependency constraints.
