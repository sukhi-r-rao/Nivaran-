# Sandbox image for untrusted code: agent snippets, uploaded projects, NIVARAN_SANDBOX_ALL.
# Built automatically by nivaran.sandbox.ensure_sandbox_image(), or by hand:
#   docker build -t nivaran-sandbox:3.14 -f docker/sandbox.Dockerfile docker
# Containers run with --network none, CPU/memory/pid limits, no capabilities and a
# read-only root filesystem (see nivaran/sandbox.py).
FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1

# pytest plus the test dependencies of the benchmark projects (QuixBugs, tdom, fastopenapi).
RUN pip install \
        "pytest==9.2.0" "pytest-timeout==2.4.0" \
        "MarkupSafe==3.0.4" "sybil[pytest]==10.2.0" \
        "pydantic==2.14.4" "pytest-asyncio==1.5.0" "anyio==4.16.0" "httpx==0.29.0"

# Unprivileged user; /work is the mounted project.
RUN useradd --create-home --uid 10001 runner
USER runner
WORKDIR /work
