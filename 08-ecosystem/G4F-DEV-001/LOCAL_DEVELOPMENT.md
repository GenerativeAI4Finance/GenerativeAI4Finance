# Local development setup

This repository is a collection of independent projects rather than one installable Python package. There is no root-level `requirements.txt` or root-wide test command. Set up Python in the project folder you intend to work on, and use that project's dependency and test instructions where provided.

### Prerequisites

- Git.
- Python 3.11 or newer. Python 3.11 is the baseline used by the repository's packaged Python tool; an individual project may require a newer version or document a different one.
- A shell: Bash or zsh on Linux/macOS, or PowerShell on Windows.

No cloud account, API key, or cloud credentials are needed for the local setup or for the example test suite below. Some optional project integrations may use external services; check that project's README before enabling them.

### Clone and choose a project

Clone the repository (or use your existing checkout), then change into the folder for the task you are working on:

```sh
git clone https://github.com/GenerativeAI4Finance/GenerativeAI4Finance.git
cd GenerativeAI4Finance
cd 07-applications/gnpa/G4F-GNPA-003
```

The example project has a `requirements.txt` and pytest tests. Other projects may use different dependencies or test commands; look for `README.md`, `requirements*.txt`, `pyproject.toml`, and `pytest.ini` in that project folder. Do not install every requirements file in the repository into one environment.

### Create an environment and install dependencies

Run these commands from the chosen project folder. On Linux/macOS:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

On Windows PowerShell:

```powershell
py -3 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

If the project has no `requirements.txt`, follow its own README or packaging configuration instead of running the install command above. Keep `.venv` local; do not commit it.

### Run tests

With the example `G4F-GNPA-003` folder as the current directory and its environment activated:

```sh
python -m pytest
```

For another project, run its documented test command from the directory containing its tests/configuration. If it uses pytest and has a `tests/` directory, `python -m pytest` from that project directory is a good starting point. There is no repository-wide pytest invocation, so running pytest at the repository root is not a substitute for testing the project you changed.

### Common setup problems

- **`python` or `python3` is not found:** install Python 3.11 or newer and ensure it is on `PATH`. On Windows, use the Python launcher command `py -3` to create the environment.
- **The wrong Python is used:** after activating the environment, check `python --version` and `python -m pip --version`. Recreate `.venv` with the intended interpreter if needed.
- **PowerShell blocks activation:** run `python -m pip install -r requirements.txt` using the environment's interpreter directly (`.\.venv\Scripts\python.exe -m pip install -r requirements.txt`), then use `.\.venv\Scripts\python.exe -m pytest` for tests. This avoids changing the machine's execution policy.
- **`pytest` or a library is missing:** confirm the environment is active, then install the selected project's dependencies with `python -m pip install -r requirements.txt`. Use `python -m pytest` so pytest is found in that same environment.
- **A dependency fails to install:** check the Python version and the selected project's own setup notes first. Projects have separate dependency sets and may have different platform requirements.
- **A command asks for credentials:** stop and check whether an optional integration was enabled. The local setup and example tests above do not require cloud credentials; do not put secrets in the repository.
