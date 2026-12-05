# WebSentinel V1.0 · Bàn giao vận hành

**AWS phục vụ `b78ad3c620307f13c1702e0e44be2207d8dd6323` với R37 SIGNED Advisory.** AI v4 đạt tiêu chí Development và kiểm thử cục bộ. AWS đã thử candidate `349f2eb` và hoàn tác sau khi systemd phát hiện scorer thiếu heartbeat. Trạng thái bàn giao là `ACCEPTED_SCOPED_R37_FALLBACK`. [Bằng chứng theo checkpoint](../../release/v1/websentinel-v1-final-evidence.json)

## Phiên bản phục vụ ngày 05/12/2026

| Hạng mục | Giá trị đã đọc trên EC2 |
| --- | --- |
| Security Web | PID `1008688`, SHA-256 `9d07b762bb45014c1e4cff53419ae7362a06c9a658c442d95869ae1dd5d95578` |
| AI scorer | `r37-hgb-uri100-v1`, PID `1008853`, ONNX SHA-256 `91fe8bad280f7c103adc3601579e350fccd1e3b0de65d43c062aec5b34e60aff`, ngưỡng `> 0.7664756774902344` |
| Độ phủ và quyền AI | `SIGNED` được chấm, `DIRECT` ngoài phạm vi R37. AI Advisory tối đa `ALERT`, tách khỏi Rule risk. |
| Frontend và rules | `61682b5`, 4/4 asset HTTPS khớp. Registry 59 declared / 58 enabled, Suricata Post-TLS có 26 luật enabled. SID 1000001 vẫn disabled. |
| Cơ sở dữ liệu và Prevention | Security 1–22, Student Flyway V1–V2. `MANUAL`, `AUTO_BLOCK=false`, 0 lease, 0 kernel entry, 0 pending job. |

Smoke sau hoàn tác đối soát **120/120** request qua HTTPS, đồng thời tối đa 4 client. 102 HTTP 200, 6 HTTP 204 đúng hợp đồng logout và 12 HTTP 401 đúng hợp đồng truy cập ẩn danh. Không có 5xx, mất bản ghi, trùng edge/receipt hoặc cảnh báo AI trên cohort. 54/54 SIGNED chấm, 36/36 DIRECT Unicode có edge record và 0/36 chấm, 30 request trang tĩnh ngoài mẫu số AI. Chromium xác minh hai trang public HTTP 200, 4/4 asset, 0 lỗi JavaScript và một 401 kiểm tra phiên Student dự kiến. Dashboard đã đăng nhập, Alert API và Drawer dùng binary V4 được kiểm chứng trong lab. Scorer R37 dùng đỉnh **38,39 MiB** và **96,47 ms CPU/s** trong 32 mẫu 0,5 giây, dưới trần 608/768 MiB và 250 ms/s. SQLite có 0 vector và 0 khóa nhạy cảm được dò trên 1.552 receipt, outbox rỗng. Suricata ghi thêm 91 HTTP transaction trong cửa sổ sensor bao quanh cohort, gồm cả traffic nền. Các bộ đếm drop, reassembly gap và lỗi parser giữ ở 0. Đối soát thêm 600/600 API của soak P13A từ roster đã khóa, gồm 300/300 SIGNED chấm và 300/300 DIRECT có bằng chứng sensor. [Evidence runtime](../../release/v1/websentinel-v1-final-evidence.json)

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

Bản sao cuối **`~/.local/share/websentinel/backups/offhost-dr/v1-final/ws-v1-final-fallback-20261205T022530Z.tar.gz.gpg`** chứa hai PostgreSQL dump và artifact của release đang phục vụ. Ciphertext có 76.260.297 byte và SHA-256 `bd0adb8f71c17ea4596ef6a9014b723bc6c4f053b9264bb42a65c5035dc99e99`. Đã giải mã trong tmpfs, đối chiếu **94/94** thành phần và checksum bản rõ. Thư mục/ciphertext có mode `0700/0600`. Hai DB có khoảng chụp riêng. Full boot cấu hình cuối và ký gửi khóa độc lập vẫn thuộc G13. [Thông số backup](../../release/v1/websentinel-v1-final-evidence.json)

- **Rollback về `b78ad3c` trên EC2** — `sudo python3 -B /var/backups/websentinel-v1-final-rollback/rollback.py rollback`. Kiểm tra bản rollback bằng cùng lệnh với tham số `verify`. Lần phục hồi thứ hai cần xóa trạng thái start-limit của riêng scorer và chạy lại unit gốc. Readback cuối xác nhận watchdog R37 3 giây, 0 restart sau phục hồi và timer cutover inactive.
- **Kiểm tra sức khỏe và lưu trữ** — từ checkout có sẵn trên EC2, chạy `sudo python3 scripts/v1/p13a_operational_check.py --precut /var/backups/websentinel-p12-retention/p12-20261204T125540Z/receipts.db`.
- **WS-09** — mode `0600`, checksum giữ nguyên. Rà soát thủ công vào **2026-12-11T12:55:40Z**, tức **19:55:40 giờ Việt Nam**. [Readback](../../release/v1/websentinel-v1-final-evidence.json)

## Các điều kiện đang mở

G03/G06 chờ đánh giá độc lập. Các kết quả V4 chỉ áp dụng cho WAF MIT Development và cohort Student benign đã định danh. G07 public, G10/G11, G13 và G15 vẫn mở. Yêu cầu kỹ thuật trước cutover V4 là tích hợp candidate vào supervisor đang kiểm chứng boot identity, release pin, cgroup, disk headroom và heartbeat. Nghiệm thu bằng unit có cấu hình tương đương EC2, chạy scorer dưới tải lành tính qua nhiều chu kỳ watchdog, kiểm SQLite/journal và phục hồi sau lỗi. [Master Closure Checklist](WEBSENTINEL_V1_MASTER_CLOSURE_CHECKLIST.md)
