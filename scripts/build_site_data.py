"""Build the landing page's data file from results/ (one JSON the page imports).

    python scripts/build_site_data.py              # writes web/src/data/site.json
    python scripts/build_site_data.py --offline    # no GitHub star count

Every number on the landing page comes from this file. A value that results/ does not
have yet is written as null (or a status such as "running" / "not-run"), and the page
shows it as pending; nothing is ever filled in by hand.

Text taken from logs (test output, model replies, diffs) is cleaned before it is written:
ANSI colour codes and absolute paths of this machine are removed and long text is cut.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import tomllib

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from experiments import metrics  # noqa: E402  (after the path set-up above)

REPO = "sukhi-r-rao/Nivaran-"
# TODO: the paper is not published yet. Set its URL (and title) here; until then the page
# links "Read the paper" to the README's notes for the paper and marks the link as pending.
PAPER_URL: str | None = None
PAPER_TITLE: str | None = None
# TODO: the address the landing page is published at, e.g. "https://nivaran.example/". Until it is
# set the page has no canonical link or og:url and the build writes no sitemap.
SITE_URL: str | None = None
DATASETS = {"quixbugs": "QuixBugs", "planted": "Planted", "bugsinpy": "BugsInPy"}
# The seven setups of the page, in order, and the local config suffix each one is read from.
SETUPS = [("B0", "b0"), ("B1", "b1"), ("B2", "b2"), ("B3", "b3"), ("B4", "b4-3"),
          ("B5", "b5"), ("B5+", "b5plus")]
# Key comparisons for the McNemar footnotes: (better-equipped setup, the one before it).
PAIRS = [("B1", "B0"), ("B2", "B1"), ("B3", "B2"), ("B4", "B3"), ("B5", "B4"), ("B5+", "B5")]
MIN_BUGS = 10  # rates are shown only for setups run on at least this many bugs (DECISIONS)
TEXT_MAX = 1600

# ---------------------------------------------------------------- cleaning log text

_ANSI = re.compile(r"(?:\x1b|#x1B)\[[0-9;]*[A-Za-z]")
_WIN_PATH = re.compile(r"[A-Za-z]:\\(?:[^\\\s'\"]+\\)*([^\\\s'\"]*)")
_POSIX_HOME = re.compile(r"/(?:home|Users|c/Users)/[^\s'\"]+/((?:[^/\s'\"]+/)*[^/\s'\"]*)")
_NOISE = ("PytestDeprecationWarning", "warnings.warn(", "The event loop scope",
          "asyncio_default_fixture_loop_scope")


def clean(text: str | None, limit: int = TEXT_MAX) -> str:
    """Log text made safe to publish: no colour codes, no local paths, no pytest noise."""
    if not text:
        return ""
    t = _ANSI.sub("", str(text))
    t = _WIN_PATH.sub(lambda m: "…/" + m.group(1), t)
    t = _POSIX_HOME.sub(lambda m: "…/" + m.group(1), t)
    lines = [ln.rstrip() for ln in t.splitlines()]
    out, skip = [], False
    for ln in lines:
        if any(n in ln for n in _NOISE):
            skip = True
            continue
        if skip and not ln.strip():
            skip = False
            continue
        if skip and ln.startswith(" "):
            continue
        skip = False
        out.append(ln)
    t = "\n".join(out).strip("\n")
    return t if len(t) <= limit else t[: limit - 1].rstrip() + "…"


def diffstat(diff: str | None) -> dict:
    """Lines added and removed in a unified diff."""
    add = rem = 0
    for ln in (diff or "").splitlines():
        if ln.startswith("+") and not ln.startswith("+++"):
            add += 1
        elif ln.startswith("-") and not ln.startswith("---"):
            rem += 1
    return {"add": add, "del": rem}


def patched_files(diff: str | None) -> list[str]:
    return [ln[6:].strip() for ln in (diff or "").splitlines() if ln.startswith("+++ b/")]


# ---------------------------------------------------------------- statistics

def mcnemar_exact(b: int, c: int) -> float:
    """Two-sided exact McNemar p-value (binomial test on the discordant pairs)."""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n
    return round(min(1.0, 2 * tail), 6)


def _rate(num: int, den: int) -> float | None:
    return round(num / den, 4) if den else None


# ---------------------------------------------------------------- reading results

def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    out = []
    for ln in path.read_text(encoding="utf-8").splitlines():
        if ln.strip():
            try:
                out.append(json.loads(ln))
            except json.JSONDecodeError:  # a line cut short by a crash
                continue
    return out


def load_labels(results: Path) -> dict:
    """Manual review labels {(bug_id, final_diff): label}; empty until the review is done."""
    path = results / "reviews" / "labels.json"
    if not path.exists():
        return {}
    raw = json.loads(path.read_text(encoding="utf-8"))
    return {tuple(k.split("\0", 1)): v for k, v in raw.items()}


def dataset_counts(data_dir: Path) -> dict[str, int | None]:
    out = {}
    for ds in DATASETS:
        p = data_dir / f"{ds}_verified.txt"
        out[ds] = (sum(1 for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip())
                   if p.exists() else None)
    return out


def setup_metrics(records: list[dict], total: int | None, labels: dict,
                  has_config: bool) -> dict:
    """One bar of the results chart: status plus the rates when there are enough bugs."""
    if not has_config:
        return {"status": "not-applicable"}
    if not records:
        return {"status": "not-run", "n": 0, "total": total}
    m = metrics.config_metrics(records, labels)
    done = {r["bug_id"] for r in records}
    status = "done" if total is not None and len(done) >= total else "running"
    out = {"status": status, "n": len(done), "total": total,
           "setup_errors": m["setup_errors"], "plausible": m["plausible"],
           "plausible_rate": None, "correct": None, "correct_rate": None,
           "unreviewed": m["unreviewed"], "recall1": m["recall@1"], "recall5": m["recall@5"],
           "seconds_median": m["seconds_median"]}
    if status == "done" and m["N"] >= MIN_BUGS:
        out["plausible_rate"] = m["plausible_rate"]
        if m["unreviewed"] == 0:  # correct only once every plausible patch was read
            out["correct"], out["correct_rate"] = m["correct"], m["correct_rate"]
    return out


def mcnemar_rows(logs: dict[str, list[dict]], ds: str, table: dict, labels: dict) -> list:
    rows = []
    suffix = dict(SETUPS)
    for a, b in PAIRS:
        if table[a].get("status") != "done" or table[b].get("status") != "done":
            continue
        ra, rb = logs[f"{ds}_{suffix[a]}_local"], logs[f"{ds}_{suffix[b]}_local"]
        correct_ready = table[a].get("correct") is not None and table[b].get("correct") is not None
        outcome = "correct" if correct_ready else "plausible"
        judge = (lambda r: metrics.is_correct(r, labels)) if correct_ready \
            else metrics.is_plausible
        pa = {r["bug_id"]: judge(r) for r in ra if not metrics.is_setup_error(r)}
        pb = {r["bug_id"]: judge(r) for r in rb if not metrics.is_setup_error(r)}
        common = sorted(set(pa) & set(pb))
        bb = sum(pa[x] and not pb[x] for x in common)
        cc = sum(pb[x] and not pa[x] for x in common)
        rows.append({"a": a, "b": b, "outcome": outcome, "n": len(common),
                     "a_only": bb, "b_only": cc, "p": mcnemar_exact(bb, cc)})
    return rows


# ---------------------------------------------------------------- replay runs

def _test_summary(t: dict | None) -> dict | None:
    if not t:
        return None
    return {"status": t.get("status"), "passed": t.get("passed", 0),
            "failed": t.get("failed", 0) + t.get("errors", 0)}


def _setup_of(rec: dict, settings: dict | None = None) -> str:
    name = rec.get("config_name") or ""
    for sid, suf in SETUPS:
        if name.endswith(f"_{suf}_local") or name.endswith(f"_{suf}_api"):
            return sid
    if settings:  # a run from the web app
        return "Agent" if str(settings.get("mode", "")).lower().startswith("agent") else "Pipeline"
    return name or "?"


def replay_steps(rec: dict) -> list[dict]:
    """The run as replay steps: reproduce, rank, tool calls, attempts, review, verdict."""
    steps: list[dict] = []
    fail = rec.get("failure") or {}
    steps.append({"kind": "reproduce", "summary": _test_summary(fail),
                  "output": clean(fail.get("first_failure"), 1200)})
    ret = rec.get("retrieval") or {}
    method = ret.get("method")
    if method in ("hybrid", "plain_rag"):
        sus = []
        for sc in (ret.get("chunks") or [])[:5]:
            ch = sc.get("chunk") or {}
            sus.append({"name": ch.get("qualname"), "file": ch.get("file"),
                        "lines": [ch.get("start_line"), ch.get("end_line")],
                        "score": round(float(sc.get("score") or 0), 4),
                        "sources": sc.get("sources") or [],
                        "culprit": metrics._chunk_hit(ch, rec) if rec.get("buggy_function")
                        else None})
        steps.append({"kind": "rank", "method": method, "suspects": sus})
    elif method:
        steps.append({"kind": "context", "method": method,
                      "files": sorted({(sc.get("chunk") or {}).get("file")
                                       for sc in ret.get("chunks") or []} - {None})})
    else:
        steps.append({"kind": "context", "method": "none", "files": []})
    for s in rec.get("agent_steps") or []:
        args = s.get("args") or {}
        steps.append({"kind": "tool", "tool": s.get("tool"), "valid": bool(s.get("valid")),
                      "args": clean(json.dumps(args, ensure_ascii=False), 200),
                      "thought": clean(s.get("thought"), 400),
                      "observation": clean(s.get("observation"), 900)})
    for a in rec.get("attempts") or []:
        test = a.get("test") or {}
        steps.append({"kind": "attempt", "index": a.get("index", 0),
                      "target": a.get("target"),
                      "ok": test.get("status") == "pass",
                      "summary": _test_summary(test),
                      "output": clean(test.get("first_failure"), 900),
                      "parse_error": clean(a.get("parse_error"), 300) or None,
                      "reply": clean(((a.get("response") or {}).get("text")), 900),
                      "diff": clean(a.get("diff"), 2400)})
    rv = rec.get("reviewer")
    if rv:
        steps.append({"kind": "review", "verdict": rv.get("verdict"),
                      "reason": clean(rv.get("reason") or rv.get("explanation"), 400)})
    kept = rec.get("status") == "pass"
    steps.append({"kind": "verdict", "kept": kept, "diff": clean(rec.get("final_diff"), 2400)
                  if kept else "", "reason": clean(rec.get("error"), 200) or None})
    return steps


def make_run(rec: dict, source: str, settings: dict | None = None) -> dict:
    bug = rec["bug_id"]
    ds = bug.split("/", 1)[0]
    func = rec.get("buggy_function") or metrics.target_function(rec) or bug.split("/")[-1]
    final = rec.get("final_diff") or ""
    attempts = rec.get("attempts") or []
    return {"id": f"{(rec.get('config_name') or 'app').replace('_', '-')}--{bug.replace('/', '-')}",
            "bug": bug, "dataset": ds, "function": f"{func.split('.')[-1]}()",
            "setup": _setup_of(rec, settings), "source": source,
            "status": "kept" if rec.get("status") == "pass" else "none",
            "attempts": len(attempts), "tool_calls": len(rec.get("agent_steps") or []),
            "seconds": round(float(rec.get("seconds") or 0)),
            "files": patched_files(final), "diffstat": diffstat(final),
            "model": rec.get("model") or None, "version": rec.get("nivaran_version"),
            "commit": (rec.get("git_commit") or "")[:7] or None,
            "date": (rec.get("timestamp") or "")[:10] or None,
            "steps": replay_steps(rec)}


def app_runs(results: Path) -> list[tuple[dict, dict]]:
    out = []
    for p in sorted((results / "app_runs").glob("*.json")):
        try:
            j = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if j.get("status") == "done" and j.get("result"):
            rec = dict(j["result"])
            rec.setdefault("timestamp", datetime.fromtimestamp(
                j.get("finished") or 0, timezone.utc).isoformat())
            ds, _, name = rec.get("bug_id", "").partition("/")
            if ds == "quixbugs" and not rec.get("buggy_function"):  # one function per bug
                rec["buggy_function"] = name
                rec["buggy_file"] = f"python_programs/{name}.py"
            out.append((rec, j.get("settings") or {}))
    return out


def curate(logs: dict[str, list[dict]], trial: dict[str, list[dict]],
           apps: list[tuple[dict, dict]]) -> tuple[list[dict], list[dict]]:
    """The replay's runs (gcd, an agent retry, a planted bug, a run with no patch), the
    rest of the history rows, and the slots that have no run yet."""
    pool = [(r, "experiment", None) for recs in logs.values() for r in recs]
    pool += [(r, "app", s) for r, s in apps]
    tpool = [(r, "trial", None) for recs in trial.values() for r in recs]
    is_agent = lambda r: bool(r.get("agent_steps"))  # noqa: E731

    def first(cands, key=None):
        cands = list(cands)
        if key:
            cands.sort(key=key)
        return cands[0] if cands else None

    runs, pending = [], []
    gcd = first(((r, s, st) for r, s, st in pool + tpool
                 if r["bug_id"] == "quixbugs/gcd" and r.get("status") == "pass"
                 and not is_agent(r)),
                key=lambda x: (x[1] == "trial", float(x[0].get("seconds") or 1e9)))
    agent = first(x for x in pool + tpool if x[0]["bug_id"] == "quixbugs/sqrt"
                   and is_agent(x[0]) and x[0].get("status") == "pass"
                   and len(x[0].get("attempts") or []) >= 2) or first(
        (x for x in pool + tpool if is_agent(x[0]) and x[0].get("status") == "pass"),
        key=lambda x: (x[1] == "trial", -len(x[0].get("attempts") or []),
                       -len(x[0].get("agent_steps") or [])))
    planted = first((x for x in pool + tpool if x[0]["bug_id"].startswith("planted/")
                     and x[0].get("status") == "pass"),
                    key=lambda x: (x[1] == "trial",
                                   (x[0].get("retrieval") or {}).get("method") != "hybrid"))
    nopatch = first((x for x in pool + tpool if x[0].get("status") != "pass"
                     and not metrics.is_setup_error(x[0])),
                    key=lambda x: (x[1] == "trial", -sum(bool(a.get("diff")) for a in
                                                          x[0].get("attempts") or []),
                                   x[0].get("status") != "fail"))
    for slot, x, why in [("gcd", gcd, "No passing quixbugs/gcd pipeline run yet."),
                         ("agent", agent, "No agent run with a retry yet."),
                         ("planted", planted, "No passing planted-bug run yet."),
                         ("nopatch", nopatch, "No run that ended without a patch yet.")]:
        if x:
            run = make_run(x[0], x[1], x[2])
            run["slot"] = slot
            runs.append(run)
        else:
            pending.append({"slot": slot, "reason": why})
    # a few more recent experiment runs for the history list (each opens in the replay)
    seen = {r["id"] for r in runs}
    recent = sorted(((r, s, st) for r, s, st in pool if not metrics.is_setup_error(r)),
                    key=lambda x: x[0].get("timestamp") or "", reverse=True)
    # newest first, at most two of each outcome, so the list shows both kinds
    per = {"kept": 0, "none": 0}
    for r, s, st in recent:
        if len(runs) >= 8:
            break
        run = make_run(r, s, st)
        if per[run["status"]] >= 2:
            continue
        if run["id"] not in seen and run["bug"] not in {x["bug"] for x in runs}:
            per[run["status"]] += 1
            run["slot"] = None
            runs.append(run)
            seen.add(run["id"])
    return runs, pending


# ---------------------------------------------------------------- the whole file

def github_stars(timeout: float = 5.0) -> int | None:
    req = urllib.request.Request(f"https://api.github.com/repos/{REPO}",
                                 headers={"User-Agent": "nivaran-site-build",
                                          "Accept": "application/vnd.github+json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return int(json.load(resp).get("stargazers_count"))
    except Exception:
        return None


def project_facts(root: Path) -> dict:
    py = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    req = py.get("requires-python", "")
    m = re.search(r">=\s*([0-9.]+)", req)
    from nivaran import config  # read-only: the pinned models and limits
    from nivaran.agent.schemas import TOOLS
    return {"version": py.get("version"), "python_min": m.group(1) if m else None,
            "name": py.get("name"), "description": py.get("description"),
            "authors": [a.get("name") for a in py.get("authors", []) if a.get("name")],
            "license": (py.get("license") or {}).get("text") if isinstance(
                py.get("license"), dict) else py.get("license"),
            "local_model": config.LOCAL_MODEL, "embed_model": config.EMBED_MODEL,
            "agent_tools": len(TOOLS), "agent_max_steps": config.AGENT_MAX_STEPS,
            "per_test_timeout_s": config.PER_TEST_TIMEOUT_S}


def build(root: Path = ROOT, results: Path | None = None, offline: bool = False) -> dict:
    results = results or root / "results"
    counts = dataset_counts(root / "data")
    labels = load_labels(results)
    logs = {p.stem: read_jsonl(p) for p in sorted((results / "logs").glob("*.jsonl"))}
    trial = {p.stem: read_jsonl(p) for p in sorted(
        (results / "archive" / "v0-trial").glob("*.jsonl"))}
    configs = {p.stem for p in (root / "experiments" / "configs").glob("*.yaml")}
    table: dict = {}
    mc: dict = {}
    for ds in DATASETS:
        table[ds] = {}
        for sid, suf in SETUPS:
            name = f"{ds}_{suf}_local"
            table[ds][sid] = setup_metrics(logs.get(name, []), counts[ds], labels,
                                           name in configs)
        mc[ds] = mcnemar_rows({**{f"{ds}_{s}_local": [] for _, s in SETUPS}, **logs},
                              ds, table[ds], labels)
    apps = app_runs(results)
    runs, pending = curate(logs, trial, apps)
    gcd_times = sorted(float(r.get("seconds") or 0) for r, _ in apps
                       if r.get("bug_id") == "quixbugs/gcd" and r.get("status") == "pass")
    gcd_times += [float(r.get("seconds") or 0) for recs in logs.values() for r in recs
                  if r["bug_id"] == "quixbugs/gcd" and r.get("status") == "pass"]
    return {
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "repo": {"url": f"https://github.com/{REPO}",
                 "stars": None if offline else github_stars()},
        "project": project_facts(root),
        "paper": {"url": PAPER_URL, "title": PAPER_TITLE},
        "site": {"url": SITE_URL},
        "datasets": {ds: {"label": DATASETS[ds], "count": counts[ds]} for ds in DATASETS},
        "setups": [sid for sid, _ in SETUPS],
        "results": table,
        "mcnemar": mc,
        "reviewed": bool(labels),
        "gcd": {"fastest_s": round(min(gcd_times)) if gcd_times else None,
                "runs": len(gcd_times)},
        "runs": runs,
        "pending_runs": pending,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=ROOT / "web" / "src" / "data" / "site.json")
    ap.add_argument("--offline", action="store_true", help="skip the GitHub star count")
    args = ap.parse_args(argv)
    data = build(offline=args.offline)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8",
                        newline="\n")
    done = sum(v.get("status") == "done" for t in data["results"].values() for v in t.values())
    print(f"wrote {args.out.relative_to(ROOT)}: {len(data['runs'])} runs, "
          f"{done} finished setups, {len(data['pending_runs'])} replay slots pending")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
