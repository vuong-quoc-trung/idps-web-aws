# P12 · Data Admission và chốt SQLite live

## 1. WS-09 · Bảo toàn replay khi xóa vector

NGINX dùng `$request_id` và thời điểm dispatch cho nhánh SIGNED. `receiver.record` tra theo `(lineage, request_id)` rồi so `dispatch_ns`, `vector_sha256` và `model_sha256`. `serve.drain` ghi và fsync journal trước khi xóa outbox. `https_research::ingest` đối soát receipt theo request và định danh model. Deadline scoring và cache nonce ở edge phục vụ các mục đích riêng. Cả mã nguồn và runtime chưa chứng minh khóa SQLite hết hiệu lực sau 7 ngày. Giữ đủ 726 khóa trên dòng đủ tuổi và 251 khóa trên dòng còn hạn hoặc chưa rõ tuổi. [Gateway](../../security-web/deploy/aws-r48/gateway.py) · [Receiver](../../ai-training/contracts/https-shadow-r35/receiver.py) · [Scorer](../../ai-training/contracts/https-model-r36/serve.py) · [Ingest](../../security-web/src/https_research.rs)

Chọn B và bỏ riêng `data.features`. Mã đang chạy khớp pin của cả hai module scorer. Bản sao SQLite trong RAM trên EC2, không swap, xác minh nguyên vẹn 1.040 receipt, các khóa/digest, cờ conflict, trigger và outbox. Cùng khóa sau scrub vẫn duplicate, thay đổi định danh vẫn quarantine, journal conflict không chứa vector, restore khớp bản gốc. Outbox live bằng 0 trước thao tác. Snapshot pre-cut 0600 được tạo và đối chiếu trước khi transaction cho phép ghi. [Scrubber](../../scripts/v1/p12_scrub_receipts.py) · [Retention evidence](../../release/v1/p12-retention-closure-evidence.json)

**SQLite live 977 → 0 vector, 1.040 receipt được bảo toàn tại thời điểm thao tác.** Transaction mất 63,5 ms, VACUUM mất 11,0 ms. Sau đó quick check đạt, freelist và outbox bằng 0. Ba request SIGNED lành tính có 3/3 input, receipt và SCORED, 0 conflict, 0 lỗi mức error trong scorer journal ở cửa sổ kiểm. [SQLite backup và VACUUM](https://sqlite.org/lang_vacuum.html) · [Readback](../../release/v1/p12-retention-closure-evidence.json)

Snapshot `/var/backups/websentinel-p12-retention/p12-20261204T125540Z/receipts.db` vẫn chứa 977 vector trên root volume. Áp dụng kỳ giữ 7 ngày cho snapshot pre-cut. SRE và Privacy Owner đối chiếu vòng đời và xác nhận xử lý thủ công khi đến hạn **11/12/2026 12:55:40 UTC**. Phạm vi xóa được xác nhận ở SQLite live và freelist. Bản sao ngoài phạm vi kiểm kê và mức xóa vật lý trên volume vẫn chưa xác minh. Nếu cần phục hồi, mở snapshot ở môi trường cô lập và đối soát receipt mới cùng outbox/journal trước khi xem xét khôi phục runtime. G13 vẫn mở. [Retention evidence](../../release/v1/p12-retention-closure-evidence.json) · [Recovery P11](../../release/v1/p11-recovery-evidence.json)

## 2. Tiếp nhận bốn gói

Đã kiểm khu vực tiếp nhận riêng `~/.local/share/websentinel/research/p12/intake` và các thư mục dữ liệu nghiên cứu được chỉ định. Chưa có manifest được duyệt, artifact mã hoá, projection của bốn gói hoặc roster fingerprint tham chiếu hoàn chỉnh. Cả bốn gói có support thực nhận bằng 0 và chưa có bằng chứng cấp quyền hay review nhãn của đợt tiếp nhận này. WAF Development, P07B, R2 Fresh và R3 Fresh là tham chiếu exposure giữ nguyên trạng thái. [Admission evidence](../../release/v1/p12-admission-evidence.json)

| Gói | Trạng thái | Thiếu hụt |
|---|---|---|
| Rule Development | BLOCKED_APPROVED_ARTIFACT_MISSING | Cả hai lớp, đơn vị chính và quota Kish Owner đăng ký trước |
| AI Native Development | BLOCKED_APPROVED_ARTIFACT_MISSING | Cả hai lớp ở TRAIN, VALIDATION, CAL_FIT và CAL_OP, độ phủ SIGNED/DIRECT, method, tiếng Việt UTF-8 và quota Kish Owner đăng ký trước |
| G03 Holdout | BLOCKED_APPROVED_ARTIFACT_MISSING | 1.000 benign và 500 positive hiệu dụng ở đơn vị request. Chưa niêm phong. |
| G06 Holdout | BLOCKED_APPROVED_ARTIFACT_MISSING | 1.000 benign và 500 positive hiệu dụng ở đơn vị request. Chưa niêm phong. |

## 3. Toolchain và bàn giao Owner

CLI nhận từng task riêng. SHA-256 manifest từ kênh Owner/Custodian độc lập ràng buộc quyền, thời hạn, lineage, provenance, adjudication, phạm vi, roster exposure và artifact. Scanner từ chối metadata chứa field ngoài schema hoặc mẫu credential/PII đã định nghĩa. Việc kiểm dữ liệu tại nguồn, tính xác thực của hồ sơ quyền và việc giữ khoá dựa trên xác nhận của Custodian. CLI đối chiếu định dạng và SHA-256 tệp mã hóa trong lúc sao chép. Khoá Holdout giữ tại Custodian tới P14. [CLI](../../scripts/v1/p12_data_admit.py) · [Mẫu và lệnh](../../release/v1/p12-owner-intake-templates/README.md)

CLI dùng Kish `(sum n_g)^2 / sum(n_g^2)` theo lớp, đơn vị, role và phân tầng. Dùng component nối các fingerprint phụ thuộc chung, loại đơn vị và exact trùng. Các kiểm tra chéo dùng exact, canonical, template, near-band, vector theo ABI có thể so sánh, nguồn, phiên, nhóm capture và khoảng thu thập. Roster phải đủ 405.061 dòng WAF Development (399.019 TRAIN), 1.086 P07B, 706 R2 Fresh và 1.321 R3 Fresh. Đối chiếu thêm giữa các gói đến trước và đến sau trong cùng kho custody. Đã thử đầy đủ logic với fixture tổng hợp vô hại. Support, độ phủ và chống rò rỉ của dữ liệu thật vẫn chờ Custodian nạp roster và gói tương ứng. [Schema roster](../../contracts/p12-exposure-reference-v1.schema.json) · [Evidence](../../release/v1/p12-admission-evidence.json)

## 4. Readiness và tiêu chí giữ nguyên

**P08A** và **P08B-R3** vẫn chờ dữ liệu phát triển đúng quyền của từng gói. **G03** và **G06** chờ các Holdout độc lập riêng. Gói Development đạt có thể mở công việc nghiên cứu tương ứng khi Owner cho phép. P14 yêu cầu khóa candidate và evaluator trước khi Custodian mở Holdout. Các chỉ số đã đăng ký giữ nguyên. Rule cần Recall ≥90%, Precision ≥90%, FPR ≤1% và BA ≥90%. AI cần Recall ≥85%, Accuracy ≥85%, FPR ≤1%, BA ≥R37 và Coverage ≥99%. P12 có 0 huấn luyện mới và 0 lượt đánh giá Holdout. [Handoff](../../release/v1/p12-data-admission-handoff.json)

## 5. Checklist và AWS readback

Checklist giữ đủ 23 mục, gồm 2 CLOSED, 9 AWS_VERIFIED theo phạm vi, 1 LOCAL_VERIFIED, 7 OPEN và 4 BLOCKED. WS-02/WS-04 giữ phạm vi P11, WS-09 xác minh live với việc theo dõi snapshot còn mở và WS-14 giữ phạm vi phục hồi cùng host. G03, G06, G07 public, G10–G11, G13 và G15 vẫn mở. [Checklist](WEBSENTINEL_V1_MASTER_CLOSURE_CHECKLIST.md)

Readback xác nhận backend `bde167d` và binary khớp P11, Security PID 932929, Scorer PID 918328, 8/8 dịch vụ active và hai site HTTPS 200. Frontend `61682b5` khớp 4/4 asset. Registry 59/58, Suricata 26 loaded, Security 22 migration và Student 2 Flyway. R37 giữ SHA-256, ngưỡng `> 0.7664756774902344` và Advisory tối đa ALERT. Prevention MANUAL, AUTO_BLOCK=false, 0 lease/kernel/pending job. Hồi quy P12 và các test tương thích đạt 30 test cộng diễn tập P11 trong cgroup 2 CPU, 4 GiB, 0 swap. [Admission evidence](../../release/v1/p12-admission-evidence.json)

Bước tiếp theo do Owner/Custodian bàn giao nguồn đúng quyền cho gói sẵn sàng đầu tiên. P08A, P08B-R3 và đánh giá P14 giữ trạng thái chờ theo dữ liệu tương ứng. [Mẫu bàn giao](../../release/v1/p12-owner-intake-templates/README.md)
