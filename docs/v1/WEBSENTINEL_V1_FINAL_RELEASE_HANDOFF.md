# WebSentinel V1.0 · Bàn giao vận hành

**AWS đang phục vụ AI V4 Advisory trên cả SIGNED và DIRECT.** Backend `349f2eb` chạy với supervisor `c807206`. Trạng thái bàn giao là `AWS_VERIFIED_SCOPED_V4_SIGNED_DIRECT`. R37 được giữ làm phương án rollback. [Bằng chứng theo checkpoint](../../release/v1/websentinel-v1-final-evidence.json)

## Phiên bản phục vụ ngày 05/12/2026

| Hạng mục | Giá trị đã đọc trên EC2 |
| --- | --- |
| Security Web | PID `1012017`, SHA-256 `01ce387103cf784bfa1463bab03c79f6baa87eb1811bd89a70cb3cf1f7d964bb` |
| AI scorer | `v4-hgb-uri100-utf8`, PID `1010578`, ONNX SHA-256 `2e06675a2faf11094cd7fce370ef19d40b46781fd5394be9b602d93a826ebd17`, ngưỡng `> 0.9492753148078918`, ABI 116 chiều |
| Supervisor | `Type=notify`, `NotifyAccess=main`, `WatchdogSec=3s`. Qua 180 giây và 88 lần cập nhật heartbeat, `NRestarts=0`, `Result=success`, 0 lỗi journald mức `err`, timer cutover inactive. |
| Độ phủ và quyền AI | `SIGNED` và `DIRECT` API được chấm. Advisory tối đa `ALERT`, tách khỏi Rule risk. |
| Frontend và rules | Frontend `61682b5`, 4/4 asset HTTPS khớp. Registry 59 declared / 58 enabled. |
| Cơ sở dữ liệu và Prevention | Security 1–22, Student Flyway V1–V2. `MANUAL`, `AUTO_BLOCK=false`, 0 lease, 0 kernel entry, 0 pending job. |

Supervisor gửi `READY=1` sau khi ONNX chấm thử thành công qua pipe riêng và tiếp tục gửi `WATCHDOG=1` từ process chính. Giữ kiểm tra boot identity, manifest, cgroup, OOM và dung lượng đĩa. `EnvironmentFile` của Security Web từng ưu tiên đường journal R37, dù scorer V4 đã ghi 91 kết quả. Drop-in trỏ vào `EnvironmentFile` riêng của V4 đã khôi phục Collector. Chỉ Security Web đổi PID khi sửa journal. Có 7 kiểm thử Python đạt, kiểm cú pháp systemd đạt trên EC2 và 3/3 request mục tiêu qua NGINX/scorer cục bộ đạt. [Bằng chứng supervisor](../../release/v1/websentinel-v1-final-evidence.json)

Cohort live độc lập sau sửa đối soát **82/82 HTTPS**. PostgreSQL có **30/30 SIGNED** và **36/36 DIRECT tiếng Việt UTF-8** `SCORED`. 16 request tĩnh nằm ngoài mẫu số AI. 64 HTTP 200, 6 HTTP 204 logout và 12 HTTP 401 ẩn danh đúng hợp đồng. Có 0 lỗi 5xx, 0 duplicate, 0 abstain và 0 cảnh báo AI nhầm. Suricata ghi thêm 66 giao dịch HTTP trong cửa sổ bao quanh cohort, giữ 0 drop/gap/parse error. Chromium xác minh 2 trang public HTTPS 200, 4/4 asset và 0 lỗi JavaScript. Luồng Drawer đã đăng nhập được kiểm chứng trong lab. Scorer dùng đỉnh **42,17 MiB** và **16,23 ms CPU/s**, dưới giới hạn 608/768 MiB và 250 ms/s. SQLite có 0 vector/khóa nhạy cảm được dò trên 157 receipt và outbox rỗng. 0 lượt train hoặc mở holdout ở lần phát hành này. [Runtime và cohort](../../release/v1/websentinel-v1-final-evidence.json)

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

- **Rollback về `b78ad3c` + R37** — `sudo python3 -B /var/backups/websentinel-v4-supervisor-rollback/rollback.py rollback`. Dùng `verify` thay cho `rollback` để kiểm tra snapshot hiện có.
- **Health scorer** — `systemctl show websentinel-r47-scorer -p MainPID -p ActiveState -p Result -p NRestarts -p WatchdogTimestampMonotonic`.
- **WS-09** — checksum và mode `0600` nguyên vẹn. Rà soát thủ công **2026-12-11T12:55:40Z**, tức **19:55:40 giờ Việt Nam**.

## Các điều kiện đang mở

G03/G06 chờ đánh giá độc lập. Chất lượng định lượng của V4 dựa trên WAF MIT Development và Student Web benign. G07 public, G10/G11, G13 và G15 tiếp tục mở. R37 và bản sao fallback lịch sử được bảo lưu. [Bằng chứng và giới hạn](../../release/v1/websentinel-v1-final-evidence.json)
