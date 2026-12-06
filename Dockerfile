# Base image for sandboxed test runs (BugsInPy bugs and uploaded projects).
# Build:  docker build -t nivaran-base:3.8 --build-arg PYTHON_VERSION=3.8 .
# scripts/setup_bugsinpy.py builds one image per project on top of this, adding the
# project's own requirements. Containers always run with --network none.
ARG PYTHON_VERSION=3.11
FROM python:${PYTHON_VERSION}-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

RUN apt-get update && apt-get install -y --no-install-recommends git build-essential \
    && rm -rf /var/lib/apt/lists/*

# pytest + pytest-timeout versions that still support old Pythons are chosen by pip.
RUN pip install "pytest>=6" "pytest-timeout>=1.4"

WORKDIR /work
