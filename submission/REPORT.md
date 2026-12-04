# Báo cáo công bố orders

Can Xuan Nghia · MSSV 2A202603805 · Track 2 · Day 20 · 04/12/2026

## R1 · Chất lượng và đối soát

Nguồn số liệu: `results/quality.json` (`integration`), `results/integration.json`, `results/gate.json` (`hold.order_diffs`); sinh bằng `python run.py all`.

Q01–Q06 lần lượt có số đơn vị lỗi/mẫu số và action: 32/4054 HOLD, 8/2000 HOLD, 9/4252 QUARANTINE, 27/4252 QUARANTINE, 162/4090 WARN, 60/4252 PASS. Q05 và Q06 có severity WARN; Q06 vẫn PASS vì tỷ lệ đạt 98,59% vượt ngưỡng 95%, còn thông báo lần nhận muộn là WARN. Đổi action lỗi thành HOLD sẽ chặn lô đang chỉ có replay hoặc chậm trong mức dung sai, giảm khả năng công bố; nâng cả ngưỡng Q06 lên 100% sẽ chặn lô này. Gold so theo `(cutoff_utc, order_date_utc, region, currency)` để không bù trừ sai lệch giữa nhóm: O-1042 có 240.000 VND ở Silver nhưng ứng viên ngây thơ là 480.000 VND, nên giữ `gold-prev`. Sau phục hồi, tích hợp cách ly 107 lần nhận, loại 150 replay và công bố Gold 1.630 đơn paid, 358.429.000 VND trên 42 nhóm.

## R2 · Nguồn đối chứng

Nguồn số liệu: `results/quarantine.jsonl`, `data/integration/order_events.jsonl#L817`, `data/integration/payments_ledger.csv`.

Đơn O-00141/source_seq 2 có amount 261.500 VND và status paid: số nguyên không âm, trạng thái hợp lệ nên qua Q04. Ledger cùng khóa ghi 261.000 VND, chênh 500 VND; Q01 cách ly lần nhận `orders:0:816` với mã `ACCURACY_MISMATCH`. Validity chỉ kiểm miền và kiểu, không chứng minh giá trị đúng nghiệp vụ. Hệ thật cần sổ thanh toán độc lập đã đối soát, cùng khóa nguồn và phiên bản/cutoff, có chủ sở hữu xử lý trường hợp thiếu hoặc lệch đối chứng.

## R3 · Hợp đồng và RACI

Nguồn số liệu: `results/ci/{results.xml,summary.json}`, `contracts/ownership.yaml`.

Đổi tên ở 1.5.0 bị BLOCK/BREAKING_REQUIRES_MAJOR; 2.0.0 chưa duyệt bị BLOCK/MISSING_CONSUMER_APPROVAL, cả hai chưa chạy fixture. Candidate major đủ phê duyệt đúng phiên bản và SHA-256 nhận PASS/MIGRATION_VERIFIED với fixture PASS. Đề xuất chuyển sang 2.0.0, duy trì alias hai cột trong 30 ngày và chỉ bỏ alias khi ba consumer xác nhận chuyển đổi; đây là đề xuất, chưa phải phê duyệt vận hành. RACI theo registry: orders_owner=A duy nhất; orders_steward và platform_custodian=R; privacy_officer cùng revenue_dashboard, cancel_training_set, orders_agent=C, trong đó cả ba consumer phải duyệt đúng candidate; S10 áp charter SEV1 của INC-20: orders_owner quyết định, data_council duyệt ngoại lệ, hạn 07:40Z và thông báo cancel_training_set. Workflow chạy CLI/registry từ base, đọc candidate/migration/rows từ head và luôn tải JUnit; S2 đo được DCC breaking=1, ci=0 và 17 kiểm tra đạt ở mỗi ca, vì DCC không thực thi registry phê duyệt của core.

## R4 · Lineage và độ phủ

Nguồn số liệu: `results/lineage/deck/events.jsonl`, `results/lineage/{deck,full}/impact.json`.

Run normalize_orders trong deck là `7924f02e-8cad-5692-bb04-7b3993fccb16`, cũng được gắn vào `_ol_run_id` của Silver. Đường phụ thuộc: `source.orders/status → bronze.order_events/after.status → silver.orders/status → serving.orders_agent/order_status`. Deck quan sát 2/3 cạnh nên tác động từ source tới view là POSSIBLE_IMPACT, trong khi từ Bronze tới view đã CONFIRMED_IMPACT. Cần START và COMPLETE cùng job/run cho bước nguồn→Bronze, với columnLineage trong output COMPLETE; ca full có đủ 3/3 và xác nhận toàn đường. Chỉ vòng đời thành công thuộc tập run của lô góp cạnh; ca HOLD phát FAIL và không công bố output Gold.

## R5 · Quyền đọc và lưu giữ

Nguồn số liệu: `results/{audit.jsonl,access.json,pii.json}`, [LEGAL_NOTES](../docs/LEGAL_NOTES.md).

req-01 ALLOW_REGION cho agent_north đọc một hàng NORTH bằng một truy vấn; req-03 REGION_DENIED khi yêu cầu SOUTH, trả rỗng và không chạy SQL. Detector trên fixture công khai có TP=78, FP=0, FN=0, precision=recall=1, không quan sát lỗi nhưng chưa chứng minh bao phủ dữ liệu thực tế. Nhãn restricted cho tên/email/phone/national_id và projection cố định vẫn hạn chế đọc khi detector bỏ sót; view che email, harness che span ghi chú và PDP lọc vùng, song mã đơn/email đã che vẫn có thể liên kết lại. Theo LEGAL_NOTES, Luật 91/2025/QH15 Điều 2 khoản 1,11 và Điều 3 khoản 2–4, cùng Nghị định 356/2025/NĐ-CP Điều 3 khoản 1,7,11 và Điều 9 khoản 2 b–c đặt yêu cầu bảo vệ dữ liệu định danh/liên kết và lưu theo mục đích ([Luật](https://vanban.chinhphu.vn/?docid=214590&pageid=27160), [Nghị định](https://vanban.chinhphu.vn/?docid=216387&pageid=27160&typegroupid=4)). Đề xuất quarantine tối đa 30 ngày phục vụ đối soát/replay, xóa sớm khi xong mục đích; ngoại lệ cần người có thẩm quyền/pháp chế duyệt, và hồ sơ vi phạm thuộc Điều 29 khoản 1 phải tách riêng với hạn tối thiểu 5 năm sau khắc phục, không áp hạn đó cho mọi hàng quarantine.
