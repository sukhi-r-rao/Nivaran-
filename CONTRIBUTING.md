# Contributing

## Set up

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pip install -e ".[app,dev]" --no-deps
pip install pre-commit; pre-commit install; pre-commit install --hook-type pre-push
```

Ollama with the pinned models is only needed for real repairs and the `slow` tests; Docker
Desktop is needed for the sandbox tests, agent configurations and uploads.

## Before you open a pull request

```powershell
ruff check .
pytest --cov                 # fast suite, must stay at 80 % coverage or more
pytest -m slow               # if you touched embeddings, the sandbox or uploads
```

CI runs ruff and the fast suite on Ubuntu and Windows with Python 3.12 and 3.14, and the
Docker sandbox tests on Ubuntu.

## Rules of the project

- **No agent frameworks.** The agent loop, tools and validation are plain Python + pydantic.
- **Untrusted code only runs in the sandbox.** Uploaded projects and model-written snippets
  go through `nivaran/sandbox.py`; never add a code path that runs them on the host.
- **Secrets.** The API key is read only from `NIVARAN_API_KEY` and is never logged, written to
  results or committed.
- **Pinned models.** Do not change `LOCAL_MODEL`, `API_MODEL` or the embedding model without
  the project owner's approval — the experiments compare against them.
- **Datasets.** Never modify the original dataset files or commit to the benchmark repos.
  New planted bugs go in `data/planted/bugs.yaml` and must pass `python
  scripts/verify_planted.py`; describe the symptom, never the buggy function.
- **Decisions.** Anything the specification does not fix goes in `docs/DECISIONS.md` as
  `date — decision — reason`.

## Adding things

The README explains how to add a configuration, a planted bug or a dataset. New code needs
tests; new web-app pages need an AppTest in `tests/test_app_pages.py`.
