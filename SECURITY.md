# Security

Nivaran runs code it did not write: benchmark projects, uploaded projects and snippets
written by a language model. This page says what is protected and how.

## What runs where

| code | where it runs |
|------|---------------|
| Benchmark tests (QuixBugs, planted) | a temporary copy on the host, with a time limit; in the Docker sandbox when `NIVARAN_SANDBOX_ALL=1` |
| BugsInPy tests | the bug's own Docker image, with the sandbox restrictions |
| Agent `run_snippet` | Docker sandbox only — refused when Docker is not running |
| Uploaded projects | Docker sandbox only — refused when Docker is not running |

## The sandbox

Every container is started with `--network none`, CPU / memory / process limits,
`--cap-drop ALL`, `--security-opt no-new-privileges`, a read-only root filesystem (only the
project folder and a 256 MB `/tmp` are writable), a non-root user and `--rm`. A hard time
limit is enforced inside the container and from outside it (`docker kill`).

A project's `requirements.txt` is installed while building a per-project image; the
tests themselves never get network access.

## Uploads

Zip files over 50 MB, archives that unpack to over 200 MB, symbolic links and entries
whose path leaves the project folder are rejected before anything is written.

## Web app

- Without `NIVARAN_APP_PASSWORD` the app only serves on localhost and refuses to start on
  any other address.
- With it, every page needs the password (constant-time comparison, increasing delay after
  failed attempts). Use HTTPS (a reverse proxy) if the app is reachable from a network.
- The Compose file publishes the port on 127.0.0.1 only and does not mount the Docker
  socket by default — mounting it gives the app container control of the host's Docker.

## Secrets

The API key is read only from `NIVARAN_API_KEY`. It is never logged, written to results or
committed. Logs store prompts and replies, never request headers.

## Reporting a problem

Please open a private security advisory on the GitHub repository rather than a public issue.
