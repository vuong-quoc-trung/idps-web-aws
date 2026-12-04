# P08B-R2 · Kết quả kiểm chứng trước huấn luyện

**`BLOCKED_TECHNICAL_OR_RESOURCE`.** Tách mù và admission đã hoàn thành. ABI thử nghiệm có vector trùng ở cả sáu cặp split và chỉ chiếu được 96,75% cohort Validation đã khóa. Giao thức dừng ở cổng trước fit. R37 tiếp tục phục vụ AWS và P09 vẫn chặn tích hợp ứng viên mới. [Bằng chứng tổng hợp](../../release/v1/p08b-r2-training-evidence.json) · [Manifest ứng viên](../../release/v1/p08b-r2-candidate-manifest.json)

## 1. Tách mù và đối chiếu URI100

CP1 dùng quyền Custodian mới đối với WAF Data v2 publisher TRAIN, ghim SHA-256 `3e1f8bc6e3acfccf87218fc9e5272ff2218e808d7686c6ce461335c00a7a3fd6`. Arrow giải nén ba cột trong hai row group vào RAM. Chương trình lấy đúng tọa độ allowlist trước khi đọc giá trị Python, thống kê hoặc ghi đĩa. Toàn bộ 981 tọa độ exposed holdout và 1.518.419 dòng ngoài allowlist bị loại trước các bước đó. Không dùng body, header hoặc nguồn chưa được cấp quyền. Hai file Parquet có mode `0600` trong thư mục `0700` ngoài Git. Cgroup của bước tách có swap và core dump bằng 0. [CLI tách mù](../../scripts/v1/p08b_custodian_blind_export.py) · [Manifest dữ liệu](../../release/v1/p08b-r2-data-manifest.json)

| Role | Số dòng | Âm / dương | Component | Khớp URI100 |
|---|---:|---:|---:|---:|
| TRAIN | 399.019 | 367.228 / 31.791 | 3.060 | 399.019 |
| VALIDATION | 1.325 | 271 / 1.054 | 354 | 1.325 |
| CAL_FIT | 3.627 | 1.765 / 1.862 | 166 | 3.627 |
| CAL_OP | 1.090 | 349 / 741 | 193 | 1.090 |

CLI admission nhận file tách mù qua `--custodian-file` và `--custodian-sha256`, exit `0`. File Development đã nạp có SHA-256 `3653d4bedeeb7787db8712880d942d12fcfda6ad78abf185fb282bb282b1c5cd`. Phép chiếu ngược khớp chính xác toàn bộ multiset P07 theo role, component, lớp, byte float32 và số lần xuất hiện. Roster kiểm tra từng tọa độ trước khi chiếu. Tham chiếu P07 không lưu khóa đối chiếu riêng cho từng dòng trùng trong một component. [CLI admission](../../scripts/v1/p08b_isolate_raw_development.py) · [Kiểm chứng projection](../../scripts/v1/p08br2_project.py)

## 2. ABI v2, ranh giới Unicode và cổng chống rò rỉ

`research-uri-method-shape-utf8-v2` dùng 254 đặc trưng float32 từ method và request target tại dispatch. Path và query có nhóm đặc trưng riêng. Giải mã percent một lượt, kiểm UTF-8 nghiêm ngặt và dùng NFC. Chỉ giữ đặc trưng hình dạng sau lọc các trường nhạy cảm theo các mẫu đã định. Ba fixture xác minh giá trị riêng tư tổng hợp không làm đổi vector. Việc loại trừ PII trong văn bản tự do còn `UNVERIFIED`. Cần xác minh quyền và cơ chế lọc đầu vào trước khi dùng ở runtime. [Schema ABI](../../ai-training/contracts/https-model-p08b-r2/schema.json) · [Parity harness](../../scripts/v1/p08br2_parity.py)

- **Python ↔ Rust** khớp đúng 1.089/1.089 vector hữu hạn. Cả 316/316 ca tiếng Việt/Unicode P07B chiếu thành công, so với 316 ca R37 abstain trên tham chiếu đó. Tám ca frame/UTF-8 lỗi bị từ chối đúng. Bằng chứng parity giới hạn ở fixture. Python dùng bảng NFC Unicode 15.0.0, Rust dùng 17.0.0. Trước khi fit cần đồng nhất phiên bản Unicode và kiểm thêm biên chuẩn hóa.
- **Collision** trên đúng 398.702 dòng TRAIN mà cả hai ABI chiếu được. URI100 có 405 vector lẫn nhãn, ABI v2 có 524. Tổng số mẫu thuộc lớp thiểu số trong các vector lẫn nhãn giảm từ 12.366 xuống 8.745. Đây là đại lượng của biểu diễn, không phải sai số đã đo của classifier.
- **Leakage**. Component và tọa độ tách rời theo roster. Cả sáu cặp split có 0 giao canonical và 0 giao theo phép giải mã một lượt dùng cho kiểm tra gần trùng. Tất cả có giao template và giao vector float32. Riêng TRAIN–VALIDATION trùng 84 vector, TRAIN–CAL_FIT trùng 49 và TRAIN–CAL_OP trùng 71. Session, capture/time độc lập và các dạng gần trùng ngoài phép kiểm tra trên chưa xác minh.
- **Projection coverage**. TRAIN 398.702/399.019 (99,92%), VALIDATION 1.282/1.325 (96,75%), CAL_FIT 3.580/3.627 (98,70%), CAL_OP 1.072/1.090 (98,35%). Các trường hợp projection abstain trong census thuộc `INVALID_UTF8`. Giữ chúng trong mẫu số ban đầu. Việc đưa các mẫu này ra khỏi scope sẽ cần đăng ký giao thức và báo cáo mẫu số mới riêng.

## 3. Fit, calibration và nhánh dừng

CP3 đã ghim panel lành tính. Protocol giữ seed `70437`, ngân sách tối đa bốn fit và kế hoạch CAL_FIT/CAL_OP riêng. Trạng thái `BLOCKED_PRE_FIT_ELIGIBILITY` vì điều kiện giao vector bằng 0 đã thất bại. Không có lượt fit, Platt calibration, ngưỡng R2 hoặc ứng viên khóa SHA. Giữ nguyên cohort và số liệu lớp để lần sau có thể so sánh chính xác. [Giao thức và cổng fit](../../release/v1/p08b-r2-experiment-protocol.json)

## 4. ONNX và tài nguyên

Bản Rust build offline đạt. Kiểm thử intake và evaluator hiện hữu đạt 18/18. Census đối chiếu đã hoàn thành trong 56,7 giây, peak 531,9 MiB. Panel lành tính mất 22,8 giây, peak 176,8 MiB. Các lần chạy hoàn tất chịu giới hạn 2 CPU, 4 GiB, không swap. Đây là chi phí bước chuẩn bị trên máy nghiên cứu. Chưa có ONNX R2, số đo latency hoặc benchmark ứng viên để so với 250 ms/s, MemoryHigh 608 MiB và MemoryMax 768 MiB của scorer EC2. [Bằng chứng kiểm thử và tài nguyên](../../release/v1/p08b-r2-training-evidence.json)

## 5. Panel mới và đối chứng đã tiếp xúc

Panel tổng hợp mới giữ 706 request lành tính thuộc 50 nhóm, gồm 288 ca Unicode. Loại nguyên nhóm nếu trùng request, workflow hoặc template với tham chiếu P07B, hoặc trùng canonical/vector ABI v2 với WAF TRAIN. Một nhóm bị loại theo P07B và hai nhóm theo WAF TRAIN. Panel chỉ dùng cho hồi quy và báo cáo độ phủ. Đánh giá dưới đây chấm R37 native ngoại tuyến trước fit theo cổng đã đăng ký. Không có lượt chấm R2 hậu khóa. [Builder panel](../../scripts/v1/p08br2_fresh_benign.py) · [Manifest panel](../../release/v1/p08b-r2-data-manifest.json)

| Nhánh | Tổng | R37 SCORED | R37 ABSTAIN | FP / scored | CI exact 95% của FPR |
|---|---:|---:|---:|---:|---:|
| SIGNED | 208 | 208 | 0 | 0/208 | 0%–1,76% |
| DIRECT | 475 | 187 | 288 | 0/187 | 0%–1,95% |
| EDGE_NON_API | 23 | 23 | 0 | 0/23 | 0%–14,82% |
| Unicode, nằm trong DIRECT | 288 | 0 | 288 | Chưa xác định | Chưa xác định |

Panel mới tập trung vào luồng nghiệp vụ hợp lệ tổng hợp. Bootstrap theo nhóm cho kết quả `[0, 0]` ở các nhánh đã chấm vì không có FP quan sát. Khoảng exact và cận cho tỷ lệ nhóm có FP được giữ trong evidence để thấy giới hạn của mẫu hữu hạn. P07B 50 nhóm đã tiếp xúc có 934 mẫu. R37 và HGB vòng trước đều 0/168 FP ở SIGNED. DIRECT có 438 mẫu chấm được, R37 99 FP, HGB 243 FP, cùng 316 Unicode abstain. Hai panel có mục đích và độ khó khác nhau.

WAF Development lưu lại kết quả R37 của P08B trên mẫu số đã khóa. VALIDATION có TP/TN/FP/FN `948/269/2/106`, Recall 89,94%, Accuracy 91,85%, FPR 0,74% và Balanced Accuracy 94,60%. CAL_OP có `695/348/1/46`, Recall 93,79%, Accuracy 95,69%, FPR 0,29% và Balanced Accuracy 96,75%. Brier/ECE trên score thô tương ứng `0,02936/0,04784` và `0,01751/0,04484`. Các ước lượng và CI của R37 được liên kết để đối chiếu sau này. Notes/SR-BH hiện chỉ có vector URI100 dùng làm chẩn đoán, thiếu đường chiếu lại ABI v2 theo quyền nguồn. Holdout evaluation `0`. [Baseline P08B và khoảng tin cậy](../../release/v1/p08b-training-evidence.json)

## 6. AWS và điều kiện bàn giao

Readback `2026-12-04T06:30:31Z` khớp Security PID `881845` và binary `a9068119bb9b976440de1fd6aa2d1c72f3fe4e50e30dc6c95424878e6aaf5146` của `f6bd599`. R37 checksum `91fe8bad280f7c103adc3601579e350fccd1e3b0de65d43c062aec5b34e60aff`, `> 0.7664756774902344`, Advisory tối đa `ALERT`. `MANUAL`, `AUTO_BLOCK=false`, 0 lease, 0 kernel entry, 0 pending job. Registry 59/58 theo baseline đã nghiệm thu P05RQ-01. Phiên này chỉ đọc AWS. [Readback R2](../../release/v1/p08b-r2-training-evidence.json) · [Serving baseline](../../release/v1/p05-rq01-serving.json)

Mở lại từ CP2 khi ABI mới chứng minh giao vector bằng 0 và đạt ít nhất 99% coverage trên cohort đã đăng ký. Nếu cần embargo, tách theo toàn bộ component với quy tắc được duyệt trước và công bố lại support. Đồng nhất dữ liệu chuẩn hóa, xác minh privacy và requalify fresh panel trước khi khóa fit. P09 cần ứng viên qua post-lock cùng tuyến nhập dữ liệu có provenance và phương án DIRECT shadow giữ nguyên quyền Advisory. P08A giữ blocker dữ liệu Rule riêng. G03, G06, G07 public, G10–G11, G13 và G15 tiếp tục mở. [Handoff R2](../../release/v1/p08b-r2-handoff.json) · [Handoff P09](../../release/v1/p09-handoff.json)
