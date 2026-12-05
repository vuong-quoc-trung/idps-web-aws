# P10 · Độ phủ dữ liệu và chất lượng phát hiện

P10 xác nhận AWS trong phạm vi 52 request lành tính đã đăng ký. Hai lỗi kỹ thuật có bản sửa cục bộ. AWS vẫn phục vụ P09A và giữ R37 ở vai trò tư vấn. P08A còn thiếu corpus hai lớp đúng quyền sử dụng. R3 dừng trước fit vì chưa có dữ liệu native đại diện và có nhãn.

## CP1 · Ma trận đầu vào và cohort AWS

| Thành phần | Đơn vị và đối chứng | Trường và phạm vi quan sát | Giới hạn và quyền riêng tư |
|---|---|---|---|
| NGINX | Request edge, roster client và ID từ phản hồi HTTPS | NGINX thấy method, URI, query, headers và status để routing. Journal có route lọc, method, status, IP edge, leg và marker dispatch hợp lệ. | Journal Student ghi Student API. Trang tĩnh và Security Web ngoài funnel. Không xuất body, cookie hay token. |
| Suricata 8.0.3 Post-TLS | HTTP transaction, khóa thế hệ, flow và transaction. EVE và sidecar | Các leg SIGNED/DIRECT sau TLS. Engine có buffer method, URI/URI raw, body và HTTP fields. Sidecar giữ metadata đã lọc. | EVE runtime chỉ bật alert. HTTP vào sidecar riêng. Profile không khai báo override libhtp hoặc body limit. Mốc 100 KiB của config tham chiếu chưa được xác nhận là giới hạn hiệu lực. Không bật lưu body, headers hay query thô. [Suricata 8.0.3 về vùng kiểm tra HTTP](https://docs.suricata.io/en/suricata-8.0.3/rules/http-keywords.html) |
| Student Audit | Event nghiệp vụ. Đối chứng ID, method/status và địa chỉ đã xác minh tại edge/audit | API trong scope có method, route lọc, status, outcome và role/session khi hợp đồng cho phép. | Không gán role mặc định cho anonymous. Audit không tự cung cấp nhãn độc lập. |
| AI scorer và funnel | Request SIGNED đủ điều kiện. Marker, receipt theo version/SHA, SQLite và journal | Dispatch dùng ABI URI100, method/target theo scope. Receipt giữ trạng thái, score hoặc reason, timing và model identity. | DIRECT ngoài production scoring. Không dùng status, latency hoặc business outcome làm feature. Receipt mới không lưu vector hoặc target thô. |
| Unified Evidence | Giao dịch gắn bằng khóa được xác minh và provenance | SIGNED yêu cầu proof. DIRECT cần witness edge/sensor và Audit phù hợp, chỉ dùng cho điều tra. | Không coi IP, timestamp hay Flow ID riêng lẻ là khóa ghép. Kết quả điều tra không cấp quyền Prevention. |

Roster khóa trước lượt gửi. Cửa sổ client **09:55:16.844–09:56:00.450 UTC, 04/12/2026**. Client ghi ordinal, nhóm, method, leg, mốc gửi/nhận và HTTP status. Request ID phục vụ đối soát ở file riêng 0600. Evidence chỉ lưu hash và thống kê.

| Mốc độc lập | Kết quả |
|---|---:|
| Gửi / HTTP xác nhận | 52 / 52 |
| NGINX Student API quan sát / funnel đối soát | 46 / 46 |
| SIGNED đủ điều kiện / R37 SCORED hợp lệ dưới hoặc bằng ngưỡng | 34 / 34 |
| DIRECT có witness phù hợp, ngoài scoring | 12 |
| EDGE_NON_API xác nhận HTTP / xuất hiện trong funnel | 6 / 0. Ngoài scope Student API. |
| Sidecar HTTP / Student Audit khớp | 46 / 46 mỗi nguồn |
| Chưa giải thích / duplicate outcome / liên kết sai quan sát được | 0 / 0 / 0 |

Sensor cùng invocation có +46 HTTP transactions. Delta packet drop, reassembly gap và HTTP parser/alloc/internal/gap đều bằng 0. Đối chiếu khóa giao dịch trong EVE không thấy alert Suricata trong cohort. Nhóm API có 8 workflow, support Kish 6,37. PUT/DELETE được kiểm bằng fixture P07B ở local. Roster AWS dùng GET và POST đăng nhập/đăng xuất để tránh thay đổi dữ liệu nghiệp vụ thật. Con số chỉ áp dụng cho cohort và cửa sổ đo. [Evidence P10](../../release/v1/p10-data-coverage-evidence.json)

## CP2 · Sửa pipeline và điều kiện phát hành

- Funnel từng dùng cờ AI để nhận diện cả phạm vi SIGNED. Hai khai báo SIGNED/DIRECT cùng ID mà thiếu marker bị phân loại DIRECT. Regression tái hiện scope_conflict 0 thay cho 1. Bản vá tách khai báo leg khỏi marker eligibility, trả CONFLICTING_EDGE_SCOPE và giữ ca SIGNED thiếu marker ở UNKNOWN_SCOPE. Mẫu số scoring giữ contract cũ. [SQL funnel](../../security-web/src/ai_funnel.sql) · [Regression](../../security-web/src/integration_tests.rs)
- Trình kiểm registry phát hiện sáu dòng metadata NGINX dùng digest cũ sau khi P09A sửa events.rs. Registry được sinh lại. Danh tính, số lượng, severity, điều kiện và ruleset giữ nguyên. [Registry](../../security-web/config/rule-inventory-v1.json) · [Trình kiểm](../../scripts/v1/rule_inventory.py)
- Hai test cũ được sửa theo contract, gồm bổ sung một bản ghi NGINX SIGNED vào phép kiểm đầy đủ schema và xác nhận loopback không phải IP client của nhóm Student Audit. Assertion đối với địa chỉ đủ căn cứ vẫn giữ nguyên. Hai test Hybrid lịch sử cũng được đồng bộ với chính sách P04 đã duyệt về vai trò tư vấn của AI, đánh giá độc lập từ Rule và veto an toàn. Logic Hybrid giữ nguyên. Mỗi job offline dùng cgroup có giới hạn riêng. Giới hạn tổng 2 CPU trong lúc các job kiểm tra chạy chồng nhau chưa được chứng thực. Không có lượt huấn luyện.
- Regression hoàn tất với 154 ca trong binary Rust và 156 ca trong crate Hybrid, trong đó 154 ca được biên dịch lại từ cùng module. Năm bài yêu cầu fixture/rehearsal cũ nằm ngoài lượt chạy. Baseline P09A chạy lại 29/29, fixture 304/304, frontend 48/48. Binary release cục bộ SHA-256 fc0da81d013cec079eb08fb68887cd717b343b199190a3e84e1690328378a605.
- Phát hành sau cần duyệt riêng, chuẩn bị snapshot binary và registry theo cặp, xác minh rollback, 59/58 và đối soát cohort. Giữ nguyên R37, Student JAR, frontend và DB ledger. AWS vẫn phục vụ P09A. [Manifest đang phục vụ](../../release/v1/p09a-acceptance-manifest.json)

## CP3 · Quyền dữ liệu và panel benign mới

WAF MIT đã tách 405.061 dòng cho phát triển AI. Giữ riêng TRAIN 399.019, VALIDATION 1.325, CAL_FIT 3.627 và CAL_OP 1.090. Chưa có phê duyệt corpus hai lớp cho Rule hoặc independent native. P07B và R2 Fresh đã mở chỉ dùng làm benign regression. Mỗi gate G03/G06 còn thiếu tối thiểu 1.000 benign và 500 positive hiệu dụng có quyền, lineage và adjudication. [Danh mục P07](../../release/v1/p07-dataset-manifest.json)

R3 Fresh có 1.321 case benign tổng hợp, 61 template, 47,99 nhóm template hiệu dụng và 960 Unicode. Nhóm giao với P07B 1.086 và R2 Fresh 706 đã được loại. Soát thêm exact/near/template và vector ABI v2.1 trên WAF TRAIN. R37 ngoại tuyến chấm được SIGNED 4/4 và EDGE_NON_API 357/357. DIRECT 0/960 do UNVALIDATED_DECODED_UNICODE. Chấm DIRECT và EDGE_NON_API chỉ là phép chiếu nghiên cứu. Bốn giao dịch SIGNED còn lại thiếu độ đa dạng để đại diện vận hành. R3 không chấm ứng viên trên panel, holdout không mở. [Builder](../../scripts/v1/p10_fresh_benign.py) · [Evidence R3](../../release/v1/p08b-r3-research-evidence.json)

## CP4 · Kiểm toán Rule P08A

Registry có 27 SID Suricata, 13 định danh NGINX, 19 Student Audit. SID 1000001 giữ disabled theo kiến trúc Post-TLS. Suricata 8.0.3 chạy kiểm tra cấu hình và nạp 26 luật, 0 failed/skipped, SHA ruleset khớp runtime. Đã kiểm tra nhóm buffer, biên normalization, liên kết và replay. Không sửa detector hoặc ruleset.

Suricata có 0 alert trong 1.074 P07B, 683 R2 Fresh và 964 R3 Fresh thuộc phạm vi. Số nhóm template hiệu dụng lần lượt 13,35 / 14,43 / 30,25. Cận trên exact 95% theo request 0,34% / 0,54% / 0,38%. Cận trên theo tỷ lệ nhóm có ít nhất một FP 8,81% / 11,22% / 10,28%. Bootstrap cho 0–0 trên panel không có FP quan sát. Cận theo nhóm thể hiện giới hạn của mẫu. Trong cùng panel theo phạm vi riêng, NGINX có 0/1.074, 0/683 và 0/964 FP. Student Audit có 0/1.072, 0/672 và 0/964. Tổ hợp cả ba nguồn trên tập con chung có cùng mẫu số Audit, 0 FP, support hiệu dụng 13,30 / 13,97 / 30,25 và cận trên exact theo request 0,34% / 0,55% / 0,38%. Fixture producer chỉ bao phủ metadata lành tính đã cho phép. Hành vi rate-window và actor group cần tập riêng. Hai lớp chưa có corpus hợp quyền cho Rule. [Evidence P08A](../../release/v1/p08a-rule-quality-evidence.json)

## CP5 · Forensics R2, runner và quyết định R3

| Cấu hình | VALIDATION Recall / Accuracy / FPR / Balanced Acc. | CAL_OP Recall / Accuracy / FPR / Balanced Acc. |
|---|---|---|
| HGB khôi phục | 62,43% / 70,11% / 0,00% / 81,21% | 57,89% / 71,28% / 0,29% / 78,80% |
| Small MLP | 78,27% / 82,11% / 2,95% / 87,66% | 84,08% / 89,08% / 0,29% / 91,90% |
| Debiased MLP | 62,24% / 69,36% / 2,95% / 79,64% | 64,10% / 75,50% / 0,29% / 81,91% |

HGB đã fit. Lỗi NumPy bool làm gián đoạn báo cáo lần đầu, còn bản khôi phục vẫn hụt Recall, Accuracy và Balanced Accuracy. Hai MLP cũng hụt tiêu chí dù đạt parity. Debiased MLP có 256/288 FP Unicode Fresh và 243/316 P07B. R37 abstain toàn bộ các mẫu Unicode này, nên mẫu số chung Unicode bằng 0. DIRECT chấm được ở cả hai có 0/187 → 5/187 FP trên Fresh, 99/438 → 100/438 trên P07B. Sai lệch theo nhóm là quan sát có bằng chứng. Giả thuyết đại diện percent-encoding và vai trò riêng của lệch phân bố chưa được kiểm chứng nhân quả. [Bằng chứng R2](../../release/v1/p08b-r2-training-evidence.json)

Runner serialize scalar NumPy, ghi metadata nguyên tử, giữ mode 0600 và khóa chống hai runner. Resume chỉ nạp checkpoint khớp digest/binding. Attempt dở cần adjudication thay vì fit lại tự động. Năm test dùng dữ liệu tổng hợp, không gọi fit thật. R2 đã khóa tiếp tục tham chiếu Git ref lịch sử. R3 dừng BLOCKED_NATIVE_DATA, 0 fit, 0 holdout. [Runner](../../scripts/v1/p08br2_train.py) · [Regression](../../scripts/v1/test_p10_research_checkpoint.py) · [Handoff R3](../../release/v1/p08b-r3-handoff.json)

## CP6 · Retention và vận hành

SQLite live có 34 receipt mới, 0 vector/khóa nhạy cảm và 0 duplicate trong journal. 977 receipt vector cũ giữ mode 0600, mốc từ 25/11 đến 04/12 UTC. Chưa xóa hoặc đưa lịch sử ra khỏi host. Một đợt riêng cần Owner duyệt để kiểm retention, xác nhận outbox/checkpoint đã bàn giao, giữ replay digest và khóa còn dùng, dry-run, diễn tập rotation/restore rồi mới áp dụng retention theo phạm vi được duyệt. Mốc 7 ngày là đề xuất cho SQLite/journal theo tham chiếu contract. Fixture in-memory có 1 ca đủ tuổi, 1 ca bảo lưu do pending, 1 ca thiếu mốc, 0 xóa. [Fixture retention](../../scripts/v1/p10_legacy_retention_fixture.py)

## CP7 · Nghiệm thu tách biệt

| Hạng mục | Trạng thái |
|---|---|
| DATA_COMPLETENESS_ACCEPTED | ACCEPTED_SCOPED, 52/52 accounted theo roster với giới hạn method và static observation. |
| PIPELINE_LOCAL_FIX_READY | Bản vá SQL và metadata kiểm tra riêng, artifact cục bộ gắn SHA trong evidence. |
| AWS_PIPELINE_ACCEPTED | P09A AWS_ACCEPTED_SCOPED. P10 chưa triển khai. |
| RULE_EVALUATION_STATUS | BLOCKED_RULE_DATA cho hai lớp. Có technical/benign evidence. |
| AI_RESEARCH_STATUS | BLOCKED_NATIVE_DATA. 0 fit. |
| INDEPENDENT_QUALITY_STATUS | BLOCKED_INDEPENDENT_DATA. Holdout 0 lượt. |

AWS khớp backend P09A, frontend 4/4 checksum, R37 URI100 ngưỡng 0.7664756774902344 với toán tử > và Advisory, ruleset 59/58, MANUAL và AUTO_BLOCK=false. 0 active lease, kernel entry hay job chờ. Chromium đọc cùng cửa sổ funnel với 46 observed, 34 scored, 12 DIRECT và 0 console error trong luồng Drawer/Related Activity. G03, G06, G07 public, G10–G11, G13 và G15 giữ mở. [Handoff P09](../../release/v1/p09-handoff.json) · [Handoff P08A](../../release/v1/p08a-handoff.json)
