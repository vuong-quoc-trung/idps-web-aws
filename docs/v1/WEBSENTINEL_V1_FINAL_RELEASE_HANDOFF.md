# WebSentinel v1.0.4 · Bàn giao vận hành

**AWS, 14/12/2026 lúc 23:03 giờ Việt Nam.** Security Web chạy từ `c5e9e4405b38`, PID `28182`, SHA-256 `77fecef8983298f514899b48f793ca3bd957228566376e6108623ad22bab8580`. PID ghi nhận khi nghiệm thu, có thể đổi sau khi khởi động lại. [Bằng chứng triển khai](../../release/v1/websentinel-v104-serving.json) · [Bản phát hành](https://github.com/vuong-quoc-trung/idps-web-aws/releases/tag/v1.0.4)

## Kiểm tra khi vận hành

1. Chọn **Tổng quan → 7 ngày gần nhất → Xem nhật ký thao tác**. Trước đây thẻ đếm các cảnh báo có hành động `AUTO-BLOCK`. Trong dữ liệu thật, cảnh báo vẫn là `ALERT` và worker ghi kết quả riêng vào `firewall_actions`. Thẻ và nhật ký nay cùng lọc `BLOCK` thành công từ `AUTO_PUBLIC`, `AUTO_POLICY` hoặc `AUTO` theo thời điểm hoàn tất, tính từ đầu khoảng đến trước cuối khoảng. Chặn thủ công, gỡ chặn và `AUTO_PEER_TEST` đều bị loại. Thống kê này vẫn tính lệnh đã hết hạn.
2. Chromium trên AWS xác nhận **2** lệnh #32 và #33 liên kết với #00812 và #00823. Lệnh #30 từ ngày 05/12 nằm ngoài khoảng. Lần đọc sau, lệnh #36 liên kết với #00830 nâng tổng lên **3**. Cả hai lần danh sách khớp bộ đếm. Lệnh thủ công #34 và lệnh gỡ #35 không làm tăng tổng.
3. **IP bị chặn** hiển thị loại chặn, người yêu cầu, nguồn, luật và thời hạn. Bấm số cảnh báo để mở bảng chi tiết. Lệnh thủ công từ cảnh báo lưu liên kết riêng, không cấp thêm quyền chặn. Lệnh nhập trực tiếp hiển thị lý do quản trị viên. Nhật ký giữ mã kỹ thuật trong mục thu gọn.
4. Bản này gồm các sửa đổi `386e6c3` cho tín hiệu đường dẫn nhạy cảm ngoài API, việc loại đường dẫn đã che khỏi phép đếm và đồng bộ phiên bản luật. Giữ 59 luật khai báo, 58 bật, 26 luật Suricata. Bốn luật chặn tự động, TTL 300 giây, chế độ AUTO. AI V4 chỉ tư vấn, giữ nguyên 116 chiều, ngưỡng `> 0.9492753148078918`, PID 1137, số lần tự khởi động lại bằng 0. Ba tệp AI giữ nguyên nội dung từ v1.0.2, bao gồm phiên bản gốc trong manifest.

## Đo cập nhật và nghiệm thu

Nhật ký từng phải chờ đợt tải định kỳ khi chỉ có log mới. PostgreSQL nay báo sau khi ghi thành công, máy chủ gom trong 220 ms, giao diện gom trong 320 ms và đọc lại khi kết nối SSE được khôi phục. Trang đầu giới hạn số dòng trước khi ghép dữ liệu chi tiết. Với 100.000 bản ghi cho mỗi phép thử, trung vị 7 lần chạy SQL nhật ký giám sát giảm từ 148,146 xuống 13,849 ms. Nhật ký thao tác mất 0,585 ms, khi lọc mất 4,956 ms.

| Trang | Từ lúc bắt đầu ghi đến khi Chromium cập nhật, cục bộ |
| --- | ---: |
| Nhật ký giám sát | 556 ms |
| Nhật ký thao tác | 559 ms khi tạo, 548 ms khi hoàn tất |
| Tổng quan | 557 ms |
| Cảnh báo | 561 ms |
| IP bị chặn | 548 ms |
| Trạng thái hệ thống | 549 ms |

Đây là số đo kiểm tra nhanh. Bốn luật qua 8 trường hợp DIRECT và SIGNED với dữ liệu giao dịch cô lập, PostgreSQL và kernel riêng. Cổng SSH vẫn mở, các lệnh chặn tự hết hạn. Giữ nguyên điều kiện ký của gateway.

Trên AWS, 8/8 dịch vụ hoạt động, hai website trả 200, API ẩn danh trả 401, 5/5 tệp giao diện đúng SHA-256, kiểm tra NGINX và Suricata đạt. Chromium đã đăng nhập kiểm tra 6 trang qua một kết nối SSE và không ghi nhận lỗi JavaScript hay console. Đợt thử lành tính qua HTTPS ngay trên EC2 có 24 SIGNED và 24 DIRECT có truy vấn tiếng Việt. Cả 48 trả 200 và được chấm điểm, không có cảnh báo hoặc chặn nhầm. Nhật ký mới xuất hiện trong tối đa 941 ms tính cả khâu gửi lệnh thử. SQLite có 0 vector trong 1.552 biên nhận, hàng đợi rỗng. Chỉ đọc kiểm tra WS-09, mode 0600 và SHA-256 khớp.

## Khôi phục v1.0.2 nếu cần

Đã xác minh 11 tệp sao lưu và tắt hẹn giờ hoàn tác sau nghiệm thu. Dùng lệnh dưới đây trên EC2 nếu cần trở về `19e0a5a`. Lệnh khôi phục cấu hình và chương trình cũ, tháo trigger và chỉ mục của migration 23, giữ cột liên kết cảnh báo thủ công để bảo toàn lịch sử. Sau đó kiểm tra lại dịch vụ và hai website.

```bash
sudo python3 -B /var/backups/websentinel-v104-rollback/c5e9e4405b38/rollback.py rollback
```

---

## Bàn giao lịch sử v1.0.2

**Tại thời điểm phát hành, AWS phục vụ Security Web `19e0a5a`**, PID `1064754`, SHA-256 `fd12968ebc96140254554c139a77d43ce94d3fd8a76aae960b0003bc6f204b4f`. AI V4 giữ PID `1010578`, ONNX `2e06675a…`, ngưỡng `> 0.9492753148078918`, 116 chiều và quyền Advisory. [Manifest v1.0.2](../../release/v1/websentinel-v102-serving.json)

- **Auto Block.** PostgreSQL xác nhận cả #701 và #642 đi qua DIRECT. Canonical JSON bỏ trường `ai_projection` khi giá trị là `false`. Bộ chọn v1.0.1 lại yêu cầu khóa này có mặt. #701 có khóa cảnh báo và địa chỉ peer NGINX khớp. #642 có cùng thế hệ sensor, flow, `tx_id=0` và witness digest, với sidecar đến sau edge khoảng 297 ms. Luật NGINX S1 đã được cấp quyền dùng bản ghi biên gắn đúng request. Suricata vẫn yêu cầu bằng chứng giao dịch chính xác. Worker xét lại cảnh báo mới trong cửa sổ hiệu lực ngoài giới hạn danh sách Hybrid. Cả hai cảnh báo lịch sử được giữ nguyên và hiện nằm ngoài cửa sổ chặn. [Truy vấn admission](../../security-web/src/public_auto_evidence.sql) · [Truy vấn xét lại](../../security-web/src/public_auto_requests.sql)
- **Chặn và bảo vệ quản trị.** Chế độ AUTO, TTL 300 giây, bốn luật 90 điểm gồm NGINX `SQLI`, `COMMAND_INJECTION` và Suricata `SID 1000002`, `SID 1000008`. Phiên quản trị đang hoạt động có thông báo loại trừ riêng. Local Collector/DB/worker tạo 3/3 lease 300 giây với metadata cô lập. Thử kết nối qua namespace xác nhận DROP TCP/80 và TCP/443, giữ TCP/22. Chặn và gỡ thủ công đạt ở AUTO và MANUAL. AI đơn lẻ tạo 0 action.
- **Giao diện và realtime.** Nhãn chi tiết đủ tối thiểu năm chữ số. Mã nhật ký AI được rút gọn ổn định từ receipt để hiển thị, có thể trùng mã hiển thị và vẫn dùng Request ID gốc để tra cứu. SSE phát tín hiệu khi ghi yêu cầu chặn/gỡ, tạo lease tự động, worker chốt kết quả và DB đánh dấu hết hạn. Trang sử dụng lại đọc trạng thái DB/kernel, kèm đếm ngược và đối soát dự phòng mỗi 4 giây khi cần. Chromium local đo 0,79–1,81 giây qua các ca thêm/gỡ/hết hạn rút ngắn. Chromium AWS mở đúng Drawer cả bốn nguồn từ hai bảng, nút rộng 136 px tại viewport đo, 5/5 file HTTPS đúng hash và 0 lỗi console/JS. SSE gửi resync và heartbeat sau 15,25 giây.
- **Kiểm chứng AWS.** 8/8 dịch vụ active, hai site HTTPS 200 và API ẩn danh 401. Cohort qua ingress loopback EC2 có 48/48 HTTP 200 và 48/48 SCORED, gồm 24 SIGNED và 24 DIRECT tiếng Việt. Có 0 lỗi 5xx, 0 cảnh báo AI nhầm và 0 lệnh chặn trong cohort. Lúc bàn giao có 0 lease, kernel entry, pending job và outbox. SQLite có 0 vector và 0 khóa nhạy cảm trong 751 receipt. Scorer watchdog báo `NRestarts=0`. Kết quả public enforcement trên một nguồn độc lập thuộc G07. [Bằng chứng](../../release/v1/websentinel-v102-serving.json)
- **Rollback.** `sudo python3 -B /var/backups/websentinel-v102-rollback/19e0a5aeaf66/rollback.py verify` kiểm snapshot. Thay `verify` bằng `rollback` để về `ba0af9a`. Timer đã tắt sau nghiệm thu. WS-09 giữ nguyên checksum và mode `0600`. Các gate G03, G06, G07 public, G10–G11, G13 và G15 tiếp tục mở.

## Kiểm tra ngày 14/12/2026 · Chưa phát hành v1.0.3

Tại lần kiểm tra trước v1.0.4, AWS vẫn chạy binary v1.0.2 với cùng SHA-256. PID khi kiểm tra là 1138 cho Security Web và 1137 cho AI. Không triển khai, khởi động lại dịch vụ hay tạo timer rollback trong lần kiểm tra này.

- **Hai lệnh chặn thành công.** #794 và #812 đều là SQLI từ NGINX, thời hạn 300 giây. #814 thuộc cùng yêu cầu với #812. #818 thuộc yêu cầu khác từ cùng IP, đến khi #812 đang chờ. Cơ chế chống lặp giải thích vì sao hai cảnh báo này không tạo thêm lệnh. Dữ liệu cũ không đủ để kết luận từng lý do từ chối ngày 05/12.
- **Bản sửa trên nhánh phát triển.** Commit `386e6c3` bổ sung dấu hiệu đường dẫn nhạy cảm ngoài API, bỏ qua nhãn đã che khi đếm đường dẫn và đồng bộ phiên bản trong registry. Không thay đổi quyền chặn hoặc AI.
- **Giới hạn nghiệm thu.** [Biên bản và danh sách từng luật](../../release/v1/websentinel-v103-audit.json) ghi nhận 58/58 bài kiểm tra ở tầng tương ứng. Bốn luật tự động chặn đã qua tám trường hợp có dữ liệu giao dịch dựng sẵn. Luồng HTTP thử thật xác nhận ghép hai yêu cầu SIGNED và bốn yêu cầu DIRECT lành tính. Các mẫu kích hoạt dựa vào URI không thuộc tập yêu cầu được gateway ký. Do đó chưa có bằng chứng xuyên suốt từ HTTP đến kernel trên cả hai tuyến. Không nới điều kiện ký để đạt chỉ tiêu kiểm thử.

Để kiểm tra lại, dùng PostgreSQL 18 dùng riêng cho SQLx qua Unix socket, một tài khoản Linux không đặc quyền, NGINX, Suricata 8, nftables và Python có PyYAML. Từ `security-web`, chạy `cargo test --offline --locked --features ai-v4 --bin pbl4-security-demo --no-run`. Từ gốc repo, truyền đường dẫn tuyệt đối của binary kiểm thử vừa tạo cho [verify_public_rules.py](../../scripts/v1/verify_public_rules.py). Script tự tạo mạng riêng và chờ hết hạn thật. [verify_rule_sensors.py](../../scripts/v1/verify_rule_sensors.py) hỗ trợ `--model` để kiểm tra thêm ONNX bên ngoài Git trong mạng chỉ có loopback.

## Bàn giao lịch sử v1.0.1

**AWS tại mốc v1.0.1 phục vụ Security Web `ba0af9a`**, PID `1058257`, binary SHA-256 `47807078250a06a78248387152fac5226894b0c687a9b96888635251daac560d`. AI V4 giữ nguyên ONNX, ABI 116 chiều, ngưỡng `> 0.9492753148078918` và PID `1010578`. [Manifest và bằng chứng v1.0.1](../../release/v1/websentinel-v101-serving.json)

- **Giao diện.** Bảng cảnh báo chỉ hiển thị IP trong cột kết nối. Nhật ký bỏ dòng phụ khi chưa xác minh IP. Mã số nhật ký AI là biểu diễn thập phân của khóa receipt 128 bit, liên kết chi tiết tiếp tục dùng Request ID gốc. Chromium kiểm tra Drawer #642 và một cảnh báo AI, biểu mẫu chặn trong Drawer, SSE và 5/5 file frontend.
- **Prevention.** Admin có thể chặn và gỡ trong cả `MANUAL` và `AUTO`. Profile AWS hiện chạy `AUTO_BLOCK=true`, TTL tự động 300 giây. `DIRECT` được xét khi có edge NGINX trùng peer thật và luật gắn chính xác với request. Cảnh báo Suricata cần thêm sidecar cùng flow, transaction và witness khớp. `SIGNED` tiếp tục yêu cầu proof, receipt và Student Audit. Các luật giữ nguyên `NGINX SQLI`, `COMMAND_INJECTION`, `SID 1000002`, `SID 1000008` tại ngưỡng 90. AI chỉ tư vấn. Tab Hybrid giải thích kết quả kiểm tra chính sách hiện tại, bao gồm IP quản trị và bằng chứng thiếu.
- **Kiểm chứng.** 156 ca Rust/PostgreSQL, 50 ca frontend và bài thử worker/kernel cô lập đạt. Trên AWS, 48/48 request lành tính trả 200 và được chấm, gồm 24 SIGNED và 24 DIRECT có dấu tiếng Việt. Có 0 cảnh báo AI nhầm, 0 lệnh chặn tự động với cohort, 0 lease và 0 phần tử kernel lúc đọc lại. `203.0.113.250` được từ chối vì thuộc TEST-NET-3. Kiểm chứng chặn và gỡ thành công dùng fixture cô lập. Không có probe tấn công trên AWS. SQLite có 0 vector trong 595 receipt và WS-09 giữ nguyên.
- **Rollback.** `sudo python3 -B /var/backups/websentinel-v101-rollback/ba0af9acdc8d/rollback.py rollback` khôi phục `a11b4be`. Snapshot đã kiểm checksum và timer đã tắt sau xác minh.
- **Phạm vi.** G03, G06, G07 public, G10–G11, G13 và G15 vẫn mở. Cohort AWS qua loopback xác nhận độ ổn định, phạm vi chặn thực tế được kiểm thử trong namespace cô lập.

## Bàn giao lịch sử v1.0.0

**AWS tại mốc v1.0.0 phục vụ Security Web `a11b4be` và AI V4 Advisory trên cả SIGNED và DIRECT.** Supervisor vẫn ở `c807206`. `v1.0.0` được Owner phê duyệt phát hành với phạm vi nghiệm thu nêu dưới đây và các release gate còn mở. [Manifest đang phục vụ](../../release/v1/websentinel-v1-public-auto-serving.json)

## Phiên bản phục vụ ngày 05/12/2026

| Hạng mục | Giá trị đã đọc trên EC2 |
| --- | --- |
| Security Web | PID `1026803`, SHA-256 `805063f970b20a61b75b93aac97872d4c8ba7ba2523178dfd84d068324f942d8` |
| AI scorer | `v4-hgb-uri100-utf8`, PID `1010578`, ONNX SHA-256 `2e06675a2faf11094cd7fce370ef19d40b46781fd5394be9b602d93a826ebd17`, ngưỡng `> 0.9492753148078918`, ABI 116 chiều |
| Supervisor | `Type=notify`, `NotifyAccess=main`, `WatchdogSec=3s`. Qua 180 giây và 88 lần cập nhật heartbeat, `NRestarts=0`, `Result=success`, 0 lỗi journald mức `err`, timer cutover inactive. |
| Độ phủ và quyền AI | `SIGNED` và `DIRECT` API được chấm. Advisory tối đa `ALERT`, tách khỏi Rule risk. |
| Frontend và rules | Frontend có bản vá `b085d8a`, 5/5 file HTTPS khớp checksum. Registry 59 declared / 58 enabled. |
| Cơ sở dữ liệu và Prevention | Security 1–22, Student Flyway V1–V2. `AUTO`, `AUTO_BLOCK=true`, TTL 300 giây, 0 lease, 0 kernel entry, 0 pending job lúc nghiệm thu. |

Supervisor gửi `READY=1` sau khi ONNX chấm thử thành công qua pipe riêng và tiếp tục gửi `WATCHDOG=1` từ process chính. Giữ kiểm tra boot identity, manifest, cgroup, OOM và dung lượng đĩa. `EnvironmentFile` của Security Web từng ưu tiên đường journal R37, dù scorer V4 đã ghi 91 kết quả. Drop-in trỏ vào `EnvironmentFile` riêng của V4 đã khôi phục Collector. Chỉ Security Web đổi PID khi sửa journal. Có 7 kiểm thử Python đạt, kiểm cú pháp systemd đạt trên EC2 và 3/3 request mục tiêu qua NGINX/scorer cục bộ đạt. [Bằng chứng supervisor](../../release/v1/websentinel-v1-final-evidence.json)

## Bản vá hiển thị và nghiệm thu AWS

Danh sách và Drawer đọc `ai_context` từ đúng Request ID, bản ghi NGINX duy nhất và receipt của đúng model. IP có nhãn quan sát tại NGINX và chỉ dùng để điều tra. Thông tin đã được bổ sung khi đọc cho **9/9 cảnh báo #523–#531**. Cách này giữ nguyên các cột PostgreSQL lịch sử dùng cho quy thuộc và quyền chặn. Khi bằng chứng mâu thuẫn hoặc không còn, API giữ trạng thái thiếu dữ liệu.

Chromium đã đăng nhập trên AWS và xác minh #575 hiển thị Client IP quan sát tại NGINX ở cả bảng tổng và bảng lọc AI. Tìm nhanh theo IP trả đúng #575, CSV chứa IP và Drawer giữ đủ năm tab. Có 0 lỗi console hoặc JavaScript và API ẩn danh trả 401. Kiểm thử frontend đạt 49 ca. Bộ Rust/PostgreSQL chạy 314 ca thành công trên các target và bỏ qua 11 ca fixture ngoài theo cấu hình sẵn. Sau bản sửa khởi động Post-TLS, cả 13 ca hồi quy liên quan đều đạt. [Kết quả API và trình duyệt](../../release/v1/websentinel-v1-public-auto-serving.json)

Cohort sau cutover đối soát **82/82 HTTPS**, gồm **30/30 SIGNED** và **36/36 DIRECT tiếng Việt UTF-8** được chấm. 16 request tĩnh nằm ngoài mẫu số. Có 0 lỗi 5xx, 0 duplicate, 0 abstain, 0 cảnh báo AI nhầm, 0 action chặn và 0 lỗi journald mức `err` trong cửa sổ cohort. Cohort đi qua HTTPS trên loopback của EC2, nên kết quả không ước lượng tỷ lệ chặn nhầm đối với các IP công khai độc lập. 8/8 dịch vụ active, scorer giữ PID `1010578` với `NRestarts=0` và `Result=success`. SQLite có 0 vector và 0 khóa nhạy cảm trong 419 receipt, outbox rỗng. [Đối soát cohort](../../release/v1/websentinel-v1-public-auto-serving.json)

## Phạm vi tự động chặn công khai

| Nguồn | SID hoặc mã luật | Điểm / ngưỡng |
| --- | --- | --- |
| NGINX | `SQLI` | 90 / 90 |
| NGINX | `COMMAND_INJECTION` | 90 / 90 |
| Suricata | `SID 1000002` | 90 / 90 |
| Suricata | `SID 1000008` | 90 / 90 |

Chỉ giao dịch `SIGNED` có bản ghi NGINX và Student Audit cùng IP, proof/receipt khớp transaction, cảnh báo mới và chưa bị bác bỏ mới được xét. Đích chặn phải là IPv4 TCP/80 hoặc 443 trên ingress đã xác thực. IP quản trị đang xác minh, allowlist, loopback, VPC, link-local và địa chỉ hạ tầng được bảo vệ. Cổng 22 vẫn hoạt động. Khi thiếu phiên quản trị đã xác minh hoặc mất chứng cứ giao dịch, hệ thống không tạo lease. AI chỉ cung cấp tư vấn tối đa `ALERT`.

Kiểm thử cô lập ghi nhận TTL 300 giây từ PostgreSQL và 299 giây còn lại khi worker chuyển lease sang kernel. Đã kiểm tra gỡ chặn qua API, cơ chế hết hạn với khoảng chờ rút ngắn, TCP/443 bị chặn và TCP/22 vẫn thông trong namespace riêng. AWS xác minh cấu hình hiệu lực, đồng bộ DB/kernel và cohort lành tính. Phiên này có 0 probe tấn công công khai. [Kết quả cô lập và AWS](../../release/v1/websentinel-v1-public-auto-serving.json)

## Bằng chứng chất lượng mô hình

| Cấu hình | WAF VAL Recall / Accuracy / FPR | Benign-Unseen DIRECT | P07B SIGNED / DIRECT | R3 Fresh Unicode |
| --- | --- | --- | --- | --- |
| R37 · `bde167d` | 89,94% / 91,85% / 0,74% | Chưa đo cùng panel | 0/295 FP SIGNED. Tham chiếu ASCII lịch sử DIRECT 99/438 FP. | 960/960 abstain khi thử ngoài tuyến serving. |
| R37 · `b78ad3c` | 89,94% / 91,85% / 0,74% từ cùng ONNX, với pipeline xuất ALERT cải tiến | Chưa đo cùng panel | Cùng mô hình, phạm vi AWS SIGNED. | Cùng mô hình, Unicode DIRECT ngoài phạm vi. |
| V3 · ABI 57 chiều | 54,46% / 63,77% / 0% | 0/1.747 FP | 0/295 và 0/779 FP | 960/960 chấm, 0 FP. |
| V4 · ABI 116 chiều | 89,47% / 91,47% / 0,74% | 0/1.747 FP | 0/295 và 0/779 FP | 960/960 chấm, 0 FP. |

CI exact 95% trên WAF Validation của V4 là **87,46–91,26% Recall**, **89,84–92,92% Accuracy** và **0,09–2,64% FPR**. V4 giữ 100 chiều URI100, cộng 16 chiều UTF-8 phân theo path/query. Ba lượt HGB và ba lượt Platt hoàn tất trong ngân sách. Ngưỡng V4 `> 0.9492753148078918` cho 2/349 FP trên WAF CAL_OP và 0/308 trên Benign-Adapt CAL_OP. Native và Python khớp 4.155/4.155 phép chiếu hậu khóa. Hai đường ONNX khớp 5.480/5.480 score và quyết định. Benchmark worker p99 0,0142 ms, peak RSS 37,54 MiB. Panel Unseen DIRECT gồm 1.747 request, thiếu ca Unicode chưa từng thấy trên panel đó. Unicode được đối chiếu với 316 ca P07B và 960 ca R3, đều là bằng chứng lịch sử đã tiếp xúc. Body thuộc phạm vi Suricata Post-TLS. [Chi tiết chất lượng](AI_DETECTION_ROOT_CAUSE_AND_FIX.md) · [Kết quả hậu khóa](../../release/v1/websentinel-v1-final-evidence.json)

Local E2E có **60/60** request benign qua NGINX cô lập và scorer V4, gồm 30 SIGNED, 30 DIRECT và 12 Unicode, 0 FP, 0 abstain và 0 vector. Sáu mẫu dương có sẵn được chấm bằng ONNX V4 hoàn toàn ngoại tuyến. Bốn điểm vượt ngưỡng đi qua journal đến PostgreSQL, API và Chromium, một SIGNED và ba DIRECT. Phần replay dùng score và metadata riêng, còn nội dung corpus ở lại đường chấm trong RAM. Viewer thấy 4/4 Drawer và không phát sinh thao tác Firewall. [Kiểm chứng V4](../../release/v1/websentinel-v1-final-evidence.json)

## Khôi phục và vận hành

Bản sao cuối **`~/.local/share/websentinel/backups/offhost-dr/v1-final/ws-v1-final-v4-supervised-20261205T024513Z.tar.gz.gpg`** chứa hai PostgreSQL dump và artifact của cấu hình V4 phục vụ. SHA-256 ciphertext là `69a63895835ec0e7f2c9b2bf240fb8155a427a9308e64c65e70f99dc681b5d3d`. Đã đối chiếu **114/114 thành phần**, checksum ciphertext và checksum archive giải mã trong tmpfs. Thư mục/file có mode `0700/0600`. Hai DB có khoảng chụp riêng. Full boot phục hồi và ký gửi khóa độc lập vẫn thuộc G13. [Bằng chứng backup](../../release/v1/websentinel-v1-final-evidence.json)

- **Rollback về `745f041` ở chế độ MANUAL** — `sudo python3 -B /var/backups/websentinel-v1-final-autoblock-rollback/a11b4be559eb/rollback.py rollback`. Snapshot đã qua `verify` và timer đã tắt sau nghiệm thu. Lần cutover đầu đã phục hồi bản cũ sau khi điều kiện khởi động Post-TLS từ chối cấu hình AUTO. Bản cuối dùng kiểm tra profile chung cho đường quan sát và Prevention.
- **Gỡ chặn thủ công** — trong **IP bị chặn**, chọn **Bỏ chặn**. CLI với token Admin và IPv4 cần gỡ được cung cấp qua biến môi trường. `printf 'header = "Authorization: Bearer %s"\n' "$WS_ADMIN_TOKEN" | curl --config - --fail --request DELETE "https://websentinal.duckdns.org/api/blocked-ips/${WS_BLOCKED_IP:?}"`
- **Health scorer** — `systemctl show websentinel-r47-scorer -p MainPID -p ActiveState -p Result -p NRestarts -p WatchdogTimestampMonotonic`.
- **WS-09** — checksum và mode `0600` nguyên vẹn. Rà soát thủ công **2026-12-11T12:55:40Z**, tức **19:55:40 giờ Việt Nam**.

## Các điều kiện đang mở

G03/G06 chờ đánh giá độc lập. G07 public chờ bằng chứng thực thi trên nguồn công khai kiểm soát được. G10/G11, G13 và G15 vẫn mở. Chất lượng định lượng của V4 dựa trên WAF MIT Development và Student Web benign. Owner duyệt phát hành `v1.0.0` trong phạm vi hiện có. [Bằng chứng và giới hạn](../../release/v1/websentinel-v1-public-auto-serving.json)
