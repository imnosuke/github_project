"""Star-only evaluation and forecasting from an APP-02 snapshot."""

from datetime import date, timedelta
from hashlib import sha256
import json

import pandas as pd

from ml.spec import HORIZON_DAYS, LOOKBACK_DAYS, sample_window
from ml.training import score


def load_star_history(directory):
    manifest = json.loads((directory / "manifest.json").read_bytes())
    metrics_file = "repository_daily_metrics.parquet"
    status_file = "daily_data_status.parquet"
    for name, checksum in manifest["files"].items():
        if sha256((directory / name).read_bytes()).hexdigest() != checksum:
            raise ValueError(f"Checksum mismatch for {name}")
    scope = {row["repository_id"]: row["repository_name"] for row in manifest["scope"]}
    status = pd.read_parquet(directory / status_file).set_index("date", verify_integrity=True)
    metrics = pd.read_parquet(directory / metrics_file)
    stars = metrics.pivot(index="date", columns="repository_id", values="star_events")
    calendar = pd.date_range(manifest["from"], manifest["through"]).strftime("%Y-%m-%d")
    stars = stars.reindex(index=calendar, columns=scope)
    full = status.expected_files.eq(24) & status.processed_files.eq(24) & status.status.ne("missing")
    # In the scoped Gold export, an existing all-null repo-day on a fully
    # processed date represents a repo with no observed events.
    empty = metrics.drop(columns=["date", "repository_id"]).isna().all(axis=1)
    no_activity = metrics.assign(empty=empty).pivot(index="date", columns="repository_id", values="empty")
    no_activity = no_activity.reindex_like(stars).eq(True)
    stars = stars.mask(stars.isna() & no_activity, 0)
    stars.loc[~stars.index.isin(full.index[full])] = float("nan")
    return manifest, scope, stars


def latest_forecast(stars):
    features = stars.rolling(LOOKBACK_DAYS).sum().dropna()
    if features.empty:
        raise ValueError("Không có cửa sổ đầu vào đủ 30 ngày cho toàn bộ repo.")
    anchor = date.fromisoformat(features.index[-1])
    return sample_window(anchor), features.iloc[-1].astype(int)


def retrospective(stars):
    features = stars.rolling(LOOKBACK_DAYS).sum()
    labels = stars.rolling(HORIZON_DAYS).sum().shift(-HORIZON_DAYS)
    samples = pd.concat(
        [features.stack().rename("persistence"), labels.stack().rename("target")], axis=1,
    ).dropna().rename_axis(["anchor_date", "repository_id"]).reset_index()
    if samples.empty:
        raise ValueError("Không có cặp cửa sổ đầu vào và nhãn đủ dữ liệu.")
    end = date.fromisoformat(samples.anchor_date.max())
    start = end - timedelta(days=HORIZON_DAYS - 1)
    first_test_input = sample_window(start).feature_start
    last_train_anchor = first_test_input - timedelta(days=HORIZON_DAYS + 1)
    train = samples[samples.anchor_date.le(last_train_anchor.isoformat())]
    test = samples[samples.anchor_date.ge(start.isoformat())].copy()
    if train.empty or len(test) != HORIZON_DAYS * len(stars.columns):
        raise ValueError("Không đủ mẫu huấn luyện hoặc holdout 30 mốc cho toàn bộ repo.")

    # Ridge thử nghiệm với một đặc trưng: tổng lượt star trong 30 ngày trước mốc.
    x, y = train.persistence, train.target
    scale = x.std(ddof=0) or 1
    normalized = (x - x.mean()) / scale
    coefficient = (normalized * (y - y.mean())).sum() / (normalized.pow(2).sum() + 1.0)
    test["ridge"] = (((test.persistence - x.mean()) / scale) * coefficient + y.mean()).clip(lower=0)
    scores = {name: score(test, test[name]) for name in ("persistence", "ridge")}
    lock = {"rows": len(test), "anchors": sorted(test.anchor_date.unique()),
            "repository_ids": sorted(test.repository_id.unique())}
    return lock, scores, test
