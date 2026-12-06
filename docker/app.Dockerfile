# Nivaran web app.  Build from the repository root:
#   docker build -t nivaran-app -f docker/app.Dockerfile .
# Usually started with docker-compose.yml (app + Ollama).
FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    NIVARAN_OLLAMA_HOST=http://ollama:11434

RUN apt-get update && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY nivaran ./nivaran
COPY experiments ./experiments
COPY app ./app
COPY scripts ./scripts
COPY docker ./docker
COPY .streamlit ./.streamlit
COPY pyproject.toml README.md ./

RUN useradd --create-home --uid 10001 nivaran && mkdir -p data results \
    && chown -R nivaran /app
USER nivaran

EXPOSE 8501
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8501/_stcore/health')"
# Served on all interfaces inside the container, so the login gate requires
# NIVARAN_APP_PASSWORD (the app refuses to start without it).
CMD ["streamlit", "run", "app/streamlit_app.py", "--server.address=0.0.0.0", "--server.port=8501", "--server.headless=true"]
