# 00 · Lộ trình học WebSentinel v1.0.2

**Mốc đối chiếu** — mã chạy `19e0a5a`, tag `v1.0.2` tại `94730a3`. Tài liệu mô tả hệ thống một EC2 ở mốc nghiệm thu phát hành. Số liệu thử nghiệm luôn kèm phạm vi.

**Mục tiêu** — lần theo một request từ HTTPS đến bằng chứng điều tra, giải thích vì sao một cảnh báo có thể không tạo hành động chặn và đọc được giới hạn của từng phép kiểm thử.

```text
Request → Quan sát → Tương quan → Tư vấn & chính sách → UI → Vận hành
   01        02           02           03–04           05      06
                      Demo và phản biện (07)
```

| Bài | Kết quả sau khi đọc |
| --- | --- |
| [01 · Kiến trúc và HTTPS](01-kien-truc-va-https.md) | Vẽ hai nhánh Student API và xác định nguồn dữ liệu của từng tiến trình. |
| [02 · Phát hiện bằng luật và tương quan](02-phat-hien-bang-luat.md) | Đọc registry và ghép đúng bằng chứng biên, sensor và ứng dụng. |
| [03 · AI V4 và ONNX](03-ai-v4-va-onnx.md) | Phân biệt chất lượng mô hình, độ phủ scoring, parity và watchdog. |
| [04 · Collector, Hybrid và Prevention](04-collector-hybrid-prevention.md) | Giải thích điều kiện cấp lease, thực thi và chống tự khóa. |
| [05 · Security Web và SSE](05-security-web-va-sse.md) | Đọc đúng Drawer, định danh bản ghi và trạng thái DB/kernel. |
| [06 · Vận hành, backup và rollback](06-van-hanh-backup-rollback.md) | Đối chiếu bản chạy, kiểm bằng chứng khôi phục và đọc các gate còn mở. |
| [07 · Demo và phản biện](07-demo-va-phan-bien.md) | Trình bày hệ thống bằng lưu lượng lành tính và bằng chứng cô lập. |

Đọc mỗi bài cùng các file nguồn được liên kết. Dùng [handoff](../v1/WEBSENTINEL_V1_FINAL_RELEASE_HANDOFF.md) cho thao tác vận hành và [manifest v1.0.2](../../release/v1/websentinel-v102-serving.json) để xác định số liệu thuộc AWS hay môi trường cô lập.

**Tự kiểm tra** — Khi giao diện báo `ALERT`, cần thêm bằng chứng nào để kết luận IP thực sự bị chặn? Đọc bài 04–05 để đối chiếu.
