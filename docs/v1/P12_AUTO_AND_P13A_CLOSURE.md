# P12-AUTO và P13A · Tiếp nhận dữ liệu, tải sơ bộ và phục hồi ngoài host

## 1. Kiểm chứng kỹ thuật

- **WS-23 CLOSED** theo phạm vi test-only. P11 đã chạy APP-1012 trên PostgreSQL phục hồi cô lập tại `0dc56c8`. Gói runtime trên EC2 giữ nguyên binary và dữ liệu di trú. [P11 regression](../../release/v1/p11-regression-evidence.json)
- **WS-17 AWS_VERIFIED theo phạm vi.** Ba API Security trả 401 khi chưa xác thực. AWS staging hiện chỉ nạp vai trò admin. Kết quả admin P11 có cùng binary và PID. Kiểm thử viewer và Prevention được bảo lưu từ môi trường cô lập. Cookie của phiên Student khởi tạo qua CSRF xác nhận Secure, HttpOnly và SameSite=Lax. Security Web dùng bearer token. [Bằng chứng vận hành](../../release/v1/p13a-operational-evidence.json)
- **WS-18 AWS_VERIFIED theo phạm vi.** Kiểm trạng thái 8 unit, chính sách restart, cgroup, bộ đếm oom và dấu vân tay của systemd fragment/drop-in. **WS-19 OPEN.** Cả logrotate chung và timer WebSentinel đang active. PostgreSQL đang autovacuum, WAL archive tắt. Hạn snapshot vẫn được quản lý thủ công. Lệnh đọc trên EC2 là `sudo python3 scripts/v1/p13a_operational_check.py --precut /var/backups/websentinel-p12-retention/p12-20261204T125540Z/receipts.db`. [Health và storage check](../../scripts/v1/p13a_operational_check.py)
- **WS-20 AWS_VERIFIED theo phạm vi.** Ghi SHA-256 của Cargo.lock, hai npm lockfile, requirements Python, cấu hình NGINX và pin scorer/ruleset. **WS-21 OPEN cho tái lập byte-for-byte.** Build release offline theo recipe base + overlay cho SHA `36dcfee4…`. Lượt build theo cây `bde167d` dùng lại cache và cho cùng SHA. Binary giữ từ lần phát hành khớp SHA live `fc0da81d…`. Rollback cũ qua chế độ `verify`. Cần chốt thêm điều kiện build/link tạo đúng binary trước nghiệm thu cuối. [Bằng chứng vận hành](../../release/v1/p13a-operational-evidence.json)
- **WS-09** giữ `AWS_VERIFIED_LIVE_CLEANUP_BACKUP_EXPIRY_PENDING`. Snapshot P12 còn nguyên checksum và mode `0600`, tới hạn rà soát **11/12/2026 12:55:40 UTC**. [Retention P12](../../release/v1/p12-retention-closure-evidence.json)

## 2. Backup ngoài EC2 và Cross-Host DR

Đã chụp mới hai DB, đối chiếu thành phần P11 và chuyển bản mã hóa **61.254.131 byte** qua phiên Systems Manager hiện hữu vào `~/.local/share/websentinel/backups/offhost-dr/`. Đã đối chiếu SHA-256 bản rõ trước mã hóa với bản giải mã trong tmpfs, SHA-256 ciphertext và **19/19 thành phần**. Thư mục `0700`, ciphertext và khóa riêng `0600`. Không cấp phát tài nguyên AWS. Session Manager trên EC2 hiện hữu không có phí kết nối riêng theo AWS. Hóa đơn egress chưa được xác minh. [Bằng chứng DR](../../release/v1/p13a-offhost-dr-evidence.json) · [AWS Systems Manager pricing](https://aws.amazon.com/systems-manager/pricing/#Session_Manager)

Restore trên host cục bộ với PostgreSQL 18, container `--network none` và dữ liệu giải mã trong RAM. Security khớp ledger 1–22 và 36 bảng public. Student khớp Flyway V1–V2 và 14 bảng public. **RTO phục hồi DB và kiểm artifact là 4,632 giây.** Khi giả lập mất EC2 ngay sau khi xác nhận ciphertext ngoài host, độ cũ snapshot quan sát được là Security **103,608–104,183 giây**, Student **103,437–103,608 giây**. Hai DB có mốc riêng. WS-14 đạt kiểm chứng phục hồi DB và artifact ngoài host. G13 vẫn mở cho khóa ký gửi độc lập, cutoff phối hợp và khởi động toàn bộ dịch vụ trên cấu hình cuối. [Bằng chứng DR](../../release/v1/p13a-offhost-dr-evidence.json)

## 3. Tải đồng thời và soak trên bde167d

| Pha | HTTP 200 | Thời lượng | Request/s | p50 / p95 / p99 |
|---|---:|---:|---:|---:|
| Đồng thời, tối đa 4 GET | 208/208 | 52 s | 4,00 | 196,13 / 501,93 / 666,04 ms |
| Soak, 4 GET mỗi 4 s | 900/900 | 900 s | 1,00 | 181,07 / 448,00 / 814,96 ms |

Pha đồng thời đủ **139/139 API** trong pipeline và **69/69 trang tĩnh** được client xác nhận theo phạm vi P11. Có 70/70 SIGNED khớp correlation và R37 SCORED, 69/69 DIRECT khớp sensor, 0 thiếu hoặc trùng theo cohort. Các bộ đếm Suricata drop, gap và lỗi parser HTTP tăng 0 trong cửa sổ đối chiếu của pha đồng thời. [Bằng chứng tải và soak](../../release/v1/p13a-preliminary-load-soak-evidence.json)

Cả 1.108 request có ID phản hồi duy nhất và HTTP 200. 17 mẫu mỗi phút và 194 mẫu guard ghi 0 restart, OOM, journald mức error hoặc vector SQLite. Peak scorer theo mẫu 5 giây là **39,66 MiB** và **6,483 ms CPU/s**, dưới giới hạn 608/768 MiB và 250 ms/s. Dung lượng trống root giảm 13.893.632 byte trong cửa sổ đo, gồm 416.646 byte metadata HTTP và SQLite tăng 397.312 byte. Phiên AWS hết hạn sau soak. Còn thiếu đối soát pipeline cho 600 API của soak và thống kê Suricata bao trọn cửa sổ. Roster đã khóa được giữ riêng để đọc lại mà không chạy thêm tải. [Bằng chứng tải và soak](../../release/v1/p13a-preliminary-load-soak-evidence.json)

## 4. Dữ liệu và exposure

Chạy **98/98** giao dịch HTTP điều khiển trên loopback theo hợp đồng route Student Web. Phủ 32 SIGNED và 66 DIRECT theo phép phân loại route, GET/POST/PUT/DELETE và 8 URI tiếng Việt mã hóa phần trăm. Dùng dữ liệu tổng hợp không lấy PII sinh viên thật. Java regression riêng đạt **60/60** trên các test API, bộ lọc request và attribution. [Công cụ loopback](../../scripts/v1/p13a_benign_contract.py) · [Bằng chứng dữ liệu](../../release/v1/p12-admission-evidence.json)

Đối chiếu wire, decoded và template theo digest trên **405.061** dòng Development WAF đã pin (TRAIN 399.019), **1.086** P07B, **706** R2 Fresh và **1.321** R3 Fresh. Còn **6** mẫu benign tổng hợp sau sàng lọc, Kish theo template của phần còn lại là **6**, support độc lập được nạp bằng **0**. Roster đầy đủ vẫn thiếu lineage session, thời gian capture và projection ABI so sánh được cho từng nguồn. [Bằng chứng dữ liệu](../../release/v1/p12-admission-evidence.json)

WAF Data v2 có MIT được ghi nhận cho tập Development đã dùng để so digest. CSIC và ECML-PKDD chỉ được rà soát hồ sơ, với quyền sử dụng theo task mới chưa xác minh. SR-BH và Biblio-US17 có nhãn được hỗ trợ bởi detector và phạm vi khác Student Web. Giấy phép mở của bài báo được xét riêng với quyền xử lý artifact. Các gói chưa có positive đủ bằng chứng, nhãn được duyệt độc lập hoặc provenance nâng cấp được. [R25 source record](../../ai-training/contracts/development-bulk-v1/r25-sources.json) · [ECML-PKDD proceedings](https://fileadmin.cs.lth.se/ai/Proceedings/ECML-PKDD%202007/DC/workshop_main.pdf) · [SR-BH provenance](https://portalcientifico.uah.es/documentos/668fc479b9e7c03b01bde810?lang=es) · [Biblio-US17](https://link.springer.com/article/10.1186/s42400-024-00336-3)

## 5. Admission theo từng gói

| Gói | Kết quả thực thi | Kish benign / positive đã nạp | Điều kiện còn thiếu |
|---|---|---:|---|
| Rule Development | BLOCKED_MISSING_INPUT | 0 / 0 | Dữ liệu HTTP đúng quyền, đủ hai lớp và phân xử nhãn |
| AI Native Development | BLOCKED_MISSING_INPUT | 0 / 0 | Hai lớp native, split đúng quota và lineage ABI |
| G03 Holdout | BLOCKED_NOT_SEALED | 0 / 0 | 1.000 benign và 500 positive hiệu dụng, bộ so exposure hợp lệ |
| G06 Holdout | BLOCKED_NOT_SEALED | 0 / 0 | 1.000 benign và 500 positive hiệu dụng, bộ so exposure hợp lệ |

Đã thực thi preflight riêng bốn gói bằng CLI P12. Cả bốn thiếu manifest, projection, ciphertext và exposure reference đầy đủ. Các phép kiểm tra admission chuẩn giữ nguyên. Mẫu qua sàng lọc lưu metadata ngoài Git với mode `0600`. Khóa dữ liệu Dev và Holdout chưa cần tạo khi chưa có gói đạt chuẩn. Số lượt huấn luyện và đánh giá Holdout đều **0**. [CLI](../../scripts/v1/p12_data_admit.py) · [Bằng chứng tiếp nhận](../../release/v1/p12-admission-evidence.json)

## 6. Checklist và bàn giao

Readback EC2 trước tải xác nhận backend `bde167d`, UI `61682b5`, R37 SHA `91fe8bad…`, ngưỡng `> 0.7664756774902344`, registry 59/58, 26 Suricata loaded và ledger hai DB. Readback HTTPS sau soak xác nhận hai site trả 200 và 4/4 asset khớp. Có 8/8 đơn vị active ở lần đọc trước tải và tiếp tục qua các mẫu monitoring. Readback private sau soak bị chặn vì phiên AWS hết hạn. Prevention giữ MANUAL và AUTO_BLOCK=false với 0 lease, kernel entry và job chờ. Mẫu SQLite cuối soak có 0 vector. Hồi quy 31 test Python cùng diễn tập P11 và 60 test Java chạy trong cgroup 2 CPU, 4 GiB và 0 swap. [Readback vận hành](../../release/v1/p13a-operational-evidence.json)

Checklist giữ 23 mục gồm 3 CLOSED, 9 AWS_VERIFIED theo phạm vi, 7 OPEN và 4 BLOCKED. P08A và P08B-R3 tiếp tục theo từng gói đạt đủ quyền và nhãn. G03, G06, G07 public, G10–G11, G13 và G15 còn mở. [Checklist](WEBSENTINEL_V1_MASTER_CLOSURE_CHECKLIST.md) · [Handoff Rule](../../release/v1/p08a-handoff.json) · [Handoff AI](../../release/v1/p08b-r3-handoff.json)
