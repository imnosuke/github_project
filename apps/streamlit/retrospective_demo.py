"""Standalone demo of the completed GH Archive holdout."""

from datetime import date, timedelta
import hashlib
import json
import os
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

from ml.snapshot_stars import latest_forecast, load_star_history, retrospective

DATASET = Path(__file__).resolve().parents[2] / "ml/datasets/gharchive-2026-02-05"
UNIFIED_SNAPSHOT = Path(__file__).resolve().parents[2] / "ml/datasets/gharchive-2026-11-28/snapshot"
METRICS = {"persistence": "Persistence 30 ngày", "ridge": "Ridge"}


def verified_path(relative, checksum):
    path = DATASET / relative
    if hashlib.sha256(path.read_bytes()).hexdigest() != checksum:
        raise ValueError(f"Checksum mismatch for {relative}")
    return path


def load_holdout():
    manifest = json.loads((DATASET / "export-manifest.json").read_text(encoding="utf8"))
    files = manifest["evaluation_sha256"]
    metrics = json.loads(verified_path("evaluation/metrics.json", files["metrics.json"]).read_text(encoding="utf8"))
    lock = json.loads(verified_path("evaluation/holdout-lock.json", files["holdout-lock.json"]).read_text(encoding="utf8"))
    samples = pd.read_parquet(verified_path("evaluation/predictions.parquet", files["predictions.parquet"]))
    registry = pd.read_parquet(verified_path("snapshot/repository_registry.parquet",
                                            manifest["snapshot_files"]["repository_registry.parquet"]))
    if metrics["mode"] != "retrospective_event_time" or metrics["status"] != "completed":
        raise ValueError("Unexpected evaluation artifact")
    if (len(samples) != lock["rows"] or samples.duplicated(["repository_id", "anchor_date"]).any()
            or sorted(samples.anchor_date.unique()) != lock["anchors"]
            or sorted(samples.repository_id.unique()) != lock["repository_ids"]):
        raise ValueError("Holdout sample scope differs from the lock")
    return manifest, lock, metrics["score"], samples, registry.set_index("repository_id").repository_name.to_dict()


def main():
    st.set_page_config(page_title="RepoScope · Demo ML", layout="wide")
    st.title("Dự báo lượt star")
    try:
        manifest, lock, metrics, samples, names = load_holdout()
    except (OSError, ValueError, KeyError) as exc:
        st.error(f"Không thể đọc bộ kết quả holdout: {exc}")
        return

    st.caption(f"RepoScope · GH Archive · {manifest['repos']} repo · {manifest['hourly_files']:,} giờ dữ liệu")
    snapshot_dir = Path(os.getenv("APP_SNAPSHOT_DIR", str(UNIFIED_SNAPSHOT)))
    snapshot_error = None
    try:
        snapshot, snapshot_names, stars = load_star_history(snapshot_dir)
    except (OSError, ValueError, KeyError) as exc:
        snapshot_error = f"Không thể dùng snapshot mới: {exc}"

    evaluation, batch, latest = st.tabs(["Đánh giá hồi cứu", "Dự báo local", "Dự báo mới nhất"])
    with evaluation:
        evaluation_source = st.radio("Bộ đánh giá", ["Snapshot mới · chỉ dùng star", "Holdout ML-03 đã khóa"],
                                     horizontal=True)
        if evaluation_source == "Holdout ML-03 đã khóa":
            render_evaluation(lock, metrics, samples, names)
        elif snapshot_error:
            st.warning(snapshot_error)
        else:
            try:
                recent_lock, recent_scores, recent_samples = retrospective(stars)
            except ValueError as exc:
                st.warning(str(exc))
            else:
                st.caption(f"ML-03 · Snapshot đến {snapshot['through']} UTC · Ridge dùng tổng star 30 ngày.")
                render_evaluation(recent_lock, recent_scores, recent_samples, snapshot_names)
    with batch:
        render_batch(manifest, lock)
    with latest:
        if snapshot_error:
            st.warning(snapshot_error)
        else:
            render_latest_snapshot_forecast(snapshot, snapshot_names, stars)


def render_evaluation(lock, metrics, samples, names):
    repo_col, anchor_col = st.columns(2)
    repo = repo_col.selectbox("Repo", sorted(lock["repository_ids"], key=names.get), format_func=names.get)
    subset = samples.loc[samples.repository_id.eq(repo)].sort_values("anchor_date")
    anchor = date.fromisoformat(anchor_col.selectbox("Ngày chốt dữ liệu (UTC)", lock["anchors"],
                                                    index=len(lock["anchors"]) - 1))
    selected = subset.loc[subset.anchor_date.eq(anchor.isoformat())].iloc[0]
    st.caption(f"Kỳ dự báo 30 ngày · {anchor + timedelta(days=1)} → {anchor + timedelta(days=30)} UTC")
    output = st.columns(3)
    output[0].metric("Lượt star thực tế", f"{selected['target']:,.0f}", border=True)
    for column, (key, label) in zip(output[1:], METRICS.items()):
        error = abs(selected[key] - selected["target"])
        column.metric(label, f"{selected[key]:,.2f}", border=True)
        column.caption(f"Sai số {error:,.2f} lượt star")

    st.subheader("Sai số trung bình (MAE)")
    st.caption(f"{lock['rows']} mẫu · Mốc dự báo {lock['anchors'][0]} → {lock['anchors'][-1]} UTC")
    scores = pd.DataFrame([{"Mô hình": label, "MAE": metrics[key]["mae"]} for key, label in METRICS.items()])
    chart = px.bar(scores, x="MAE", y="Mô hình", orientation="h", text_auto=".2f",
                   labels={"MAE": "Lượt star"})
    chart.update_yaxes(title=None, autorange="reversed", automargin=True)
    chart.update_layout(height=180, margin=dict(l=8, r=12, t=8, b=12), bargap=0.4)
    st.plotly_chart(chart, width="stretch")

    trend = subset.rename(columns={"target": "Thực tế", **METRICS})
    st.subheader("Dự báo theo mốc ngày")
    chart = px.line(trend, x="anchor_date", y=["Thực tế", *METRICS.values()],
                    labels={"anchor_date": "Ngày chốt dữ liệu (UTC)", "value": "Lượt star"})
    chart.update_layout(height=280, margin=dict(l=8, r=8, t=12, b=12),
                        legend=dict(orientation="h", x=0, y=1.08, title=None))
    chart.update_xaxes(automargin=True)
    chart.update_yaxes(automargin=True)
    st.plotly_chart(chart, width="stretch")


def render_batch(manifest, lock):
    default_path = DATASET.parents[1] / "runs/ml04-local.json"
    forecast_path = Path(os.environ.get("APP_ML_BATCH_FILE", default_path))
    if not forecast_path.exists():
        st.info("Chưa có kết quả batch local.")
        return
    try:
        forecast = json.loads(forecast_path.read_text(encoding="utf8"))
        if (forecast["mode"] != "local_archive" or forecast["anchor"] != manifest["end"]
                or forecast["input_publication"] != manifest["source_publication"]):
            raise ValueError("Forecast refers to a different archive")
        rows = pd.DataFrame(forecast["rows"])
        if sorted(rows.repository_id) != lock["repository_ids"]:
            raise ValueError("Forecast scope differs from the dataset")
    except (OSError, ValueError, KeyError):
        st.error("Batch dự đoán không khớp với snapshot đã crawl.")
        return
    st.subheader("Persistence 30 ngày")
    st.caption(f"Mốc dữ liệu {forecast['anchor']} · Kỳ dự báo {forecast['forecast_start']} → {forecast['forecast_end']} UTC")
    st.dataframe(rows[["repository_name", "predicted_star_events"]].rename(columns={
        "repository_name": "Repo", "predicted_star_events": "Lượt star dự báo",
    }), hide_index=True, width="stretch")


def render_latest_snapshot_forecast(snap_manifest, repo_names, stars):
    try:
        window, predictions = latest_forecast(stars)
    except ValueError as exc:
        st.warning(str(exc))
        return
    anchor = window.feature_end
    preds = predictions.rename("star_events").rename_axis("repository_id").reset_index()
    preds["repository_name"] = preds.repository_id.map(repo_names)
    preds = preds.sort_values(["star_events", "repository_id"], ascending=[False, True])

    st.subheader("Persistence 30 ngày từ dữ liệu mới nhất")
    st.caption(
        f"Snapshot {snap_manifest['from']} → {snap_manifest['through']} UTC · "
        f"Cửa sổ đầu vào {window.feature_start} → {window.feature_end} · "
        f"Kỳ dự báo {window.label_start} → {window.label_end} UTC"
    )
    summary = st.columns(3)
    summary[0].metric("Mốc dữ liệu mới nhất", f"{anchor} UTC", border=True)
    summary[1].metric("Tổng star dự báo (20 repo)", f"{int(preds['star_events'].sum()):,}", border=True)
    summary[2].metric("Repo dẫn đầu", str(preds.iloc[0]["repository_name"]), border=True)

    st.dataframe(
        preds[["repository_name", "star_events"]].rename(
            columns={"repository_name": "Repo", "star_events": "Lượt star dự báo (30 ngày tới)"}
        ),
        hide_index=True,
        width="stretch",
    )

    # Reconcile 2026-02-05 batch forecast against actual crawled 2026-02-06..2026-03-07
    actual = stars.loc["2026-02-06":"2026-03-07"]
    previous = stars.loc["2026-01-07":"2026-02-05"]
    if len(actual) == len(previous) == 30 and not (actual.isna().any().any() or previous.isna().any().any()):
        comp = pd.DataFrame({"pred": previous.sum(), "actual": actual.sum()})
        comp["abs_err"] = (comp["pred"] - comp["actual"]).abs()
        mae = float(comp["abs_err"].mean())
        wape = float(100.0 * comp["abs_err"].sum() / max(comp["actual"].sum(), 1))
        with st.expander("Đối chiếu thực tế kỳ 2026-02-06 → 2026-03-07 UTC (từ dữ liệu backfill)"):
            c1, c2 = st.columns(2)
            c1.metric("MAE thực tế", f"{mae:,.2f} star/repo", border=True)
            c2.metric("WAPE thực tế", f"{wape:,.2f}%", border=True)
            table = (
                comp.reset_index()
                .assign(Repo=lambda df: df["repository_id"].map(repo_names))
                .sort_values("actual", ascending=False)[["Repo", "pred", "actual", "abs_err"]]
                .rename(columns={"pred": "Dự báo", "actual": "Thực tế", "abs_err": "Sai số tuyệt đối"})
            )
            st.dataframe(table, hide_index=True, width="stretch")


main()
