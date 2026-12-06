# 06 · Vận hành, backup và rollback trên AWS

[Mục lục](README.md) · [Bài tiếp theo](07-demo-va-phan-bien.md)

**Mục tiêu** — đối chiếu đúng bản chạy, phân biệt các lớp phục hồi và đọc giới hạn của bằng chứng vận hành.

```text
Manifest + checksum → snapshot rollback → timer bảo vệ → cutover
          ↓                                                ↓
  Bản sao mã hóa ngoài host                       HTTPS, unit, API, DB/kernel
          ↓                                                ↓
  Giải mã kiểm trong tmpfs → diễn tập cô lập      Đạt → tắt timer
                                                   Lỗi → rollback có kiểm
```

## Đọc theo thứ tự bằng chứng

1. **Bản chạy** — đối chiếu commit candidate, SHA-256 binary đang thực thi, PID, assets HTTPS, ledger hai DB và checksum model theo manifest. Candidate v1.0.2 là `19e0a5a`. Tag `v1.0.2` ghim merge `94730a3`. Đó là hai định danh của hai khâu phát hành.
2. **Rollback ứng dụng** — snapshot v1.0.2 đã xác minh checksum và cho phép quay về `ba0af9a`. Timer bảo vệ được đặt trước cutover rồi tắt sau nghiệm thu. Dùng lệnh `verify`, lệnh `rollback` và quy trình gỡ chặn trong [handoff vận hành](../v1/WEBSENTINEL_V1_FINAL_RELEASE_HANDOFF.md).
3. **Phục hồi ngoài host** — hồ sơ ghi archive `.tar.gz.gpg` chứa hai PostgreSQL dump và thành phần cấu hình V4. Phép kiểm đối chiếu **114/114** thành phần, checksum ciphertext và archive giải mã trong tmpfs. Hai DB có khoảng chụp riêng. Full boot có đồng bộ toàn bộ dịch vụ và ký gửi khóa độc lập vẫn thuộc G13.
4. **Lưu giữ WS-09** — snapshot SQLite pre-cut giữ mode `0600` và checksum gốc. Mốc **rà soát thủ công 11/12/2026 lúc 19:55:40 giờ Việt Nam** tương ứng `2026-12-11T12:55:40Z`. Mốc này dành cho quyết định lưu giữ và xóa có kiểm chứng. Hồ sơ chưa ghi nhận snapshot đã bị xóa.

| Gate còn mở | Phạm vi bằng chứng cần bổ sung |
| --- | --- |
| G03 | Đánh giá chất lượng luật độc lập theo phiên bản, phạm vi và ca đối chứng. |
| G06 | Đánh giá AI độc lập theo cohort, nhãn và độ phủ. |
| G07 public | Kiểm chứng tác động thực thi trên nguồn công khai kiểm soát được và có khôi phục độc lập. |
| G10–G11 | Số liệu tải, headroom và soak đủ đại diện cho bản phát hành yêu cầu. |
| G13 | Diễn tập khởi động và phục hồi toàn bộ dịch vụ từ bản sao ngoài host, quyền truy cập khóa và cutoff phối hợp. |
| G15 | Đóng các điều kiện phát hành còn mở và chốt hồ sơ nghiệm thu. |

**Đọc mã và hồ sơ** — [Đo vận hành P13A](../../scripts/v1/p13a_operational_check.py) · [Chuẩn bị snapshot P11](../../scripts/v1/p11_recovery_snapshot.py) · [Bằng chứng DR ngoài host](../../release/v1/p13a-offhost-dr-evidence.json) · [Manifest v1.0.2](../../release/v1/websentinel-v102-serving.json) · [Tiêu chí dự án](../../WEBSENTINEL_V1_MASTER_PLAN.md)

**Tự kiểm tra**

1. Tại sao checksum đúng của archive chưa chứng minh được RTO toàn hệ thống?
2. Mốc rà soát WS-09 và trạng thái vector của SQLite live liên hệ thế nào với nhau?
3. Cần ghi thêm những gì để suy rộng kết quả cohort 48 request sang G10/G11?
