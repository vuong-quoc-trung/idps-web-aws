# P06 · Phân tích nguyên nhân gốc của AI R37

**ACCEPTED_SCOPED.** Trong cửa sổ AWS bảy ngày, R37 đã chấm **447/447** Request ID eligible. Chỉ **447/1.186** Request ID NGINX còn lưu thuộc phạm vi đã xác minh. 447 điểm đều dưới ngưỡng và điểm cao nhất là **0,244482**. Đây là bằng chứng về độ phủ và kết quả chấm theo ngưỡng khóa. Recall, precision và FPR production vẫn chưa xác lập vì chưa có tập nhãn độc lập. [Bằng chứng P06](../../release/v1/p06-rca-evidence.json)

## CP1 · Baseline, inference funnel và điểm số trên AWS

Readback cuối **10:09 ICT ngày 04/12/2026** xác nhận `f6bd599a7634880e6b1a4ed0715c5bfef0b6a7aa`, PID Security `881845`, SHA-256 `a9068119bb9b976440de1fd6aa2d1c72f3fe4e50e30dc6c95424878e6aaf5146`. Scorer đang nạp R37 ONNX `91fe8bad280f7c103adc3601579e350fccd1e3b0de65d43c062aec5b34e60aff`, ABI `idps-uri100-raw-ascii-r26-v1`, threshold `0.7664756774902344`, toán tử `>`. AI chỉ Advisory, tối đa ALERT. Prevention `MANUAL`, `AUTO_BLOCK=false`, 0 lease, 0 phần tử kernel, 0 job chờ. Hash của 30 cảnh báo lịch sử cùng link vẫn khớp P05, gồm 25 bản ghi có JSON lệch. Tiếp tục dùng `detector_alert_links` cho phạm vi điều tra hợp lệ của các bản ghi đó. [Serving manifest P05](../../release/v1/p05-rq01-serving.json) · [Readback P06](../../release/v1/p06-rca-evidence.json)

Mẫu số funnel là **Request ID NGINX duy nhất còn lưu**, tính theo `normalized_events.observed_at` trong khoảng UTC `[from, until)`. Số `available_through_api` dựa trên receipt đã persist theo SQL. GET `/api/ai/funnel` khớp đúng truy vấn SQL ở bốn cửa sổ R37 và một đối chứng R36, ngoài dấu thời gian `as_of` của từng lần đọc. Các cửa sổ có giao nhau.

| Cửa sổ UTC | ID NGINX | Eligible | Direct ngoài scope | Scope chưa rõ | Input marker | SCORED ≤ ngưỡng | SCORED > ngưỡng |
|---|---:|---:|---:|---:|---:|---:|---:|
| 03/12 02:39:13 → 04/12 02:39:13, trước mốc nghiệm thu RQ01 | 764 | 167 | 597 | 0 | 167 | 167 | 0 |
| 04/12 02:39:13 → 02:57, sau nghiệm thu RQ01 | 1 | 1 | 0 | 0 | 1 | 1 | 0 |
| 03/12 02:57 → 04/12 02:57 | 765 | 168 | 597 | 0 | 168 | 168 | 0 |
| 27/11 02:57 → 04/12 02:57 | 1.186 | 447 | 614 | 125 | 244 | 447 | 0 |

Trong cả bốn cửa sổ R37, `MISSING`, `CONFLICT`, `ERROR`, `ABSTAIN` và `LATE` đều bằng 0. `input_without_result` và `no_input_evidence` cũng bằng 0. Riêng cửa sổ bảy ngày có **203 receipt không kèm marker độc lập**, nên `input_received` theo hợp đồng bằng 447 trong khi `explicit_input` bằng 244. Marker R37 sớm nhất còn lưu là 30/11 06:32:48 UTC. Receipt và marker được giữ bảy ngày theo `received_at`. Bản ghi edge được giữ bảy ngày theo `occurred_at` và có trần 1.000.000 hàng theo mặc định đang áp dụng. ID edge sớm nhất đọc được là 27/11 03:02:42 UTC. [SQL funnel](../../security-web/src/ai_funnel.sql) · [Intake R37](../../security-web/src/https_research.rs) · [Retention](../../security-web/src/ingest.rs)

- `PENDING` có trong `/api/ai` legacy ở cửa sổ trượt 15 phút. Tại lần đọc, summary trả 1 eligible, 1 scored, 0 pending và 0 anomalous. SQL funnel dùng `MISSING` khi vắng receipt. Trạng thái `UNKNOWN_SCOPE` của 125 ID là thiếu bằng chứng phân loại scope. `PERSISTENCE_OR_PROJECTION_ERROR` là kết quả đối soát riêng. Ở bốn cửa sổ đã kiểm, 0 chênh lệch projection R37 giữa bảng receipt và bảng serving legacy, 0 lỗi intake hoặc quarantine của `HTTPS_RESEARCH`.
- Đối chứng slot R36 cho cùng 1.186 ID trả 0 receipt và 447 `MISSING`, phù hợp với R36 không phục vụ. Điều này xác nhận endpoint phân biệt hai slot. Không dùng kết quả đó để suy chất lượng của R36.
- Với 447 receipt R37 `SCORED` hợp lệ theo `received_at` trong bảy ngày, min/p25/p50/p75/p95/max lần lượt là **0,117118 / 0,125357 / 0,125357 / 0,150011 / 0,181099 / 0,244482**. Bốn cửa sổ đều có 0 điểm vượt ngưỡng và 0 quyết định Advisory ALERT gắn với receipt R37 đúng version/SHA trong `hybrid_incidents`. Kết luận chỉ áp dụng cho cohort và retention đã nêu.
- NGINX chỉ mirror các request đi nhánh signed đủ điều kiện, gửi method và raw request target tới Unix socket riêng. Direct, đường tĩnh/non-API và request dừng ở edge có phạm vi quan sát riêng. Các đường không có bản ghi trong population này không có mẫu số để suy độ phủ public. Trong 1.186 ID đo được, **51,77%** thuộc direct ngoài scope, **10,54%** chưa rõ scope và **37,69%** được chấm. `NATURAL_TRAFFIC` cần chứng cứ provenance riêng. P05RQ xác nhận hai request benign có receipt truy nguyên được, còn các cohort cảnh báo lịch sử chỉ có provenance `UNKNOWN` vẫn bị loại khỏi tập nhãn chất lượng. [Hợp đồng quan sát](../../contracts/observation-scope-v1.json) · [Gateway được xác minh theo checksum](../../security-web/deploy/aws-r48/gateway.py)

## CP2 · Hợp đồng URI100, parity và tái lập

### URI100 thực tế

ABI gồm **100 giá trị `float32`** theo đúng mảng `columns` được pin SHA-256 trong manifest. Evidence P06 chứa đủ 100 tên theo thứ tự. 76 cột đầu là URI76 sắp theo tên, gồm 70 tín hiệu số và 6 tương tác. URI76 có one-hot method, độ dài/entropy/tỷ lệ ký tự, cấu trúc tham số, trạng thái khả dụng và các bộ đếm lexical đã được lọc. Flag và ratio giữ nguyên. Giá trị không âm còn lại dùng `log1p(v)/(1+log1p(v))`. Tương tác lấy `min` của hai bộ đếm. Các cột 77–88 là hình dạng path và 89–100 là hình dạng query. Mỗi nhóm 12 cột theo thứ tự presence, số phần, chiều dài, phần dài nhất, chiều dài đầu/cuối, số ký tự đại diện các nhóm chữ số/hoa/thường/dấu câu/không xác định và số chuyển lớp ký tự. Mỗi giá trị hình dạng dùng `min(n,31)/31`. [Danh sách cột chuẩn](../../ai-training/contracts/https-shadow-r35/schema.json) · [Encoding](../../ai-training/src/idps_ai/features/request_preprocessing.py)

Python dùng `python_uri100` và `from_request`. Rust dùng `features::project` theo ABI đó. Receiver cấp frame gồm schema, mode, method và target. Cả hai đường dùng biến đổi phần trăm có giới hạn vòng theo trường, loại dữ liệu riêng tư trước thống kê và dùng alias cho tên tham số. Dấu `+` đi qua quy tắc của từng lane. Không có raw header, body, cookie, mật khẩu, actor, status phản hồi, flow, clock hay Audit outcome trong vector. Các giá trị đầu vào phải hữu hạn. Với envelope lỗi, runtime abstain trước khi gọi ONNX. Không có đường chuyển `NaN` thành một lớp dự báo. [Projector Python](../../ai-training/contracts/quality-acceleration-r26/r26_runtime.py) · [Projector Rust](../../ai-training/contracts/quality-acceleration-r26/r26_rust/src/features.rs) · [Receiver](../../ai-training/contracts/https-shadow-r35/receiver.py)

### Kết quả parity

- **32/32 vector `float32` trùng chính xác** trên fixture lành tính chung. Native scorer và thư viện ONNX Runtime dùng ngoại tuyến có SHA-256 khớp executable và đường thư viện được chỉ định trong argv của worker AWS. `score` native và ONNX Runtime Python lệch tối đa **0**. Chênh lệch lớn nhất so với cột lớp dương của checkpoint HGB là **1,64 × 10⁻⁷**. Không có quyết định threshold khác nhau trong fixture.
- Estimator có `classes_ = [0, 1]`. `score` là `predict_proba[:,1]`. ONNX dùng `TreeEnsembleRegressor` một output margin theo sau bởi sigmoid và squeeze. Graph không có vector hai cột class-probability để runtime chọn index. `publisher_probability` là output Platt riêng và khớp phép tính tham chiếu trong sai số **4,67 × 10⁻⁸**. `score` dưới/bằng/trên mốc sinh đúng `[false, false, true]`. [Exporter và hiệu chuẩn](../../ai-training/contracts/https-model-r36/study.py)
- `serve.py` qua Unix socket ngoại tuyến ghi 11 input marker, 9 `SCORED`, 2 `ABSTAIN` và 0 lệch score trong 9 ca hợp lệ. Hai ca percent-encoded Unicode được projector huấn luyện tiếp nhận, còn runtime chủ động trả `UNVALIDATED_DECODED_UNICODE`. Đây là khác biệt train/serve về **phạm vi hỗ trợ**, không phải lỗi class ordering hay sai số chấm trong phạm vi chung. Năm ca envelope khác bị loại theo thiết kế. Không ghi nhận `ABSTAIN` trong các cửa sổ AWS đo được. [Kết quả từng nhóm fixture](../../release/v1/p06-rca-evidence.json)

### Tái lập lịch sử

Đã khớp SHA-256 của WAF cells và lineage, ONNX, checkpoint, selection lock và các panel transfer. Chỉ chạy `evaluate.py` để suy luận trên ma trận feature đã lưu. JSON tái lập giống từng byte với báo cáo R37 cũ, SHA-256 `fce24d21f0d7dd5c8d5396efb38f7c8745b09d8d6eb5b0148c71ff2ccc36e996`.

| WAF development holdout, 981 original / 319 component | Kết quả |
|---|---:|
| Confusion TP / TN / FP / FN | 635 / 242 / 1 / 103 |
| Recall / Accuracy / FPR / Balanced Accuracy | 86,04% / 89,40% / 0,41% / 92,82% |
| Precision / F1 | 99,84% / 92,43% |
| 95% CI bootstrap theo component, recall / FPR | 79,09–91,37% / 0–1,55% |

Đây là tái lập kết quả trên holdout publisher đã từng được đánh giá lịch sử. Native independent TEST vẫn có 0 mẫu được admission trong R37. [Báo cáo đánh giá gốc](../../ai-training/contracts/quality-freeze-r37/evidence/evaluation.json) · [Script tái chấm](../../ai-training/contracts/quality-freeze-r37/evaluate.py)

## CP3 · Provenance, leakage, domain shift và calibration

| Role | Normal | Anomalous | Component |
|---|---:|---:|---:|
| FIT | 367.228 | 31.791 | 3.060 |
| CAL_FIT | 1.765 | 1.862 | 166 |
| CAL_OP | 349 | 741 | 193 |
| SELECT | 271 | 1.054 | 354 |
| WAF exposed holdout | 243 | 738 | 319 |

- **Nguồn và leakage.** FIT đến từ `puyang2025/waf_data_v2` publisher TRAIN, revision `b035dc17…`, với quyền phát triển ghi trong hồ sơ nguồn R25. Nhãn là publisher `normal/anomalous`. Notes synthetic và SR-BH CAPEC chỉ dùng chẩn đoán chuyển nguồn sau khóa, với bài toán nhãn riêng. Kiểm lại 10 cặp role ở trên có **0 giao component và 0 giao vector exact**. Script và lock tách các role FIT, CAL_FIT, CAL_OP, SELECT và holdout. Gộp component tương ứng với khái niệm lineage đã lưu, chưa chứng minh độc lập theo người dùng, chiến dịch hay template chưa được mã hóa. Holdout từng được tiếp xúc trong lịch sử R36. Chưa đủ bằng chứng để gọi đây là native independent test hoặc xác nhận/loại trừ near-duplicate ngoài các group đã lưu. [Nguồn publisher](../../ai-training/contracts/development-bulk-v1/r25-sources.json) · [Split checks](../../ai-training/contracts/quality-freeze-r37/cohort.py) · [Selection lock](../../ai-training/contracts/quality-freeze-r37/evidence/selection.json)
- **Blind spots.** FIT có 16.453 vector, 405 vector mang hai nhãn, chiếm 255.485 normal và 14.671 anomalous. Cận sai tối thiểu của quyết định tất định theo vector trên chính FIT là 12.366 original. Bằng chứng gốc cho cận oracle chia lẻ nhóm khoảng 65,13% recall ở FPR 1% trên FIT. 295 original FIT có `non_ascii_ratio > 0` trong view huấn luyện, gồm 31 normal và 264 anomalous. Số này là thống kê feature, chưa xác định từng raw target mà runtime sẽ loại. Các tín hiệu chỉ xuất hiện trong body, header, response hoặc Audit outcome nằm ngoài URI100. [Shift evidence](../../ai-training/contracts/quality-freeze-r37/evidence/shift.json) · [Đối soát FIT](../../release/v1/p06-rca-evidence.json)
- **Domain shift.** WAF FIT benign có 99,81% GET và 0,12% POST. Tập AWS eligible quan sát được có 401 GET và 46 POST trong 447 ID, chưa gán nhãn. Hai control benign AWS được đối chiếu lại theo digest P05RQ, gồm một signed và một direct. Sáu thống kê chỉ lấy từ vector của **một signed benign**. `path_part_count` và `query_part_count` của mẫu này lần lượt là `2/31` và `2/31`, so với median WAF FIT benign `0/31` và `1/31`. Chưa đủ mẫu benign AWS để đo shift quần thể hoặc quy nguyên nhân cho riêng một feature. Trên chẩn đoán chuyển nguồn publisher đã tái lập, Notes TUNING cho recall/FPR **55,36%/17,89%** và SR-BH TUNING **70,93%/2,07%**. R37 thiếu bằng chứng chuyển ngưỡng ổn định giữa các nguồn. [So sánh theo nguồn](../../release/v1/p06-rca-evidence.json)
- **Calibration.** Platt được fit trên CAL_FIT. Ngưỡng là raw `score` nhỏ nhất thỏa cả trần 1% FP theo request benign lẫn trần theo component sau khi giới hạn mỗi component ở khối lượng 8 original trên CAL_OP. Suy luận lại đúng `0.7664756774902344`, 1/349 FP, FPR có trọng số **0,7407%**, một score đúng ngưỡng và khoảng 4,97 component benign hiệu dụng theo khối lượng. Trên CAL_OP, Brier cải thiện từ **0,01751** raw xuống **0,01365** Platt. Trên holdout, Brier đi từ **0,05969** lên **0,07092** và ECE 10 bin từ **0,06995** lên **0,07081**. Mean probability holdout **0,70037** thấp hơn tỷ lệ dương **0,75229**. Các số đo chỉ ra độ lệch theo panel, chưa đủ để kết luận overconfidence ở AWS. Runtime vẫn dùng so sánh raw `score > threshold`. [Mã chọn ngưỡng](../../ai-training/contracts/quality-freeze-r37/experiment.py) · [Đối soát calibration](../../release/v1/p06-rca-evidence.json)

## CP4 · Xếp hạng nguyên nhân và lộ trình nghiên cứu

| Nguyên nhân theo mức ưu tiên | Evidence | Confidence | Impact | Target Phase |
|---|---|---|---|---|
| Phạm vi mirror signed giới hạn coverage | 614 direct và 125 scope chưa rõ trong 1.186 ID, 447/447 eligible đã chấm | VERIFIED | HIGH | P09 |
| Điểm đều dưới ngưỡng khóa | Raw max 0,244482, ngưỡng 0,7664756774902344, 0 above/447, không có evidence mất receipt trong cohort | VERIFIED | HIGH | P07, P08B |
| Khác phạm vi Unicode và thiếu nhóm tín hiệu URI100 | Hai fixture Unicode được Python nhận và runtime ABSTAIN, 405 vector FIT mixed-label, body/header/outcome ngoài ABI | VERIFIED | HIGH | P08B, P09 |
| Chênh lệch nguồn và calibration | Transfer Notes/SR-BH tái lập, độ lệch Brier theo role và một control AWS. Chưa đủ cohort production để kết luận nguyên nhân tại AWS | HIGH cho transfer, UNVERIFIED cho hiệu ứng AWS | HIGH | P07, P08B |
| Thiếu test độc lập và rủi ro proxy label/template | Không giao exact vector hoặc component trong role đã kiểm. Publisher holdout từng được mở, native TEST chưa được admission, class mix thay đổi mạnh | VERIFIED cho giới hạn, UNVERIFIED cho leakage gần ngoài nhóm | CRITICAL cho G06 | P07 |
| Giả thuyết nhầm lớp hay numeric/export skew | `[0,1]`, positive score đúng, 32/32 vector khớp, tối đa 1,64 × 10⁻⁷ giữa checkpoint và ONNX, không đổi quyết định | VERIFIED trong fixture | MEDIUM | P08B giữ regression |

### P07 · Tập đánh giá độc lập cho G03 và G06

1. Chủ dữ liệu duyệt nguồn và quyền sử dụng trước thu thập. Lưu digest, cửa sổ, observation scope, bằng chứng nhãn và quyền trong manifest theo `evaluation-lineage-1`. Hai người review độc lập, xử lý bất đồng qua adjudication. `INDETERMINATE` chuyển `EXCLUDED`. Không dùng đầu ra luật, AI, Hybrid, status, IP hay provenance `NATURAL_TRAFFIC` làm nhãn. Lịch sử 25 alert lệch JSON chỉ giữ cho điều tra bằng link có thẩm quyền. [Schema lineage](../../contracts/evaluation-lineage-v1.schema.json)
2. Giữ `Development`, `Benign Hard-Negative` và `Sealed Independent Holdout` thành ba panel. Bên trong Development tách TRAIN / VALIDATION / CALIBRATION theo group, chia riêng calibration probability và operating point nếu dùng. Benign hard-negative chỉ dùng chẩn đoán và chặn regression, ghi đúng provenance. Khóa vòng nhóm session/capture window/campaign và template, kiểm hash exact vector và near-duplicate trước seal. Custodian giữ Holdout đến khi pin code, model, threshold, ruleset, provenance và oracle, rồi đánh giá một lần. Schema hiện pin URI100. P07 cần phê duyệt schema phiên bản mới cho feature ABI mới hoặc mapping sự kiện/episode Rule qua side manifest, tránh ép giá trị hiện hữu vào trường sai nghĩa.
3. G06 dùng request eligible theo observation scope, báo cả availability, in-scope và end-to-end theo cohort độc lập. G03 định nghĩa riêng request, event và behavioral episode; dùng khóa liên kết đã xác minh khi hợp nhất nguồn và ghi observation coverage tách khỏi recall. Mỗi confusion matrix công bố class support, subgroup, denominator, Recall, Precision, FPR, Accuracy, Balanced Accuracy, F1 và 95% CI theo capture group. Với panel dương tăng cường, ước lượng precision/accuracy/F1 vận hành cần prevalence hoặc trọng số lấy mẫu có căn cứ. Các chỉ số panel giữ tên theo phạm vi đánh giá.
4. Mốc thiết kế ban đầu cho mỗi gate là tối thiểu **1.000 ca âm và 500 ca dương hiệu dụng**, phân bổ theo ca sử dụng, method, observation point và group. Ca IID 0 FP cần ít nhất 368 âm để CI hai phía 95% có cận trên ≤1%. Với 1.000 âm, 3 FP cho cận trên khoảng 0,874%, 4 FP cho khoảng 1,021%. Với 500 dương, 450 TP cho cận dưới recall khoảng 87,03%, 465 TP cho khoảng 90,40%. Tăng số ca và capture group theo độ phụ thuộc thực đo. Nếu CI theo group còn vượt gate, P07 ghi thiếu bằng chứng, giữ holdout đã khóa và thu panel mới theo protocol. [Khoảng tin cậy nhị thức chính xác của NIST](https://www.itl.nist.gov/div898/handbook/prc/section2/prc241.htm)

### P08A · Chất lượng Rule-based Detection

Giữ 59 định danh làm baseline với đúng 58 enabled. Đối chiếu từ producer tới API theo artifact digest và observation scope. Dùng Development để sửa lỗi xác minh được, Benign Hard-Negative để kiểm FP và hồi quy, Holdout do custodian chạy đúng một lần sau khóa. Mục tiêu nghiên cứu là Recall, Precision và Balanced Accuracy ≥90%, FPR ≤1%, kèm CI và chất lượng pipeline. Xét luật mới khi có nguồn quan sát, dữ liệu, giá trị bổ sung và test trọn chuỗi. Các luật tiếp tục alert-only theo phạm vi hiện hành.

### P08B · Feature và model

Giữ R37 frozen làm đối chứng. So sánh tối đa hai ứng viên có chi phí tính toán rõ ràng, một tuyến tính và một cây boosting nông, thêm một ablation và một lượt full fit ứng viên thắng. Làm tối đa bốn fit chính trong ngân sách đề xuất tám CPU-giờ và 4 GiB offline, một seed đăng ký trước. Feature ưu tiên Unicode chuẩn hóa có kiểm chứng, method/route shape, nhóm Content-Type, coarse length/latency và Audit outcome được phép khi đúng giai đoạn quyết định. Tách đặc trưng tại dispatch khỏi hậu kiểm. Không lưu password, raw body, token, PII hoặc dùng kết quả detector làm nhãn hay feature proxy không được kiểm chứng. Nhắm Recall ≥85%, Accuracy ≥85%, FPR ≤1%, duy trì hoặc cải thiện Balanced Accuracy với CI. Dùng cùng quy trình calibration và parity raw-score trước khi seal. [Kế hoạch kỹ thuật tổng thể](../../WEBSENTINEL_V1_MASTER_PLAN.md)

### P09 · Direct shadow và Hybrid

Thiết kế shadow direct riêng version và scope. Chỉ phát frame ngắn trên kênh nội bộ từ điểm có bằng chứng nguồn rõ ràng, gắn Request ID và hạn dùng. Exact join dùng ranh giới đã hợp đồng. Nếu không có input/receipt hay có conflict/late, giữ trạng thái rõ và bảo toàn Rule-only. GIữ AI advisory tối đa ALERT. Nghiệm thu coverage đủ điều kiện ≥99% theo gate, parity, null, Unicode, late/dedup, redaction, latency, CPU/RAM và rollback trên profile đã cấp phép. Cgroup readback của scorer hiện là quota **250 ms mỗi giây**, `MemoryHigh 608 MiB`, `MemoryMax 768 MiB`, RAM lúc đọc khoảng 39 MiB; đây là giới hạn và mẫu hiện trạng để đặt ngân sách thử tải. Giữ model cũ, flag scope và rollback chỉ kích hoạt sau duyệt. G03, G06, G07 public, G10–G11, G13 và G15 tiếp tục mở. [Handoff P07](../../release/v1/p07-handoff.json)
