# GH Archive Unified Snapshot (2025-01-01 → 2026-11-26 UTC)

Bộ dữ liệu hợp nhất theo hợp đồng APP-02 cho cùng phạm vi **20 repository** trong [scope.json](scope.json), nối liền 3 chặng dữ liệu thật từ GH Archive:

| Chặng | Khoảng ngày (UTC) | Nguồn |
| --- | --- | --- |
| Lịch sử 2025 | `2025-01-01` → `2025-11-16` | [gharchive-2025-11-16](../gharchive-2025-11-16/snapshot/manifest.json) |
| Holdout ML-03 | `2025-11-17` → `2026-02-05` | [gharchive-2026-02-05](../gharchive-2026-02-05/snapshot/manifest.json) |
| Backfill Medallion (Airflow + ClickHouse Gold) | `2026-02-06` → `2026-11-26` | Pipeline `gharchive_to_minio_hourly` → Bronze/Silver/Gold + `app_serving.gold_hour_receipts` (`294/294` ngày đủ 24/24h) |

## Độ phủ và chất lượng

- **Tổng khung ngày:** `695` ngày liên tục (`2025-01-01` → `2026-11-26` UTC), `13.900` dòng repo-ngày, **0 ngày `missing`**.
- **Ngày đủ 24/24 tệp giờ:** `692` ngày (toàn bộ `294/294` ngày của đợt backfill 2026 đều đủ 24/24h).
- **Trạng thái APP-02:** `421` ngày `complete`, `274` ngày `provisional`, `0` ngày `missing`. Đối chiếu lịch sử đóng và merge công khai trên GitHub bổ sung kết quả cho 489 cặp repo-ngày. Chỉ công bố hai chỉ số PR khi toàn bộ sự kiện đóng PR của cặp repo-ngày có trạng thái xác định.
- **Tổng hoạt động ghi nhận:** `1.856.299` sự kiện và `105.737` lượt star.
- **Bằng chứng pipeline:** [app10-airflow-runs.json](de-evidence/app10-airflow-runs.json) (`305` lượt chạy Airflow xuất từ metadata thực tế).

## Cách nối vào pipeline và ứng dụng

- **RepoScope (`/reposcope`):** Đọc trực tiếp `snapshot/` qua `APP_SNAPSHOT_DIR` và `de-evidence/app10-airflow-runs.json` qua `APP_PIPELINE_RUNS_FILE` trong `docker-compose.demo.yaml`.
- **ClickHouse & Superset (`/superset`):** `demo-first-run` gọi `airflow/scripts/seed_snapshot_to_clickhouse.py` để nạp idempotent toàn bộ ngày có dữ liệu vào `gold.gold_repo_daily_activity` và công bố cửa sổ 366 ngày gần nhất (`2025-11-26` → `2026-11-26`) vào `app_serving.*` theo hợp đồng APP-02.
- **Demo ML (`/ml`):** Dùng `snapshot/` cho tab dự báo Persistence 30 ngày mới nhất (`2026-11-27` → `2026-12-26` UTC) và đối chiếu thực tế kỳ `2026-02-06` → `2026-03-07` UTC, đồng thời giữ nguyên bộ holdout ML-03 đã khóa ở `gharchive-2026-02-05`.
