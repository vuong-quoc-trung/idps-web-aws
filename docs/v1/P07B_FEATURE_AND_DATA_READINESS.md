# P07B · Feature and data readiness

**ACCEPTED_SCOPED.** Có đủ dữ liệu lưu trữ để chuẩn bị nghiên cứu ABI URI, method, Unicode và shape vượt URI100. Bộ kiểm thử lành tính và giao thức P08B đã cố định SHA-256. URI Unicode trên leg signed nằm ngoài hợp đồng AWS hiện hành. Thay đổi phạm vi đó cần quyết định riêng. [Evidence P07B](../../release/v1/p07b-feature-data-evidence.json) · [Giao thức P08B](../../release/v1/p08b-experiment-protocol.json)

## CP1 · Dữ liệu gốc và ABI khả thi

| Nguồn | Bằng chứng đã đọc | Vai trò đã duyệt và giới hạn |
|---|---|---|
| WAF Data v2 publisher TRAIN | Parquet footer có **1.924.461** dòng và cột `method`, `url`, `protocol`, `headers`, `body`, `label` kiểu string. SHA-256 `3e1f8bc6e3acfccf87218fc9e5272ff2218e808d7686c6ce461335c00a7a3fd6` khớp R25. Audit gốc ghi 1.924.460 dòng có header và 77.823 dòng có body | **FULL_RAW_REQUEST_AVAILABLE** ở archive publisher TRAIN. Quyền theo hồ sơ R25 giới hạn vào publisher development. Trước khi reproject, phải tái lập mapping dòng gốc → component → vai trò phát triển và loại exposed rows. Cột dạng chuỗi không chứng minh đủ byte on-wire |
| Ma trận P07 WAF Development | NPZ riêng ngoài Git, mode `0600`, SHA-256 `2e5654b773792602d5295f8dc810ada98dca6d6fb7eca5ce13d571ad5c2afff3` | URI100 số cho TRAIN, VALIDATION, CAL_FIT và CAL_OP. Giữ nguyên split. Là đường dự phòng nếu không chứng minh được mapping từ archive raw |
| Notes | Parquet TRAIN 11.949 dòng với `text` và `label`. Projector Notes đã định nghĩa parser request line, method, target, headers và body từ `text`. NPZ chuyển nguồn có 2.019 vector × 100 | Chỉ `TRANSFER_DIAGNOSTIC`. Nhãn tổng hợp giữ nguyên. NPZ đã khóa dùng được khi ABI tương thích. Archive gốc cần quyền đúng mục đích và mapping trước khi dùng ABI mới |
| SR-BH | CSV gốc có method, target, protocol, nhóm header, body và status/phản hồi tách riêng. NPZ chuyển nguồn có 36.282 vector × 100. Parquet sample có lineage, nhãn và structured projection | Chỉ `TRANSFER_DIAGNOSTIC`. Giữ nhãn CAPEC/Normal. Không nhập dữ liệu raw vào panel P07B |
| R27 | Admission và lineage graph đã kiểm checksum và schema. Giữ sáu target policy, ba nhóm workflow, cùng digest cho primary view, actor/session/campaign | Nghiên cứu policy riêng. Chưa có artifact raw độc lập đủ điều kiện cho bài toán anomaly WAF/native. Machine oracle của R27 không chuyển thành nhãn attack intent |

Các phép kiểm tra đọc footer, header CSV, trường metadata và checksum. Không xuất giá trị raw trong báo cáo. [Hồ sơ nguồn R25](../../ai-training/contracts/development-bulk-v1/r25-sources.json) · [Profile R27](../../ai-training/contracts/native-independent-r27/admission-profile.json) · [Audit nguồn chi tiết](../../release/v1/p07b-feature-data-evidence.json)

- **A và B tại dispatch.** ABI nghiên cứu khóa method, Unicode được chuẩn hóa có giới hạn, path/route/query shape. R37 có 405 vector mixed-label trong WAF FIT theo P06. P08B sẽ đo lại collision và minority conflict floor với split đã khóa để biết ABI mới có giảm mâu thuẫn hay không. P07B chưa chạy fit hay mở exposed holdout.
- **C tại dispatch.** Content-Type group, độ dài thô và header allowlist có thể nghiên cứu khi có bằng chứng nguồn phù hợp và parity. R37 hiện nhận method và target, vì vậy những trường này nằm ngoài ABI ứng viên đã khóa. Không lấy header chứa định danh, cookie, credential hoặc raw body để làm feature.
- **D sau phản hồi.** HTTP status, latency và Audit outcome chỉ thuộc hậu kiểm/oracle khi có căn cứ. Không được đưa vào feature ở dispatch. [P06 RCA](AI_ROOT_CAUSE_ANALYSIS_P06.md) · [Observation scope](../../contracts/observation-scope-v1.json)

## CP2–CP3 · Benign corpus, quyền riêng tư và leakage

Đã dựng **1.086** request ngoại tuyến. **1.081** ca theo route nghiệp vụ hoặc giao diện hiện có, trừ bốn parser-only và một mock login. Có **58 nhóm thiết kế** trong 1.081 ca. Bộ đầy đủ có 61 nhóm. Số mẫu hiệu dụng bảo thủ theo nhóm workflow là **45,99**, tính bằng `(Σ n_g)² / Σ n_g²`. Theo cấu trúc template của cả corpus, số mẫu hiệu dụng là **13,64**, với 50 template và tỷ lệ dùng lại template **95,40%** theo `1 - unique / total`. Có 0 trùng canonical request và 902 near key. Đây là các nhóm được thiết kế trong lab. Số nhóm độc lập đủ điều kiện production là **0**.

| Scope | Tổng | URI Unicode |
|---|---:|---:|
| SIGNED | 295 | 0 |
| DIRECT | 779 | 316 |
| EDGE_NON_API | 12 | 0 |

Bao phủ GET, POST, PUT, DELETE, HEAD, OPTIONS, phân trang, tìm kiếm và filter nhiều tham số, POST/PUT JSON theo DTO, ký tự học thuật, chuỗi gần biên, vòng đời phiên mô phỏng và 401/403 có chủ đích. Form và Multipart được kiểm trên parser fixture riêng. Mock login không chứa credential. Response và trạng thái phiên là oracle đã khai báo, chưa phải kết quả chạy Java hay xác thực tài khoản thật. Gateway hiện chỉ ký route chính tắc hoặc phân trang dạng số. Vì vậy **316 URI Unicode đều thuộc direct**, gồm hành vi UTF-8 sau khi giải mã percent-encoding. Không đổi hợp đồng để tạo ca signed Unicode. Tỷ lệ direct 51,77% đã ghi trong P06 là phạm vi observation, chưa có nhãn để suy ra tỷ lệ bỏ sót.

Hai file nén tái lập byte-for-byte, **2.172 dòng lineage v2** cho G03/G06. Catalog giữ `SYNTHETIC_LAB_BENIGN_CONFIRMED` và `REGRESSION_AND_FP_CONTROL`, workflow, method, scope và digest. Không commit raw URI, request body, credential, IP, token, cookie hoặc dữ liệu sinh viên thật. Toàn bộ P07B là FP/benign control. **0 ca adaptation hoặc training** được cấp vai trò. [Artifact và checksum](../../release/v1/p07-dataset-manifest.json) · [Builder](../../scripts/v1/p07b_build_benign_corpus.py)

- **WAF và transfer.** Đối chiếu cặp panel với exact vector URI100 trên bốn split WAF, Notes và SR-BH cho kết quả 0 overlap với nhau. Trong 770 request P07B có vector, 2 trùng vector SR-BH và 0 trùng WAF hoặc Notes. So với fixture P07, tìm thấy giao exact, near và template trong phạm vi biểu diễn chuẩn hóa của các fixture. Embargo cả **11 nhóm** đã có giao theo các phép kiểm đó. Còn **50 nhóm**, gồm 168 signed, 754 direct và 12 edge/non-API. Đây là tập đối chứng tách theo bằng chứng hiện có. Các chiều raw/session/source/template xuyên publisher chưa xác minh do không có lineage so sánh chung.
- **Khóa vai trò.** Không dùng tập benign để chọn mô hình, hiệu chỉnh hay chọn ngưỡng. Làm lại kiểm tra exact/vector và bridge theo ABI mới trước khi xem kết quả FP ứng viên. Giữ Notes/SR-BH đúng nhãn và vai trò chuyển nguồn. Holdout đánh giá **0 lượt**. 13 test Python đạt, gồm 7 test P07 và 6 test P07B về scope, privacy, lineage và anti-leakage.

## CP4 · Frozen baselines và protocol

| Leg | Đủ điều kiện ở cấu hình hiện tại | Scored ngoại tuyến | Abstain Unicode ngoại tuyến | Vượt ngưỡng ngoại tuyến | Min / p50 / p95 / Max |
|---|---:|---:|---:|---:|---|
| SIGNED | 295 | 295 | 0 | 0 | 0,10763 / 0,14176 / 0,21098 / 0,24448 |
| DIRECT | 0 | 463 | 316 | 99 | 0,12652 / 0,51970 / 0,91838 / 0,94083 |
| EDGE_NON_API | 0 | 12 | 0 | 1 | 0,06630 / 0,19718 / 0,70284 / 0,89852 |

Signed 0/295 có exact 95% CI **0–1,24%**. Group bootstrap cho 0–0% vì không có FP quan sát trong 16 nhóm đã chấm. Cận trên exact cho xác suất **một nhóm có ít nhất một FP** là **20,59%**, với đơn vị là nhóm thay vì request. Chưa thể khẳng định đạt trần FPR 1%. Direct 99/463 là **21,38%** trong số ca chấm được ngoại tuyến với cluster-bootstrap **4,85–40,12%**. Đây là rủi ro khi nghiên cứu mở scope, chưa phải FP trên AWS. Điểm đều theo R37 frozen và toán tử `>`. Ngưỡng không đổi.

**Rule baseline.** Suricata 8.0.3 nạp 26 luật Post-TLS, 0 lỗi và 0 bỏ qua. Đối soát **1.074/1.074** HTTP transaction API với **0 cảnh báo**. Bốn ca Form/Multipart parser-only trả đúng giao dịch, 0 cảnh báo. Rust/PostgreSQL cô lập đạt hai bài regression hiện hữu. NGINX có **0/3** FP trên bản ghi benign và đối chứng metadata riêng. Student Audit có **0/8** FP và giữ tám event duy nhất sau replay. Hai mẫu số Rust là fixture riêng với corpus Suricata. [Số liệu baseline và kiểm thử](../../release/v1/p07b-feature-data-evidence.json)

**Giao thức P08B.** Khóa tối đa hai họ mô hình HGB và MLP nhỏ, một ablation URI100 và một full fit với seed cố định. Chọn trên VALIDATION, hiệu chuẩn trên CAL_FIT, chọn ngưỡng trên CAL_OP. Dùng Notes/SR-BH sau khi khóa ứng viên trong phạm vi ABI và quyền sử dụng. Quota runtime 250 ms/s CPU, MemoryHigh 608 MiB và MemoryMax 768 MiB. Ngân sách offline 180 phút, hai core và 4 GiB. Pin mapping, lineage, parity Python/Rust/ONNX và chặn leak trước fit. Mục tiêu nghiên cứu Recall/Accuracy ≥85%, FPR ≤1%, Balanced Accuracy ít nhất bằng R37 và coverage ≥99% trong scope đã đăng ký. Báo point estimate và CI 95% riêng. Chỉ đánh giá G06 khi có holdout độc lập đủ điều kiện và khóa chung ứng viên theo protocol P07. [Protocol đã đăng ký](../../release/v1/p08b-experiment-protocol.json)

## CP5 · AWS readback và bàn giao

Đọc lại AWS lúc **04:36:01 UTC 04/12/2026**. Serving `f6bd599`, PID `881845`, SHA-256 `a9068119bb9b976440de1fd6aa2d1c72f3fe4e50e30dc6c95424878e6aaf5146`, ruleset SHA khớp baseline. ONNX R37 `91fe8bad…`, ABI URI100, threshold `0.7664756774902344` với toán tử `>`, Advisory tối đa ALERT. Prevention `MANUAL`, `AUTO_BLOCK=false`, **0 lease, kernel entry và pending action**. Không huấn luyện, triển khai hoặc thay đổi AWS trong P07B.

P08B **sẵn sàng cho Owner khởi động trong phạm vi nghiên cứu**, với guard mapping raw và fallback URI100. P08A được bảo lưu và chờ panel Rule hai lớp đã duyệt. G03, G06, G07 public, G10–G11, G13 và G15 giữ mở. [Handoff P08B](../../release/v1/p08b-handoff.json) · [Handoff P08A](../../release/v1/p08a-handoff.json)
