# WebSentinel Version 1.0 — Master System Audit, Architecture Review & Engineering Plan

**Phase 0 · 28/11/2026 · AWS staging đang phục vụ · Quyết định phát hành: giữ Beta.**\
Chủ thể kiểm toán là hệ thống WebSentinel của dự án PBL4. “AWS” dưới đây chỉ môi trường Singapore đã nhận diện trong hồ sơ bàn giao. Tất cả giờ ở báo cáo dùng UTC+7, trừ nơi ghi rõ UTC. Các mốc nghiệm thu, thời lượng, ngân sách công sức và thiết kế tương lai mang trạng thái **PROPOSED**.

## Cập nhật lộ trình sau P07B

Owner đã chốt Hướng B+. Trình tự hiện hành là P07B chuẩn bị dữ liệu và feature → P08B nghiên cứu AI → P08A tối ưu Rule khi có corpus đúng phạm vi → P09 tích hợp AI và Hybrid → đánh giá độc lập Rule, AI và Hybrid → Final Acceptance. P08A vẫn là hạng mục bắt buộc của lộ trình. Các chuẩn chứng cứ G03/G06 và điều kiện Stable tiếp tục áp dụng. [Báo cáo P07B](docs/v1/P07B_FEATURE_AND_DATA_READINESS.md) · [Giao thức P08B](release/v1/p08b-experiment-protocol.json)

### Readback sau P08B

P08B kết thúc `NO_QUALIFIED_CANDIDATE`. Giữ R37 frozen. P08A vẫn chờ cohort Rule hai lớp đúng scope. P09 chưa sẵn sàng tích hợp model mới. Nhánh URI/Unicode cần archive development tách exposed holdout, mapping kiểm chứng, quyền sử dụng và giao thức mới được duyệt trước một vòng nghiên cứu tiếp theo. Tiêu chí độc lập G03/G06 giữ nguyên. [Báo cáo P08B](docs/v1/AI_MODEL_TRAINING_OPTIMIZATION_P08B.md)

### Điều kiện mở P08B-R2

CLI intake đối chiếu đúng roster nhưng từ chối archive WAF mixed-chunk trước giải mã. Custodian cần cung cấp bản Development-only được tách từ kho phù hợp. Sau đó mới chạy back-projection, kiểm ABI v2 và khóa fresh benign panel cùng protocol. P08A bảo lưu với blocker dữ liệu riêng. P09 vẫn chặn ứng viên HGB đã bị loại. [Handoff R2](release/v1/p08b-r2-handoff.json)

### Readback sau P08B-R2

Custodian đã cho phép tách mù trong RAM. 405.061 dòng Development đã nạp và đối chiếu URI100. ABI v2 cải thiện projection Unicode trên fixture, nhưng giao vector giữa các split và coverage Validation 96,75% chặn khóa protocol. P08B-R2 có 0 fit. Tiếp tục từ cổng pre-fit với ABI hoặc embargo component đã đăng ký, đồng nhất chuẩn hóa Unicode và đối chiếu lại panel lành tính. P08A vẫn chờ dữ liệu Rule phù hợp. P09 tiếp tục chặn tích hợp ứng viên mới. [Báo cáo R2](docs/v1/AI_MODEL_TRAINING_P08B_R2.md)

### Readback sau ABI v2.1 Remediation

ABI v2.1 đạt 100% projection, 0 giao vector và parity trên fixture. Giao thức dừng trước fit vì lõi URI100 vẫn phụ thuộc văn bản cá nhân giả lập. Cần quyết định hợp đồng lọc tại dispatch rồi kiểm chứng lại trên toàn bộ cohort. P08A bảo lưu. P09A UI Hotfix đã nghiệm thu, còn pipeline accounting và DIRECT shadow thuộc P09 khi có ứng viên. [Báo cáo remediation](docs/v1/AI_MODEL_TRAINING_P08B_R2.md)

### Pipeline P09A và cổng nghiên cứu R2

P09A-FINAL đạt `AWS_ACCEPTED_SCOPED` cho ba bản sửa pipeline trong bản dựng `p09a-7022ee3`. R37 giữ nguyên phạm vi SIGNED và quyền tư vấn. Thử nghiệm R2 WAF MIT ngoại tuyến trước đó kết thúc `NO_QUALIFIED_CANDIDATE`. ABI cải thiện độ phủ Unicode nhưng R2 hụt Recall và tăng FP DIRECT trên panel lành tính. P08A giữ điều kiện dữ liệu riêng. P09B chờ ứng viên đủ điều kiện, thẩm định quyền riêng tư runtime và nghiệm thu DIRECT shadow. R3 cần dữ liệu native có nhãn đại diện theo leg, method và Unicode, độc lập với panel đã mở. [Nghiệm thu P09A](docs/v1/P09A_AI_INPUT_PIPELINE_ACCEPTANCE.md) · [Handoff](release/v1/p09-handoff.json)


### Lộ trình và ràng buộc cấu hình sau P11

Lộ trình chính thức **P11 Engineering Closure → P12 Data Acquisition & Privacy-by-Design → P08A + P08B-R3 Rule & AI Quality → P09B Runtime Privacy & Safe Shadow → P13 Performance, Stability & Full DR → P14 Independent Evaluation & Stable**.

Mỗi bằng chứng nghiệm thu phải gắn source commit, binary/model hash, cấu hình và phạm vi quan sát. Khi thay đổi model, ABI, ruleset, config, schema hoặc trust boundary, kiểm chứng lại các gate bị ảnh hưởng trên cấu hình cuối. P09B chỉ tích hợp privacy và shadow có kiểm soát. Bất kỳ quyền thực thi mới nào cần đánh giá độc lập ở P14 và phê duyệt riêng. Gọi V1.0 Stable khi toàn bộ gate bắt buộc đạt trên cùng baseline. [Master Closure Checklist](docs/v1/WEBSENTINEL_V1_MASTER_CLOSURE_CHECKLIST.md)

### Readback sau P12

WS-09 đã nghiệm thu SQLite live. Đã xóa riêng trường vector ở 977 receipt và chạy VACUUM, giữ nguyên khóa replay và trạng thái receipt. Snapshot pre-cut 0600 vẫn chứa dữ liệu lịch sử và đến hạn rà soát 11/12/2026 12:55:40 UTC. WS-14/G13 tiếp tục mở cho backup độc lập khỏi volume và diễn tập mất host.

P12 đã bàn giao CLI và mẫu manifest cho bốn gói. Tại mốc kiểm tra, Custodian chưa cung cấp gói nào. P08A và P08B-R3 mở riêng khi gói Development tương ứng được nạp. G03 và G06 chuẩn bị, niêm phong và đánh giá độc lập theo từng gói, giữ quyền mở tại P14. Các gate G03, G06, G07 public, G10–G11, G13 và G15 vẫn mở. [Báo cáo P12](docs/v1/P12_DATA_ADMISSION.md) · [P12 handoff](release/v1/p12-data-admission-handoff.json)

### Readback sau P12-AUTO và P13A

P13A đã phục hồi được Security DB, Student DB và 19 thành phần từ ciphertext ngoài EC2, với 4,632 giây tính từ bắt đầu giải mã đến khi kiểm xong DB và artifact. G13 còn yêu cầu diễn tập full-service boot, ký gửi khóa độc lập và cutoff phối hợp. Bài tải 208 request đã đối soát đủ, bài soak 900 giây đã hoàn thành ở client và monitoring. SSM hết hạn sau soak, nên đối soát 600 API và thống kê Suricata cuối cửa sổ còn chờ. G10/G11 tiếp tục mở.

P12-AUTO đối chiếu lịch sử exposure ở mức wire, decoded và template. Cả bốn gói vẫn thiếu dữ liệu được phân xử độc lập và roster với lineage đủ chiều. Giữ P08A và P08B-R3 chờ theo từng gói. WS-23 đã đóng trong phạm vi fixture. WS-21 mở cho tái lập binary byte-for-byte. [Báo cáo](docs/v1/P12_AUTO_AND_P13A_CLOSURE.md) · [Checklist](docs/v1/WEBSENTINEL_V1_MASTER_CLOSURE_CHECKLIST.md)

## 1. Executive Summary

WebSentinel đã có đường giám sát hoạt động thực tế trên một EC2. Đã đối chiếu binary Rust đang chạy trong `/proc`, HTML và assets được HTML tham chiếu, file model, journal của tiến trình Suricata và dữ liệu đã lưu ở cả hai DB. **Khoảng trống cần sửa trước tiên là tính đầy đủ của bằng chứng và khả năng giải thích quyết định ở từng request.** Việc thêm luật hoặc train lại ngay sẽ không giải quyết được khoảng trống này.

| Kết quả có thể dùng để ra quyết định | Ý nghĩa đối với v1 | Chứng cứ |
|---|---|---|
| **VERIFIED** · 27 luật Suricata nạp thành công, 0 lỗi. Trong 24 giờ có 171 HTTP transaction và 19 cảnh báo EVE, cả 19 cùng SID SYN Burst. PostgreSQL phản ánh đúng hai số này. | Driver, parser và UI không phải lời giải thích chung cho phân bố SID. Cần kiểm tra điều kiện quan sát trên từng leg. | HOST, W24, §8 |
| **VERIFIED** · 17/17 cảnh báo NGINX trong cửa sổ thuộc nhánh direct. 106 request direct không đi qua nhánh HTTP dành cho sensor và scorer. | Không thể dùng 17 cảnh báo trên làm mẫu số recall Suricata hay AI. | EDGE, W24, §8–11 |
| **VERIFIED** · 171/171 request signed có score R37 dưới ngưỡng. Cả 171 có edge, Audit, EVE và Lua lưu được, nhưng chỉ **111/171** có output tương quan `MATCHED`. | Có thể khoanh 60 trường hợp tới trước đầu ra correlator. Cần đếm lý do loại, trễ và lỗi theo nguồn trước khi nâng quyền Prevention. | COR, W24 |
| **PARTIAL** · R37 đạt recall 86,04%, FPR 0,41% trên WAF development holdout. Số ghi nhận đã nhập vào bốn tập native của đợt freeze đều bằng 0. | Chất lượng có nhãn trên AWS là **UNVERIFIED**. G06 bị chặn ở dữ liệu đánh giá độc lập. | ML, §11 |
| **VERIFIED** · Manual IPv4 web đang bật trong scope actuator, AUTO_BLOCK tắt. Có 8 BLOCK thành công, trong đó 3 đích IPv4 global. Hai BLOCK từng trả ERROR. Kernel và DB đều không có lease còn hiệu lực tại lúc đọc. | Hồ sơ R62 “public OFF” đã lỗi thời đối với manual. Packet drop public và quyền chặn tự động public là hai câu hỏi cần chứng cứ riêng. | FW, HOST, DB |
| **PARTIAL** · Budget 25 USD/tháng, Lambda auto-stop đang dry run. Root EBS xóa theo termination, tài khoản có 0 EBS snapshot cho đúng volume. Có dump trong guest. | Chưa chứng minh khả năng hồi phục khi mất volume. Kiểm soát giờ máy và diễn tập restore phải đi trước Stable. | AWS, HOST, BETA |

**Quyết định kỹ thuật:** giữ NGINX, Suricata, Java, Rust/Axum, scorer ONNX, PostgreSQL, SSE và actuator hiện có. Xây contract evidence/attribution dùng chung, kiểm soát scope observation và hoàn tất recovery trên một EC2. Chỉ đưa AI v1 vào chiến dịch có giới hạn khi mẫu số, lineage và nhãn đã sẵn sàng. **V1 Stable hiện BLOCKED.**

## 2. Current Project Status

| Nhãn dùng trong báo cáo | Cách hiểu |
|---|---|
| VERIFIED | Đã đối chiếu trực tiếp cho đối tượng, phiên bản, thời điểm và phạm vi ghi cạnh kết quả. Một lần nạp luật hoặc một lần trả score chỉ xác minh hành vi đó. |
| PARTIAL | Có bằng chứng cho một phần yêu cầu. Phần thiếu được nêu cụ thể. |
| UNVERIFIED | Chưa có phép đo, nhãn, provenance hoặc thử nghiệm đủ để quyết định. |
| BLOCKED | Chưa thể đạt mục tiêu vì thiếu điều kiện xác định, ví dụ chưa có cohort test độc lập. |
| PROPOSED | Thiết kế, chỉ tiêu, ước lượng hoặc thử nghiệm cho phase sau. |

**Sổ bằng chứng.** Các đường dẫn nguồn viết ngắn trong báo cáo tính từ cây tích hợp ở `6e1c1e0`. Checkout đang chứa báo cáo cũ hơn cây này. Liên kết dưới đây cố định theo commit để tránh tra nhầm phiên bản.

| Mã | Nguồn kiểm tra và phạm vi |
|---|---|
| GIT | `git ls-remote --symref origin`, `rev-parse`, `rev-list --left-right --count`, `worktree list`, status chỉ đọc và lịch sử. [Cây nguồn đã kiểm](https://github.com/vuong-quoc-trung/idps-web-aws/tree/6e1c1e09dbf0ab852716a1f96204629136273ecc) |
| AWS | CLI với profile staging sẵn có. STS, EC2 Describe instances/status/type/attributes/volumes/addresses/SG/VPC/routes/NACL/snapshots, SSM instance information, Budgets, Scheduler, Lambda và CloudWatch hourly. Inventory chỉ áp dụng cho tài nguyên gắn với instance đích. SSM ListCommandInvocations trả AccessDeniedException. Đã kiểm guest qua kênh quản trị SSM có sẵn. |
| HOST | Phiên đọc guest, 11:41–11:47; đối soát bổ sung khóa alert và capability lúc 12:00. `systemctl show/list-units/list-unit-files`, PID/exe/cgroup, các cờ runtime chọn lọc, journal theo invocation, file hash, metadata socket, cert trên đĩa, route/listener, log rotation, đọc riêng table nftables của WebSentinel. Không có phép thử tác động traffic. |
| DB, W24 | PostgreSQL qua psql với `default_transaction_read_only=on`, timeout câu lệnh 4,5 giây và timeout lock 700 ms. DB là ảnh tại thời điểm đọc. W24 là khoảng nửa mở **[27/11 11:40, 28/11 11:40)**. Dùng `normalized_events.observed_at`, `security_alerts.occurred_at`, `request_correlations.received_at` cho các bảng tương ứng. Đối chiếu roster theo request, edge/EVE timestamp, journal scorer, file hiện hành và các vòng xoay còn lưu. Kết quả chỉ xuất aggregate. |
| BETA | [Bàn giao AWS](https://github.com/vuong-quoc-trung/idps-web-aws/blob/6e1c1e09dbf0ab852716a1f96204629136273ecc/docs/AWS_STAGING_OPERATIONS_HANDOFF.md), [freeze PBL4](https://github.com/vuong-quoc-trung/idps-web-aws/blob/6e1c1e09dbf0ab852716a1f96204629136273ecc/docs/evidence/final-aws/freeze.json), [nghiệm thu actuator](https://github.com/vuong-quoc-trung/idps-web-aws/blob/6e1c1e09dbf0ab852716a1f96204629136273ecc/docs/evidence/final-aws/acceptance.json). Chứng cứ lịch sử, so với HOST khi mô tả hiện tại. |
| EDGE, COR | [gateway.py](https://github.com/vuong-quoc-trung/idps-web-aws/blob/6e1c1e09dbf0ab852716a1f96204629136273ecc/security-web/deploy/aws-r48/gateway.py), [correlate.py](https://github.com/vuong-quoc-trung/idps-web-aws/blob/6e1c1e09dbf0ab852716a1f96204629136273ecc/security-web/deploy/aws-r48/correlate.py), `update.py::logrotate`, `src/{three_source,ingest,suricata_origin,hybrid}.rs`. |
| DET, DATA | [Luật sensor](https://github.com/vuong-quoc-trung/idps-web-aws/blob/6e1c1e09dbf0ab852716a1f96204629136273ecc/security-web/suricata/pbl4.rules), `src/main.rs::api_rules`, `detection.rs::detect`, `nginx_detection.rs::RULES`, `application_detection.rs::RULES`, `security_detection.rs::matches`. [Migrations](https://github.com/vuong-quoc-trung/idps-web-aws/tree/6e1c1e09dbf0ab852716a1f96204629136273ecc/security-web/migrations), `contracts/canonical-event-v1.schema.json`, `src/{events,application_audit}.rs`, `alert_detail.sql`. |
| ML | [Freeze và evidence R37](https://github.com/vuong-quoc-trung/idps-web-aws/tree/6e1c1e09dbf0ab852716a1f96204629136273ecc/ai-training/contracts/quality-freeze-r37), [đánh giá và so sánh theo nguồn](https://github.com/vuong-quoc-trung/idps-web-aws/blob/6e1c1e09dbf0ab852716a1f96204629136273ecc/docs/121_T09_R37_FINAL_AI_QUALITY_AND_MODEL_FREEZE.md), `https-shadow-r35/{schema.json,receiver.py}`, `src/{https_research.rs,ai_report.sql,ai_lookup.sql}`. |
| FW | `src/{prevention,firewall,aws_firewall,network,controlled_prevention,hybrid}.rs`, `aws-r48/{scoped_actuator.py,websentinel-aws-prevention.service}`, [canary R61](https://github.com/vuong-quoc-trung/idps-web-aws/blob/6e1c1e09dbf0ab852716a1f96204629136273ecc/docs/evidence/r61/acceptance.json). |
| UI, JAVA | [Frontend Security](https://github.com/vuong-quoc-trung/idps-web-aws/tree/6e1c1e09dbf0ab852716a1f96204629136273ecc/security-web/frontend/src), [Student Web](https://github.com/vuong-quoc-trung/idps-web-aws/tree/6e1c1e09dbf0ab852716a1f96204629136273ecc/student-web), đặc biệt `App.tsx`, `ProtectedRoute`, `SecurityConfiguration`, `RequestAttribution.resolve`, `SecurityAuditService`. |
| LAB | `docs/FOUNDATION_VALIDATION.json`, `COMMIT_READINESS_VALIDATION.json`, `docs/evidence/{r57,r58,r60,r61}/acceptance.json`, `security-web/deploy/local-r38/evidence/database.json`. Phiên bản cũ, marker hoặc namespace riêng được ghi rõ khi dùng. |

Phase 0 đọc metadata và bằng chứng sẵn có. Các phép đọc PostgreSQL chỉ trả số liệu kỹ thuật. Không lấy hồ sơ người dùng, đăng nhập web, chạy simulator, build, test tạo dữ liệu hoặc chạy lại acceptance.

## 3. Git and AWS Deployment Verification

| Đối tượng | Kết quả xác minh |
|---|---|
| Remote mặc định | `origin/HEAD → main`, HEAD `c19becd119283d1fd01d46b8263465c1fd854d4d` (“Initial commit”). Dòng tích hợp sản phẩm là `feature/ai-idps-https-ml-integration`. Cả hai ref được đọc trực tiếp từ remote. |
| Workspace nhận báo cáo | `/home/trung/projects/idps-r35`, HEAD `e80b6418aead7c1125dce3ec4f328f6faf4313e8`. Cùng nhánh tích hợp nhưng chậm 101 commit, 238 đường dẫn khác giữa hai tree. Trước audit có `docs/129_T09_R44_AWS_PREFLIGHT.md` untracked. |
| Cây được dùng kiểm mã | Worktree `r45-aws-acceptance/idps-r35` detached ở **`6e1c1e09dbf0ab852716a1f96204629136273ecc`**, trùng SHA nhánh trên remote. Có sửa đổi simulator và bản audit cũ ngoài commit. Không dùng chúng như bản phát hành. Worktree `idps-web-aws` ở nhánh shadow `173149f` có thay đổi riêng. Thư mục `web-idps` là cây lab cũ. |
| Mốc lịch sử | Local Beta.2 → R47/R48 lên EC2 → R61 canary → R62 cài package → freeze ứng dụng `d10f1f3` → manual scoped web `5f90cc0` → rotation `1bc5216` → ingress SYN `67b71a0` → request-bound evidence `82fb5927264c206ecede52ff5e2a111ac04692cc` → JSON detail `6e1c1e0` (một commit sau mốc yêu cầu). [Thay đổi JSON cuối](https://github.com/vuong-quoc-trung/idps-web-aws/commit/6e1c1e09dbf0ab852716a1f96204629136273ecc) |

**SHA-256 trực tiếp trong guest.** Index Security của freeze cũ bắt đầu `0632ad43`, binary cũ `41a205b1`. Hai artifact đó đã thay. Bộ package JSON detail lưu cục bộ ngày 27/11 có digest binary và bytes index/JS/CSS trùng bản chạy. SHA của generator, correlator, rule file và actuator trùng bản nguồn tích hợp. Việc gắn toàn bộ binary vào một clean build từ commit vẫn **PARTIAL** do chưa có build attestation toàn bộ release. [HOST, GIT, BETA]

| Thành phần / phạm vi hash | SHA-256 đang kiểm được |
|---|---|
| Rust executable trên đĩa và `/proc/<MainPID>/exe` | `95b584d94f6e9a693cf6d1da652c01fa42ac5fef878a79a268e9450ae5f800c3` |
| Security HTML | `c9c77d22158cb48dd2a4e8ec0d13f438ea195a4beefb7d65408e61c39d8b5a9f` |
| Security JS / CSS được index trỏ tới | `bc1bcafa89d233f5fb2d774d5b79aa527929bb561b2c0996b205fcdf22255093` / `06483104cf6db59eb0e83fe7d6c0cd5de1f7f965ff0ef715869bd65b66cb3589` |
| Student JAR / HTML | `3e5fc58174c3793956f80238efe334a525e9dc4ea485c0a34d4bd97192add7af` / `54c5415982a3792a98502678ac43fd72a0db5a47fc06454c147d84fe79afa7aa` |
| Student entry JS / CSS | `79d5630b47a35955291ce265fdf2b15044e0c9b0dd042021f5bec0e181a73449` / `8acd3f247ef113a5c49a97a42e708794a595838f9d9a88e77e713ba8486f3ba3` |
| ONNX R37 trên đĩa, registry và receipt active | `91fe8bad280f7c103adc3601579e350fccd1e3b0de65d43c062aec5b34e60aff` |
| Suricata rules / YAML triển khai | `799d8112a7f1a941cf69e7cdb90b1158b2195a9990e6e1e5e2004360bd046033` / `40168179d5517343fbfcfe7bcc288494569f303b629298252ac8aef6d18a02ad` |
| Gateway generator / correlator Python | `9be1ba1c4b18b4fba80fddb1d651d648fcfad1afe3575e0b6b78d845611e8f74` / `4b2db9723048aed23fbe4caa978a8c8bd29e55e82670bfb011bfd7840f5cc5eb` |
| NGINX site config trên đĩa / actuator Python | `45fb9408b6e4983318398008180e864659dd0ab1e212c0317baac1cd30b36bdc` / `8c96e61ec348f9258f4c5b616a6b577f6d704e26a906e48133de7c1bf7fa05b1` |

Cách tái đối chiếu khi phát hành là lấy PID từ unit, hash executable, đọc index trước khi hash assets, so SHA/version của receipt, so ledger migration và manifest release. `frontend/dist` Security không có file tracked. Bản dist cũ trong worktree trỏ bộ asset khác với EC2. Chọn file mới nhất theo tên hoặc thời gian có thể nhận nhầm build. Cache đối chiếu là `/var/tmp/websentinel-json-details.lpUguMAF/package/{security.sha256,dist/}`, có thể bị hệ điều hành thu hồi. [HOST, GIT]

## 4. AS-IS Architecture

```mermaid
flowchart LR
  Client[Trình duyệt] --> EIP[EIP · IGW · SG · ENI]
  EIP --> Edge[NGINX TLS · hai virtual host]
  Edge --> Static[Student UI tĩnh]
  Edge -->|API direct| Java[Student Spring]
  Edge -->|allowlist signed| Leg[HTTP leg riêng trên loopback]
  Leg --> Java
  Edge -->|Security HTTP / SSE| Rust[Rust Axum · API / ingest]
  EIP -. SYN ingress .-> IDS[Suricata AF_PACKET]
  Leg -. HTTP hai chiều .-> IDS
  Edge -->|mirror qua Unix socket| AI[Receiver · scorer R37]
  Edge --> Logs[Access JSONL]
  Java --> Audit[Student Audit JSONL]
  Java --> StudentDB[(PostgreSQL Student)]
  IDS --> Sensor[EVE JSONL / Lua TSV]
  Logs --> Cor[Python correlator]
  Audit --> Cor
  Sensor --> Cor
  Logs --> Rust
  Audit --> Rust
  Sensor --> Rust
  Cor -->|journal kết quả| Rust
  AI -->|receipt journal| Rust
  Rust --> H[Hybrid worker trong Rust]
  H --> SecDB[(PostgreSQL Security)]
  Rust <--> SecDB
  SecDB -->|NOTIFY sau commit| Rust
  Rust -->|SSE resync / alert qua NGINX| Client
  Rust -->|action và Unix socket| Act[Actuator root giới hạn capability]
  Act <--> Kernel[nftables · scope quản lý]
```

Chỉ mirror của nhánh signed cấp input cho AI. Sensor có hai điểm bắt thực tế. Ingress đọc SYN tới cổng web trên ENI. HTTP sau TLS đi qua leg được chọn mới vào BPF loopback. Security Dashboard là một virtual host khác. Có request đi tới EC2 hoặc tới NGINX mà không tạo bản ghi Student API. [HOST, EDGE, BETA]

## 5. End-to-End Data Flow

| Thành phần, chủ dữ liệu | Input → output, giao thức và phạm vi quan sát | Điều kiện, đồng bộ, lỗi, phục hồi và điểm nghẽn |
|---|---|---|
| AWS networking · vận hành hạ tầng | Internet IPv4 → IGW/EIP → private ENI. SG TCP 80/443, một subnet/AZ. | Routing/SG trước Linux. Mất EC2/EBS ảnh hưởng cả hai site. AWS status checks chỉ đo lớp hạ tầng. [AWS] |
| NGINX · đội edge | TCP/TLS, SNI → static, Spring hoặc Axum qua HTTP. Với Student API tạo request ID, safe route label, status, kích thước và latency ở access JSONL. | Phụ thuộc cert/clock, app readiness, quyền reopen log. Edge tạo proof/receipt cho leg ký. Mất log trong cửa sổ tương quan vẫn có thể phục vụ thành công. [EDGE, HOST] |
| Student Web · chủ nghiệp vụ | Session/RBAC → controller/service/repository → PostgreSQL Student. Browser dùng API riêng của Student. | Spring Security quyết định quyền. DB nghiệp vụ và audit export có failure boundary riêng. Login, reset và thay đổi hồ sơ có dữ liệu nhạy cảm. [JAVA] |
| Student Audit · đội Student | Security filter → `AuditEvent` → DB access_logs và JSONL đã lọc. Có peer, request ID, outcome, role và tín hiệu server tùy sự kiện. | `SecurityAuditService` bắt lỗi hai writer riêng. Lỗi DB không ngăn nỗ lực ghi JSONL. Hai đích không có commit nguyên tử chung. Đối soát bằng event ID. [JAVA] |
| Suricata · đội detection | AF_PACKET ingress SYN hoặc HTTP sau proxy → EVE + Lua; native SID, tuple, flow, tx, generation. | Phụ thuộc BPF, parser, đúng leg/phiên bản rules, vòng đời sensor. Stats trong YAML này tắt. Thiếu drop counter gây khó định lượng packet loss. [EDGE, HOST] |
| Collector/normalizer · Rust | Tail nhiều file → canonical, quarantine, alert và cursor qua SQLx. Cùng process Security Web. | Cursor có generation/offset/anchor, identity receipt và unique constraint. Quarantine record quá lớn theo vùng byte/hash. Khi DB, I/O hoặc lock chậm, ingest và API dùng chung tài nguyên. [DATA, `ingest.rs`] |
| Correlator · đội evidence | Edge + Audit + EVE + Lua → join bằng ID/generation/flow/tx và proof → correlation JSONL → Rust → DB. | Poll 120 ms, bộ nhớ giới hạn, HMAC/nonce/epoch, cutoff. Đọc tail và khôi phục hữu hạn; rotation/restart/record loại âm thầm tạo khoảng trống. [COR, §10] |
| AI · đội ML | Projection method/target được phép → Unix socket có peer UID → receiver Python, scorer native qua pipe, ONNX → receipt đã lọc. Có journal/ghi nhận cục bộ và watcher Rust. | Một worker, queue hữu hạn, deadline/clock/schema/model SHA. ABSTAIN, conflict, inference error là trạng thái riêng. Watchdog sống có thể chưa có score mới. [ML, HOST] |
| Hybrid · đội policy | Evidence đã lưu + receipt đúng model → risk, nguồn, reason → incident/proposal/decision audit theo request. | Worker refresh bất đồng bộ, fingerprint và khóa unique; severity tối đa hạn chế cộng trùng. Bỏ link chỉ cùng flow khi tính rule risk. Incident có thể là LOG_ONLY. [`hybrid.rs::evaluate`, DB] |
| Prevention · đội an ninh | Admin qua Axum → DB action PENDING → worker → Unix socket root → nftables → readback → kết quả DB/audit. | Quyền nguồn gọi, scope, target, deadline, TTL còn lại, fingerprint và đồng bộ kernel. Hai hệ thống DB/kernel có thể lệch khi lỗi giữa chừng. [FW, §12] |
| PostgreSQL · DBA | Hai DB trên một cluster. SQLx/Flyway, schema và retention riêng. Alert INSERT → trigger NOTIFY. | Transaction, index, dedup. Volume chung làm sự cố storage lan qua hai sản phẩm. Bản ghi được giữ theo các giới hạn khác nhau. [DATA, HOST] |
| API/SSE/Dashboard · đội Security UI | Bearer → REST snapshot/search/detail và stream `/api/events`. JSON qua NGINX. React mở detail và lấy thêm evidence theo ID. | SSE gửi resync lúc kết nối/lag, heartbeat, reconnect backoff. NOTIFY là tín hiệu; DB là nơi phục hồi. Nhiều list/filter/poll tạo tải lặp. [UI, `realtime.rs`, §14] |

## 6. Feature Inventory

| Chức năng | Trạng thái và giới hạn |
|---|---|
| Student portal | **VERIFIED mã/bản cài, PARTIAL kiểm thử hành trình.** Trang đăng nhập/kích hoạt/khôi phục; dashboard, đổi mật khẩu, danh mục; ADMIN/STAFF quản lý sinh viên và chi tiết; STUDENT hồ sơ; ADMIN tài khoản và access logs. Có theme context riêng. Hành trình lịch sử ở R54–R55/freeze. Không truy cập tài khoản nghiệp vụ trong audit. [JAVA, BETA] |
| Detection, audit và triage | **VERIFIED** ghi alert ở ba nguồn, phân trang/tìm, detail, severity, triage có version và history. **PARTIAL** đối với toàn bộ 59 rule và tính nhất quán IP. [DET, DB, LAB] |
| AI & Hybrid | **VERIFIED** scorer nhận dữ liệu signed, status/score và decision được lưu. **BLOCKED** kiểm chứng chất lượng AWS độc lập. API research/AI cũ và controlled intake có nhánh profile riêng. [ML, `main.rs::router`] |
| Prevention | **VERIFIED** có manual action thật, kernel table giới hạn và queue. Rule/Hybrid có nghiệm thu canary độc lập. TTL dài, IPv6 enforcement và admin guard đầy đủ còn thiếu gate. [FW, HOST] |
| Realtime/operations | **VERIFIED lịch sử** SSE qua browser và trigger; **PARTIAL** với tải/concurrent reconnect của build hiện tại. Dashboard có trạng thái service, CPU/RAM, lưu lượng, nguồn quan sát, alert, action, audit. [BETA, UI] |
| API và dependency | Axum 0.8, Tokio, SQLx 0.8 + rustls, serde, Argon2, HMAC/SHA. Rust edition 2024, MSRV 1.88. React 19/Vite/TypeScript ở Security. Java 25, Spring Boot 4.1.1, MVC, JPA, Security, Flyway, mail và PostgreSQL ở Student. Các phiên bản khai báo từ Cargo.toml, pom.xml, package.json/lock. Chưa chứng nhận toàn bộ SBOM của release. |
| Entry point Security | `main.rs::router` có auth/login/me/logout; alerts/search/detail/triage/eligibility, stats/status/readiness, rules, application-audit, AI, hybrid-incidents/proposals, prevention proposals/review, blocked-ips, audit và events. Trên AWS bỏ route legacy `/api/ai-shadow` và `/api/prevention/ai-verdict`. |

## 7. Root Cause Analysis

| Hiện tượng | Nguyên nhân xác định và bằng chứng phản chứng | Hành động có thể kiểm chứng ở phase sau |
|---|---|---|
| Dashboard Suricata gần như chỉ có SYN Burst | **VERIFIED W24.** EVE gốc có 19 alert cùng SID, tương ứng 19 alert DB. Có cả 171 HTTP EVE. 16 alert gốc đến từ ENI, 3 từ loopback trong lịch sử cửa sổ cắt qua thời điểm sửa. 17 cảnh báo NGINX đều trên leg direct. Công cụ mạng thấy hai tập traffic khác nhau. | So ma trận route/leg trước và sau gate; kiểm từng SID trên fixture đúng điểm quan sát. Đối soát file → cursor → DB → view. |
| IP loopback xuất hiện trong điều tra | **VERIFIED.** Trong toàn bộ 39 alert Suricata còn lưu, 23 có network source loopback, 0 có `client_ip_verified=true`. Proxy tạo TCP connection mới. Commit `67b71a0` sửa capture/SID cho ingress; bản ghi cũ vẫn có giá trị lịch sử. | Hiển thị IP theo vai trò và interface, trạng thái unknown mặc định; lưu policy và sensor generation theo thời điểm. |
| Thiếu output ở 60 request signed | **VERIFIED ranh giới lỗi, PARTIAL nguyên nhân chi tiết.** Cả bốn nguồn của 60 request còn trong log, EVE đúng lo và có HTTP status, Lua có proof/receipt theo DB. Không thấy 60 ID trong correlation JSONL hoặc DB. Cả 60 trước 16:00 ngày 27/11 theo bucket giờ; 111 match ở các bucket từ 16:00. Hai lỗi mở access log ngày 27/11 trong NGINX error log phù hợp lỗi quyền reopen được sửa lúc 16:02. Không có reason ledger theo ID để quy cả 60 cho cùng một lỗi. | Fixture rotation đổi inode dưới tải hữu hạn, kiểm writer/reader/cursor. Ghi reject/expiry/eviction và thời điểm từng nguồn, phục hồi mà không nâng late evidence thành on-time. |
| AI ít cảnh báo | **VERIFIED W24.** Direct loại ở dispatch; signed được chấm toàn bộ, score tối đa 0,243584 dưới 0,766476. SQL report dùng 15 phút và lịch sử mới nhất 50. Thiếu independent label nên không tính được FN. | Hiển thị scope/funnel, phân loại missing/abstain; nghiên cứu representation trước khi chọn threshold. |
| Alert detail không có HTTP, hoặc các view có vẻ mâu thuẫn | **VERIFIED.** 19/19 SYN link FLOW_CONTEXT không có request/tx ID. `alert_detail.sql` chỉ mở rộng tối đa 5 matched transaction của flow, `application_audit.rs` cần match đúng generation/flow/tx để suy ra request. `82fb592` và `6e1c1e0` đã khôi phục detail có căn cứ và JSON đầy đủ hơn. Live chưa chứng minh mọi nhánh UI qua browser. | Giữ chi tiết theo loại evidence, hiển thị rõ link basis, số kết quả bị giới hạn và lý do vắng. |
| Lịch sử block khó truy về cảnh báo | **VERIFIED.** 16/16 action còn lưu có `event_id IS NULL`. UI AWS mở form manual và chép mã cảnh báo vào lý do; đường production từ chối event_id ở nhánh build dành cho lab. Gõ IP độc lập cũng hợp lệ theo policy hiện hành. | Thêm foreign key tham chiếu bằng chứng điều tra, độc lập với chứng cứ cấp quyền chặn; giữ lịch sử legacy với provenance chưa biết. [FW, UI] |

## 8. Detection Coverage Assessment

**Trạng thái hiển thị khác trạng thái nạp thực tế.** `operations.rs::annotate_rules` đặt `tested_current_deployment=false`, gán `deployment=UNVERIFIED` cho Suricata và chỉ so bytes file với build. `operations.ts::ruleDeployment` phản ánh đúng hạn chế đó. Lần đọc journal theo invocation của engine cho bằng chứng riêng về 27 luật nạp, 0 lỗi; UI hiện chưa lấy được bằng chứng này. P1 có thể đưa invocation ID, số loaded/failed, ruleset digest và thời điểm đo vào registry để operator phân biệt các mức xác minh.

**Rule inventory.** Catalog nội bộ gồm **27 Suricata + 13 NGINX + 19 Student Audit = 59**. 27 là số SID duy nhất trong đúng file có SHA ở §3, cũng là số engine nạp thành công theo journal **invocation đang chạy**. Rules Rust được biên dịch, có điều kiện đầu vào và nhánh theo profile. Endpoint catalog được xây từ mã, không phải bản kê lệnh do sensor xác nhận. Trong W24 có **6 định danh** phát alert (4 NGINX, 1 APP, 1 SID). Trên tất cả alert DB còn lưu là **7** (thêm APP-1002). Đây là bằng chứng phát hiện đã ghi trên AWS. **Số luật có biên bản dương/âm độc lập đạt gate v1: chưa xác lập.** Những bản nghiệm thu Foundation ghi 6 test edge/sensor offline thành công; thiếu manifest ánh xạ từng kết quả tới revision/checksum hiện hành. [DET, HOST, W24, LAB]

| Nguồn / ID (SID dưới đây đều có tiền tố 10000, hai chữ số cuối ghép vào tiền tố) | Ý nghĩa quản trị | Trạng thái phục vụ có bằng chứng |
|---|---|---|
| Suricata 01 | Tần suất TCP SYN ingress | Nạp; **19 W24**, 39 còn lưu. Kiểm chứng số alert và interface, nhãn tấn công/FP chưa biết. |
| 02, 08, 13, 25 | SQLi URI, nhóm URI timing/error, body timing, body boolean | Nạp; 0 hit W24 cho từng SID. Chỉ HTTP leg thích hợp, phụ thuộc buffer/parser. |
| 03, 26; 04; 05, 27 | XSS URI/body; traversal/LFI; command URI/body | Nạp; 0 hit W24. Các SID body có điều kiện method/route/kiểu nội dung. |
| 06, 07, 09, 10 | File/cấu hình nhạy cảm, UA scanner, login lỗi lặp, HTTP rate | Nạp; 0 hit W24. Điều kiện response/window/subject khác nhau. NAT/proxy có thể gom nhiều người. |
| 11, 12, 14, 16, 22 | Upload, SSRF URI/body, XML entity, JSON operator | Nạp; 0 hit W24. Ý nghĩa là dấu hiệu theo cú pháp, chưa xác nhận hậu quả nghiệp vụ. |
| 15, 23, 17, 18 | Framing, độ dài lặp, authority, method | Nạp; 0 hit W24. Một số đặc trưng gốc có thể bị edge từ chối hoặc chuẩn hóa trước HTTP leg. |
| 19, 20, 21, 24 | Lookup header, CRLF URI, template, header kiểu Shellshock | Nạp; 0 hit W24. Phải xác định vị trí quan sát giữ được trường nguồn. |
| NGINX SQLI, XSS, PATH_TRAVERSAL, COMMAND_INJECTION | Map ở edge trước redaction + adapter Rust | W24 lần lượt **5, 4, 5, 3**; toàn bộ lưu lần lượt 7, 5, 6, 3. Tổng số alert đếm theo rule, có thể nhiều rule cho một request. |
| SCANNER_UA, AUTH_BRUTE_FORCE | Dấu hiệu UA và cửa sổ auth failure | Mã có; 0 hit còn lưu cho nhóm này. Access format AWS chính không cấp UA trong W24. Auth phụ thuộc route/status/client và dedup request. |
| HTTP_REQUEST_BURST, HTTP_REJECTION_BURST, LARGE_RESPONSE_BURST, GATEWAY_ERROR_BURST | Rule proxy theo cửa sổ / bytes; gateway là scope proxy | Ba rule đầu chưa thấy hit W24. Gateway có 1 kết quả lab R58. Global episode không gán client/request. |
| UNEXPECTED_HTTP_METHOD, SENSITIVE_PATH_PROBE, PATH_ENUMERATION_BURST | Method đơn, route nhạy cảm, đếm distinct route | 0 hit W24. Route đã làm mờ có thể không phân biệt đủ path cho hai rule sau; cần đo overflow/redacted. |
| APP-1001…1005 | Auth lỗi, authz lỗi, probe, burst, nhiều request lỗi | 1002 có 1 alert còn lưu, ngoài W24. Bốn rule còn lại chưa thấy trong DB hiện còn. |
| APP-1006…1010 | Đăng nhập sau chuỗi lỗi, server error, đọc nhạy cảm nhiều, ghi nhanh, method probing | 0 hit còn lưu. Cần đúng outcome/method, tập route, chủ thể và cửa sổ. |
| APP-1011…1014 | Password spraying, object denial, mass assignment, privilege denial | 0 hit còn lưu. Server reason và định danh HMAC khi rule yêu cầu; generic 403 không đủ. |
| APP-1015…1019 | Session không hợp lệ, workflow denial, rate limit, CSRF, recovery token lỗi | 1015 có **1 W24**, 1018 có 1 ở lab R58. Những rule khác thiếu kết quả dương trong phạm vi đã đọc. |

Các SID lab 153001/161001/161002 có marker riêng, không thuộc 27 SID phục vụ. Bản ghi R57 từng có 512/382/711 observations và 0/16/0 alerts ở NGINX/Suricata/Student. Cửa sổ và revision khác; đây là lý do giữ scope/thời gian cạnh từng số. [`docs/evidence/{r57,r58,r61}/acceptance.json`]

**Kiểm tra trùng và cảnh báo nhầm.** W24 có 17 alert key NGINX cho 17 request khác nhau, 1 key APP cho 1 request và 19 key SYN cho 17 flow ID khác nhau. Với các alert liên kết request, nhóm theo (source, rule_name, request_id) có **0 nhóm lặp**. Nhiều alert chia sẻ flow ID có thể thuộc nhiều episode; phải đối chiếu generation, thời gian và nội dung trước khi hợp nhất. Không có tập nhãn benign/positive để công bố FPR của rule hay gọi các SYN là tấn công đã xác nhận. Trong toàn bộ raw EVE của W24, 3 alert lo nằm từ 16:03–16:14 ngày 27/11, 16 alert ENI bắt đầu từ 16:49 sau thay đổi capture. [HOST, DB, W24, GIT]

**Detection coverage matrix theo điểm nhìn.**

| Traffic / hành vi | NGINX | Suricata | Student Audit | AI | Kiểm soát chất lượng |
|---|---|---|---|---|---|
| TCP ingress, TLS chưa terminate | Connection tại edge, không có nội dung HTTP khi handshake chưa xong | BPF SYN IPv4 web; không cung cấp request ID | Ngoài phạm vi | Ngoài phạm vi | Negative control traffic bình thường; tách rate signal khỏi sự cố có nhãn. |
| Student signed, method/route hợp lệ | Main request, rule flags, signed leg | HTTP tx sau proxy, Lua + EVE | Kết quả Spring theo nghiệp vụ | Dispatch projection URI100 | Đối soát roster/nonce/tx và cutoff; test cả nhiều tx/flow. |
| Student direct API | HTTP method, safe label, 4 flags, status, size | SYN kết nối có thể thấy; direct HTTP upstream nằm ngoài BPF đã cấu hình | App outcome, actor/role được phép | Ngoài scope scorer hiện tại | Đo riêng số direct; chỉ thêm projection an toàn khi có mục đích và owner. |
| Static, Security vhost, request dừng tại edge | Phụ thuộc access format/location; W24 không đại diện toàn ingress | Có thể thấy SYN; thiếu HTTP leg Student | Thường không tới Spring | Ngoài hợp đồng signed | Inventory đường dẫn từ effective config; không dùng count Student để đại diện cả hai web. |
| Auth, CSRF, giao dịch dữ liệu | Proxy thấy outcome transport | Chỉ thấy giao thức của leg cho phép | Nguồn thẩm quyền về authz, session và business reason | Tại dispatch chưa biết kết quả cuối | Tách tín hiệu request-time và policy post-response. |
| Lỗi upstream, burst, NAT, asset lặp | Có rule global hoặc theo IP; cần cohort nền | Ngưỡng lưu lượng không chứng minh người dùng độc hại | Có event bình thường, không nhất thiết có alert | Advisory | Review đối chứng theo phiên/ngày, ghi FP có nhãn; dùng logical alert key để tránh cộng lại. |

**Nghiệm thu PROPOSED.** Mỗi rule có owner, revision, SHA ruleset hoặc binary, sensor/leg, prerequisite, policy, ngày kiểm, expected và observed tại producer, DB, API và UI. Mỗi rule áp dụng có ≥1 positive fixture đã gắn nhãn, ≥1 benign near-match và một ca không đủ dữ liệu; nhóm rate thêm kiểm hai phía ranh giới cửa sổ. Dùng normalized fixture, EVE/PCAP offline đã duyệt hoặc marker vô hại trong namespace đóng. Không suy từ fixture parser ra engine hit. Bắt buộc tách các cột *declared, loaded/compiled, applicable, observed, validated, disabled*. Điều kiện không quan sát được phải được ghi rõ tại gate thay vì tô xanh catalog. [DET, LAB]

## 9. Client IP Attribution Assessment

| Giá trị | Nguồn có thẩm quyền và thực trạng | Điều kiện dùng trong v1 |
|---|---|---|
| Network source/destination IP, port, interface | Kernel/sensor tại điểm capture. ENI và lo là hai điểm nhìn khác nhau. 19 SYN có 16 source ENI và 3 source lo; DB mới có interface cho 16, 3 bản ghi lịch sử thiếu interface dù EVE gốc có. | Giữ tuple, hướng, sensor instance, namespace/observation point và thời gian. Gắn nhãn IP mạng khi chỉ biết packet. |
| Peer IP, proxy IP | NGINX nhận TCP peer; Spring thấy peer của hop cuối. `RequestAttribution.resolve` chỉ tin XFF theo trusted peer, đi từ phải sang trái, giới hạn 16 hop/2.048 byte, từ chối header mâu thuẫn/không hợp lệ theo nhánh. | Ghi observed peer và trust policy version. Nếu chain lỗi, ghi trạng thái thay vì tự nâng peer mặc định thành người dùng đã xác minh. |
| Client IP do edge quan sát | Site config dùng `$remote_addr`, đặt lại XFF, tạo `$request_id`. Trong file site chính không thấy `$remote_port`, `$connection` hoặc `real_ip_header`. Không suy browser/device/actor cá thể từ IP NAT. | Thêm peer port/connection khi được duyệt và cần đối soát; ghi riêng loại socket/basis. Với proxy mới, xét trust ở toàn bộ config và đường vào trước khi dùng header. [NGINX realip](https://nginx.org/en/docs/http/ngx_http_realip_module.html) |
| IP trong Student Audit | JAVA lưu client/peer. Trong W24 có 276 ID giao NGINX–Audit, IP khớp cho 276; mỗi bên có 1 ID không có đối tác trong chính cửa sổ. | Tách unknown, direct-peer và trusted-forwarded, lưu reference tới edge nếu chứng minh được; tránh bù thiếu bằng join theo IP + thời gian. |
| IP trong Suricata | `Policy::resolve` giữ network_src_ip; switch post-proxy và trusted-edge=false, local egress bị khóa nâng XFF. 190 canonical row W24 có 0 client_ip. SYN thiếu tx_id; SQL alert detail có thể hiển thị danh sách HTTP cùng flow khi có proof riêng. | Phân loại theo **leg của event**, không chỉ switch post-proxy chung của process. Cấm kế thừa một client cho mọi tx của flow hoặc suy client từ đích/private IP. |
| Correlator, AI, Hybrid | COR đối chiếu edge, forwarded, method, path/digest, host, status, audit và signed receipt. AI nối theo request/model; IP hiển thị khi SQL tìm duy nhất edge. Hybrid chấp nhận basis request/tx cho risk, bỏ FLOW_CONTEXT. | Nguồn ML không xác lập IP. Verdict có thể hợp lệ khi thiếu IP; chỉ policy có bằng chứng target mới xét hành động. |
| DB và frontend | Legacy `src_ip` mang ý nghĩa khác theo nguồn. Migration 0014 giữ `client_ip`, `network_src_ip`, `client_ip_verified`, `suricata_post_proxy`. `sourceIpLabel` đã tách nhãn IP mạng, lịch sử và verified. Non-Suricata vẫn ưu tiên src_ip. | Dùng role cụ thể trên DTO, tránh fallback không có basis. Không backfill địa chỉ từ timestamp. |
| Attribution status/evidence và prevention target | `MATCHED` chứng minh dữ liệu cùng request trong phạm vi đã kiểm. Một flow có nhiều tx, một IP có nhiều người dùng. Manual nhập IP là quyết định của admin. | Đề xuất status OBSERVED / VERIFIED_REQUEST / AMBIGUOUS / UNRESOLVED / CONFLICT / EXPIRED, mỗi trạng thái có basis, evidence IDs và thời hạn. `prevention_target` là object độc lập gồm address family, scope, authority, attestation freshness, protected checks và người phê duyệt. |

**Release invariant G05.** Mọi target được đề nghị từ event phải có bằng chứng cùng request và đúng điểm thực thi. FLOW_CONTEXT, loopback, proxy, address conflict hoặc expired proof phải cho tập target tự động rỗng. Manual nhập độc lập phải ghi loại bằng chứng “operator supplied” và chịu guard hạ tầng/quản trị. [FW, COR]

## 10. Correlation and Data Integrity Assessment

**Đối soát W24.** Roster edge có 277 ID duy nhất. Có 277 audit ID nhưng chỉ 276 ID giao nhau trong cửa sổ. Trong cohort 171 signed, cả 171 có edge/audit, Lua proof+receipt không mismatched và EVE cùng generation/flow/tx. 111 có correlation output và DB `MATCHED, late_event=false` (**64,91%**); 60 không có dòng output, trong đó 56 GET và 4 POST. Đối chiếu cụ thể bốn họ file `access.jsonl*`, `audit.jsonl*`, `chain.tsv*`, `eve.json*` và `correlation.jsonl*`; chỉ xuất số đếm. Cửa sổ có 0 duplicate_count của 171 Lua row, 0 ingest error/quarantine đã ghi. Correlator có nhánh bỏ input trước khi Rust thấy lỗi, nên hai số 0 này chưa chứng minh pipeline không mất dữ liệu. [COR, DB, W24]

| Invariant / failure mode | AS-IS | PROPOSED và phép xác minh |
|---|---|---|
| Event identity / replay | Identity producer, `event_key` và unique (source, source_instance, source_event_id), cursor riêng cho file generation. NGINX có `r51-main-<request_id>`. Legacy offset có giới hạn khi copy nguồn. | Idempotency theo producer identity/version + origin locator/hash. Cùng identity khác nội dung → conflict giữ cả tham chiếu. Replay file copy, rename, truncate, dòng dở, hai consumer cạnh tranh. |
| Request ID / cardinality | Edge cấp ID cho main request. Student chỉ nhận supplied ID từ trusted peer, sinh ID mới khi thiếu. SYN/flow và episode proxy có thể không có ID. | Request ID có namespace của emitter, một request có nhiều event/detection. Chỉ link request-bound nếu duy nhất, các ứng viên khác lưu như context. |
| Sensor / flow / tx | Key là generation + flow dạng chuỗi + tx; Lua có hash/duplicate_count. Có 19 FLOW_CONTEXT không có tx, không có REQUEST_ID. `alert_detail.sql` chỉ hiển thị tx có đủ proof và một edge match. | Giữ uint64/nanosecond an toàn qua JSON/JS; nhiều tx, duplicate, sensor restart với flow ID lặp phải không lẫn. Với UI có giới hạn, cho paging hoặc total. |
| Clock và late | NTP synchronized khi đọc. Cutoff dispatch + 1.000 ms, guard 1 ms, proof TTL 60 s, cache 65 s. Correlation arrival có thể muộn hơn verdict. | Ghi occurred/observed/ingested/available, clock origin + độ chính xác; watermark theo nguồn. Bổ sung evidence muộn có revision, không sửa ngược lịch sử quyết định tại cutoff. |
| Restart / pressure | `Source.lines` khởi động từ tail tối đa 128 KiB, bỏ dòng >16 KiB; cache tối đa 2.048 identity mỗi loại, evict khi đầy. `Correlator.add/finalize` có nhánh return/continue im lặng. Recover đọc output cũ hữu hạn. | Counter theo reason/stage, checkpoint bền theo identity file; consumer đọc bù có giới hạn; test có/không có rotation/late, giữ thứ tự và privacy. |
| Incident / aggregation | Hybrid keyed request_id, audit unique theo evidence fingerprint. “Related same src_ip” hoặc FLOW_CONTEXT chỉ hỗ trợ điều tra. Trong W24 260 LOG_ONLY + 18 REVIEW theo clock incident. | Tách incident nghiệp vụ cần xử lý khỏi decision cho request thường. Cho phép group điều tra nhiều request bằng quan hệ có basis/revision; giữ original alerts và scope. |

Ưu tiên phân tích trước/sau lỗi reopen bằng event time và source offset. Độ trễ lưu normalized edge median đều 1,03 giây ở nhóm match và thiếu nên riêng timestamp insert không phân biệt được hai nhóm. Evidence thiếu căn cứ phải ở UNRESOLVED; không tự hợp thức hóa 60 dòng bằng cách nối lại theo thời gian hoặc nới cutoff. [HOST, W24, `1bc5216`]

## 11. AI Current Quality and Retraining Strategy

### P10 · Đối soát nguồn vào và chất lượng phát hiện

P10 đạt đối soát 52/52 trong phạm vi roster client, 34/34 SIGNED được R37 chấm và 12 DIRECT ngoài scoring. Bản sửa phân loại scope và metadata registry mới chỉ được chuẩn bị cục bộ. P08A vẫn cần corpus hai lớp đúng nhiệm vụ. R3 chờ dữ liệu native có nhãn đại diện theo leg, method và Unicode dù control tổng hợp mới và runner đã sẵn sàng. Giữ các gate độc lập và P09B ở trạng thái mở hoặc chờ điều kiện. [Báo cáo P10](docs/v1/P10_DATA_COVERAGE_AND_DETECTION_QUALITY.md) · [Evidence](release/v1/p10-data-coverage-evidence.json)

### Mẫu số vận hành

| Trạng thái | W24 | Cách đo / giới hạn |
|---|---:|---|
| Edge Student API có ID | 277 | File access hiện hành + .1/.2/.3 theo timestamp và 277 normalized ID; phạm vi là location ghi evidence. |
| Ngoài scope hiện hành | 106 | Producer ghi direct, canonical không có cờ true, không có receipt R37. Gồm toàn bộ 17 alert NGINX. |
| Trong scope | 171 | Producer signed, ID khớp canonical ai_projection=true. Khoảng 61,73% roster edge này. |
| Đã nhận input có bằng chứng | 171 | Journal scorer lưu 171 receipt SCORED khác ID trùng đúng cohort. Mỗi receipt chứng minh scorer đã nhận được input; không có delta signed trống trong W24. |
| Đã phân tích dưới/bằng ngưỡng · trên ngưỡng | 171 · 0 | So raw score ONNX bằng toán tử strict `>`. Min 0,124139, max 0,243583. Coverage 100% cho cohort này. |
| Chưa nhận / chưa phân giải sau đối soát · ABSTAIN · CONFLICT · INFERENCE_ERROR | 0 · 0 · 0 · 0 | Cùng 171 ID, cùng model SHA. Một cohort khác có receipt thiếu sẽ cần phân biệt mirror không tới, reject, scorer lỗi, journal/DB chậm. |
| Mất từ journal SCORED đến DB | 0 | 171/171 khớp. Không có receipt active-model trong cùng cửa sổ nhận mà thiếu edge trong roster. |
| SQL báo cáo và browser | 0 eligible ở 15 phút lúc 11:45, 50 recent đều dưới ngưỡng | Chạy logic đọc đúng `ai_report.sql`. DB còn 727 SCORED theo R37 lúc kiểm. Giới hạn 50 là hợp đồng UI; mất bản ghi từ API đến browser trên mọi view **UNVERIFIED**. |
| TP/FP/TN/FN trên AWS | **UNVERIFIED** | Chưa có nhãn độc lập cho cohort. 0 above-threshold không cho biết số request độc hại hay recall. |

Kết quả **171/171** tự nó chưa qua gate 99% dài hạn. Ngay cả với giả thiết 171 lần độc lập, cận dưới nhị thức một phía 95% cho xác suất chấm thành công chỉ khoảng **98,26%**. Theo lineage/giờ trong traffic staging còn có tương quan. Funnel tương lai cần cả counter ingress độc lập và counter receiver theo reason để xử lý cửa sổ có thất thoát thực sự. [W24, ML]

### Huấn luyện, serving và giới hạn suy rộng

| Hạng mục | Bằng chứng và kết luận |
|---|---|
| Provenance / task | WAF publisher TRAIN, nhãn normal/anomalous, raw SHA/lineage tại `quality-acceleration-r26/sources-v1.json`, `https-model-r36/plan.json`. Chỉ nguồn WAF vào FIT R37. Notes và SR-BH có định nghĩa nhãn riêng. Quyền tái sử dụng, lineage độc lập và ánh xạ nhãn cho dataset v1 phải được chủ dữ liệu xác nhận riêng. |
| Feature & collision | ABI `idps-uri100-raw-ascii-r26-v1`, 100 float32 gồm method, đặc trưng từ vựng, cấu trúc path/query; không có ngữ cảnh business authorization. FIT 399.019 request, 16.453 vector. 405 vector mang cả hai nhãn. Trên phân bố FIT đã đo, cận oracle recall ở FPR 1% với representation này chỉ **65,13%**. Cận áp dụng cho FIT. |
| Imbalance, leakage & selection | FIT 367.228 normal / 31.791 anomalous, holdout 243 / 738. R37 cân theo cell/class; split theo component, kiểm overlap vector, pilot 3 nhánh. WAF holdout từng được xem ở R36. Chọn model/ngưỡng trước khi đọc panel R37 là điểm tốt, nhưng holdout vẫn là development và không đại diện tần suất AWS. |
| Calibration | Platt trên CAL_FIT. Raw threshold trên CAL_OP, kiểm thêm trọng số benign cap 8/request-component; SELECT riêng. CAL_OP benign tập trung mạnh ở ít lineage. `publisher_probability` khác output quyết định `score`. Tối ưu probability trên WAF không hiệu chuẩn cho AWS. |
| Kết quả frozen | Holdout **635 TP, 103 FN, 1 FP, 242 TN**; accuracy 89,40%, recall 86,04%, balanced accuracy 92,82%, FPR 0,41%. Cluster bootstrap 95% recall 79,09–91,37%, FPR 0–1,55%. Notes TUNING recall/FPR 55,36%/17,89%, SR-BH TUNING 70,93%/2,07%. Khác nguồn làm giảm chất lượng rõ rệt. |
| Serving skew / parity | Frozen version `r37-hgb-uri100-v1`, threshold **0,7664756774902344**. ONNX 121.554 byte. Estimator/ONNX max sai số raw 1,39×10⁻⁷ trên 6.042 request development. Rust/Python khớp 6/6 lượt HTTPS local. Trên AWS signed route hẹp hơn WAF; domain shift tách biệt với bug extraction. Chưa có label chứng minh calibration phù hợp AWS. |
| Runtime / resource | W24 từ dispatch tới available p50/p95/p99 **3,02/42,84/52,40 ms** (171 receipt). Benchmark local R37 một frame warm inference p95 0,035 ms, không cùng phép đo end-to-end. Có timeout, identity check, ABSTAIN; ràng buộc cutoff ở `https_research.rs::parse`. |
| Registry & rollback | `quality-freeze-r37/{slots.json,release/manifest.json,freeze.json}`; R36 ExtraTrees là rollback có SHA/threshold riêng, R35 logistic legacy. Native TRAIN/DEV/CAL/TEST được admission ở R37: 0/0/0/0. Không chuyển GLU207, Request Intelligence v2 hoặc checkpoint research vào serving chỉ vì còn file. |

### Chiến lược AI v1 — PROPOSED

1. **Định nghĩa task trước khi lấy nhãn.** Chốt “phát hiện ở thời điểm dispatch” cho từng nhóm method/route/kiểu input. Công bố outcome ngoài phạm vi, lớp benign, positive có chứng cứ và inconclusive. Indexed roster giữ cả request direct để báo độ phủ hệ thống. Coverage model chỉ tính trên input công bố; thay scope phải version và công bố lại mẫu số.
2. **Cohort bản địa và quyền riêng tư.** Lấy mẫu phân tầng theo ngày, route, method, role bucket, outcome và phân bố giờ từ traffic được phép. Có mẫu ngẫu nhiên phần dưới ngưỡng để ước lượng FN, mẫu benign khó và positive có quyết định nghiệp vụ/oracle độc lập trong môi trường đóng. Hai người review giấu prediction/rule, adjudicator xử lý bất đồng, ghi provenance/consent, độ tin cậy, policy và loại bỏ unknown khỏi metric có nhãn. Không dùng IP, token, cookie, body, username, ID sinh viên, URI/query có PII làm feature. Giới hạn truy cập, TTL và dedup cho cohort.
3. **Chia dữ liệu.** Giữ nguyên nhóm theo lineage/session/campaign/template, exact vector, nguồn và thời gian. Giữ các template phụ thuộc cùng split; giữ một cửa sổ tương lai làm Independent Test do QA quản. Train để fit, Validation để chọn model/features, Calibration để hiệu chuẩn xác suất và ngưỡng đã đăng ký. Test mở một lần sau khóa SHA; dev WAF dùng làm baseline ngoại miền. Kiểm duplicate trước/sau transform, sample weights, prevalence và thiếu field theo split. Báo số request, positive/negative, số cụm và effective sample size.
4. **Đánh giá representation trước khi fit.** Đo tỷ lệ vector mixed, cận recall@FPR1%, missingness và overlap theo route/method, so train với serving. Giữ URI100 làm đối chứng. Một ablation được phép thêm route family/safe shape, loại content và kích thước khai báo dạng bucket, feature availability có mặt ở dispatch. Status, role/outcome xác minh sau request chỉ dùng cho nhãn hoặc nhánh Hybrid post-response riêng. Nếu collision bound thấp hơn target, dừng fit và quay về contract dữ liệu.
5. **Ngân sách cố định.** Tối đa hai ứng viên huấn luyện (linear regularized và HGB nông), một ablation cho ứng viên thắng và một full fit khóa sau selection, tổng ≤4 lượt fit model chính; R37 frozen zero-fit. Một seed preregistered, tối đa 8 CPU-giờ, ≤4 GiB RAM trên máy offline sẵn có. Calibration fit nhỏ ghi riêng. Chọn ở Validation theo FPR/recall, tài nguyên và độ ổn định giữa cụm. Cho phép một lần sửa **lỗi pipeline chứng minh được**, lập cohort/version mới nếu ảnh hưởng test; không dùng kết quả independent để dò ngưỡng.
6. **Gate chất lượng.** Đề xuất đích recall ≥80%, balanced accuracy ≥80%, FPR ≤1%, scoring coverage ≥99% eligible. Pre-register CI 95% theo cluster/ngày và ngưỡng phát hành bảo thủ: cận dưới recall/BA/coverage, cận trên FPR đạt các đích tương ứng. Tính sample size theo hiệu ứng cụm, số positive và prevalence từng strata trước thu thập. Minh họa với 0 FP và quan sát benign độc lập cần ≥299 để cận trên nhị thức một phía 95% xuống ≤1%; traffic cùng template cần nhiều exposure hơn. Báo confusion, abstain, coverage end-to-end, các lát cắt trọng yếu, PR-AUC, Brier/reliability và độ trễ; mẫu quá ít ghi inconclusive.
7. **Independent và AWS shadow.** Khóa ONNX/schema/threshold, manifest/split hash, golden vectors, parity score ≤10⁻⁶ và quyết định ngưỡng phải khớp cả ca sát ranh giới. Shadow chỉ tư vấn, đếm projection→receipt→DB→API, reviewer độc lập, tối đa 7 ngày lịch trong cửa sổ máy được duyệt. Dừng sớm khi hết budget, drop/backlog/PII hoặc scope drift. Hết kỳ mà chưa đủ mẫu → G06 BLOCKED, giữ R37 Advisory, trả lại yêu cầu dữ liệu cụ thể; chưa cấp quyền mới.

## 12. Prevention and Policy Assessment

| Khả năng | Trạng thái, phạm vi và bằng chứng |
|---|---|
| Manual AWS serving | **VERIFIED.** `ENFORCEMENT_MODE=MANUAL`, `WS_AWS_SCOPED_PREVENTION=1`, `WS_AWS_MANUAL_PUBLIC_IPV4=1`, `AUTO_BLOCK=false`. Scope riêng cho peer canary và manual địa chỉ IPv4 global trên đúng interface/đích web TCP 80/443. TTL API 60–300 giây. API yêu cầu admin và reason. Actuator xác minh peer UID/cgroup, interface, local IP/gateway, fingerprint table, expiry và readback. |
| Thực thi và lỗi | DB giữ 8 BLOCK SUCCESS, 6 UNBLOCK SUCCESS, 2 BLOCK ERROR. Ba BLOCK SUCCESS có đích IPv4 global (phân loại địa chỉ, không xuất giá trị). Hai ERROR có thông điệp verification. Tỷ lệ lỗi tổng thể và nguyên nhân từng lần chưa được xác nhận. Ảnh đọc table có 2 chain, 1 set IPv4, 6 rule, 0 phần tử; DB có 0 active, 0 pending theo phân bố status. |
| Hiệu ứng packet | **VERIFIED lịch sử trong scope riêng** cho drop/unblock/TTL và readback; canary R60/R61 có bằng chứng kernel. Dấu SUCCESS ở API/DB cho đích global không chứng minh packet từ Internet của đích cụ thể bị drop. Hiệu ứng public trên đúng release hiện nay **UNVERIFIED**. |
| Rule-based/Hybrid | **VERIFIED canary AWS cô lập.** R61 có hai action tự động ở hai nhánh, ca thiếu attestation hoặc session hợp lệ cho NO_ACTION, rollback lease/cleanup và RBAC. **Khóa theo thiết kế** cho tự động public. W24 có REVIEW và LOG_ONLY; 0 action trong DB mang nguồn rule/Hybrid. |
| AI/approval | **Advisory.** C1 proposal/evaluate dry-run; quyền bổ sung cần gate mới. `isolated-c2` là feature build riêng. `/api/prevention/ai-verdict` không được mount ở AWS staging. Chưa có bằng chứng cấp quyền theo IP chỉ từ score. |
| Phạm vi v1 còn thiếu | **BLOCKED** cho TTL 24 giờ và IPv6 execution: code/type nft/API/UI trần 300 s, set `ipv4_addr`, ENI chưa có IPv6. Gán sự kiện vào manual action có giới hạn như §7; danh sách IP quản trị thực tế và quy trình cấp/thu hồi deny exception **UNVERIFIED**. |

**Thiết kế PROPOSED.** Tách *chính sách cho phép*, *yêu cầu*, *quyết định* và *thực thi*. Form nhận một literal IPv4/IPv6 chuẩn, kiểm mapped-address, TTL nguyên **60–86.400 giây** và expiry UTC. Từ chối CIDR/hostname/zone ID khi API yêu cầu single host. API ghi reason, actor/role, references, scope/version, idempotency key, deadline và policy snapshot. Giữ type family độc lập với trạng thái backend hỗ trợ. IPv6 hợp lệ nhưng kernel/scope chưa nghiệm thu phải trả trạng thái **UNSUPPORTED_SCOPE** trước khi xếp hàng; G07 thử IPv6 thật ở namespace riêng. Bảo vệ loopback, link-local, multicast, unspecified, metadata, gateway, proxy, địa chỉ host, quản trị/break-glass, mạng hạ tầng và đích thiếu attestation. Tập bảo vệ được đánh version, kiểm lại ở cả admission và actuator.

Worker nhận action có lease còn hạn, khóa theo scope/target, xử lý retry/crash giữa DB/kernel bằng operation ID và readback. Trạng thái đề xuất REQUESTED → DENIED hoặc APPROVED → PENDING → APPLIED_VERIFIED / FAILED / UNKNOWN; tiếp theo EXPIRED/REVOKED có readback. DB lưu desired và observed cùng thời điểm đối soát. Khi actuator offline, UI báo UNKNOWN. Duy trì danh sách lease đang hiệu lực độc lập lịch sử, lưu lịch sử retry và ai thu hồi. Đối với scoped manual đã bật, bảo toàn phạm vi hiện hành và theo dõi drift. Mọi mở rộng scope, IPv6 public, automatic public hoặc AI enforcement cần decision record và gate tách biệt với release monitoring v1. [FW, HOST]

## 13. Database and Evidence Design

**AS-IS VERIFIED.** PostgreSQL 18.6, DB Security khoảng 27 MB, 32 bảng user và 75 index thống kê, 20 migration SQLx thành công, **20/20 checksum SHA-384** trùng SQL trong repo. Student khoảng 9.622 kB, hai bản ghi Flyway success; không kiểm từng checksum Flyway. 0 invalid index trên cả hai DB. Snapshot không thấy lock waiter ở Security. Không có benchmark DB dài hạn. [DB, DATA]

| Miền dữ liệu hiện hành | Bảng/chức năng chính | Hạn chế cần giải quyết |
|---|---|---|
| Ingest | `log_cursors, source_event_receipts, ingestion_errors, ingestion_quarantine, normalized_events`. Canonical JSONB + cột indexed, schema 1.0, unique event key/nguồn. | Receipt/hash vùng byte không chứa payload có thể khôi phục. Normalized được dọn theo occurred_at và cap số row; receipt có vòng đời riêng. |
| Detector | `security_alerts, detector_alert_links, alert_triage_history`; `auth_observations, auth_detection_state, application_observations, application_security_observations, nginx_behavior_observations`. | `security_alerts.evidence` là TEXT; cả 62/62 record còn lưu parse được thành object JSON. Một số record lưu serialization của canonical, record theo episode có JSON khác. Kiểm shape trước khi phân loại. |
| Correlation / AI | `request_correlations, suricata_lua_shadow, suricata_lua_seen, https_research_observations`; `ai_shadow_results, ai_shadow_worker, glu207_shadow_results` cho các path khác. | Một receipt R37 keyed request_id, version/SHA trong JSON. Nếu chạy hai model trên cùng request ở bảng hiện tại có thể tạo conflict. Buộc version hóa khóa trước shadow song song. |
| Incident / execution | `hybrid_incidents, hybrid_proposals, hybrid_decision_audit, prevention_proposals, prevention_decisions, prevention_ai_keys, prevention_ai_verdicts, prevention_execution, prevention_execution_audit, firewall_actions, blocked_ips`. | Nhiều đường research/lab/serving. Phân biệt decision, capability, kỳ vọng DB, readback và effect tại scope. |
| Student | `users, students, classes, majors, faculties, training_programs, student_addresses, family_members, emergency_contacts, post_graduation_contacts, access_logs, code_counters, admin_creation_lock` và Flyway ledger. | Chủ sở hữu là Student Web. Chỉ export allowlist điều tra; không join dữ liệu cá nhân sang Security để điền trường còn trống. |

**Availability W24.** Trong 277 NGINX row có 277 latency/request bytes/response bytes và 0 UA, 0 actor. Trong 277 Audit row có 277 UA/latency, 207 user_id và role, 0 request/response bytes. Trong 171 Suricata HTTP có 171 UA/response bytes, 0 latency. Trong 19 alert Suricata các trường HTTP đó vắng. IP/port không được suy cho đối tượng khác cùng request. [DB, W24]

**Contract v1 đề xuất, giới hạn thay đổi schema.**

| Nhóm thông tin | Cách lưu / xuất API | Quy tắc integrity |
|---|---|---|
| Identity và observation | event_id, schema_version, source, source_instance/boot generation, source_event_id, occurred_at, precision, observed_at, ingested_at; source locator + checksum | Chỉ observation do sensor xuất mang loại observed. Giữ presence, null và provenance theo field; không thay trường thiếu bằng số 0 hoặc chuỗi rỗng. |
| Network & HTTP | observed tuple/source/destination IP, port, direction, protocol, interface/leg; peer/proxy; request/flow/transaction/connection ID; method, safe URI, status, UA, latency, size, units | String cho ID 64 bit và nanosecond qua JavaScript. Trường có ở điểm nào ghi kèm điểm đó. Không xuất query value hoặc header tự do. |
| Verified identity và business | client_ip có status/basis/evidence refs; actor pseudonym, role, business result/mã reason allowlist từ Student | Verified có policy revision, scope và hiệu lực. Viewer chỉ thấy metadata được phép; mọi truy cập raw/copy nhạy cảm có audit theo role. |
| Detection / analysis / incident | rule SID/code+rev, severity, reason, episode window/count, detector output; correlation candidates/basis; model version/SHA/threshold/score/timing/status; Hybrid policy/version, incident member refs | Một observed event có thể 0..n detections. Một incident có nhiều evidence và revision. AI dưới ngưỡng là kết quả phân tích, không sinh alert mặc định. |
| Prevention / processing | policy eligibility, target assertion, approval, action ID, TTL/expiry, execution state, kernel readback sampled_at/scope, reconcile state | Thành công chỉ theo level được kiểm. Quarantine, duplicate, late, conflict, expired và input lỗi là trạng thái có reason/counter. |
| Tài liệu JSON | Canonical JSON (normalized), rule payload (detection evidence), receipt/correlation/decision JSON (derived/verified), và source record được lưu theo allowlist | Giữ object, array, boolean và null ở DB/API. Bản sao nguồn đã lọc phải ghi loại **source capture đã lọc**, producer, redaction version và digest của bytes được giữ. Redact lại khi đọc nếu policy đổi; ghi rõ bản view. Nếu chỉ có canonical, ghi “không có source capture đính kèm”. |
| Retention | Gắn policy theo data class, owner, TTL/cap, retention reason và deadline cho cả normalized/detection/source capture/backup | Raw log rời trên host có rotation, chưa có binding bất biến cho từng alert. Chỉ trỏ vào capture còn truy được và qua redaction/ACL; mất source sau retention hiện trạng EXPIRED. Không gọi JSON dựng lại là bằng chứng gốc. |

**Migration & query.** Giữ API v1 cũ qua adapter, thêm field/bảng nullable và view v2. Shadow-read cùng cohort, diff theo type/value/provenance; backfill chỉ những quan hệ chứng minh được từ nguồn còn giữ. Dùng cursor `(occurred_at, stable_id, source/kind)` + as-of cố định và ID namespaced khi union nhiều bảng. SQL hiện tại dùng `LIMIT/OFFSET`, một số filter dùng `strpos` và count toàn miền. Khởi đầu với index time+ID, source/kind+time, request_id, sensor+flow+tx, action active/expiry. Chọn index mới sau EXPLAIN trên bản sao với domain thật; tránh GIN toàn JSON khi chưa có query cần nó. Giao dịch migration nhỏ, kiểm lock/disk, dual-read, so row count và constraint. Rollback app đọc lại view cũ, giữ bảng thêm mới tới hết cửa sổ khôi phục. [DATA, `alert_search.sql`, `application_audit.sql`]

Hiện normalized mặc định 7 ngày hoặc 1 triệu event; host bật `COLLECT_ALL_EVENTS=true`. Receipt AI/correlation dọn khoảng 7 ngày hoặc 10.000 gần nhất theo logic từng worker. Dữ liệu hiện còn từ 25/11; không đủ chứng minh SLA giữ được 7 ngày ở tải cao. Đặt retention hiển thị và evidence forensic riêng; màn hình “tất cả còn lưu” báo mốc sớm nhất thực có và loại record đã hết hạn. [`ingest.rs::prune`, `ai_shadow.rs`, `three_source.rs`, DB]

## 14. UI/UX Redesign

**AS-IS.** Security có 8 tab: Tổng quan, Cảnh báo, Audit ứng dụng, AI, IP bị chặn, Nhật ký thao tác, Luật phát hiện, Trạng thái hệ thống. `main.tsx` 2.229 dòng, `ApplicationAudit.tsx` 699, `AlertDetail.tsx` 443. Ba đường triage/audit/AI lặp lookup request, filter và drawer mạng. Tổng quan có cả top alerts, nguồn dữ liệu, nguồn phát hiện, phân bố severity và tác vụ; trang status cũng hiển thị sức khỏe nguồn. Hợp nhất trường điều tra và giữ phân biệt **observation count / alert count / decision count**. Audit mặc định 24h với nguồn Student, stats mặc định 24h, AI có cửa sổ 15 phút và recent 50. `RequestEvidence.tsx::JsonEvidence` đã có copy, expand và fallback clipboard; dùng lại. [UI]

### Sitemap và component inventory — PROPOSED

| Sidebar | Nội dung và thao tác chính | Component/nguồn tái dùng hoặc bổ sung |
|---|---|---|
| 1. Tổng quan | Backlog incident cần xử lý, nguồn im lặng/ingest lag, tỷ lệ attribution verified và AI coverage có mẫu số, lease lệch kernel; trend một cửa sổ. Bấm chỉ số mở filter tương ứng. | Trend, trạng thái từ stats/readiness; gộp các khối tổng và top lặp, chuyển chi tiết service sang Giám sát. |
| 2. Trung tâm cảnh báo | 4 tile tương tác **NGINX / Suricata / Student Audit / AI**. Mặc định cả bốn; click một tile lọc nhanh, có trạng thái chọn và “Tất cả”. Chế độ Cảnh báo, Sự kiện/Log, AI, Incidents dùng chung time/source/search/role-aware filters. | `AlertTriage`, `ApplicationAudit`, `Ai` → shared FilterBar, SourceTiles, TimelineTable, investigation drawer và saved URL query. Tab Cảnh báo chỉ gồm detector alert hoặc AI above-threshold đã đủ điều kiện; AI view thấy cả dưới ngưỡng/error/abstain. |
| 3. Prevention | Danh sách **đang hiệu lực** luôn thấy, last readback/UNKNOWN; bảng lịch sử 24h/custom/all, đề xuất/review, form manual có scope, reason, TTL. | Reuse FirewallSync và action polling; shared action detail với lifecycle/expiry, giữ RBAC backend. |
| 4. Luật & Chính sách | Inventory, revision, source/scope, effective state/loaded, test gần nhất, owner, lý do disabled, link alert. | RegistryTable + CoverageMatrix. Quyền xem tách thao tác thay đổi được phê duyệt. |
| 5. Nhật ký hệ thống | Admin/action audit, lỗi ingest/quarantine, policy changes; lọc correlation/action ID. | Audit table shared, phân quyền trường chi tiết. |
| 6. Giám sát hệ thống | Services/dependencies, ingest lag, clock, drop/queue/disk, scorer health, SSE, DB/backup freshness. | Operations/UiState, health history và trạng thái unknown/last good. |
| 7. Cài đặt | Light/Dark/System, preferences và cài đặt quản trị trong phạm vi role. | Design tokens và theme provider, hiển thị quyền và validation nhất quán. |

**Wireframe Trung tâm cảnh báo (desktop).**

```text
Sidebar         Trung tâm cảnh báo                 [24 giờ ▾] [Tùy chỉnh] [Tất cả còn lưu]
                [NGINX]       [Suricata]       [Student Audit]       [AI]
                [Cảnh báo]    [Sự kiện/Log]    [AI]                 [Incidents]
                Nguồn: Tất cả      Severity ▾      Trạng thái ▾      Tìm ID / địa chỉ
                Thời gian   Nguồn    Rule / sự kiện   Client / basis   Severity    Trạng thái
                … hàng chọn mở điều tra …                               Trang tiếp →
Drawer          Bản ghi · nguồn · thời điểm · request ID · sao chép
                Tóm tắt  |  Network & HTTP  |  Correlation & timeline  |  AI / Hybrid / Action
                JSON chuẩn hóa ▸    Detection evidence ▸    Source capture / lý do thiếu ▸
```

**Wireframe Tổng quan và Prevention.**

```text
Tổng quan     [Incidents cần xử lý] [Nguồn trễ] [Eligible đã chấm n/N] [Lease cần đối soát]
              Trend alerts theo nguồn + thời gian     |  Hàng đợi điều tra theo ưu tiên
Prevention    Lease đang hiệu lực + last kernel readback (độc lập thời gian lịch sử)
              Yêu cầu manual → scope + target evidence → TTL + reason → receipt trạng thái
              Lịch sử [24h ▾ / custom / toàn retention]        Chi tiết action / audit
```

**Behavior và accessibility.** Một query contract trả items+cursor, coverage window, tổng theo định nghĩa từng mode và availability theo nguồn. Facet count theo cùng cửa sổ và quyền; công bố distinct alert/incident khi một incident có nhiều nguồn. Mở detail bằng ID bền, trở lại đúng filter/scroll; SSE invalidates rồi fetch snapshot. Hỗ trợ mobile drawer fullscreen, focus trap/return, keyboard, link trực tiếp, empty/error/stale/loading, badge text + color, copy nguyên JSON hiển thị cả số lớn. Với lịch sử mặc định [now−24h, now), cho custom/all, đưa UTC lên API và format theo timezone người xem. Danh sách lease đang hiệu lực dùng thời điểm hiện tại và scope quản lý. [UI]

Dùng nguyên tắc Fluent 2 với token semantic surface/text/border/focus/status, grid 4/8 px, density compact/comfortable, font hệ thống hỗ trợ tiếng Việt. Light/Dark/System theo `prefers-color-scheme`, lưu preference riêng với token đăng nhập. Test contrast chữ thường ≥4,5:1, control ≥3:1, keyboard, zoom 200%, reduced motion và trạng thái selected của tiles. Tận dụng CSS/React hiện hữu; thêm dependency khi component mang lại lợi ích kiểm được. [Microsoft Fluent 2](https://fluent2.microsoft.design/color)

**Student Web.** Giữ các route và role ở §6, session, auth, validation, dữ liệu và hành vi reset/activation. Thử hồi quy bằng tài khoản tổng hợp trong bản cô lập cho STUDENT/STAFF/ADMIN, hành trình mobile/keyboard; điều chỉnh chỉ khi có issue tái hiện ở UX nghiệp vụ. Tách test đọc dữ liệu khỏi test hành động đổi mật khẩu/ghi hồ sơ. Không có bằng chứng yêu cầu thay giao diện Student toàn diện. [JAVA, BETA]

## 15. AWS Operational Readiness

| Miền vận hành | Quan sát có ngày / giới hạn | Điều kiện cần trước Stable |
|---|---|---|
| EC2, EBS, network | **VERIFIED 28/11.** `m7i-flex.large`, 2 vCPU/8 GiB, ap-southeast-1a; một ENI, một EIP, 0 IPv6 ENI, default VPC, main route IPv4 qua IGW, default NACL allow rồi deny mặc định. SG inbound IPv4 web TCP 80/443, outbound all IPv4. 3/3 EC2/instance/EBS checks ok, IMDSv2 required, detailed monitoring disabled, SSM online Ubuntu 26.04. Root 40 GiB gp3 encrypted, 3.000 IOPS, 125 MiB/s, delete-on-termination; termination protection bật, stop protection tắt. | Drift policy, restore độc lập, owner/cửa sổ vận hành. Host sshd có listen nhưng SG không mở 22. Không mở thêm port. [AWS, HOST] |
| TLS | Leaf trên guest có hai SAN, hiệu lực 24/11/2026 10:57:31 đến 22/02/2027 10:57:30. Certbot timer active, hai HTTPS đã verify trong freeze; phiên Phase 0 dùng guest để không sinh traffic công khai. Chain/handshake từ client ngoài ở thời điểm này **UNVERIFIED**. | Theo dõi expiry, SNI, chain và renewal trong cửa sổ running; gate kiểm staging tại phase được phép. |
| Dịch vụ/process | 8 unit phục vụ active/running, NRestarts=0 tại snapshot. nginx 3 process, postgres 19, Java 1, Rust 1, scorer 2 Python + 1 native, sensor 1 Suricata, correlator 1 Python, actuator 1 Python. NRestarts không đo toàn bộ outage lịch sử. | Gate cold/warm startup, failure/retry, uptime có mẫu số. Java listen 8080 IPv4-mapped loopback, Rust 3000 loopback, PostgreSQL 5432 loopback và Unix, HTTP leg 18080 loopback. |
| Phân quyền/cgroups | Student/Security/scorer/sensor/correlator có user riêng, actuator root + CAP_NET_ADMIN, NoNewPrivileges và AF hạn chế. Scorer socket 0660, actuator socket 0660 thuộc root. Slice 150% CPU / 6 GiB, swap 0, TasksMax 512. NGINX ở system.slice. Các file env Student/Security/scorer/Prevention kiểm được root:0600. | Audit quyền thực tế, rotate secret và protected targets bằng quy trình; package scan/SBOM có ngày. Ownership file không xác minh rotation hay toàn bộ IAM. |
| Units phụ / lifecycle | Admission R47 và key R48 active/exited đúng dạng oneshot; rotate.service inactive giữa các lượt, rotate.timer active; certbot/logrotate active. Unit distro suricata inactive, engine thực ở `websentinel-r48-sensor`. Actuator disabled ở install state nhưng được Security Wants/After và active. 6 transient unit lab R52/R53 còn failed (fixture/alert-lab, actuator-lab/proof, runtime-lab/proof). | Dashboard phân biệt serving/lab/timer theo dependency. Tìm nguyên nhân lịch sử trước archive; không reset-failed để “làm xanh” audit. |
| CPU/RAM/disk/network | CloudWatch 24 hourly buckets 27/11 11:00 → 28/11 11:00: CPU trung bình các bucket 8,14%, min/max trung bình giờ 7,80–8,54%; NetworkIn 113.691.261 byte, Out 67.838.093. Guest available 6.337.648 KiB, root 21% used, avail 30.633 MiB theo df, swap 0. Slice memory.events oom/kill 0 và nr_throttled 0 tại lần đọc. | G10 đo peak, ingest lag, DB wait, PSI, CPU throttling theo service và p95/p99; số trung bình giờ che burst. |
| Quota từng unit | CPU theo % một vCPU, RAM max theo MiB: PostgreSQL 25/1.536; Student 40/1.536; Rust 15/512; scorer 25/768; correlator 10/96; sensor 25/384; actuator 10/64. NGINX không có các trần này ở unit. NTP synchronized. | So p95 với quota thực tế, điều chỉnh chỉ sau benchmark; tránh chồng nhiều job build/ML lên serving. |
| Health, DB & SSE | `/health` liveness, `/api/ready` và `/api/ready/monitoring`, readiness actuator riêng. DB `normalized_events` và `hybrid_decision_audit` lần lượt 5.824/5.544 kB. Có resync ban đầu/khi lag, timeout 15 s, reconnect 0,5–10 s+jitter; trigger bỏ NOTIFY khi queue usage ≥0,5. Không có durable replay cho mọi event. | Dựa vào refetch có watermark; thử mất tín hiệu cuối, tab ngủ, session hết hạn, phục hồi listener. Không suy detector hỏng chỉ vì không có traffic. [`realtime.rs`, migration 0020, UI] |
| Backup/rollback | Đếm 24 file .dump dưới các thư mục backup WebSentinel trên host, cặp mới nhất tìm được 26/11 23:02. 0 EBS snapshot do tài khoản sở hữu lọc theo volume này. R38 đã restore DB local; R48 có rollback/reboot lịch sử; freeze xác minh backup hash, không chạy rollback bản hiện tại. Bản sao ngoài volume, lịch backup, recovery key và restore cả hai DB ở release hiện hành **UNVERIFIED**. | G13 restore vào môi trường cô lập từ bản sao được phê duyệt ngoài volume, kiểm quyền, checksum, schema, FK, app smoke và thời gian. Không restore đè production để làm acceptance. |
| Bảo mật và dependency health | API AWS chỉ nạp admin, Argon2, Bearer memory-only và write guard. Student có RBAC riêng. `Cargo.lock`, npm locks, Maven wrapper và CI có sẵn. NGINX package 1.28.3, Suricata 8.0.3, PostgreSQL 18.6 ở guest. Có giới hạn body, redaction và bind loopback. | Kết quả advisory scan theo version Ubuntu/backport và dependency lock, IAM least privilege, negative RBAC/IDOR trong fixture nghiệp vụ, audit log/PII và break-glass. CVE inventory và SLA patch hiện **UNVERIFIED**. |

**Giới hạn quyền đọc bổ sung.** Đã truy vấn AWS Backup cho đúng instance và root volume. `ListRecoveryPointsByResource` bị từ chối cho cả hai, vì vậy số recovery point do AWS Backup quản lý là **UNVERIFIED**. EC2 `DescribeSnapshots` thành công và trả 0 trong phạm vi owner/volume đã nêu. Đã xác nhận instance có IAM profile; hai phép liệt kê managed/inline policy của role bị AccessDenied. Effective IAM và một bản backup ngoài account còn thiếu bằng chứng. Actuator guest có `NoNewPrivileges=yes`, bounding set chỉ `CAP_NET_ADMIN`; sensor có `NoNewPrivileges=yes` và `CAP_NET_RAW/CAP_NET_ADMIN`. [AWS, HOST]

**Kiểm tra lại lúc 12:11 ngày 28/11.** Cả tám unit phục vụ vẫn active, NRestarts=0, SHA binary đang chạy khớp §3. Sáu unit failed đều thuộc các lượt lab transient cũ. DB lúc này có 63 alert còn lưu, tất cả ở trạng thái triage NEW, bảy rule_code khác nhau. Snapshot lúc 11:44 có 62 alert, cả 62 evidence là JSON object. Đọc lại bằng cột `rule_code` trên đúng W24 vẫn cho nguyên phân bố 17 NGINX, 1 Student Audit và 19 Suricata. Không có nhãn FALSE_POSITIVE do operator ghi trong snapshot này. [HOST, DB]

**Mức dịch vụ.** Một EC2 có thể đáp ứng release v1 với cửa sổ phục vụ được công bố, có backup độc lập và rollback đã diễn tập. Mất AZ hoặc volume có thể gián đoạn toàn bộ hệ thống. Multi-AZ/DR đa vùng, uptime 24×7 và failover tự động nằm ngoài năng lực đã chứng minh; cần RTO/RPO, ngân sách và gate khác nếu yêu cầu thay đổi.

## 16. Technical Debt Inventory

| Phân loại | Đối tượng cụ thể | Quyết định và điều kiện |
|---|---|---|
| KEEP | Java business/RBAC/Flyway, migrations Security, canonical v1, event receipts, proof checks, post-commit SSE, kernel readback | Có khách hàng dữ liệu và runtime thật; version contract và kiểm regression. |
| KEEP | R37 ONNX/schema/selection/lineage và R36 rollback, manifest/archive R43, evidence R38/R61/final-aws | Cần cho rollback, tái lập và audit. Hash/pin trước khi chuyển storage; thử phục hồi từ manifest. |
| REFACTOR | `main.tsx` 2.229 dòng, `style.css` 2.302, 3 investigation/detail paths; search theo offset, recent AI riêng | Ưu tiên contract view và shared components; giữ URL/filter, role và hành vi thực dụng. |
| REFACTOR | `main.rs::api_rules/suricata_rule_catalog`, `pbl4.rules`, mapping SID trong `events.rs`, policy Rust/Python | Có nhiều bản mô tả cùng rule/scope; tạo registry versioned, so generated catalog với engine và actuator trong CI. |
| REFACTOR | Python correlate, Rust ingest/Hybrid và nhiều watchers; deploy từ nhiều script Rxx/patch binary | Tách bất biến correlation và persistence, không tạo service mới; build manifest và installer/rollback duy nhất. 30 file Python tracked riêng thư mục aws-r48 phản ánh lịch sử rollout. |
| ARCHIVE | `release/research-history/` 553 file tracked, khoảng 6,94 MB nội dung; các báo cáo hotfix, synthetic/development runs, lab install cũ | Chốt index “active / rollback / history”, ghi ngày, giá trị tái lập, checksum, owner. Dung lượng nhỏ này không biện minh xóa lịch sử. |
| REVIEW_REQUIRED | GLU207, RI v2, R35/legacy shadow API, `dev-hybrid-review`, `isolated-c2`, runners R52/R53 | AWS không mount một số path; lab hoặc research vẫn dùng chúng. Cần đồ thị caller/build feature/test trước khi xác định dead code. |
| REVIEW_REQUIRED | `/var/tmp/websentinel-*`, dist chứa nhiều generation assets, checkpoint, untracked simulator/audit, cấu hình lab VM so với AWS | Cần tách cache dùng lại, backup và tài liệu chưa commit thuộc người dùng. Việc đối chiếu byte hiện tại phụ thuộc một package cache. Không kết luận bỏ dependency dựa trên import search đơn lẻ. |
| REMOVE **có điều kiện** | Chỉ file tái tạo được đã xác minh như bundle trung chuyển/bytecode/cache trùng, asset cũ không referenced theo closure JS/CSS/import | Đề xuất cho P7 sau G13, expiry, manifest, kiểm trial restore và xác minh owner. Không liệt kê file đang phục vụ hay bản duy nhất của source/evidence vào diện xóa. |

Tài liệu dễ gây hiểu nhầm gồm README Research MVP/Local Beta, R62 public OFF và freeze manual 60 s. Cả ba đúng ở thời điểm khác nhau. Ghi scope, superseded-by và link release đang phục vụ; giữ tài liệu nguyên gốc trong history. Tình trạng dead code hoặc dependency có thể loại khỏi binary production hiện **UNVERIFIED** cho tới khi có feature graph và clean build. [GIT, BETA, ML]

## 17. TO-BE Architecture

```mermaid
flowchart LR
  E[NGINX · observation contract] --> N[Typed ingest trong Rust]
  J[Student Audit · business authority] --> N
  S[Suricata · scope và generation] --> N
  E --> M[AI advisory · versioned projection]
  M --> N
  N --> P[(PostgreSQL · observations và evidence refs)]
  P --> C[Correlation · basis / status / revision]
  C --> H[Hybrid · decision audit]
  H --> P
  C --> V[Investigation read model · API + SSE invalidation]
  P --> V
  V --> U[Security Dashboard]
  H --> R[Policy review]
  R --> Q[Action ledger với expiry]
  Q --> A[Scoped actuator]
  A --> K[nftables / readback]
  K --> Q
```

**Ranh giới triển khai.** Giữ trust/proof và private capture hiện có; sơ đồ biểu thị ownership và dữ liệu, không bắt buộc chuyển Python vào Rust. PostgreSQL Security là nguồn đọc điều tra; Student DB giữ quyền nghiệp vụ. Correlator hiện hành có thể phát status/reason từ vị trí đang sở hữu proof, Rust commit/đối soát. Các counter theo stage và scope xuất cùng heartbeat, kèm source watermark. API tách read model investigation khỏi action ledger; SSE báo thay đổi để client fetch snapshot đáng tin.

**Ba quyết định cần khóa ở G01.** (1) Chỉ thu thêm field phục vụ điều tra khi xác định rõ producer/ACL/thời điểm. (2) Một observation, nhiều detection; nhiều evidence có thể liên quan một incident, receipt có model version. (3) Attribution và prevention authority là hai assertion riêng. Feature mới chạy shadow/read-only trước, có khả năng rollback đường đọc. Bảo toàn một EC2/hai DB hiện tại; thêm queue ngoài, data lake hoặc đổi toàn bộ frontend chỉ khi số đo chứng minh giới hạn của phương án này.

## 18. Proposed Master Engineering Plan

**Thứ tự thực thi được Owner duyệt ngày 02/12/2026.** Data Foundation → Detection & Prevention → UI/UX → AI Research & Improvement → Final Integration → Performance & Stability → Stable Release. P04 bàn giao Detection & Prevention với gate riêng cho đường HTTPS công khai và Auto Ban. Sau khi Owner nhận phạm vi Prevention, P05 dành cho UI/UX. Các mã phase và ước lượng dưới đây ghi lại kế hoạch gốc của Phase 0. Các yêu cầu về bằng chứng, ngân sách AI, rollback và release gate tiếp tục áp dụng. [Trạng thái triển khai P04](docs/v1/IMPLEMENTATION_STATUS.md#p04-prevention-final)

Đơn vị công sức là **ngày-người** gồm code, review và bằng chứng. Đây là estimate thiết kế cho team quen hệ thống, chưa phải lịch cam kết. Một phase chỉ bắt đầu khi owner nhận scope và điều kiện vào được đáp ứng. P2/P3/P4 có thể chuẩn bị độc lập theo phần tại §19. Mỗi release ứng viên có một manifest xuyên suốt, thay cho chuỗi hotfix riêng lẻ.

| Phase / mục tiêu | Điều kiện vào, modules và công việc cụ thể | Kiểm thử, điều kiện ra / Definition of Done | Rollback, rủi ro, blocker và nguồn lực |
|---|---|---|---|
| **P0 · Audit & architecture** | Mã, quyền đọc, Beta handoff. Đối chiếu GIT/AWS/HOST/W24, inventory, AI, UI, cost và bằng chứng cũ. Công việc độc lập là xác minh control plane, source và ledger. | Hoàn thành khi có một báo cáo 27 mục, source/time/scope, gap, kiến trúc, gate và backlog có thể thực hiện. Hạn chế được gắn nhãn. | Không có thay đổi runtime cần rollback. Chi phí chỉ dùng hạ tầng sẵn có. Dự trù 0,5–1 ngày-người review/sign-off; thiếu test độc lập không ngăn lập kế hoạch. |
| **P1 · Detection, data foundation & correlation** | Sau khi duyệt P0, chọn SHA/manifest baseline. Owner edge + Rust/data + Student. Khóa event/leg/rule registry & typed attribution. Bổ sung stage counter/reason, checkpoint và liên kết raw đã lọc. Migrations additive, v1/v2 read adapter; sửa đường quan sát chỉ khi matrix có bằng chứng. | Fixtures dương/âm/không đủ cho 59 ID hoặc lý do ngoài scope đã ký. Replay/rotate/late/conflict/multi-tx; lệch count không giải thích = 0 trong cohort nghiệm thu đóng. 100% case ambiguous không tạo verified client/target. G02–G05/G08 đạt trên candidate cô lập; có baseline shadow để P2 dùng. | Flag chuyển lại reader/writer cũ, giữ cột thêm và cursor cũ. Rủi ro khóa DB/PII/cardinality; blocker là route policy, nguồn chứng cứ và reviewer nghiệp vụ. 8–12 ngày-người, 1 DB clone nhỏ, offline CPU. UI prototype và labeling guide làm độc lập. |
| **P2 · AI v1** | Sau scope/funnel v1 và data admission. ML lead + người gắn nhãn/QA độc lập. Modules R37 registry, receiver/extractor và intake Rust. Lập cohort → kiểm leakage/collision → ≤4 fit → calibration → freeze → independent test → AWS shadow. Có thể soạn manual nhãn khi P1 còn làm việc. | §11 và G06; độc lập theo lineage/time, confusion/CI/coverage/resource/parity, có kết luận signed. Shadow tới DB/API có mẫu số và điểm dừng. Không đủ dữ liệu ghi BLOCKED, không thay default vì hết lịch. | Tháo shadow candidate, pin SHA/threshold R37; giữ manifest và receipts versioned. Risk domain shift, bias chọn mẫu và thiếu benign/positive độc lập. 10–16 ngày-người, ≤8 CPU-giờ offline/4 GiB, có thể chờ exposure ngoài công sức. |
| **P3 · Prevention & policy** | Sau typed attribution/lease contract P1; độc lập với training khi AI chỉ advisory. Owner policy, Rust, actuator. Bảo vệ management/destination, chuẩn literal, RBAC, idempotency, scope family, TTL, action/observed ledger + reconciliation. | G07; boundary TTL 59/60/86.400/86.401, IPv4/IPv6 trong scope cô lập, mapped/invalid/protected, duplicate, concurrent, actuator offline, crash trước/sau kernel, hết hạn khi backend dừng. Assert kernel state, packet effect và audit ở đúng namespace. | Quay về policy/scope manual baseline, thu hồi authority candidate qua bản duyệt và reconcile lease đang có. Không gia hạn lease khi rollback. Rủi ro chặn nhầm/NAT; blocker là owner IP quản trị/test peer và policy. 6–9 ngày-người, namespace local trước. |
| **P4 · Dashboard v1** | Sau read-contract P1; mock dữ liệu đã lọc/theme/sitemap làm song song. Frontend + UX + API. Hợp nhất 4 nguồn/4 mode, detail, cursor, time windows, thao tác active lease, Fluent themes, sửa deep-link/resync. Tích hợp action sau contract P3. | G09; golden API↔DOM trên snapshot cố định, đủ/thiếu/legacy/conflict, copy JSON exact, keyboard/mobile và 3 theme, role, SSE reconnect/expiry, list active không mất khi đổi time range. Hồi quy Student theo §14. | Feature flag route cũ, index/hashed assets cùng release và compatibility API. Nguy cơ tính trùng/hỏng deep-link, phụ thuộc DTO/permissions. 7–11 ngày-người trên dev/CI. |
| **P5 · AWS hardening & operations** | Inventory/cost P0 đủ cho phần chuẩn bị sớm; candidate/backend ổn định cho sizing. Owner SRE/DBA. Release manifest, readiness, minimal permissions, backup ngoài volume đã duyệt, restore/rollback, rotation, metrics/cost runbook và service windows. | G10/G12/G13; cold/warm boot, DB restore hai schema, mất/reconnect workers, disk/rotate, kiểm hash và dependency scan. Xác minh restore cô lập và mục tiêu RPO/RTO thống nhất. | Giữ image/bundle/manifest và bộ backup hoạt động, restore thử trên bản sao; không ép rollback DB nếu app tương thích. Risk mất EBS/cost; blocker là đích backup có quyền và owner operational SLO. 5–8 ngày-người, dùng clone/host sẵn có. |
| **P6 · Integration & final acceptance** | Các gate thành phần đủ evidence, cùng manifest, cả hai site và policy scope khóa. QA độc lập + owners. Một campaign end-to-end và soak có timebox, matrix G01–G14; regression sau rollback rồi forward trên môi trường kiểm soát. | G11 và tập evidence tích hợp; input→sensor→DB→API/UI, negative controls, validated restore, bearer expiry, score/proof cutoff, active leases. Không còn critical/high unresolved ảnh hưởng gate bắt buộc; sign-off độc lập. | Trả về release đã pin, lưu bằng chứng lỗi, mở lại đúng gate. Không lặp chiến dịch toàn hệ thống khi chỉ một component đổi. 4–7 ngày-người, ≤2 cửa sổ staging có owner và budget. |
| **P7 · Cleanup, documentation & stable** | Chỉ sau G01–G13 đạt, evidence freeze và owner rollback đồng ý. Dedupe documentation, archive, SBOM/model/data cards, runbook, quyết định release. Dọn có thể trì hoãn khi retention chưa hết. | G14–G15; manifest trước/sau, kiểm restore archive và clean build, test link, rollback package truy xuất được. Stable chỉ sau sign-off tất cả gate bắt buộc cùng version. | Phục hồi archive đã kiểm checksum; giữ release trước trong rollback window. Rủi ro xóa nguồn duy nhất. 2–4 ngày-người, storage hiện có; thiếu owner → REVIEW_REQUIRED. |

## 19. Dependencies and Critical Path

```mermaid
flowchart LR
  P0[P0 · baseline] --> P1[P1 · scope, event, identity]
  P1 --> P2[P2 · independent AI + shadow]
  P1 --> P3[P3 · scoped prevention]
  P1 --> P4[P4 · investigation UI]
  P3 --> UI[Hoàn tất action UI]
  P4 --> UI
  P0 --> P5[P5 · backup, release, hardening]
  P2 --> P6[P6 · cùng một RC và soak]
  UI --> P6
  P5 --> P6
  P6 --> P7[P7 · freeze và stable]
```

**Critical path dự kiến:** P0 → P1 (mẫu số/identity) → P2 (nhãn độc lập, đủ benign, locked evaluation và shadow) → P6 → P7. Nếu chưa có nơi restore độc lập, P5/G13 cũng có thể chi phối lịch. P3/P4 bắt đầu với contract version đã khóa; QA không nghiệm thu UI action trước khi P3 có trạng thái và readback. Việc chuẩn bị backup/labeling không phụ thuộc thay đổi engine. P2 không là prerequisite cho manual/prevention có scope hiện tại. Mọi cấp quyền cho AI là một decision ngoài kế hoạch Stable này.

**Quick wins ở phase được phép.** (i) Đưa “27 loaded / 1 SID observed / coverage chưa nghiệm thu” và scope leg vào catalog. (ii) Thêm denominator, time window và reason khi không có score/correlation; dùng lại JSON detail hiện có. (iii) Khóa manifest liên kết Git–binary–assets–model–migrations và evidence. (iv) Tách lab unit failed khỏi serving readiness nhưng vẫn còn trong system log. Đây là thay đổi P1/P4/P5, chưa thực hiện.

**Công việc tránh.** Không mở thêm sensor/giải mã mọi request chỉ để tăng hit; không dùng số cảnh báo làm KPI recall; không duyệt 59 rule bằng 59 chiến dịch trên AWS; không rewrite Student, thử hàng chục model, đưa Kubernetes/queue/cloud service mới vào khi chưa đo nghẽn hoặc dọn cache làm mất rollback.

## 20. Resource and Cost Strategy

**VERIFIED ngày 28/11.** Budgets trả monthly COST limit **25,00 USD**, actual **7,469 USD**, forecast **11,903 USD**; CostFilters rỗng. Đây là mức của budget, chưa có phân bổ riêng WebSentinel theo tag và không phải cam kết giá cuối kỳ. Threshold ACTUAL 85%/100%, FORECASTED 100%, cả ba trạng thái OK. Scheduler ENABLED, rate(15 minutes), flexible window OFF; Lambda trả MAX_SESSION_MINUTES=480, **DRY_RUN=true**. Không dùng auto-stop này làm giới hạn chi phí cứng. Không tiêu budget bằng dịch vụ mới trong Phase 0. [AWS, BETA]

**PROPOSED:** tổng P1–P7 **42–67 ngày-người**, chưa gồm thời gian chờ quyền/nhãn, cửa sổ vận hành và giám sát sau phát hành. Phục vụ trên EC2 hiện có, train/fixture/build chủ yếu offline. Tách ngân sách tiền và giờ kỹ sư. Biến chi phí chủ yếu là giờ máy, EBS/EIP khi giữ hạ tầng, nơi giữ backup được duyệt, retention/transfer. Các estimate giá gộp R45 là lịch sử, không ngoại suy hóa đơn v1. Trước chiến dịch staging lớn, đọc lại actual+forecast, kiểm giờ chạy dự kiến và thời gian giữ bản sao. Owner chấp nhận trước bất kỳ chi phí tăng thêm.

| Hạng mục | Ngân sách đề xuất / điều kiện dừng |
|---|---|
| P1 fixtures/detection | Một baseline, một vòng sửa có nguyên nhân, ≤2 lượt full matrix/RC. Chạy cục bộ, tối đa 2 vCPU/4 GiB cho fixture nhỏ; reuse dữ liệu đã lọc và kết quả khi SHA không đổi. |
| P2 | ≤4 lượt fit chính, ≤8 CPU-giờ, ≤4 GiB; independent test một lần và shadow ≤7 ngày lịch, chỉ trong giờ phục vụ đã duyệt. Hết budget hoặc thiếu lớp/lineage → ghi blocker. |
| P3/P4 | Namespace, DB và tài khoản tổng hợp cục bộ; TTL dài kiểm bằng clock điều khiển ở policy và readback expiry kernel. Thử expiry thật ngắn, cộng một ca thực 24h trong lab có thời gian được duyệt trước G07. |
| P5/P6 | Ưu tiên bản restore cô lập trên storage có sẵn; 1 rehearsal + 1 retest khi có fix. Acceptance có tối đa 2 cửa sổ AWS hữu hạn, không kéo dài phiên máy để chờ đủ nhãn. Benchmark có stop conditions ở §21. |

Nếu cần 24×7 hoặc DR khác vùng, phải lập cost model mới theo giờ máy, storage/backup, transfer, on-call và SLO. **UNVERIFIED** hiện nay gồm spend riêng dự án, credit còn lại/expiry, giá tương lai và chi phí full DR.

## 21. Testing Strategy

**Cách tái kiểm evidence W24.** Dùng cùng cutoff và timezone, phân trang đến hết retention khi kiểm toàn tập. Ví dụ câu đọc dưới đây trả các tầng cohort theo đúng ID/SHA. Nguồn xác nhận direct nằm trong JSONL edge; thiếu cờ ở canonical legacy cần phân loại “chưa biết” nếu thiếu cả producer. Tất cả câu trong audit chạy với default transaction read-only.

```sql
WITH edge AS (
  SELECT DISTINCT request_id, canonical @> '{"ai_projection":true}' AS projected
  FROM normalized_events
  WHERE source = 'NGINX' AND request_id IS NOT NULL
    AND observed_at >= TIMESTAMPTZ '2026-11-27 04:40:00+00'
    AND observed_at <  TIMESTAMPTZ '2026-11-28 04:40:00+00'
), model AS (
  SELECT request_id, observation, conflicted
  FROM https_research_observations
  WHERE observation->>'version' = 'r37-hgb-uri100-v1'
    AND observation->>'model_sha256' =
      '91fe8bad280f7c103adc3601579e350fccd1e3b0de65d43c062aec5b34e60aff'
)
SELECT projected,
       CASE WHEN m.request_id IS NULL THEN 'NO_RECEIPT'
            WHEN m.conflicted THEN 'CONFLICT'
            ELSE observation->>'status' END AS receipt_status,
       CASE WHEN NOT m.conflicted AND observation->>'status' = 'SCORED'
            THEN (observation->>'score')::float8 >
                 (observation->>'threshold')::float8 END AS above,
       count(*) AS requests
FROM edge e LEFT JOIN model m USING (request_id)
GROUP BY 1, 2, 3 ORDER BY 1, 2;
```

| Chiến dịch tương lai | Setup, oracle & budget | Điều kiện đạt / dừng |
|---|---|---|
| Data contract | Fixture đã lọc cho ba sensor, AI, Hybrid và action; schema v1/v2, enum lạ, missing/null/nested, Unicode, big integer, conflict. Dùng sample có version. | Round-trip typed JSON, không lộ secret, old reader đọc event cũ; tất cả sai lệch có phân loại. Privacy fail → dừng ngay. |
| Detection | Cùng bộ fixture đại diện theo họ rule. Decode sensor offline, marker benign trong namespace nếu cần engine thật. Tách expected từ producer, ingest, DB, API và component. | Ma trận signed/direct, nguồn không áp dụng ghi rõ. Đủ dương/âm và benign near-match cho rule kích hoạt; alert count/key khớp oracle. Không gửi probe public. |
| Attribution/correlation | Tình huống nhiều tx/flow, flow ID lặp sau restart, nhiều client dùng chung NAT, forwarded header lỗi, mất một nguồn, tx tới muộn, replay/copy/rotate/restart. | 0 verified join/target sai, 100% cohort đóng được phân trạng thái, event cũ không đổi quyết định lịch sử. Mới test failure/restart trong lab. |
| AI | Cố định task/lineage, split seal, hidden labels, ablation, CI, parity, resource và shadow theo §11. QA độc lập với ML owner. | G06 dùng đúng mẫu số; dừng ở cận bất khả thi, leakage, thiếu lớp, drift vượt scope, false positive budget hay hết quota. |
| Prevention | DB/actuator/nftables thật trong scope cô lập, đối chiếu packet counters/peer và TTL, lock, outage, crash và retry. | 0 thay đổi ngoài scope, deny/unknown khi thiếu proof, audit/DB/readback khớp; dừng ngay khi guard/rollback sai. |
| UI/API | Snapshot cố định theo giờ, 4 nguồn, tất cả 4 mode, dấu null/copy exact, >50 records, 3 themes, timezone, role, focus, SSE disconnect/reconnect, active lease ngoài range. | Count theo mode khớp truy vấn, pagination ổn định trong phiên đọc, không lặp/mất ID khi resync, Student authorization được giữ. |
| Performance/stability | Chạy synthetic benign trên bản sao/namespace, workload hỗn hợp theo histogram W24. Ramp 1×/2× đỉnh đã đo lại theo phút ở P5, mỗi nấc 10 phút, ≤2 lượt/RC. Soak 24 giờ trên clone, đọc passive trong cửa sổ AWS được duyệt; phân biệt khi máy chủ động dừng. | Đề xuất p95/p99 Student API ≤550/1.000 ms trong cohort tương đương, tăng ≤20% so baseline cùng workload; dispatch→score p99 <999 ms, 0 OOM và 0 side effect trái scope. Dừng khi backlog tăng liên tiếp 3 cửa sổ một phút, disk <20% trống, timeout/5xx bất thường hoặc vượt budget. |
| Recovery/integration | Hai DB + release + secrets do owner cung cấp an toàn, restore sang nơi cô lập, xác minh schema/hash/role/referential counts, SSE, TTL và rollback version. | RPO/RTO đo được so mục tiêu P5; phục hồi từ bản ngoài volume, kiểm lease hết hạn không sống lại và 2 website đọc được. Không thử khôi phục vào serving. |

## 22. Release Gates

Mọi gate G01–G15 dưới đây **bắt buộc cho v1 Stable trong scope một EC2 đã công bố**. Các mức số là đề xuất cần owner phê duyệt trước khi mở test. Mỗi gate lưu RC SHA, config/model/ruleset digest, phạm vi, window, người xác minh và bằng chứng âm/dương. Thay artifact liên quan thì mở lại gate chịu ảnh hưởng.

| Gate | Current status | Target | Acceptance method & evidence required | Failure handling |
|---|---|---|---|---|
| G01 Architecture | PARTIAL · có AS-IS, boundary và proposal | ADR chốt owner, trust boundary, failure domain, scope và manifest | Architecture review, so graph với effective config/PID/IPC, signed ADR + inventory cùng RC | Hoãn thay đổi phụ thuộc contract; sửa/scope lại ADR. |
| G02 Network & Observation | PARTIAL · hai interface, 106 direct/171 signed | 100% route class và điểm mù đã kê; drop/unknown được đo | Đối chiếu gateway, BPF, counters, TLS/cert, offline fixture từng leg, signed scope manifest | Đóng coverage chưa quan sát, sửa instrumentation. |
| G03 Detection | PARTIAL · 27 loaded, 7 ID có hit retained, thiếu matrix nghiệm thu | 100% rule enabled và in-scope có positive/negative, rev/scope; ngoại lệ owner ký | Golden fixture/PCAP offline, SID→DB→API; registry/test digest, benign panel và review FP | Giữ rule alert-only/disabled theo phê duyệt, sửa đúng stage, chạy lại họ bị ảnh hưởng. |
| G04 Data Integrity & Correlation | PARTIAL · 111/171 matched, 60 không có output | 100% fixture cohort phân trạng thái có reason, 0 mất/nhân bản không giải thích; toàn bộ mẫu đủ proof hợp lệ match | Replay/copy/rotation/late/conflict/multitx; ledger ingress→DB, diff theo ID và revision | Giữ read path cũ, quarantine conflict, không bù theo thời gian. |
| G05 Client IP Attribution | PARTIAL · SYN chỉ là network source, edge thiếu connection/port | 0 client/target gán sai; 100% VERIFIED có basis/leg + proof, ambiguous luôn abstain khỏi execution | Ma trận direct/proxy/NAT/multi-tx/conflict và protected; field-level evidence, independent review | Thu hồi quyền tự động cho scope lỗi, đánh unresolved. |
| G06 AI Quality & Coverage | BLOCKED · thiếu independent native TEST | Recall ≥80%, BA ≥80%, FPR ≤1%, coverage ≥99% + CI, shadow và tài nguyên theo §11 | Split/hash/model card, confusion/cluster CI độc lập, parity + AWS shadow verdict và funnel | Giữ R37 Advisory, ghi data/representation blocker; chưa gắn Stable. |
| G07 Prevention | PARTIAL · manual IPv4 60–300s, rule/Hybrid lab | TTL 1 phút–24h; dual-family trong scope lab, protection, expiry/retry/readback và audit đạt; public giữ nguyên scope đã ký | Test matrix §12/21, kernel effect, action/DB/expiry snapshot, simulate failure + rollback | Fail closed; dừng promotion, reconcile owned lease, không mở rộng firewall. |
| G08 Evidence | PARTIAL · canonical và JSON detail có, source capture binding thiếu | Evidence versioned, type fidelity, field provenance, redaction, availability có lý do | Contract/golden DB/API/DOM, exact copy, large IDs, migration legacy, negative privacy cases | Ẩn field chưa lọc, giữ original đã được phép, rollback projection. |
| G09 Frontend | PARTIAL · 8 tab, detail hiện có | 7 mục, 4 source tile/4 mode, shared filter, 24h/custom/all, active lease, 3 theme và RBAC | Browser keyboard/mobile, a11y, role matrix, screenshots đã lọc, data reconciliation | Chuyển về route/UI cũ cùng assets tương thích. |
| G10 Performance | PARTIAL · có số đo passive và benchmark local nhỏ | Đạt p95/p99 §21, headroom CPU/RAM/disk và workload operator ký | Bench trên clone + passive AWS trước/sau, số mẫu/phân vị, cgroup/DB plans và backlog | Giới hạn work/queue, loại bottleneck rồi retest; không nâng instance mặc định. |
| G11 Stability | UNVERIFIED · uptime snapshot, chưa soak RC v1 | 24h soak lab, 0 crash/OOM, reconnect/rotation không mất ID, planned stop có accounting | Timeline service/cgroup, source lag, SSE snapshots, rollback/restart có kiểm soát | Block RC, replay đúng failure, không reset lịch sử. |
| G12 Security | PARTIAL · SG, TLS file, RBAC và modes đã đọc | Least privilege, secret/PII guard, RBAC ma trận, dependency inventory, scope protection đạt | Config + permission review, SBOM/advisory triage, test âm cô lập, audit người duyệt | Chặn RC với issue nghiêm trọng chưa xử lý, giới hạn scope, rotate nếu được phê duyệt riêng. |
| G13 Backup, Recovery & Rollback | BLOCKED · chưa chứng minh restore từ bản độc lập ngoài root volume | Đề xuất RPO ≤24h, RTO ≤2h cho single-host; phục hồi cả app/config/DB + rollback cùng RC | Restore mới cô lập, timestamp/manifest, integrity/FK/role/smoke, đo RPO/RTO và expired leases | Không release; giữ recovery set trước, bổ sung bản sao/quyền đã duyệt và diễn tập lại. |
| G14 Documentation | PARTIAL · handoff nhiều đời, phạm vi manual thay đổi | Một index current, source/model/data card, runbook, ADR, retention/gate và owner | Review đường dẫn, clean build/restore theo runbook từ manifest, chốt bản superseded | Sửa tài liệu và kiểm lại với operator không tham gia build. |
| G15 Release | BLOCKED · G06/G13 và các gate khác còn mở | Tất cả gate bắt buộc đạt cho cùng RC, rollback truy xuất được, owner chấp nhận operational window | Release ledger đã ký, checksum, evidence matrix G01–G14, deployment/readback ở phase được phép | Giữ nhãn Beta/RC. Khi artifact thay đổi, mở lại gate có dependency. |

**Gate mở rộng public riêng.** Manual public đang có kết quả trong scope IPv4 web hiện hành. Mọi subnet/port/family public mới, public rule/Hybrid auto hay AI actuator cần hồ sơ riêng về kernel ingress identity, protected admin, shared NAT, approval, blast radius, effect và rollback. Owner có thể phát hành v1 monitoring/scoped-manual khi G01–G15 đạt dù những quyền ngoài scope vẫn khóa. Nếu một tính năng nằm trong scope v1 chưa đạt gate bắt buộc, không thể dùng ngoại lệ này để công nhận Stable.

## 23. Risk Register

| Rủi ro / mức ưu tiên | Dấu hiệu thực tế hoặc tác nhân | Kiểm soát, owner và điều kiện nâng cấp xử lý |
|---|---|---|
| R1 · Gán sai client dẫn tới chặn nhầm · nghiêm trọng | 23/39 SYN retained có network source loopback, 19/19 W24 chỉ FLOW_CONTEXT | Owner policy/network; gate G05/G07. Bất kỳ verified target sai → dừng promotion ngay. |
| R2 · Mất chứng cứ sau rotation · cao | 60 ID có đủ input lưu được nhưng không có output, writer từng lỗi reopen | Owner ingest; monitor fd/inode, reason ledger, replay an toàn. Delta không giải thích → G04 mở. |
| R3 · Đánh giá AI lạc quan · cao | WAF holdout exposed, collision, FPR transfer cao, 0 native test được admission | ML/QA độc lập; seal cohort, CI và scope. Thiếu benign/positive đại diện → G06 BLOCKED. |
| R4 · Mất DB cùng root volume · nghiêm trọng | DeleteOnTermination, 0 snapshot đúng volume, dump nằm cùng failure domain | SRE/DBA; off-volume copy và restore proof. Không chứng minh được RTO/RPO → G13 BLOCKED. |
| R5 · Quyền actuator/lease tồn tại sai sau sự cố · cao | Đường API/kernel có thể dừng giữa chừng, 2 verification errors lịch sử | Owner actuator; deadline/idempotency/readback + dry failure cases. Offline/drift → UNKNOWN và từ chối yêu cầu mới theo scope. |
| R6 · Rò dữ liệu qua evidence/AI · cao | Có audit role/actor, URI/UA, proof, business rows và bản backup | Data steward; allowlist, HMAC, ACL/retention, negative tests. Phát hiện dữ liệu cấm → dừng capture/shadow. |
| R7 · Sai RC hoặc rollback thiếu · cao | CWD chậm 101 commit, dist không tracked, nhiều assets/Rxx | Release owner; manifest reproducible, hash process/index/model/migrations, thử rollback. Digest khác → dừng promotion. |
| R8 · False freshness/UI bỏ sự kiện · vừa/cao | Cửa sổ AI 15m vs 24h, cap 50; SSE signal có thể mất và nhiều list dùng OFFSET | UI/API; query as-of, resync + polling phục hồi. Diff request/alert IDs không giải thích → G08/G09/G11 mở. |
| R9 · Chi phí / thời gian phục vụ · cao | Budget chung, auto-stop DRY_RUN=true, single AZ | SRE/budget owner; cửa sổ có người chịu trách nhiệm, theo dõi forecast, không bật/tắt tự động khi chưa được duyệt. |
| R10 · Khóa DB hay pressure từ phân tích · vừa | Global advisory locks detector, window SQL, offset/count, API và workers chung Rust | DBA; đo lag/query plan trước khi tối ưu. 3 cửa sổ backlog tăng → dừng benchmark. |
| R11 · Hiểu sai coverage bình thường/alert · cao | 17 cảnh báo edge ở direct, 0 HTTP SID trong W24 | Detection owner; matrix theo leg/route, benign controls và class ngoài scope. Không tăng capture dữ liệu nhạy cảm để hoàn thành số lượng. |

## 24. Cleanup Strategy

1. **Trước khi động tới artifact**, ghi active, rollback, candidate, research-only và owner, hash/size/caller/last evidence. Truy closure từ index HTML → JS/CSS → lazy imports và static assets, từ unit → binary/env → scripts/model, từ manifest AI → dataset lineage/checkpoint/dependencies.
2. **Điều kiện P7** gồm G13, release manifest, ít nhất một cửa sổ rollback đã thống nhất sau Stable trước khi loại bỏ bản còn hỗ trợ. Đề xuất giữ ≥1 release trước và ≥1 chu kỳ backup đã restore. Hạng mục CLEANUP không bắt buộc xóa khi còn nghĩa vụ audit/retention.
3. **Archive trước, purge sau.** Dùng bản lưu có quyền truy cập thích hợp, kiểm checksum và restore offline. Đối với tài liệu mâu thuẫn, thêm chỉ dẫn current/superseded, giữ lịch sử commit. Với dữ liệu cá nhân tuân thủ TTL và policy chủ dữ liệu, tránh sao lưu vô thời hạn vào history.
4. **Tiêu chí xóa** là không còn reference, có bản tái tạo hoặc archive đã phục hồi, owner xác nhận, không thuộc audit hold. Cách quay lui là phục hồi theo manifest và kiểm SHA/consumer/CI. Toàn bộ hành động dọn dẹp để sau Phase 0.

## 25. Final Recommendation

Cho phép chuyển **kế hoạch** sang khâu duyệt P1 với baseline `6e1c1e0` và SHA ở §3. **Chưa phê duyệt release v1 Stable.** Trở ngại quan trọng nhất trong luồng dữ liệu là 60/171 signed request thiếu correlation output dù bằng chứng đầu vào còn đủ để đối soát. Trở ngại ML là không có independent native evaluation. Trở ngại vận hành là khả năng khôi phục release hiện hành sau khi mất volume chưa được chứng minh.

Giữ AI Advisory và phạm vi manual đang được quản lý. Ưu tiên registry/coverage theo leg, attribution có provenance, receipt funnel và restore drill. Đây là các điều kiện giúp nhóm quyết định có cần mở rộng feature, sửa detector hay thay model bằng dữ liệu đo được. Không có bằng chứng đòi hỏi tăng số EC2 hoặc viết lại Student Web.

## 26. Concrete Implementation Backlog

Các ticket dưới đây là đề xuất có thể giao việc. **P0 không tạo ticket ngoài hệ thống hay bắt đầu thực thi.** Ưu tiên P0/P1 ở cột ID lần lượt là *chặn release* / *cần trong phase*.

| ID · ưu tiên | Owner / module | Đầu ra cụ thể | Phụ thuộc → tiêu chí chấp nhận |
|---|---|---|---|
| B01 · P0 | Release / Git + deployment | Manifest RC gồm commit, locks, binary/index/assets/model/rules/config/schema, rollback và scope | §3 → so được tất cả artifact, phát hiện dist stale và migration drift. |
| B02 · P0 | Edge / gateway.py | Bảng method/route/leg/privacy và schema ID, capture points | B01 → đối soát signed/direct/unknown, bao gồm static/reject/no projection. |
| B03 · P0 | Detection / pbl4.rules + Rust catalog | 59 row có ID, revision, scope, điều kiện, provenance, enabled/loaded/validated | B02 → số SID từ invocation khớp file/catalog; rule thiếu input có lý do. |
| B04 · P0 | Data / events.rs + SQL | DTO v2 và compatibility views cho observed/verified/derived/processing | B01/B02 → round-trip legacy, null/array/nested/uint64 và redaction. |
| B05 · P0 | Correlation / correlate.py + ingest.rs | Ledger reject/late/evict/missing, checkpoint bền và test reopen | B02/B04 → toàn bộ cohort đóng có disposition, 0 duplicate hoặc join sai khi rotate/restart. |
| B06 · P0 | Network / suricata_origin + Student attribution | Role-based IP và target assertion, matrix NAT/multi-tx/legacy | B04/B05 → unknown/conflict/flow-only không tạo verified target. |
| B07 · P0 | Detection QA | Fixture dương/âm/không áp dụng + digest cho từng rule và end-to-end canary benign | B03/B05 → G02–G05 có evidence theo layer, không sinh traffic công khai. |
| B08 · P0 | Data steward + Student owner | Schema redacted capture/ref/retention, policy role/copy | B04 → G08 negative privacy pass, source missing/expired hiển thị đúng. |
| B09 · P0 | ML platform / receiver, ai_report | Funnel theo event cohort, versioned key nhiều model + loss/coverage counters | B02/B04 → số producer/receiver/DB/view có thể đối soát, baseline R37 khớp. |
| B10 · P0 | QA nhãn độc lập + ML | Datasheet bản địa, 4 split bất giao, group weights, collision bound và admission | B08/B09 → reviewer ký trước fit; thiếu mẫu có phiếu blocker. |
| B11 · P0 | ML / registry + ONNX | ≤4 fit, threshold lock, independent report, parity, AWS Advisory shadow | B10 → đủ toàn bộ G06; lưu cả kết quả không đạt. |
| B12 · P0 | Policy / Rust API, network Safety | Scope registry, RBAC, protected targets/version, TTL/IPv4/IPv6 và idempotency | B06 → identity/scope không đủ được từ chối và audit hóa. |
| B13 · P0 | Actuator + DBA | Lease/readback state machine, kernel reconciliation, reference tới evidence | B12 → G07 private namespace, không nhân lease/khôi phục lease hết hạn. |
| B14 · P1 | API / SQL + SSE | Read API chung có mode/source/time/cursor, historical all và active-leases riêng | B04/B08/B09 → count hợp đồng khớp DB, reconnect/resync có oracle. |
| B15 · P1 | UX / React | Sidebar 7 mục, 4 source tiles, 4 mode, Fluent tokens, detail/copy JSON | B14 + B13 cho action → G09 qua 3 themes/role/keyboard, Student journeys giữ nguyên. |
| B16 · P0 | SRE / packaging, cgroup | Reproducible build, dependency + permissions review, health/rotation, resource/cost SLO | B01; tích hợp P1/P3 → G10/G12 theo digest. |
| B17 · P0 | DBA + SRE | Điểm backup độc lập được duyệt, restore cả hai DB, secrets & rollback drill | B01 → G13 với RPO/RTO đo được, không thay serving trong drill. |
| B18 · P0 | QA độc lập + operators | Acceptance RC/soak trên cùng manifest, đóng các gate G01–G13 thuộc P6 | B07/B11/B13/B15/B16/B17 → biên bản kỹ thuật G01–G13 và danh sách issue đã xử lý; chuyển hồ sơ sang B19. |
| B19 · P1 | Release / docs | Active index và archive/dependency manifest, model/data card, handover | B18 → G14 ký sau kiểm tài liệu/restore; sau đó release owner đối chiếu G01–G14 và ký G15. Xóa có điều kiện theo §24. |

## 27. Next Phase Execution Scope

**Phase tiếp theo đề xuất: P1 — Detection, Data Foundation & Correlation.** Chủ nhiệm cần khóa baseline và cách đo trước khi mở thay đổi đầu tiên. Khởi động lần lượt B01 → B02/B03 + B04 → B05/B06 → B07/B08; chỉ làm phần đo funnel B09 phục vụ data foundation. P5 có thể chuẩn bị phương án backup độc lập trên giấy. Phase 2–7 chưa được triển khai.

**Tiêu chí bàn giao P1** là manifest đã đối chiếu, rule/route matrix có âm và dương theo scope, schema tương thích, cohort có expected/observed theo tầng và mọi delta được giải thích, log rotation/restart có oracle, 0 IP/target verified sai trong negative controls, evidence không chứa dữ liệu cấm và rollback reader được thử. Owner dữ liệu phê duyệt việc lấy nhãn trước khi chuyển sang P2. Không thay model/threshold hoặc quyền public trong P1.

| Trường kết luận | Giá trị |
|---|---|
| **PHASE_0_AUDIT_STATUS** | **PARTIAL** về độ xác minh toàn hệ thống; đã hoàn thành báo cáo và các kiểm tra chỉ đọc. Chất lượng native, public packet effect, soak và off-volume restore còn gate mở. |
| **V1_ARCHITECTURE_PROPOSED** | **YES — PROPOSED** · kiến trúc một EC2 với evidence và authority được định nghĩa theo nguồn. |
| **V1_IMPLEMENTATION_PLAN_READY** | **YES** · kế hoạch, backlog, ngân sách, rollback và gate đã lập đủ để xét duyệt. Trạng thái release v1 Stable hiện **BLOCKED**. |
| **NEXT_PHASE** | **P1 — Detection, Data Foundation & Correlation · chờ phê duyệt, chưa bắt đầu.** |

## Mốc điều hành 03/12/2026 · Baseline Non-AI trước P06

Production đang phục vụ candidate `32193d3`. Foundation Non-AI được nghiệm thu theo phạm vi. Sensor Post-TLS quan sát Student API qua nhánh ký và nhánh direct. Exact transaction tại sensor được giữ riêng với quy thuộc client và proof liên nguồn. Unverified và ngoài phạm vi là kết quả hợp lệ. Kiểm chứng 59 định danh và rule loading giữ độc lập với G03.

Điểm bắt đầu P06 dùng R37 freeze và mẫu số AI funnel đã đối soát. Phân tích nguyên nhân trên cohort signed, báo cáo data shift, missingness và nhãn độc lập. HTTP 401, cảnh báo detector và quyết định policy thuộc bằng chứng vận hành. Ground truth cần căn cứ riêng. Mọi mở rộng trust boundary của direct, thay đổi model hoặc năng lực enforcement cần review và phê duyệt theo phase tương ứng.

G03, G06, G07 public, G10–G11, G13 và G15 tiếp tục mở. G13 cần bản sao độc lập và restore drill cả hai database. P06 chưa bắt đầu.

[Serving manifest](release/v1/p05-final-system-serving.json) · [Ma trận trường](docs/v1/P05_FIELD_COVERAGE.md) · [Handoff P06](release/v1/p06-handoff.json)

### Bổ sung bàn giao P05 về quy thuộc direct sau TLS

Liên kết điều tra nhánh direct dùng dấu xác minh sinh tại NGINX và xác nhận tại Suricata, rồi yêu cầu đúng một quan sát Student Audit đồng thuận. Phạm vi là điều tra. Signed Correlator, điều kiện chấm R37 và quyền Prevention dùng hợp đồng riêng. Dữ liệu lịch sử thiếu dấu xác minh tiếp tục hiển thị metadata tại sensor và lý do thiếu bằng chứng. [Ma trận trường](docs/v1/P05_FIELD_COVERAGE.md) · [Bàn giao AWS](release/v1/p05-ultimate-non-ai-serving.json) · [Điều kiện P06](release/v1/p06-handoff.json)
