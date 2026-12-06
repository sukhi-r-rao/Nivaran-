"""Tables (CSV) and charts (PNG) from all logs + the review labels (spec 11.14).

    python -m experiments.report
"""

from __future__ import annotations

import re
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from experiments import metrics
from experiments.review_sheet import load_labels
from nivaran import config
from nivaran.logging import read_all_logs

METRICS_DIR = config.RESULTS_DIR / "metrics"
CHARTS_DIR = config.RESULTS_DIR / "charts"
MCNEMAR_PAIRS = [("b3", "b2"), ("b3", "b0"), ("b4-3", "b3"), ("b4-3", "b4-ctrl4"),
                 ("b5plus", "b4-3")]
COLORS = ["#2563eb", "#f59e0b", "#10b981", "#ef4444", "#8b5cf6", "#64748b", "#ec4899",
          "#14b8a6"]


def parse_name(name: str) -> tuple[str, str, str]:
    """'{dataset}_{ID}_{model}' -> (dataset, ID, model)."""
    m = re.match(r"^([^_]+)_(.+)_([^_]+)$", name)
    return (m.group(1), m.group(2), m.group(3)) if m else (name, name, "")


def build_tables(logs: dict[str, list[dict]], labels: dict) -> dict[str, pd.DataFrame]:
    """metrics, recall, mcnemar and failures tables."""
    rows, recall, fails = [], [], []
    for name, recs in logs.items():
        ds, cid, model = parse_name(name)
        m = metrics.config_metrics(recs, labels)
        rows.append({"config": name, "dataset": ds, "id": cid, "model": model, **m})
        if m.get("recall@1") is not None:
            method = (recs[0].get("config") or {}).get("retriever", cid)
            recall.append({"config": name, "dataset": ds, "retriever": method,
                           "model": model, "recall@1": m["recall@1"],
                           "recall@5": m["recall@5"]})
        fails.append({"config": name, "dataset": ds,
                      **metrics.failure_counts(recs, labels)})
    mc = []
    for ds in sorted({parse_name(n)[0] for n in logs}):
        for model in ("local", "api"):
            for a, b in MCNEMAR_PAIRS:
                na, nb = f"{ds}_{a}_{model}", f"{ds}_{b}_{model}"
                if na in logs and nb in logs:
                    mc.append({"dataset": ds, "A": na, "B": nb,
                               **metrics.mcnemar(logs[na], logs[nb], labels)})
        na, nb = f"{ds}_b4-3_local", f"{ds}_b4-3_api"
        if na in logs and nb in logs:
            mc.append({"dataset": ds, "A": na, "B": nb,
                       **metrics.mcnemar(logs[na], logs[nb], labels)})
    return {"metrics": pd.DataFrame(rows), "recall": pd.DataFrame(recall),
            "mcnemar": pd.DataFrame(mc, columns=["dataset", "A", "B", "n", "b", "c", "p"]),
            "failures": pd.DataFrame(fails)}


def _save(fig, name: str) -> Path:
    CHARTS_DIR.mkdir(parents=True, exist_ok=True)
    path = CHARTS_DIR / name
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def _empty(ax, text="No data yet") -> None:
    ax.text(0.5, 0.5, text, ha="center", va="center", transform=ax.transAxes, color="#64748b")
    ax.set_xticks([])
    ax.set_yticks([])


def chart_correct_rate(df: pd.DataFrame) -> Path:
    """Bar chart: correct-fix rate per configuration, grouped by dataset."""
    fig, ax = plt.subplots(figsize=(11, 4.5))
    if df.empty:
        _empty(ax)
    else:
        d = df.sort_values(["dataset", "config"])
        datasets = list(dict.fromkeys(d["dataset"]))
        colors = [COLORS[datasets.index(x) % len(COLORS)] for x in d["dataset"]]
        ax.bar(range(len(d)), d["correct_rate"].fillna(0), color=colors)
        ax.set_xticks(range(len(d)), [f"{i}\n{m}" for i, m in zip(d["id"], d["model"])],
                      fontsize=7)
        for i, ds in enumerate(datasets):
            ax.bar(0, 0, color=COLORS[i % len(COLORS)], label=ds)
        ax.legend(frameon=False)
        ax.set_ylabel("correct-fix rate")
        ax.set_ylim(0, 1)
        ax.spines[["top", "right"]].set_visible(False)
    ax.set_title("Correct-fix rate per configuration")
    return _save(fig, "chart_correct_rate.png")


def chart_recall(rec: pd.DataFrame) -> Path:
    """Bars: Recall@1 / @5 per retriever (and dataset)."""
    fig, ax = plt.subplots(figsize=(7, 4))
    if rec.empty:
        _empty(ax, "No retrieval logs (B2/B3) yet")
    else:
        g = rec.groupby(["dataset", "retriever"])[["recall@1", "recall@5"]].mean()
        labels = [f"{r}\n{d}" for d, r in g.index]
        x = range(len(g))
        ax.bar([i - 0.2 for i in x], g["recall@1"], 0.4, label="Recall@1", color=COLORS[0])
        ax.bar([i + 0.2 for i in x], g["recall@5"], 0.4, label="Recall@5", color=COLORS[1])
        ax.set_xticks(list(x), labels)
        ax.set_ylim(0, 1)
        ax.legend(frameon=False)
        ax.spines[["top", "right"]].set_visible(False)
    ax.set_title("Localization: Recall@k per retriever")
    return _save(fig, "chart_recall.png")


def chart_feedback(df: pd.DataFrame) -> Path:
    """Line: correct fixes vs feedback rounds (0,1,3), with the pass@k control line."""
    fig, ax = plt.subplots(figsize=(7, 4))
    drawn = False
    for i, ((ds, model), g) in enumerate(df.groupby(["dataset", "model"]) if not df.empty
                                         else []):
        by = dict(zip(g["id"], g["correct"]))
        fb = [(r, by[k]) for r, k in ((0, "b3"), (1, "b4-1"), (3, "b4-3")) if k in by]
        ctrl = [(r, by[k]) for r, k in ((1, "b4-ctrl2"), (3, "b4-ctrl4")) if k in by]
        c = COLORS[i % len(COLORS)]
        if fb:
            ax.plot(*zip(*fb), marker="o", color=c, label=f"{ds}/{model} feedback")
            drawn = True
        if ctrl:
            ctrl = ([(0, by["b3"])] if "b3" in by else []) + ctrl
            ax.plot(*zip(*ctrl), marker="s", ls="--", color=c,
                    label=f"{ds}/{model} pass@k (equal calls)")
            drawn = True
    if drawn:
        ax.set_xticks([0, 1, 3])
        ax.set_xlabel("feedback rounds (control: same number of LLM calls)")
        ax.set_ylabel("correct fixes")
        ax.legend(frameon=False, fontsize=7)
        ax.spines[["top", "right"]].set_visible(False)
    else:
        _empty(ax)
    ax.set_title("Test feedback vs independent retries")
    return _save(fig, "chart_feedback.png")


def chart_cost(df: pd.DataFrame) -> Path:
    """Scatter: mean tokens per bug vs correct-fix rate, one point per configuration."""
    fig, ax = plt.subplots(figsize=(7, 4.5))
    if df.empty:
        _empty(ax)
    else:
        tokens = df["tokens_in_mean"] + df["tokens_out_mean"]
        ax.scatter(tokens, df["correct_rate"].fillna(0), color=COLORS[0])
        for t, c, n in zip(tokens, df["correct_rate"].fillna(0), df["config"]):
            ax.annotate(n, (t, c), fontsize=6, xytext=(3, 3), textcoords="offset points")
        ax.set_xlabel("mean tokens per bug (prompt + completion)")
        ax.set_ylabel("correct-fix rate")
        ax.spines[["top", "right"]].set_visible(False)
    ax.set_title("Cost vs correctness")
    return _save(fig, "chart_cost.png")


def chart_failures(fails: pd.DataFrame) -> Path:
    """Stacked bars: failure types per configuration."""
    fig, ax = plt.subplots(figsize=(11, 4.5))
    if fails.empty:
        _empty(ax)
    else:
        d = fails.set_index("config")[list(metrics.FAILURE_LABELS)]
        bottom = [0] * len(d)
        for i, lab in enumerate(d.columns):
            ax.bar(range(len(d)), d[lab], bottom=bottom, label=lab, color=COLORS[i])
            bottom = [b + v for b, v in zip(bottom, d[lab])]
        ax.set_xticks(range(len(d)), d.index, rotation=60, ha="right", fontsize=7)
        ax.legend(frameon=False, fontsize=7)
        ax.set_ylabel("bugs")
        ax.spines[["top", "right"]].set_visible(False)
    ax.set_title("Why repairs fail")
    return _save(fig, "chart_failures.png")


def main() -> None:
    logs = read_all_logs()
    labels = load_labels()
    t = build_tables(logs, labels)
    METRICS_DIR.mkdir(parents=True, exist_ok=True)
    for name, df in t.items():
        df.to_csv(METRICS_DIR / f"{name}.csv", index=False)
    charts = [chart_correct_rate(t["metrics"]), chart_recall(t["recall"]),
              chart_feedback(t["metrics"]), chart_cost(t["metrics"]),
              chart_failures(t["failures"])]
    print(f"{len(logs)} configurations -> {METRICS_DIR}")
    for c in charts:
        print(f"  {c}")


if __name__ == "__main__":
    main()
