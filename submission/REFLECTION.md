# Phản tư kỹ thuật

Can Xuan Nghia · MSSV 2A202603805 · 04/12/2026

| Nội dung | Ghi nhận |
|---|---|
| Một quyết định kỹ thuật đã đổi sau phép kiểm. Ghi tên phép kiểm và thay đổi. | `test_decide_matrix_8_requests` phát hiện req-04 thiếu vùng đang được cho phép. Codex sửa PDP để yêu cầu vùng request khớp vùng principal tin cậy; thiếu vùng trả REGION_DENIED, không có SQL. Trước đó sửa tên tài nguyên chính sách thành orders_agent theo giao diện, khác tên view SQL serving.orders_agent. Bộ core sau sửa đạt 88 test. |
| Một giới hạn còn lại và tình huống ảnh hưởng đến kết quả. | Detector theo mẫu chỉ được đo trên dữ liệu tổng hợp công khai (78 span, không lỗi); ghi chú có PII sai định dạng hoặc ngoài ba loại có thể bị bỏ sót. Mask email không phải khử nhận dạng hoàn toàn. Lab dùng gateway giả lập: triển khai thật cần chặn agent truy cập tệp DuckDB/bảng gốc ở lớp quyền hệ thống. Chưa chạy GitHub Actions trên máy chủ, dữ liệu thật, stretch S1–S14 hoặc kiểm chứng hiểu bài của học viên. |
| Mức dùng AI theo RULES, công cụ và phần đã dùng nếu có, cùng cách tự kiểm. | Có dùng AI để sinh mã và văn bản: OpenAI Codex đọc hướng dẫn/test công khai, triển khai CP1–CP5, SQL, workflow CI, nhãn cột, soạn REPORT và REFLECTION từ kết quả chạy. Theo yêu cầu tiếp tục hoàn thành của người dùng sau khi đã thông báo xung đột, áp dụng quyền hỗ trợ sinh mã tại RULES.md thay cho giới hạn không viết lời giải ở AGENTS.md; nội dung này không phải xác nhận ngoại lệ từ giảng viên. Codex tự kiểm bằng run.py test, run.py all, evaluate.py, submit-check, labkit và chạy lại từ clone cục bộ sạch; không sửa frozen/test/fixture, không tạo kết quả bằng tay và chỉ dùng dữ liệu tổng hợp. Học viên cần kiểm chứng và giải thích nội dung theo trách nhiệm trong RULES; chưa ghi nhận lượt tự kiểm độc lập của học viên. |

## Tái tạo

Trong PowerShell tại thư mục repo (uv 0.13.10, Python 3.12.16):

```powershell
$env:PYTHONUTF8 = "1"
uv sync --locked
.\.venv\Scripts\python.exe check_setup.py
.\.venv\Scripts\python.exe run.py test
.\.venv\Scripts\python.exe run.py all
.\.venv\Scripts\python.exe evaluate.py
.\.venv\Scripts\python.exe run.py submit-check
.\.venv\Scripts\python.exe -m labkit
```

Core được hoàn thành; stretch là phần tùy chọn chưa thực hiện. Điểm D công khai 85/85 không bao gồm 15 điểm báo cáo do giảng viên chấm và không phải điểm chính thức.
