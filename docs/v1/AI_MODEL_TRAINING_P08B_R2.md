# P08B-R2 · Kiểm chứng, huấn luyện và đánh giá

## P09A và cổng privacy theo phạm vi nghiên cứu

P09A đã đạt `LOCAL_ENGINEERING_ACCEPTED`. AWS `f6bd599` và `61682b5` được đọc lại với cùng binary, model và 4/4 asset. `AWS_PIPELINE_ACCEPTED` giữ `NOT_DEPLOYED_IN_THIS_PHASE`. [Nghiệm thu P09A](P09A_AI_INPUT_PIPELINE_ACCEPTANCE.md)

Test mở rộng đã phát hiện các alias `auth`, `pwd`, `JWT` ở phần mở rộng và `HMAC` ở cả hai khối có thể giữ thống kê phụ thuộc giá trị. Đã lọc các alias tại ranh giới feature, giữ thứ tự và chiều dữ liệu 136. Scope WAF đã khóa vẫn có prefix URI100 khớp toàn bộ 405.061 dòng, coverage 100% bốn split, 0 giao vector sáu cặp, 1.103/1.103 parity vector và 7/7 frame sai bị từ chối. Panel 706 mẫu giữ nguyên. Sau chỉnh alias có **21/21 cặp khóa nhạy cảm bất biến**. Test đầu ra riêng tư ghi 0 marker và 0 vector trong artifact tổng hợp đã quét. [Hồ sơ privacy](../../release/v1/p08b-r2-privacy-assessment.json)

Lõi URI100 vẫn cho thống kê khác nhau với văn bản tự do, gồm ca cùng hình dạng từng đổi một tọa độ. Khi vector hoặc model bị lộ, thống kê đó có thể góp phần suy luận thuộc tính hoặc tư cách thành viên. Owner đã chấp nhận rủi ro còn lại **chỉ cho nghiên cứu ngoại tuyến WAF MIT**. Cổng tổng hợp đạt 5/5 và protocol được khóa. Privacy runtime vẫn chờ P09B. [Quyết định privacy](../../release/v1/p08b-r2-privacy-assessment.json) · [Protocol](../../release/v1/p08b-r2-experiment-protocol.json)

## Kết quả R2 sau khóa

**NO_QUALIFIED_CANDIDATE.** Đã dùng 4 lượt fit, gồm HGB, một lần khôi phục HGB, Small MLP và ablation cân bằng GET/non-GET theo lớp trên MLP. Lượt HGB đầu đã fit xong nhưng lỗi kiểu boolean NumPy làm dừng ghi JSON trước khi lưu checkpoint. Lần khôi phục giữ nguyên cohort, seed, cấu hình và tiêu chí. Ba cấu hình có kết quả đều dùng toàn bộ TRAIN. Hai lượt MLP chạm giới hạn 28 epoch đã đăng ký. Protocol giữ nguyên snapshot trước fit và evidence ghi các lượt đã thực hiện. [Kết quả từng arm](../../release/v1/p08b-r2-training-evidence.json)

Bản đóng băng để đối chiếu là **MLP giảm thiên lệch**, với Platt calibration trên `CAL_FIT` và ngưỡng raw positive score **`> 0.9999261796474457`** chọn trên `CAL_OP`. FPR CAL_OP đạt 0,29% theo request và 0,74% theo component đã cap. File ONNX và checkpoint nằm trong thư mục nghiên cứu riêng ngoài Git, mode `0600`.

| Cohort | Model | TP / TN / FP / FN | Recall | Accuracy | FPR | Balanced accuracy | Brier / ECE đã calibration |
|---|---|---|---:|---:|---:|---:|---:|
| VALIDATION · 1.325 | R37 | 948 / 269 / 2 / 106 | 89,94% | 91,85% | 0,74% | 94,60% | 0,02391 / 0,02250 |
| VALIDATION · 1.325 | R2 | 656 / 263 / 8 / 398 | 62,24% | 69,36% | 2,95% | 79,64% | 0,07447 / 0,07778 |
| CAL_OP · 1.090 | R37 | 695 / 348 / 1 / 46 | 93,79% | 95,69% | 0,29% | 96,75% | 0,01365 / 0,01322 |
| CAL_OP · 1.090 | R2 | 475 / 348 / 1 / 266 | 64,10% | 75,50% | 0,29% | 81,91% | 0,02127 / 0,02117 |

Coverage trên hai cohort WAF là 100% cho cả hai model theo phép chiếu ngoại tuyến. Precision, F1, CI exact và bootstrap theo component nằm trong evidence. Kết quả theo tỷ lệ lớp của các cohort WAF đã khóa.

| Panel và phạm vi | FP trên mẫu số chung chấm được, R37 → R2 | Toàn cohort, R37 → R2 |
|---|---|---|
| Fresh SIGNED · 208 | 0/208 → 0/208 | Cả hai chấm 208/208 |
| Fresh DIRECT · 475 | 0/187 → 5/187 | 187/475 chấm, 288 abstain → 475/475 chấm, 261 FP |
| Fresh Unicode · 288 | Mẫu số chung bằng 0 | 288 abstain → 288/288 chấm, 256 FP |
| Fresh EDGE_NON_API · 23 | 0/23 → 4/23 | Cả hai chấm 23/23 |
| P07B SIGNED · 168 | 0/168 → 0/168 | Cả hai chấm 168/168 |
| P07B DIRECT · 754 | 99/438 → 100/438 | 438/754 chấm, 316 abstain → 754/754 chấm, 343 FP |
| P07B Unicode · 316 | Mẫu số chung bằng 0 | 316 abstain → 316/316 chấm, 243 FP |

P07B là tham chiếu đã tiếp xúc. So với HGB P08B cũ, R2 giảm FP trên 438 mẫu DIRECT chung từ 243 xuống 100, còn R37 là 99. Fresh đã được mở một lần sau khóa và từ đây là panel đã tiếp xúc. Notes/SR-BH tiếp tục `URI100_ONLY`. `HOLDOUT_EVALUATION_RUNS = 0`. Các tỷ lệ FP này thuộc fixture ngoại tuyến.

Python và Rust/ONNX khớp hoàn toàn trên **7.145 vector**, gồm 6.042 Development và 1.103 fixture. Sai khác tối đa checkpoint so với ONNX là `1,67e-6`, 0 lệch quyết định. Biên strict threshold trả false, false, true. 7/7 frame lỗi abstain. Benchmark cục bộ 2.000 lượt warm mỗi model dưới CPU 250 ms/s, MemoryHigh 608 MiB và MemoryMax 768 MiB. ONNX R2 **19.592 byte** so với R37 **121.554 byte**. P95 inference **16,97 µs** so với **19,35 µs**, còn p99 **127,06 µs** so với **76,22 µs**. Phép đo chỉ bao gồm inference ONNX cục bộ. [Manifest ứng viên](../../release/v1/p08b-r2-candidate-manifest.json)

P09B tiếp tục chờ mô hình đạt chất lượng, nghiệm thu privacy runtime và bản dựng pipeline được phê duyệt triển khai riêng. Hướng nghiên cứu tiếp theo cần dữ liệu gán nhãn đại diện cho method, Unicode và từng nhánh quan sát. Giữ nguyên đối chứng R37 và đăng ký tập kiểm tra chưa tiếp xúc trước vòng tiếp theo. [Handoff](../../release/v1/p09-handoff.json)

## Bằng chứng ABI v2.1 Remediation đã ghi tại `f77b717`

## Cập nhật P08B-R2 Remediation

**`BLOCKED_TECHNICAL_OR_RESOURCE` tại cổng privacy.** ABI v2.1 đã xử lý giao vector, coverage và sai khác NFC của vòng trước. Bốn trong năm điều kiện pre-fit đạt. Ba cặp giá trị riêng tư ở các khóa được bảo vệ cho vector không đổi. Tuy nhiên, thay tên giả lập trong một trường tìm kiếm làm đổi 23 tọa độ URI100. Với một cặp tên giả cùng độ dài và cấu trúc, một tọa độ vẫn thay đổi. Phần mở rộng giữ nguyên ở cả hai cặp. Projector chỉ xuất số hữu hạn và trạng thái. Thống kê của lõi giữ nguyên vẫn phụ thuộc văn bản cá nhân, do đó giao thức chưa đủ điều kiện khóa. [Bằng chứng và cổng kiểm](../../release/v1/p08b-r2-training-evidence.json)

| Checkpoint | Kết quả ABI v2.1 |
|---|---|
| CP1 | Dùng lại Parquet 405.061 dòng với SHA-256 `3653d4bedeeb7787db8712880d942d12fcfda6ad78abf185fb282bb282b1c5cd`. Không lặp blind export. P09A UI Hotfix đã nghiệm thu. Pipeline acceptance và DIRECT shadow vẫn chờ ứng viên. |
| CP2 | 136 giá trị float32 gồm 100 đặc trưng URI100 và 36 đặc trưng path/query. Prefix khớp multiset đã khóa theo từng role, component và lớp. 0 giao vector ở 6/6 cặp split. Coverage 100% trên 399.019 TRAIN, 1.325 VALIDATION, 3.627 CAL_FIT và 1.090 CAL_OP. |
| CP3 | Panel lành tính giữ nguyên 706 mẫu, 50 nhóm, 288 Unicode, 0 nhóm giao với TRAIN. Gate pre-fit thất bại ở privacy, giữ nguyên mẫu số. |
| CP4–CP6 | Dừng theo gate. 0 fit, 0 mở holdout, chưa có calibration, ngưỡng, checkpoint hoặc R2 ONNX. Không chạy hậu khóa và chưa đo latency ứng viên so với trần EC2. |
| CP7 | Readback đầu và cuối phiên khớp `f6bd599` và frontend `61682b5`. Security PID hiện hành `905527` ở cả hai lần đọc, khác PID `881845` trong bàn giao cũ. SHA-256 binary khớp manifest. Bốn asset HTTPS khớp SHA-256. R37 frozen ở `> 0.7664756774902344`, MANUAL, AUTO_BLOCK=false, 0 lease/kernel/pending. Phiên này chỉ đọc AWS. |

- **Parity và byte lỗi.** 1.103/1.103 vector Python/Rust khớp chính xác, trong đó 316/316 ca Unicode P07B chiếu được ở cả hai runtime. Bảy ca non-UTF-8 khớp số byte lỗi dự kiến. Bảy frame không hợp lệ trả abstain đúng. Phần mở rộng phân loại qua dải scalar cố định, không dùng NFC. NFD và NFC được giữ theo wire view tương ứng, nên hai cách viết tương đương về chữ có thể cho hai vector khác nhau. Parity được xác minh trên fixture, chưa phải chứng nhận toàn bộ đầu vào runtime. [Schema](../../ai-training/contracts/https-model-p08b-r2/schema.json) · [Parity harness](../../scripts/v1/p08br21_parity.py)
- **Collision.** ABI v2.1 có 507 vector lẫn nhãn và conflict floor 9.616 trên toàn bộ TRAIN. Tham chiếu URI100 là 405 và 12.366. ABI v2 trước đó có 524 và 8.745 trên 398.702 dòng chiếu được. Các kiểm tra này đo thuộc tính của biểu diễn. Chất lượng dự báo vẫn chưa được đo.
- **R37 và tài nguyên.** Requalification không đổi panel nên baseline cùng mẫu số vẫn là SIGNED 0/208 FP, DIRECT 0/187 FP trên 187/475 được chấm và 288 abstain, EDGE_NON_API 0/23 FP. Unicode 288/288 abstain ở R37, 0 abstain ở projector v2.1. Tham chiếu lịch sử P07B và Notes/SR-BH giữ nguyên. 18/18 regression Python đạt. Lượt kiểm chứng cuối chạy 48,0 giây, peak 308,9 MiB trong cgroup 2 CPU, 4 GiB, không swap. [Bằng chứng kiểm chứng](../../release/v1/p08b-r2-training-evidence.json)

Để tiếp tục, cần xác minh đầu vào đã loại hoặc thay thế văn bản có khả năng chứa PII trước **cả** lõi URI100 lẫn phần mở rộng. Cách đó thay đổi điều kiện giữ nguyên bit của prefix trên raw target, nên cần hợp đồng mới được duyệt cùng bằng chứng anti-leakage, coverage và parity mới trên toàn bộ mẫu số. P09 giữ `BLOCKED_NO_QUALIFIED_CANDIDATE`, chờ ứng viên đủ điều kiện, pipeline accounting và DIRECT shadow trong phạm vi Advisory. P08A và các release gate tiếp tục mở. [Handoff P09](../../release/v1/p09-handoff.json)

## Bằng chứng vòng trước tại `9c3b27d`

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
