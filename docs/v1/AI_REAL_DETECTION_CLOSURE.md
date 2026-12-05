# AI Real Detection Closure

## 1. Dữ liệu đại diện và chống rò rỉ

**G06 vẫn mở.** AI Native Development và G06 Holdout đều có **0 benign và 0 positive được tiếp nhận**. `APP_NATIVE_EVAL` thiếu toàn bộ mức tối thiểu 1.000 benign và 500 positive. Chưa có số liệu theo nhánh, Unicode hoặc họ tấn công trên tập độc lập. Không có tập đủ điều kiện để niêm phong hoặc kiểm tra rò rỉ. Phiên này có 0 lượt fit mới và 0 lượt mở hoặc đánh giá WAF Exposed Holdout. [Data admission](../../release/v1/p12-admission-evidence.json)

| Tập V3 đã khóa, chỉ dùng tham chiếu | Tổng | SIGNED | DIRECT | Unicode | Phạm vi |
|---|---:|---:|---:|---:|---|
| Benign-Adapt | 1.876 | 324 | 1.552 | 1.160 | TRAIN 1.333, CAL_FIT 235, CAL_OP 308 |
| Benign-Unseen tổng hợp | 1.748 | 1 | 1.747 | 0 | 61 template, Kish 55,91; công cụ chẩn đoán |
| APP_NATIVE_EVAL được tiếp nhận | 0 | 0 | 0 | 0 | Chưa có artifact hai lớp đủ điều kiện |

Đã đối chiếu SHA-256 và mode `0600` của bốn artifact benign V3. Audit V3 ghi 0 trùng exact, canonical và template giữa tập tổng hợp mới với Adapt, P07B, R2 Fresh, R3 Fresh và WAF Development. Cả 36 template tìm kiếm Unicode theo hợp đồng route hiện tại đã có trong các panel đó. Từ vựng khác có thể tạo thêm request mới trên cùng template. Nó không tăng số template độc lập. Cấu hình SIGNED hiện chỉ nhận route cố định và truy vấn danh mục theo số, nên truy vấn tìm kiếm Unicode đi DIRECT. [Evidence V3](../../release/v1/ai-fix-v3-evidence.json) · [Hợp đồng gateway](../../security-web/deploy/aws-r48/gateway.py)

## 2. Bảy tiêu chí nghiệm thu

| # | Tiêu chí | Trạng thái | Bằng chứng |
|---|---|---|---|
| 1 | Recall APP_NATIVE_EVAL ≥85% | BLOCKED | Chưa có mẫu dương độc lập đủ điều kiện |
| 2 | Accuracy APP_NATIVE_EVAL ≥85% | BLOCKED | Chưa có tập hai lớp đủ điều kiện |
| 3 | FPR ≤1% riêng SIGNED, DIRECT và Unicode | BLOCKED | Chưa có panel native độc lập có đủ cả ba nhóm |
| 4 | Scoring coverage ≥99% | FAIL_BASELINE | Lab 30/60 trên hai nhánh. AWS 471/1.021 request API ghi nhận, 46,13%. DIRECT chưa được chấm |
| 5 | 0 request mất không giải thích được | PARTIAL | Lab đối soát 60/60 đến edge/journal. AWS không thiếu kết quả trong SIGNED đã quan sát; chưa đo được chênh lệch từ client tới edge ở production |
| 6 | 100% cảnh báo đủ điều kiện qua DB, API, Chromium | PARTIAL | Fixture số V2 đạt 2/2 trên SHA đang phục vụ. Cohort lành tính mới có 0 điểm vượt ngưỡng, nên không có mẫu số để nghiệm thu giao cảnh báo |
| 7 | Phát hiện E2E có ground truth trên local và AWS | BLOCKED | Chưa có đánh giá dương tính local hoặc probe production |

WAF Validation lịch sử của R37 đạt Recall 89,94% (CI 95% 87,97–91,69%), Accuracy 91,85% (90,24–93,27%) và FPR 0,74% (0,09–2,64%). V3 khóa đạt Recall **54,46%** (CI exact 95% 51,40–57,50%), Accuracy **63,77%** (61,12–66,37%) và FPR **0/271** (0–1,35%). V3 chấm 1.325/1.325 mẫu Validation. P07B là tham chiếu đã tiếp xúc. R37 SIGNED có 0/295 FP (CI exact 0–1,24%) và DIRECT ASCII có 99/438 FP trên tập con ghép cặp (CI exact 18,77–26,81%). V3 có 0/295 FP SIGNED (0–1,24%), 0/779 FP DIRECT (0–0,47%) và chấm toàn bộ 316 Unicode. Trên R3 Fresh, R37 abstain 960/960 Unicode nên FPR không xác định; V3 chấm 960/960 và ghi 0 FP (CI exact 0–0,38%). Các mốc này có provenance riêng, do đó không suy ra chất lượng triển khai mới hoặc chất lượng theo họ tấn công trên Student Web. [Evidence V2](../../release/v1/ai-fix-v2-evidence.json) · [Evidence V3](../../release/v1/ai-fix-v3-evidence.json)

## 3. Kiểm chứng cục bộ và AWS

Lab loopback riêng dùng NGINX 1.28.3, gateway thực, R37 đóng băng và Student contract stub. Client khớp chính xác 60/60 bản ghi edge bằng cổng TCP nguồn và method. Có 36 GET, 12 POST, 6 PUT, 6 DELETE. Upstream nhận đúng 12 body JSON lành tính. R37 chấm 30/30 SIGNED, 0 vượt ngưỡng (CI exact 0–11,57% cho các control SIGNED). 30 DIRECT ngoài scope, trong đó 12 query Unicode. SQLite có 30 receipt, 0 trường vector/raw được dò và 0 outbox chờ. Phép đo đi tới journal. Bằng chứng DB/API/Chromium cho đường ALERT được bảo lưu từ fixture số V2 trên đúng SHA serving. Hai phép đo là bằng chứng plumbing, chưa đủ cho bài E2E 40 dương tính và 60 benign độc lập. [Harness loopback](../../scripts/v1/ai_real_benign_loopback.py) · [Công cụ đối soát](../../scripts/v1/ai_real_detection_accounting.py)

Readback AWS lúc 08:02:36 ICT ngày 05/12/2026 xác nhận Security chạy `b78ad3c`, PID `996913`, SHA-256 `9d07b762bb45014c1e4cff53419ae7362a06c9a658c442d95869ae1dd5d95578`. Tám dịch vụ active. R37 PID `918328`, ONNX `91fe8bad…`, ngưỡng `> 0.7664756774902344` và SIGNED Advisory. SQL đang phục vụ ghi 471/471 SIGNED chấm, 0 trên ngưỡng và 550 DIRECT ngoài phạm vi trong cửa sổ 24 giờ. Không có nhãn ground truth cho cửa sổ này. RAM peak 39,80 MiB. Mẫu CPU ba giây là 1,80 ms/s trên quota 250 ms/s. SQLite 0/1.440 vector và 0 khóa nhạy cảm trong danh sách kiểm tra, outbox rỗng. WS-09 giữ checksum, mode `0600`. `MANUAL`, `AUTO_BLOCK=false`, 0 lease, kernel entry, pending job. [Evidence tổng hợp](../../release/v1/ai-real-detection-evidence.json)

## 4. Quyết định phát hành

**FAIL_CLOSURE.** Giữ nguyên runtime. Lượt này chỉ kiểm tra AWS đọc và không gửi probe. Chưa có ứng viên mới để mở DIRECT, thay ABI production hoặc chạy nghiệm thu toàn bộ. Công cụ đối soát dùng roster độc lập, phân biệt mất kết quả với ngoài scope, yêu cầu ≥99% trên từng nhánh và so khớp một Alert ID từ DB qua API tới Chromium. 11/11 kiểm thử metadata trơ đạt, gồm nhóm rỗng, dữ liệu mâu thuẫn, request chưa chấm và Alert ID lớn. Khi có kết quả model theo nhãn độc lập, có thể dùng lại [evaluator G06](../../scripts/v1/p07_evaluate.py) và công cụ đối soát mà giữ nguyên tiêu chí.
