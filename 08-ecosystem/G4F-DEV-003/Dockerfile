# Build from the repository root:
# docker build -f 08-ecosystem/G4F-DEV-003/Dockerfile -t g4f-wm010:local .
FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONPATH=/opt/benchmark

WORKDIR /opt/benchmark

COPY 08-ecosystem/G4F-DEV-003/requirements-container.txt /tmp/requirements-container.txt
RUN python -m pip install --no-cache-dir -r /tmp/requirements-container.txt \
    && rm /tmp/requirements-container.txt

COPY 01-world-models/vs-banking-worldmodel/benchmarks/perception/financial_state_reconstruction/G4F-WM-010/evaluate.py ./evaluate.py
COPY 01-world-models/vs-banking-worldmodel/benchmarks/perception/financial_state_reconstruction/G4F-WM-010/make_synthetic.py ./make_synthetic.py
COPY 01-world-models/vs-banking-worldmodel/benchmarks/perception/financial_state_reconstruction/G4F-WM-010/scenario_eval ./scenario_eval
COPY 08-ecosystem/G4F-DEV-003/run-benchmark /usr/local/bin/run-benchmark

RUN groupadd --system --gid 10001 benchmark \
    && useradd --system --no-log-init --uid 10001 --gid benchmark --create-home \
        --home-dir /home/benchmark --shell /usr/sbin/nologin benchmark \
    && mkdir -p /output \
    && chown benchmark:benchmark /output \
    && chmod 0555 /usr/local/bin/run-benchmark

ENV INPUT_DIR=/input \
    OUTPUT_DIR=/output \
    DATA_SEED=7 \
    ENTITIES_PER_SCENARIO=25 \
    EVALUATION_SEED=0 \
    N_BOOT=500 \
    N_BINS=10

USER 10001:10001
ENTRYPOINT ["/usr/local/bin/run-benchmark"]
