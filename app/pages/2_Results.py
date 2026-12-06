"""Results page: metrics table and charts from experiments/report.py."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from components import auth
from components.ui import ROOT  # noqa: F401 - puts the repo root on sys.path
from nivaran import config

st.set_page_config(page_title="Nivaran · Results", page_icon="📊", layout="wide")
auth.gate()
st.title("📊 Experiment results")

metrics_csv = config.RESULTS_DIR / "metrics" / "metrics.csv"
charts = config.RESULTS_DIR / "charts"
if not metrics_csv.exists():
    st.info("No results yet. Create them with:")
    st.code("python -m experiments.run --config experiments/configs/quixbugs_b4-3_local.yaml\n"
            "python -m experiments.review_sheet export   # then fill the label column\n"
            "python -m experiments.review_sheet import\n"
            "python -m experiments.report", language="bash")
    st.stop()

df = pd.read_csv(metrics_csv)
if df.empty:
    st.info("metrics.csv is empty: no experiment logs were found.")
    st.stop()
datasets = sorted(df["dataset"].dropna().unique())
pick = st.multiselect("Dataset", datasets, default=datasets)
view = df[df["dataset"].isin(pick)]
main_cols = [c for c in ["config", "dataset", "id", "model", "N", "plausible_rate",
                         "correct_rate", "overfitting_rate", "recall@1", "recall@5",
                         "llm_calls_mean", "tokens_in_mean", "seconds_mean", "fallback_rate"]
             if c in view.columns]
st.dataframe(view[main_cols], hide_index=True, use_container_width=True)
with st.expander("All metric columns"):
    st.dataframe(view, hide_index=True, use_container_width=True)

for name in ("recall", "mcnemar", "failures"):
    p = config.RESULTS_DIR / "metrics" / f"{name}.csv"
    if p.exists():
        t = pd.read_csv(p)
        if "dataset" in t.columns:
            t = t[t["dataset"].isin(pick)]
        with st.expander(f"{name}.csv"):
            st.dataframe(t, hide_index=True, use_container_width=True)

st.subheader("Charts")
names = ["chart_correct_rate.png", "chart_recall.png", "chart_feedback.png",
         "chart_cost.png", "chart_failures.png"]
cols = st.columns(2)
for i, n in enumerate(names):
    if (charts / n).exists():
        cols[i % 2].image(str(charts / n), caption=n)
st.caption("Charts cover all datasets; regenerate with `python -m experiments.report`.")
