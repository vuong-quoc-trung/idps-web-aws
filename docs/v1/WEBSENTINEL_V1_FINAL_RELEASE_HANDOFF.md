# WebSentinel V1.0 · Bàn giao vận hành

**AWS đang phục vụ Security Web `745f041` và AI V4 Advisory trên cả SIGNED và DIRECT.** Supervisor vẫn ở `c807206`. Bản vá cảnh báo AI đã nghiệm thu trên AWS. Phát hành Stable đang chờ nghiệm thu chất lượng luật độc lập và đường tự động chặn công khai. [Manifest bản vá](../../release/v1/ai-alert-final-polish-serving.json)

## Phiên bản phục vụ ngày 05/12/2026

| Hạng mục | Giá trị đã đọc trên EC2 |
| --- | --- |
| Security Web | PID `1017634`, SHA-256 `5fdb3bea58baf04c8a67cd9a9be98cd7c7df1342b607ac72308280d273d1170d` |
| AI scorer | `v4-hgb-uri100-utf8`, PID `1010578`, ONNX SHA-256 `2e06675a2faf11094cd7fce370ef19d40b46781fd5394be9b602d93a826ebd17`, ngưỡng `> 0.9492753148078918`, ABI 116 chiều |
| Supervisor | `Type=notify`, `NotifyAccess=main`, `WatchdogSec=3s`. Qua 180 giây và 88 lần cập nhật heartbeat, `NRestarts=0`, `Result=success`, 0 lỗi journald mức `err`, timer cutover inactive. |
| Độ phủ và quyền AI | `SIGNED` và `DIRECT` API được chấm. Advisory tối đa `ALERT`, tách khỏi Rule risk. |
| Frontend và rules | Frontend `745f041`, 5/5 file HTTPS khớp checksum. Registry 59 declared / 58 enabled. |
| Cơ sở dữ liệu và Prevention | Security 1–22, Student Flyway V1–V2. `MANUAL`, `AUTO_BLOCK=false`, 0 lease, 0 kernel entry, 0 pending job. |

Supervisor gửi `READY=1` sau khi ONNX chấm thử thành công qua pipe riêng và tiếp tục gửi `WATCHDOG=1` từ process chính. Giữ kiểm tra boot identity, manifest, cgroup, OOM và dung lượng đĩa. `EnvironmentFile` của Security Web từng ưu tiên đường journal R37, dù scorer V4 đã ghi 91 kết quả. Drop-in trỏ vào `EnvironmentFile` riêng của V4 đã khôi phục Collector. Chỉ Security Web đổi PID khi sửa journal. Có 7 kiểm thử Python đạt, kiểm cú pháp systemd đạt trên EC2 và 3/3 request mục tiêu qua NGINX/scorer cục bộ đạt. [Bằng chứng supervisor](../../release/v1/websentinel-v1-final-evidence.json)

## Bản vá hiển thị và nghiệm thu AWS

Danh sách và Drawer đọc `ai_context` từ đúng Request ID, bản ghi NGINX duy nhất và receipt của đúng model. IP có nhãn quan sát tại NGINX và chỉ dùng để điều tra. Thông tin đã được bổ sung khi đọc cho **9/9 cảnh báo #523–#531**. Cách này giữ nguyên các cột PostgreSQL lịch sử dùng cho quy thuộc và quyền chặn. Khi bằng chứng mâu thuẫn hoặc không còn, API giữ trạng thái thiếu dữ liệu.

Chromium đã đăng nhập trên AWS và kiểm tra #531. Cả ba cột hiển thị, cả năm tab hoạt động và tra cứu cùng IP trả 139 cảnh báo trong cửa sổ đã chọn. Có 0 lỗi console hoặc JavaScript và API ẩn danh trả 401. Cục bộ đạt 17/17 Rust/PostgreSQL, 49/49 frontend và Chromium viewer có 0 thao tác Firewall. [Kết quả API và trình duyệt](../../release/v1/ai-alert-final-polish-serving.json)

Cohort sau cutover đối soát **82/82 HTTPS**. PostgreSQL chấm **30/30 SIGNED** và **36/36 DIRECT tiếng Việt UTF-8**. 16 request tĩnh nằm ngoài mẫu số. Có 0 lỗi 5xx, 0 duplicate, 0 abstain, 0 cảnh báo AI nhầm và 0 lỗi journald mức `err` trong cửa sổ cohort. 8/8 dịch vụ active. Scorer giữ nguyên PID với `NRestarts=0`, watchdog tiếp tục cập nhật, peak RAM **42,54 MiB** và CPU trung bình **7,77 ms/s** trong phép đo. SQLite có 0 vector hoặc khóa nhạy cảm trong 289 receipt và outbox rỗng. [Đối soát cohort](../../release/v1/ai-alert-final-polish-serving.json)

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

- **Rollback bản vá hiển thị về V4 supervised** — `sudo python3 -B /var/backups/websentinel-v1-final-release-rollback/rollback.py rollback`. Snapshot đã qua `verify` và timer được tắt sau nghiệm thu. Đường phục hồi sâu hơn về `b78ad3c` + R37 ở `/var/backups/websentinel-v4-supervisor-rollback/rollback.py`.
- **Gỡ chặn thủ công** — đăng nhập Admin, mở **IP bị chặn**, chọn **Bỏ chặn** ở dòng địa chỉ cần gỡ và xác nhận.
- **Health scorer** — `systemctl show websentinel-r47-scorer -p MainPID -p ActiveState -p Result -p NRestarts -p WatchdogTimestampMonotonic`.
- **WS-09** — checksum và mode `0600` nguyên vẹn. Rà soát thủ công **2026-12-11T12:55:40Z**, tức **19:55:40 giờ Việt Nam**.

## Các điều kiện đang mở

**Prevention giữ `MANUAL`, `AUTO_BLOCK=false`, 0 lease, 0 kernel entry và 0 pending job.** Chưa có luật được nghiệm thu tự động chặn công khai. Bộ thực thi công khai hiện yêu cầu `MANUAL` và `AUTO_BLOCK=false`. Đường tự động hiện có chỉ dành cho peer riêng. Kiểm thử cục bộ xác nhận ranh giới bảo vệ, từ chối target thiếu bằng chứng và đường dọn trạng thái hết hạn. TTL tự động công khai 300 giây chưa được nghiệm thu. Cohort lành tính xác nhận 0 block trong chế độ MANUAL.

G03/G06 chờ đánh giá độc lập. Chất lượng định lượng của V4 dựa trên WAF MIT Development và Student Web benign. G07 public, G10/G11, G13 và G15 tiếp tục mở. Giữ nhánh `main` và mốc Stable `v1.0.0` chờ nghiệm thu. [Bằng chứng và giới hạn](../../release/v1/websentinel-v1-final-evidence.json)
