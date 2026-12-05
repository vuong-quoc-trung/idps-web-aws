# P09A · Nghiệm thu pipeline đầu vào AI

| Phạm vi | Trạng thái | Bằng chứng |
|---|---|---|
| `LOCAL_ENGINEERING_ACCEPTED` | `PASS` | Scorer R37 thật qua Unix socket, correlator và collector đọc log vào PostgreSQL 18 cô lập. API chịu RBAC và đối soát đầy đủ cohort. |
| `AWS_READ_ONLY_VERIFIED` | `PASS` | Backend `f6bd599`, PID `905527`, frontend `61682b5`, 4/4 SHA asset HTTPS khớp. Cửa sổ 24 giờ ghi 765 request, 169 SIGNED eligible có 169 score và 596 ngoài phạm vi theo funnel đang chạy. |
| `AWS_PIPELINE_ACCEPTANCE` | `AWS_ACCEPTED_SCOPED` | Đã triển khai bản dựng P09A theo allowlist, đối soát 8/8 request AWS và xác minh SQLite trên EC2. |

[Hợp đồng pipeline](../../release/v1/p09a-pipeline-contract.json) · [Bằng chứng kiểm thử và AWS](../../release/v1/p09a-pipeline-evidence.json) · [Serving manifest](../../release/v1/p09a-acceptance-manifest.json)

## Lỗi kỹ thuật đã sửa cục bộ

- Handler R35 dùng chung từng đưa vector vào SQLite receipt trước khi R36 lọc trường lúc xuất journal. Outbox SQLite sao chép cả receipt, nên đường lọc journal không bảo vệ được hai bảng SQLite. R36/R37 bây giờ loại vector trước khi ghi và giữ digest nội bộ để nhận diện replay. Hành vi fixture nghiên cứu R35 giữ cấu hình riêng.
- Funnel cũ đếm request chưa có kết quả là `MISSING` ngay. Funnel mới tách `PENDING` trong khoảng đệm ingest hai giây từ quan sát đầu tiên. Số request, số event và số receipt có mẫu số riêng. `OUTSIDE_SCOPE_NON_API` chỉ nhận nguồn NGINX khai báo hợp lệ, còn nguồn chưa có bằng chứng giữ `UNKNOWN_SCOPE`. Các bản ghi edge có phạm vi mâu thuẫn được đối soát vào `CONFLICT` và loại khỏi mẫu số SIGNED eligible.
- Bộ chuyển tiếp bỏ mất lý do abstain của scorer. Receipt mới lưu mã lý do allowlist. Bản ghi cũ chưa có mã giữ `LEGACY_REASON_UNAVAILABLE` khi truy vấn, không dùng nội dung tự do để điền.

Các thay đổi không dùng kết quả AI để cấp quyền thực thi. Regressions kiểm quyền viewer, cảnh báo và model digest. Chưa đổi NGINX trên AWS để bổ sung quan sát non-API.

## Cohort cô lập

| Nhóm | Request | Kết quả |
|---|---:|---|
| SIGNED eligible | 301 | 300 SCORED, 1 ABSTAIN với lý do `UNVALIDATED_DECODED_UNICODE`. Coverage 99,67%. |
| DIRECT | 1 | Ngoài phạm vi R37. Fixture tìm kiếm Unicode vẫn qua đường edge. |
| EDGE_NON_API | 1 | Phân loại qua bằng chứng edge được khai báo. |
| UNKNOWN_SCOPE | 1 | Thiếu bằng chứng phân loại, không gán mặc định. |

Đối soát **304/304**, 0 mất không giải thích, 0 kết quả nhân đôi, 0 liên kết sai và 0 action Firewall. Đã khởi động lại scorer và correlator, ép replay một receipt còn trong outbox và đối chiếu đúng 8/8 binding. Một frame thiếu trường bị từ chối ở transport. Các trường hợp bổ sung kiểm riêng `PENDING`, `MISSING`, sai phạm vi và case lỗi/late/tái xử lý lịch sử. Không tìm thấy marker tìm kiếm, password, cookie, token, raw target hoặc vector trong các đầu ra telemetry đã kiểm. [Fixture native](../../scripts/v1/p09a_pipeline_fixture.py) · [Kiểm thử PostgreSQL và API](../../security-web/src/integration_tests.rs)

## Phát hành P09A-FINAL trên AWS

Bản dựng `p09a-7022ee3` dùng cây `f6bd599` và các file P09A được ghim SHA-256 trong manifest. Binary Security Web sửa phân loại funnel và nhận mã lý do. Hai script scorer lọc vector trước khi lưu và ngăn vector lịch sử đi vào outbox khi replay hoặc cập nhật xung đột. Chỉ restart Security Web và scorer lúc 09:08 UTC ngày 04/12/2026. Bản dựng release qua 12 Rust integration, 12 correlator và 5 scorer tests. Bằng chứng native cô lập lặp lại kết quả 304/304 request, 8/8 binding, 0 duplicate và 0 vector bị lưu.

PID Security Web `918194`, SHA-256 `d4bd6275cf478ddaf11ecb7bd869d0367ed68e217947ee5855e3d07aee1a357b`. Scorer PID `918328`. Tám dịch vụ active, hai website HTTPS 200, funnel ẩn danh 401 và 4/4 checksum asset `61682b5` khớp. Chromium kiểm Drawer 5 tab, Unified Evidence, Related Activity #392 ↔ #393, Student Audit và AI Detail mới với 0 lỗi console. Hai dịch vụ vừa đổi đều có 0 lần restart tự động và 0 lỗi trong mẫu journal sau cutover. Registry giữ 59 khai báo / 58 enabled, gồm 26 luật Suricata đang nạp. R37 URI100 giữ nguyên ONNX, ngưỡng `0.7664756774902344`, toán tử `>` và quyền tư vấn tối đa ALERT. Security DB 1–22, Student DB V1–V2 và bản ghi APP lịch sử đã đối chiếu giữ nguyên. Prevention giữ MANUAL, `AUTO_BLOCK=false`, 0 lease, 0 kernel entry, 0 job chờ.

### Cohort và SQLite trên EC2

| Phạm vi | Kết quả |
|---|---|
| Student API, 09:10:15.990–09:10:20.476 UTC | 8/8 đối soát theo request ID. SIGNED 7/7 `MATCHED` và `SCORED` dưới hoặc bằng ngưỡng. DIRECT 1/1 `OUTSIDE_SCOPE_DIRECT`, có bằng chứng edge/sensor/audit và giữ ngoài scoring. 0 mất, 0 duplicate, 0 liên kết sai quan sát được, 0 cảnh báo AI trong cohort. |
| Trang Student ngoài API | HTTPS 200. Gateway hiện hữu chỉ ghi Student API vào mẫu số funnel. Ca `EDGE_NON_API` có trong fixture cục bộ. |
| `PENDING`, `MISSING`, `ABSTAIN` | API trả counter riêng. Cohort live kết thúc với 0 cho ba trạng thái. Fixture cô lập trên cùng EC2 dùng scorer triển khai thật và SQL funnel trên PostgreSQL chỉ đọc, thu được một ca cho mỗi trạng thái và giữ lý do `UNVALIDATED_DECODED_UNICODE`. |
| SQLite và journal live | 7 receipt mới, 7 input và 7 outcome qua journal. 0 vector, 0 khóa raw URI, credential, token hoặc cookie trong trường đã kiểm. Outbox live đã drain khi đọc. Hai trigger đang chạy được replay cô lập trước drain với 3 dòng, 0 vector, 1 conflict và lý do abstain được bảo toàn. |
| 977 receipt cũ | Giữ trong SQLite riêng mode `0600`. Trigger mới lọc vector khỏi outbox khi replay dữ liệu cũ. Lifecycle và retention của SQLite/journal tiếp tục chờ P09B. |

Scorer dùng **26,4 → 38,3 MiB** trong hai mẫu, đỉnh sau restart **38,5 MiB**, không có sự kiện OOM. Cgroup giữ 250 ms/s CPU và MemoryHigh/Max 608/768 MiB. G10–G11 cần đo vận hành riêng.

### Rollback và handoff

Snapshot `f6bd599` được xác minh checksum lúc 09:08:06 UTC trước khi restart. Script rollback tại `/var/backups/websentinel-p09a-final/7022ee3/rollback.py` đã qua chế độ `verify` trước và sau cutover. Timer đã tắt lúc 09:14:22 UTC, phục hồi thật chưa cần thực hiện. SQL baseline nằm trong binary snapshot. Bản rollback ứng dụng tương thích với trigger SQLite đã lọc vector và giữ nguyên lịch sử. G13 vẫn mở.

Bằng chứng cục bộ cũ vẫn có nguyên bytes tại `a5cdc3d:release/v1/p09a-pipeline-evidence.json` cho giao thức và khóa R2 đã đăng ký. Bản P09A-FINAL hiện tại ghi rõ ref và checksum lịch sử trong manifest.

P08A bảo lưu. P09B tiếp tục chờ ứng viên đủ điều kiện và thẩm định quyền riêng tư ở dispatch, retention và DIRECT shadow. R3 cần dữ liệu native mới có nhãn và provenance được duyệt theo SIGNED/DIRECT, method và Unicode, độc lập với các panel lành tính đã mở. Phiên này có 0 lượt training và 0 lượt đánh giá holdout. G03, G06, G07 public, G10–G11, G13 và G15 mở. [Handoff](../../release/v1/p09-handoff.json)
