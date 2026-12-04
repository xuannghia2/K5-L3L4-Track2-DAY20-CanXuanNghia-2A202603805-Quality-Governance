# Phần mở rộng S1–S14

Đã triển khai các hàm S1–S14 trong danh mục được phép; không thay test, fixture, lockfile hay tệp frozen. Dữ liệu kiểm đều là tổng hợp công khai. Điểm cộng do giảng viên xác nhận và tối đa +10; `evaluate.py` chỉ chấm phần D core.

## Tái tạo

```sh
uv sync --locked --extra gx --extra obs
uv tool install --python 3.12 'datacontract-cli[duckdb]==1.2.12'
# Cài OPA 1.23.0 đúng hệ điều hành, kiểm SHA-256 phát hành, đặt LAB_OPA_BIN.
export LLM_MODE=mock
python run.py all
python stretch/dcc_parity.py
python -m stretch.orchestrated_lineage
python run.py up
python stretch/replay_lineage.py
python -m pytest tests -q --timeout=240 --junitxml=results/stretch/all_tests.xml
python run.py down
```

Windows dùng `.venv\Scripts\python.exe`, khai báo biến bằng `$env:...`; Docker/WSL cần cho Marquez. Nếu thiếu Docker trên máy, vào GitHub Actions → Contracts → Run workflow trên nhánh main. Job `stretch-validation` cài đúng tool, kiểm checksum OPA, dựng Marquez/Postgres và Prometheus/Pushgateway, chạy toàn bộ test rồi dọn container/volume. Artifact `day20-stretch-evidence` chứa kết quả từ chính commit được chạy.

## Bằng chứng

| Mã | Thực hiện | Tệp trong `results/stretch/` |
|---|---|---|
| S1 | GX pandas datasource → asset → batch → suite → ValidationDefinition → Checkpoint; kiểm cả kiểu gốc amount | `gx_parity.json` |
| S2 | DCC 1.2.12 thật: breaking và ci, DuckDB storage v1.4.0 tương thích adapter | `dcc_parity.json`, ba `*.xml`, `*.log`, `core/` |
| S3 | Rego từ chối mặc định, đúng thứ tự reason, 6 policy test và parity 20 input | `opa_policy_tests.json`, `opa_parity.json` |
| S4 | Validate toàn bộ RunEvent trước POST, kiểm HTTP 200/201, đối chiếu run ID và ghi đồ thị API | `marquez_jobs.json` |
| S5 | Tối đa 50 lần nhận chỉ lấy status/amount/currency; mock ODCS có 4 sai lệch, xử lý INVALID_DRAFT | `draft.odcs.yaml`, `draft_review.json`; usage tại `results/llm_usage.jsonl` |
| S6 | Volume, freshness có timezone, dải nền mẫu, phân phối hai hướng, SLO bằng Fraction | `observability.json` |
| S7 | Chặn future feature và order xuất hiện ở nhiều split | `training_gate.json` |
| S8 | BFS có chống chu trình, bỏ tài sản không chứa customer_id, xét owner trước legal hold, audit mỗi quyết định | `erasure_plan.json` |
| S9 | Đổi unit từ ODCS customProperties là major; median ratio kiểm riêng ý nghĩa dữ liệu | `unit_drift.json` |
| S10 | Kiểm đúng một A và có R; áp severity, hạn phản hồi, consumer đọc cột bị ảnh hưởng | `escalation.json` |
| S11 | Mô phỏng 10 sự kiện DAG/task thành công, 8 khi lỗi, parent/root/jobType và 3 cạnh | `airflow_events.jsonl`, `airflow_failed_events.jsonl`, `task_graph.json` |
| S12 | Cổng PUBLISH trước huấn luyện, tag lineage, dataset input digest 16 ký tự, MLflow thật với SQLite | `mlflow_record.json`, `training_events.jsonl` |
| S13 | Exposition 0.0.4, escape nhãn, không NaN, không cập nhật last_success khi HOLD; kiểm Pushgateway/Prometheus trong workflow | `quality.prom`, `quality_hold.prom`, `prometheus_query.json` |
| S14 | Đọc retention ODCS, phân biệt personal/breach_record/aggregate, legal hold; DSAR 2 ngày làm việc và 10/15/20 ngày lịch | `retention.json` |

`provenance.json` ghi commit và runtime sinh bằng chứng. `all_tests.xml` là báo cáo test thực tế của runner. Không coi test skip là đạt. S11 dùng mô phỏng fixture theo yêu cầu, không giả nhận đã chạy Airflow thật; S5 dùng mock 0 USD, không giả nhận đã gọi LLM live. S14 dùng giả định 1 năm=365 ngày khi đọc hợp đồng, nhưng kiểm hạn hồ sơ vi phạm bằng mốc lịch 5 năm sau khắc phục; cách tính DSAR là mô hình của lab, xem [LEGAL_NOTES](../docs/LEGAL_NOTES.md).

## Kết quả kiểm chứng

[GitHub Actions thành công](https://github.com/xuannghia2/K5-L3L4-Track2-DAY20-CanXuanNghia-2A202603805-Quality-Governance/actions/runs/47346888821) chạy commit `3b0dd4878e8b23f2cf5de80101b8e29e5601e520`: **116 test đạt, 0 lỗi, 0 skip**; D core **85/85**. OPA đạt 6 policy test và parity 20/20; DCC ghi 3 JUnit với 17 kiểm tra đạt mỗi ca; Marquez nhận 8 sự kiện, kiểm đủ 4 run UUID và đối chiếu hướng cạnh từ dữ liệu job/dataset đã lưu trong API; Pushgateway/Prometheus đọc lại Q01=1, Q03=0,9825. Bộ test trên Windows có 115 test đạt, loại riêng một test cần Docker.

Bằng chứng CI được tải nguyên trạng vào results/ (không đưa log dịch vụ tạm vào bài nộp). S11 thực hiện mô phỏng fixture như yêu cầu; chưa chạy tùy chọn Airflow thật. S5 dùng mock 0 USD; chưa chạy tùy chọn LLM live. Không tự nhận điểm bonus chính thức.
