# 05 · Giao diện Security Web và Realtime SSE

[Mục lục](README.md) · [Bài tiếp theo](06-van-hanh-backup-rollback.md)

**Mục tiêu** — mở đúng chi tiết, phân biệt địa chỉ quan sát với quyền chặn và giải thích cách giao diện nhận cập nhật.

```text
Collector/worker commit PostgreSQL → NOTIFY → PgListener Rust → /api/events
                                                                  ↓
                    #/blocked ← GET /api/blocked-ips ← SSE resync / update
                         ↓
          DB lease, số phần tử kernel, số job chờ và đếm ngược
```

## Các màn hình điều tra

- **Dashboard** tóm tắt số liệu và sức khỏe runtime theo mẫu số được chọn. **`#/alerts`** liệt kê cảnh báo của Suricata, NGINX, Student Audit và AI. `ai_context` chỉ bổ sung IP quan sát tại NGINX khi có bằng chứng phù hợp. Việc hiển thị IP không cấp quyền xử lý.
- **`#/logs`** liệt kê nhật ký, gồm cả biên nhận AI không vượt ngưỡng. Nút “Chi tiết” đệm số ngắn thành năm chữ số và giữ đủ số của ID lớn. Với biên nhận AI, API tính mã hiển thị ổn định trong khoảng `00000–99999`. Hai nhãn có thể trùng. UI vẫn mở bản ghi qua `ref` đầy đủ. Các nút ở hai bảng rộng **136 px** tại viewport Chromium đã kiểm tra.
- **Drawer** có năm tab — Quan sát trực tiếp, Bằng chứng liên kết, Hoạt động liên quan, Hybrid & Prevention, JSON kỹ thuật. Nút **Chặn thủ công** có thể hiện trên header cho Admin khi điều kiện của hành động phù hợp. API kiểm lại phạm vi địa chỉ.
- **`#/blocked`** đối chiếu danh sách DB, kernel và số job chờ. Request chặn/gỡ, lease tự động, kết quả worker và đánh dấu hết hạn phát tín hiệu sau commit. Client đọc lại snapshot khi nhận `prevention.updated` hoặc `resync`. Đếm ngược hiển thị thời hạn. Client đọc lại khi đến hạn và có polling 4 giây khi cần. Trạng thái thực thi lấy từ readback.

## Cách đọc phép đo

Chromium AWS mở đúng Drawer của bốn nguồn từ hai bảng và nhận heartbeat sau **15,25 giây**. Thời gian giao diện phản ánh chặn/gỡ/hết hạn rút ngắn là **0,79–1,81 giây** trong kiểm thử Chromium cô lập.

**Đọc mã** — [Định tuyến và trang IP bị chặn](../../security-web/frontend/src/main.tsx) · [Bảng Cảnh báo và Nhật ký](../../security-web/frontend/src/ActivityCenter.tsx) · [Drawer](../../security-web/frontend/src/InvestigationDrawer.tsx) · [Chi tiết cảnh báo](../../security-web/frontend/src/AlertDetail.tsx) · [API Nhật ký](../../security-web/src/monitoring.rs) · [SSE backend](../../security-web/src/realtime.rs) · [SSE client](../../security-web/frontend/src/alertStream.ts)

**Tự kiểm tra**

1. Hai biên nhận cùng mã năm chữ số. UI phân biệt chúng bằng trường nào?
2. Sau khi SSE reconnect, vì sao client cần snapshot mới?
3. Khi giao diện đếm tới 0, trạng thái nào chứng minh kernel đã gỡ chặn?
