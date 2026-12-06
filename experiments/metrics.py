"""Metrics from JSONL logs + review labels (spec 13) and error-analysis labels (spec 12.3)."""

from __future__ import annotations

import statistics

FAILURE_LABELS = ("setup_error", "no_valid_patch", "wrong_location", "wrong_fix",
                  "overfitted", "unreviewed")


def review_key(rec: dict) -> tuple[str, str]:
    """Reviews are keyed by (bug_id, final_diff)."""
    return rec["bug_id"], rec.get("final_diff") or ""


def is_setup_error(rec: dict) -> bool:
    """Nivaran or the environment failed (crash, Docker, bug not reproduced)."""
    if rec.get("status") != "error":
        return False
    err = rec.get("error") or ""
    return err != "no valid patch" and not err.startswith(("two invalid", "step limit"))


def is_plausible(rec: dict) -> bool:
    """All original tests pass."""
    return rec.get("status") == "pass"


def is_correct(rec: dict, labels: dict) -> bool:
    """Plausible and reviewed 'correct'."""
    return is_plausible(rec) and labels.get(review_key(rec)) == "correct"


def target_function(rec: dict) -> str | None:
    """Qualname of the patched function, from 'file::qualname'."""
    t = rec.get("target")
    return t.split("::", 1)[1] if t and "::" in t else t


def failure_label(rec: dict, labels: dict) -> str | None:
    """Exactly one error-analysis label for a non-correct result (None if correct)."""
    if is_setup_error(rec):
        return "setup_error"
    if is_plausible(rec):
        lab = labels.get(review_key(rec))
        if lab == "correct":
            return None
        return "overfitted" if lab == "overfitted" else "unreviewed"
    if not rec.get("final_diff"):
        return "no_valid_patch"
    gt = rec.get("buggy_function")
    if gt and target_function(rec) != gt:
        return "wrong_location"
    return "wrong_fix"


def _chunk_hit(ch: dict, rec: dict) -> bool:
    gt, gfile, rng = rec.get("buggy_function"), rec.get("buggy_file"), rec.get("buggy_range")
    if ch.get("kind") == "window":
        if not rng or ch.get("file") != gfile:
            return False
        lo, hi = max(ch["start_line"], rng[0]), min(ch["end_line"], rng[1])
        return (hi - lo + 1) >= (rng[1] - rng[0] + 1) / 2
    return ch.get("qualname") == gt and (not gfile or ch.get("file") == gfile)


def recall_hit(rec: dict, k: int) -> bool | None:
    """Whether the buggy function is in the top k retrieved chunks (None: not applicable)."""
    ret = rec.get("retrieval")
    if not ret or ret.get("method") not in ("hybrid", "plain_rag") or not rec.get(
            "buggy_function"):
        return None
    return any(_chunk_hit(sc["chunk"], rec) for sc in ret["chunks"][:k])


def _mean_median(vals: list[float]) -> tuple[float, float]:
    return (round(statistics.mean(vals), 2), round(statistics.median(vals), 2)) if vals \
        else (0.0, 0.0)


def _rate(num: int, den: int) -> float | None:
    return round(num / den, 4) if den else None


def config_metrics(records: list[dict], labels: dict) -> dict:
    """Every Section-13 metric for one configuration's records."""
    setup = [r for r in records if is_setup_error(r)]
    rs = [r for r in records if not is_setup_error(r)]
    n = len(rs)
    plausible = sum(is_plausible(r) for r in rs)
    correct = sum(is_correct(r, labels) for r in rs)
    out: dict = {"N": n, "setup_errors": len(setup), "plausible": plausible,
                 "correct": correct, "plausible_rate": _rate(plausible, n),
                 "correct_rate": _rate(correct, n),
                 "overfitting_rate": _rate(plausible - correct, plausible)
                 if plausible else "n/a",
                 "unreviewed": sum(is_plausible(r) and review_key(r) not in labels
                                   for r in rs)}
    for k in (1, 5):
        hits = [recall_hit(r, k) for r in rs]
        hits = [h for h in hits if h is not None]
        out[f"recall@{k}"] = _rate(sum(hits), len(hits)) if hits else None
    for field in ("llm_calls", "tokens_in", "tokens_out", "seconds"):
        out[f"{field}_mean"], out[f"{field}_median"] = _mean_median(
            [float(r.get(field) or 0) for r in rs])
    steps = [s for r in rs for s in r.get("agent_steps") or []]
    agent_runs = [r for r in rs if r.get("config", {}).get("mode") in ("agent", "agent_plus")]
    if agent_runs:
        out["steps_mean"] = round(statistics.mean(len(r["agent_steps"]) for r in agent_runs), 2)
        out["valid_call_rate"] = _rate(sum(s["valid"] for s in steps), len(steps))
        out["fallback_rate"] = _rate(sum(bool(r.get("fallback")) for r in agent_runs),
                                     len(agent_runs))
        out["plausible_rate_no_fallback"] = _rate(
            sum(is_plausible(r) and not r.get("fallback") for r in agent_runs), n)
        out["correct_rate_no_fallback"] = _rate(
            sum(is_correct(r, labels) and not r.get("fallback") for r in agent_runs), n)
        plus = [r for r in agent_runs if r["config"]["mode"] == "agent_plus"]
        if plus:
            out["repro_kept_rate"] = _rate(sum(bool(r.get("repro_test")) for r in plus),
                                           len(plus))
            reviewed = [r for r in plus if r.get("reviewer")]
            out["reviewer_reject_rate"] = _rate(
                sum((r["reviewer"].get("rejects", 0) > 0) or r["reviewer"].get("verdict")
                    == "reject" for r in reviewed), len(reviewed))
    return out


def failure_counts(records: list[dict], labels: dict) -> dict[str, int]:
    """Count of each error-analysis label."""
    counts = dict.fromkeys(FAILURE_LABELS, 0)
    for r in records:
        lab = failure_label(r, labels)
        if lab:
            counts[lab] += 1
    return counts


def mcnemar(a: list[dict], b: list[dict], labels: dict) -> dict:
    """Exact McNemar on paired per-bug correct outcomes over the bugs both configs ran.

    b = A correct and B not, c = B correct and A not, p = binomtest(min(b,c), b+c, 0.5).
    """
    from scipy.stats import binomtest
    ca = {r["bug_id"]: is_correct(r, labels) for r in a if not is_setup_error(r)}
    cb = {r["bug_id"]: is_correct(r, labels) for r in b if not is_setup_error(r)}
    common = sorted(set(ca) & set(cb))
    bb = sum(ca[x] and not cb[x] for x in common)
    cc = sum(cb[x] and not ca[x] for x in common)
    p = binomtest(min(bb, cc), bb + cc, 0.5).pvalue if bb + cc else 1.0
    return {"n": len(common), "b": bb, "c": cc, "p": round(float(p), 6)}
