# P05 · Chất lượng luật phát hiện

**Cập nhật 04/12/2026.** AWS hiện phục vụ `f6bd599`. P05RQ-01 đã đóng đối với luồng cập nhật episode. Các mục A–E ghi baseline và quyết định tại đợt tối ưu trước cutover. [Serving manifest](../../release/v1/p05-rq01-serving.json)

## A. Baseline Quality

AWS được đọc lại lúc **09:06 ICT ngày 04/12/2026**. Runtime Security Web khớp commit `e2eca6f`, hai website trả HTTPS 200 và tám dịch vụ active. Danh mục có **59 định danh, 58 enabled** gồm 26 Suricata, 13 NGINX và 19 Student Audit. Receipt Suricata 8.0.3 thuộc đúng PID và invocation đang chạy, ghi 26 luật nạp, 0 lỗi và 0 bỏ qua. SID 1000001 vẫn tắt theo kiến trúc Post-TLS. NGINX và Student Audit nằm trong binary đã đối chiếu checksum. Số định danh có alert mới trong PostgreSQL từ mốc nghiệm thu baseline `2026-12-03T18:03:07Z` đến readback là 0. Cohort lưu trước mốc này có alert; dữ liệu đó chưa có nhãn chất lượng độc lập. [Bằng chứng runtime và đối chiếu 59 định danh](../../release/v1/p05-rule-quality-evidence.json)

Sensor Post-TLS thấy HTTP Student API trên hai nhánh loopback. Một sample stats ghi 28 gói, 1 HTTP transaction, 0 kernel drops và 0 reassembly gap. Đây là counter gần nhất của invocation và có đơn vị khác Request ID. Kết quả khả dụng theo luật giữ **23 applicable, 3 not applicable, 1 unverified**. Nghiệm thu G03 còn yêu cầu đo riêng quan sát được bao nhiêu ca có nhãn, bao nhiêu ca quan sát được phát hiện và bao nhiêu ca đầu vào có cảnh báo chính xác đầu cuối. [Hợp đồng điểm quan sát](../../contracts/observation-scope-v1.json) · [Inventory Suricata](SURICATA_RULE_INVENTORY.md)

## B. Confirmed Issues, Iterations & Selective Rule Expansion

**P05RQ-01 · HIGH · Sửa cục bộ.** Khi một episode Student Audit nhận thêm sự kiện trong cửa sổ, hai detector cập nhật `security_alerts.evidence.request_id` từ sự kiện mới. `detector_alert_links` tiếp tục giữ Request ID gốc, hoặc giữ trạng thái chưa có link. JSON kỹ thuật vì vậy có thể mô tả sai request kích hoạt. Truy vấn đối soát `evidence.request_id IS DISTINCT FROM detector_alert_links.request_id` ghi **25/30** cảnh báo `APP-*` còn lưu có sai lệch tại thời điểm đọc, gồm APP-1002 **7/8**, APP-1005 **11/14** và APP-1018 **7/7**. APP-1015 **0/1**. Đây là lỗi lưu bằng chứng. Bản ghi này giữ riêng chỉ số FP/FN của detector. [Truy vấn và số liệu](../../release/v1/p05-rule-quality-evidence.json)

Vòng **1/5** giữ link đã lưu trong chính giao dịch cập nhật episode. Nếu không có link hợp lệ, trường JSON giữ `null`. Cách đếm, severity, điều kiện mở episode, schema, API contract, Hybrid và quyền thực thi giữ nguyên trong bản sửa. Revision nguồn Student Audit thay đổi do checksum nhóm triển khai. Định nghĩa 59 luật giữ nguyên. Bản sửa không chạy backfill. [Candidate `f6bd599`](../../security-web/src/application_detection.rs) · [Detector theo reason](../../security-web/src/security_detection.rs) · [Regression](../../security-web/src/integration_tests.rs)

| Nhóm rủi ro | Phạm vi và quyết định |
|---|---|
| Xác thực, phiên, phân quyền và nghiệp vụ Student | Event và reason chính thống thuộc Student Audit. Đường phát hiện theo actor của APP-1012 tiếp tục fail-closed. Thiếu panel nhãn độc lập để đề xuất thêm luật hoặc khẳng định FP/FN theo nhóm. |
| HTTP và tài nguyên | Suricata quan sát nhánh Signed/Direct đã được NGINX chuyển tiếp. Framing gốc ở edge nằm ngoài upstream. NGINX có tín hiệu phân loại và bộ đếm trong phạm vi log. Nhánh ngoài Student API và request kết thúc ở edge tiếp tục theo `P05U-02`. |
| Sức khỏe Detection, ingress | Dùng load receipt, counters và giám sát pipeline để theo dõi. TCP ingress đã rời sensor Post-TLS. Việc đánh giá mức bảo vệ thay thế thuộc Final Integration. |

**0 luật mới** vào candidate. Chưa có ứng viên đủ đồng thời bằng chứng đầu vào runtime, giá trị bổ sung, kiểm thử trọn chuỗi, FP kỹ thuật và tác động tài nguyên. Dừng sau vòng một vì thiếu panel độc lập và thiếu ca phát hiện có nhãn đủ để hiệu chỉnh tiếp.

## C. Before/After Metrics

| Phép đo và đơn vị | Baseline | Candidate | Phạm vi |
|---|---:|---:|---|
| Episode Audit có JSON lệch link | 3/3 | 0/3 | APP-1005 và APP-1018. Gồm một episode mở khi chưa có link. Candidate xác nhận 28 input duy nhất sau khi replay lặp, 3 episode, 0 action. |
| Suricata benign panel, giao dịch có alert | 0/10 | 0/10 | Một lần replay trên engine 8.0.3 và ruleset Post-TLS có cùng SHA ở cả hai phiên bản. Quan sát đủ 10/10. Gồm tám mẫu theo Student API và hai control bộ đệm form/multipart. Các response là dữ liệu tổng hợp. |
| NGINX journal, event lành tính có alert | 0/3 | 0/3 | Cả hai phiên bản giữ đủ bốn event qua Collector/DB/API. Một event là probe metadata, sinh đúng một cảnh báo SCANNER_UA trên mỗi phiên bản. Phép này bắt đầu ở journal đã lọc. |
| Student Audit benign panel, event có alert | 0/8 | 0/8 | Cùng chuỗi canonical tổng hợp có đăng nhập, đọc, cập nhật hợp lệ, đăng xuất và bootstrap 401. 8 event duy nhất qua replay. Không ghi dữ liệu Student thật. |
| Sealed holdout, mọi nguồn | Chưa có | Chưa chạy | 0 mẫu đủ điều kiện, 0 lượt mở. |

Replay riêng hai probe metadata vô hại trên profile lab xác nhận SID 1000007 và SID 1000018, cùng một control không alert. Kết quả Suricata 27/27 từ batch cũ được giữ theo từng SID/revision và profile offline cũ. Ma trận lưu riêng độ nạp, phạm vi, kết quả engine, pipeline và kiểm chứng độc lập. Bằng chứng NGINX và Student Audit trước đây giữ ranh giới producer, parser hoặc canonical events như chứng từ gốc. [Baseline Lab](../../release/v1/p05-suricata-batch.json) · [Ma trận trước đây](../../release/v1/p03-final-rule-matrix.json) · [Benign PCAP checker](../../scripts/v1/check_rule_quality_benign.py)

**18 targeted Rust regression đạt** trên PostgreSQL 18 cô lập, gồm replay/rotation, viewer API, signed/direct evidence và AI funnel. Trên ba lần chạy xen kẽ của cùng fixture Audit, trung vị wall time là `1,20 → 1,20 s`, CPU user+sys `0,81 → 0,79 s` và RSS đỉnh `64.636 → 64.752 KiB` của tiến trình test. Mẫu này gồm khởi tạo fixture và giới hạn ở tiến trình test, chưa đo CPU/RAM của PostgreSQL hay latency production. Ruleset và engine dùng cùng phiên bản nên phép chạy PCAP dùng chung cho hai bản. Candidate chưa vượt cổng tài nguyên và chất lượng cho triển khai. [Kết quả regression](../../release/v1/p05-rule-quality-evidence.json)

## D. Remaining Limitations & G03 Assessment

- Development Panel chỉ đủ cho kiểm tra tính toàn vẹn episode và regression theo nhóm. Benign panel có nhãn từ hành động fixture; không đại diện phân bố vận hành. Kết quả lịch sử AWS giữ provenance `UNKNOWN` nếu thiếu căn cứ độc lập. Một ca có thể có nhiều alert; phép đánh giá theo request chỉ đếm một lần theo khóa giao dịch đã xác minh.
- Recall trong phạm vi dùng mẫu số là số ca dương độc lập có đầu vào đủ ở điểm quan sát. Observation Coverage dùng mẫu số là toàn bộ ca thuộc cohort đã định nghĩa trước. Recall đầu cuối giữ cả ca mất quan sát trong mẫu số dương và yêu cầu alert tới API đúng bằng chứng. Precision, FPR, F1, accuracy và balanced accuracy cần số lượng TP/TN/FP/FN theo đúng đơn vị. Hiện chưa có estimand đáng tin cậy hoặc 95% CI theo nguồn hay toàn hệ thống. Số lần alert phát và các kết quả 0/x trên fixture không dùng để lấp các ô đó.
- G03 mở. Detection Owner cần corpus độc lập có quyền sử dụng, SHA-256, oracle và nhãn được adjudicate, có cả ca dương, ca âm và ca không quan sát được. Khóa capture group, template, hash và khoảng thu thập giữa Development, Benign và Holdout. Khi mẫu số đủ, niêm phong manifest trước vòng tối ưu mới và đánh giá holdout đúng một lần trên candidate cố định. Không dùng Request ID thiếu căn cứ, đầu ra Rule/Hybrid/AI hoặc HTTP status làm nhãn tự động. [Hợp đồng lineage cho dữ liệu AI](../../contracts/evaluation-lineage-v1.schema.json) · [Handoff](../../release/v1/p06-handoff.json)
- P05RQ-01 trên AWS vẫn mở đến khi bản sửa qua gate và được triển khai. Khi nghiên cứu P06, dùng `detector_alert_links` như tham chiếu điều tra đã lưu và loại các episode chưa đủ provenance khỏi cohort có nhãn. Phần JSON mâu thuẫn không được quy thành ca dương hoặc dùng để xây liên kết mới.

## E. Final Status

**ACCEPTED_SCOPED · AWS giữ `e2eca6f`.** Bare binary, ruleset, Student JAR, R37 và DB được đọc lại từ EC2. R37 giữ threshold `0.7664756774902344`, toán tử `>` và giới hạn Advisory `ALERT`. Prevention ở `MANUAL`, `AUTO_BLOCK=false`, 0 lease, 0 phần tử kernel và 0 job chờ. Rollback baseline có mặt; G13 vẫn mở cho restore độc lập. Candidate cục bộ `f6bd599` bị giữ tại cổng quality. G03, G06, G07 public, G10–G11, G13 và G15 tiếp tục mở. P06 chỉ sẵn sàng trong phạm vi phân tích trên baseline frozen và chờ Owner khởi động. [Manifest hiện phục vụ](../../release/v1/p05-final-ui-audit-drawer-serving.json) · [Evidence manifest](../../release/v1/p05-rule-quality-evidence.json)

## F. Nghiệm thu triển khai P05RQ-01

Đợt riêng này triển khai bản sửa tính nhất quán của bằng chứng. Review diff xác nhận hai truy vấn cập nhật thêm `LEFT JOIN` theo khóa chính của link, chỉ khóa hàng alert và ghi lại Request ID đã lưu. Ngưỡng, cửa sổ, bộ đếm, severity, schema và quyền thực thi giữ theo baseline. Registry được nhúng trong release binary và `/api/rules` khớp từng định danh và revision. 18 targeted regression đạt. Fixture độc lập bổ sung APP-1002, nhiều lần cập nhật và replay. Chính binary AWS được kiểm trên PostgreSQL cô lập, gồm 4 episode, 45 event duy nhất từ 90 dòng và 0 link lệch hay firewall action.

AWS `f6bd599`, PID `881845`, giữ nguyên checksum của cả 30 alert lịch sử và link liên quan, gồm 25 bản ghi đã biết có JSON lệch. P05RQ-01 **CLOSED**. Dùng link đã lưu để điều tra các bản ghi đó. Kiểm tra Chromium và cohort đọc lành tính xác nhận bản triển khai, với signed `MATCHED` và R37 `SCORED`, direct đủ ba nguồn và 0 alert phát sinh gắn với cohort. Timer rollback đã tắt sau nghiệm thu; đường rollback thủ công tới `e2eca6f` có checksum hợp lệ. [Readback, regression và số liệu tài nguyên](../../release/v1/p05-rq01-serving.json)

G03 vẫn `OPEN_BLOCKED_INDEPENDENT_DATA`. P07 chuẩn bị tập đánh giá độc lập cho cả Rule-based Detection G03 và AI G06. Các gate khác giữ trạng thái đã ghi. [P06 handoff đồng bộ baseline AWS](../../release/v1/p06-handoff.json)
