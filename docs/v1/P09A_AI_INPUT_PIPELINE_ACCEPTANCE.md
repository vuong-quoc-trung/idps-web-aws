# P09A · Nghiệm thu pipeline đầu vào AI

| Phạm vi | Trạng thái | Bằng chứng |
|---|---|---|
| `LOCAL_ENGINEERING_ACCEPTED` | `PASS` | Scorer R37 thật qua Unix socket, correlator và collector đọc log vào PostgreSQL 18 cô lập. API chịu RBAC và đối soát đầy đủ cohort. |
| `AWS_READ_ONLY_VERIFIED` | `PASS` | Backend `f6bd599`, PID `905527`, frontend `61682b5`, 4/4 SHA asset HTTPS khớp. Cửa sổ 24 giờ ghi 765 request, 169 SIGNED eligible có 169 score và 596 ngoài phạm vi theo funnel đang chạy. |
| `AWS_PIPELINE_ACCEPTED` | `NOT_DEPLOYED_IN_THIS_PHASE` | Các bản sửa nằm ở nhánh local. Readback AWS dùng schema funnel đang phục vụ và kết quả triển khai trước đó. |

[Hợp đồng pipeline](../../release/v1/p09a-pipeline-contract.json) · [Bằng chứng kiểm thử và AWS](../../release/v1/p09a-pipeline-evidence.json)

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

## Điều kiện triển khai sau này

P09B cần thẩm định bộ lọc free text tại dispatch, chính sách truy cập và dọn store SQLite cũ sau khi có phê duyệt. Retention PostgreSQL input/result là bảy ngày theo mã hiện hành. Cần nghiệm thu TTL và rotation cho cả SQLite/journal trong bài kiểm tra runtime riêng. Sau triển khai được cấp quyền, phải đối soát lại scoring, DIRECT shadow và danh tính artifact đang phục vụ. [Hồ sơ privacy theo môi trường](../../release/v1/p08b-r2-privacy-assessment.json)
