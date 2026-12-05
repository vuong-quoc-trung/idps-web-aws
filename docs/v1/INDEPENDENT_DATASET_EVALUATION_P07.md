# P07 · Independent dataset and evaluation

**ACCEPTED_SCOPED.** Panel lành tính, dữ liệu WAF Development và evaluator đã được tạo, kiểm tra và cố định phiên bản. P08A thiếu dữ liệu phát triển hai lớp đúng bài toán Rule. P08B có thể nghiên cứu trên WAF publisher trong phạm vi đã phê duyệt. Cả hai gate còn thiếu test native độc lập. P07 đã chạy **0** lượt đánh giá holdout. [Dataset manifest](../../release/v1/p07-dataset-manifest.json) · [Evidence](../../release/v1/p07-dataset-evidence.json)

## CP1 · Inventory và quyền sử dụng

| Nguồn | Vai trò và căn cứ | Giới hạn |
|---|---|---|
| Student Web controls P07 | `REGRESSION_ONLY`. 21 workflow tổng hợp, 8 nhóm ca. Quyền tạo fixture lành tính trong P07 | Oracle đến từ tình huống đã định nghĩa. Chưa có hai reviewer độc lập |
| WAF Data v2, revision `b035dc17` | `TRAINING_ELIGIBLE`, `DEVELOPMENT_ELIGIBLE` và `CALIBRATION_ELIGIBLE` theo từng role đã khóa. Tái sử dụng quyền MIT publisher TRAIN ghi nhận trong hồ sơ R25 | Nhãn publisher normal/anomalous, nguồn thiên về GET. Chỉ dùng ma trận số đúng mục đích nghiên cứu |
| WAF exposed holdout | `EXPOSED_HOLDOUT`. 243 âm, 738 dương, 319 component theo hồ sơ cũ | Đã được đánh giá trong R36/R37/P06. P07 không chấm, đưa vào panel mới hay công bố lại dữ liệu gốc |
| Notes / SR-BH | `REGRESSION_ONLY` cho chẩn đoán chuyển nguồn đã lưu. 2.019 / 36.282 record trong các panel FIT và TUNING được báo cáo | Bài toán và nhãn khác native. Giữ quyền theo mục đích cũ |
| R27 / các nghiên cứu ngữ cảnh | R27 `DEVELOPMENT_ELIGIBLE` cho policy-violation research riêng, 6 target trong 3 nhóm, TRAIN 2 và DEV 4. Các nghiên cứu lân cận giữ phạm vi cũ | Machine oracle theo chính sách, principal và database. Không thay thế nhãn native anomalous hoặc independent test |
| Fixture P03/P05, CSIC/PKDD TRAIN | `REGRESSION_ONLY` theo hồ sơ đã lưu. Các bản ghi P03/P05 có nhiều đơn vị và nguồn quan sát | CSIC/PKDD chỉ giữ phạm vi stress test đã ghi. Không mở file test được bảo vệ |
| AWS traffic tự nhiên và 25 alert lịch sử P05RQ-01 | `EXCLUDED` cho nhãn nghiên cứu. Cửa sổ P06 gồm 1.186 ID, 447 request R37 đã chấm | Thiếu nhãn request độc lập và sampling frame. Giữ nguyên 25 bản ghi lịch sử và quy tắc chỉ sử dụng link đã xác minh cho điều tra được cấp quyền |
| Nguồn ngoài đã có hồ sơ R29 | Biblio-US17 `BLOCKED_PERMISSION`. Web Server Log, SecAlertBench, SOC-MLD và ModSec-WP `UNVERIFIED_PROVENANCE` cho bài toán này | Thiếu quyền sử dụng phù hợp, nhãn gắn với request, mẫu số hoặc lineage. Chỉ dùng quyết định metadata đã lưu |
| Holdout prospective | `BLOCKED_PERMISSION`. Chưa có nguồn đủ điều kiện đưa vào `INDEPENDENT_EVALUATION_ELIGIBLE` | 0 mẫu, 0 nhóm và chưa có Custodian approval |

Tên phiên bản, SHA-256, số liệu lớp và nhóm khi có, quyết định quyền sử dụng, privacy và các lý do loại trừ nằm trong manifest. Trường `null` biểu thị dữ liệu chưa phục hồi hoặc không so sánh được. [Hồ sơ quyền R25](../../ai-training/contracts/development-bulk-v1/r25-sources.json) · [Quyết định nguồn R29](../../ai-training/contracts/defensive-handoff-r29/source-decisions.json) · [Selection lock R37](../../ai-training/contracts/quality-freeze-r37/evidence/selection.json)

## CP2–CP3 · Admission, nhãn và hợp đồng dữ liệu

- **Artifact Student Web** có GET, POST, PUT, DELETE, truy vấn và phân trang, JSON hợp lệ, phiên đăng nhập/đăng xuất mô phỏng, 401 bootstrap, và ba ca tìm kiếm Unicode mã hóa phần trăm. Form và Multipart có ca HTTP parser riêng. Hai ca non-API được đánh dấu ngoài điểm quan sát Student API. Chúng không chứng minh ứng dụng chấp nhận endpoint đó. Body tổng hợp dùng trong PCAP tạm được tạo ngoại tuyến từ mã builder. Bốn file bàn giao chỉ chứa catalog trường allowlist, lineage dạng digest và kết quả kiểm thử. Chúng không chứa URL, IP, dữ liệu sinh viên, body hoặc credential. [Artifact Student Web](../../release/v1/fixtures/p07) · [Builder](../../scripts/v1/p07_build_panels.py)
- **Định nghĩa nhãn.** Mỗi gate đăng ký câu hỏi cụ thể trước khi lấy mẫu. `BENIGN` cần bằng chứng workflow hợp lệ. `ANOMALOUS` chỉ được ánh xạ thành `POSITIVE` trong bài toán tương ứng và khi được adjudication xác nhận. Giữ `source_label` riêng. `INDETERMINATE` đi vào `EXCLUDED` có lý do. Detector output, HTTP status, Hybrid và AI score không làm căn cứ gán nhãn. Hai reviewer độc lập, không thấy dự báo, đối chiếu nguồn bằng chứng đã được duyệt. Custodian giao người adjudication khi có bất đồng, giữ lịch sử đồng thuận và từ chối. Chưa có hồ sơ duyệt độc lập thực tế trong P07.
- **Đơn vị đánh giá.** G03 có Request, Event, Behavioral Episode và Incident. Manifest đăng ký Request là đơn vị chính. Những đơn vị còn lại có chỉ số riêng. Cần khóa liên kết đã xác minh và một outcome mỗi đơn vị, kể cả khi có nhiều alert. G06 tách tổng mẫu đã đăng ký, phạm vi scoring, observation, inference hợp lệ và lý do không chấm. End-to-end tính thiếu quyết định là không alert trong mẫu số đăng ký. Chỉ số model giới hạn ở kết quả hợp lệ trong phạm vi. Mẫu ngoài scope không trở thành FN của riêng model.
- **Schema.** V2 nghiên cứu bổ sung task, gate, evaluation unit, nguồn nhãn, hai reviewer, feature ABI, mục đích, khoảng thu thập và trạng thái projection. G06 yêu cầu `AT_DISPATCH`. Dữ liệu response, outcome và episode chỉ dùng cho oracle/phân tích phù hợp. V1 và hợp đồng observation production giữ nguyên. V2 kiểm danh sách trường chặt, định dạng digest, giờ có offset, phạm vi và yêu cầu review. Lưu dữ liệu giới hạn phân phối ngoài Git theo quyền nguồn. [Schema v2](../../contracts/evaluation-lineage-v2.schema.json) · [Observation scope](../../contracts/observation-scope-v1.json)

## CP4 · Panel, chống leakage và custodial seal

| Panel | Vai trò | Số âm / dương | Nhóm |
|---|---|---:|---:|
| A | WAF TRAIN | 367.228 / 31.791 | 3.060 |
| A | WAF VALIDATION, tên lịch sử SELECT | 271 / 1.054 | 354 |
| A | WAF CAL_FIT, fit xác suất | 1.765 / 1.862 | 166 |
| A | WAF CAL_OP, ngưỡng vận hành | 349 / 741 | 193 |
| A | RULE_DEVELOPMENT | 0 / 0 đã duyệt theo bài toán | 0 |
| B | BENIGN_HARD_NEGATIVE | 21 / 0 | 8 |
| C | INDEPENDENT_TEST cho mỗi gate | 0 / 0 | 0 |

Số WAF là khối lượng original trong artifact, TRAIN lưu class counts trên vector đã gộp. Nhóm WAF là connected component lịch sử. Hai gate dùng chung 21 workflow ở panel B và có 42 dòng lineage. Không cộng hai gate thành 42 request. Artifact WAF-only thật đã lưu ở thư mục nghiên cứu riêng ngoài Git với mode `0600`. SHA-256 `2e5654b773792602d5295f8dc810ada98dca6d6fb7eca5ce13d571ad5c2afff3`. Builder có chế độ `--assign-development` cho dữ liệu mới đã duyệt. Phân role theo digest nguồn trước khi đánh giá rồi từ chối các bridge xuyên role.

**Kết quả leakage.** 10 cặp role WAF đã lưu có 0 giao exact vector và 0 giao component. Component lịch sử không đủ để xác nhận mọi chiều exact-request, near-duplicate, nguồn, session, capture, template và khoảng thu thập. Tám chiều được kiểm bằng các ca mô phỏng có đáp án, mỗi chiều có ca chạm riêng. Audit với intake rỗng xác nhận chưa thể niêm phong. Không có cặp exposure/holdout thực để công nhận độc lập. [Evidence theo phạm vi](../../release/v1/p07-dataset-evidence.json)

### Thao tác Custodian

1. Cung cấp bảng sampling và quyền dùng theo nguồn cho cả G03 và G06. Ưu tiên hồ sơ phòng vệ đã có quyết định theo request, với bằng chứng gắn chính xác Observation Point. Cần mẫu âm nghiệp vụ đã duyệt và mẫu dương từ corpus phòng vệ được phép sử dụng, kèm strata method, route, điểm quan sát và phạm vi. G03 cần khai báo oracle theo family và unit. G06 cần input chứng minh có tại dispatch cùng scope. Mẫu positive của hai gate phải phục vụ đúng bài toán từng gate.
2. Sinh hai JSONL theo schema v2 **ngoài Git**. Exposure index dùng `EXCLUDED` để đánh dấu mọi nguồn đã tiếp xúc. Bao gồm cả nguồn đã từng chọn feature/tune/triage và mọi alias, tối thiểu đủ SHA trong `registered_exposure_artifact_sha256`. Holdout batch dùng `INDEPENDENT_TEST`. Thu độc lập trước khi ứng viên thấy nội dung. Cùng một namespace riêng với fingerprint có khóa cho material chuẩn hóa. So canonical exact, từng band của phương pháp near đã đăng ký, vector tương ứng ABI, source, session, capture group, template và khoảng thời gian nửa mở. So band là phép sàng lọc. Custodian rà thủ công collision và giới hạn bỏ sót trước khi chấp nhận phương pháp. Các fingerprint mẫu công khai P07 không thay thế private index cùng namespace. Kiểm riêng vai trò của bản ghi ngoài scope và record loại trừ để chúng vẫn mang quan hệ lineage.
3. Hồ sơ approval JSON chỉ chứa digest, gồm `exposure_reference_sha256`, `holdout_lineage_sha256`, `raw_corpus_commitment`, `namespace`, `permissions`, `adjudications`, `exposure_artifact_sha256`, `scope_review_ref`, `near_method_ref`, `privacy_review_ref`, `representativeness_review_ref`. Ba danh sách dùng digest duy nhất. Custodian xác minh chủ thể, quyền, tính độc lập và hồ sơ gốc trong kho riêng. CLI ràng buộc checksum và kiểm metadata. CLI không xác thực chữ ký người duyệt hoặc nội dung corpus gốc.
4. Chạy audit rồi seal khi blocker rỗng. Chỉ chia sẻ aggregate và commitment, giữ dữ liệu gốc và file approval trong custody. Không có đủ mẫu hoặc authority thì dừng mà không tạo seal.

```bash
python3 scripts/v1/p07_seal_holdout.py audit --reference /private/exposure.jsonl --holdout /private/intake.jsonl
python3 scripts/v1/p07_seal_holdout.py seal --reference /private/exposure.jsonl --holdout /private/intake.jsonl --approval /private/approval.json --out /private/p07-seal.json
```

**Khóa chung trước khi mở.** Owner và Custodian ký nhận một lần danh sách hash bất biến gồm commit và ruleset P08A, model/ABI/ngưỡng P08B, R37 comparator, scope, oracle, evaluator, dữ liệu sealed, tiêu chí và manifest báo cáo. Chấm cả hai candidate trong cùng đợt riêng của Custodian. Chỉ công bố aggregate sau khi cả hai kết quả đã ghi nhận. Các thử nghiệm sửa tiếp dùng panel khác. CLI evaluator của P07 chặn role `INDEPENDENT_TEST`. Lần mở chính thức cần quy trình release riêng của Custodian và cùng logic tính chỉ số đã khóa. [CLI niêm phong](../../scripts/v1/p07_seal_holdout.py) · [Evaluator](../../scripts/v1/p07_evaluate.py)

## CP5 · Kết quả và tiêu chí thống kê

- **Suricata 8.0.3.** 19/19 giao dịch API ở sensor, 0 alert, 2/2 giao dịch parser-only tại fixture ngoại tuyến với 0 alert. Hash ruleset khớp AWS. Evaluator G03 trên panel B readback TN 19, FP 0 trong scope. Cận trên exact 95% trên 19 mẫu âm là 17,65%. Không thể ước lượng Recall, Precision hoặc Balanced Accuracy hai lớp. Regression Student Audit trên PostgreSQL cô lập lưu đúng 8 event duy nhất dù replay, 0 alert và 0 firewall action. Dùng lại regression NGINX P05. Chưa có baseline Rule hai lớp đúng bài toán.
- **R37.** 10/10 signed control được chấm, TN 10, FP 0, 11 ngoài phạm vi. Native diagnostic ngoài scope tái hiện 3 ca decoded Unicode abstain trên nhánh direct. Đây là kết quả projector ngoài phạm vi signed và không bị tính vào FN signed. Chạy lại ONNX frozen trên WAF VALIDATION với 1.325 record và 354 component. TP/TN/FP/FN = 948/269/2/106. Recall **89,94%**, Accuracy **91,85%**, FPR **0,74%**, Balanced Accuracy **94,60%**. Exact 95% CI cho FPR **0,09–2,64%**, cluster-bootstrap **0–2,11%**. Brier **0,02391**, ECE 10 bin **0,02250** cho output `publisher_probability`, trong khi quyết định giữ raw score `>` ngưỡng R37. Tỷ lệ dương và Precision thuộc panel publisher. Không dùng làm số liệu hiệu quả AWS.
- **Evaluator.** Chạy 7 test với kết quả số biết trước và ca từ chối. Tính confusion matrix, Recall, Precision, FPR, Accuracy, Balanced Accuracy, F1, exact Clopper–Pearson cho bốn tỷ lệ trực tiếp và cluster-bootstrap theo capture group cho cả sáu chỉ số. Có Observation Coverage, Inference/Decision Availability, end-to-end và Brier/ECE cho AI có xác suất hợp lệ. Mẫu số bằng 0 cho kết quả `null`. Bootstrap hữu hạn giữ số replicate khả dụng và có thể suy biến với mẫu nhỏ. Khoảng exact giả định IID, do đó cần kiểm cùng phân bố theo nhóm và sample support.
- **Đăng ký mục tiêu.** P08A đặt Recall, Precision và Balanced Accuracy ≥90%, FPR ≤1%. P08B đặt Recall và Accuracy ≥85%, FPR ≤1%, Balanced Accuracy không thấp hơn R37 trên cohort cặp đã khóa, đồng thời giữ scoring coverage trong scope ≥99%. Báo riêng point estimate và CI 95%, không đổi khi thấy holdout. Mỗi gate cần ít nhất **1.000 âm và 500 dương hiệu dụng** ở primary unit. Tính `(Σ n_g)² / Σ n_g²` theo capture group và lớp trong giả định bảo thủ phụ thuộc hoàn toàn nội nhóm. Cần đủ nhóm đại diện. Nếu CI cho chất lượng còn yếu, đặc biệt cận trên FPR vượt 1%, giữ gate mở và lấy panel mới. Hiện mỗi gate thiếu **1.000 âm và 500 dương hiệu dụng**, **0** nhóm được duyệt.

## CP6 · Runtime và bàn giao

Readback AWS chỉ đọc lúc **03:45:17 UTC 04/12/2026**. Binary PID `881845` và SHA-256 `a9068119bb9b976440de1fd6aa2d1c72f3fe4e50e30dc6c95424878e6aaf5146` khớp serving manifest `f6bd599`. Security ledger 1–22. Student V1–V2 giữ mốc đã nghiệm thu P05, không đo lại ledger Student trong P07. R37 `r37-hgb-uri100-v1` giữ ONNX SHA `91fe8bad280f7c103adc3601579e350fccd1e3b0de65d43c062aec5b34e60aff`, threshold `0.7664756774902344`, toán tử `>`, Advisory tối đa ALERT. `MANUAL`, `AUTO_BLOCK=false`, 0 active lease/kernel entry/job. Không có thao tác thay đổi AWS hoặc huấn luyện trong P07.

| Bàn giao | Điều kiện tiếp |
|---|---|
| P08A | **BLOCKED**. Detection Owner cần cung cấp Rule development panel hai lớp theo đơn vị và phạm vi đã đăng ký |
| P08B | **DEVELOPMENT_READY_PUBLISHER_ONLY**. Giữ blocker native development và độc lập. Owner giao corpus native phù hợp mục tiêu để đánh giá generalization |
| P09 | Sau khi có ứng viên đóng băng và protocol đã khóa. P07 không khởi động P09 |
| G03/G06 | Giữ `OPEN_BLOCKED_INDEPENDENT_DATA` và `OPEN_BLOCKED_INDEPENDENT_NATIVE_TEST`. G07 public, G10–G11, G13, G15 mở |

[Handoff P08A](../../release/v1/p08a-handoff.json) · [Handoff P08B](../../release/v1/p08b-handoff.json)
