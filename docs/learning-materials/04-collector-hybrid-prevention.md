# 04 · Collector, Hybrid và Prevention

[Mục lục](README.md) · [Bài tiếp theo](05-security-web-va-sse.md)

**Mục tiêu** — lần theo một cảnh báo tới lease và xác định nơi kiểm tra quyền, thời hạn và thực thi.

```mermaid
flowchart LR
    Edge["Edge / sensor / audit"] --> C["Collector · chuẩn hóa và chống ghi trùng"]
    C --> DB["Sự kiện + cảnh báo + liên kết"]
    DB --> H["Hybrid · đánh giá bằng chứng"]
    AI["AI V4 · Advisory"] --> H
    DB --> A["Public Auto Block · nguồn luật, độ mới, địa chỉ"]
    S["Bảo vệ quản trị"] --> A
    A --> P["firewall_actions · PENDING"]
    P --> W["Worker · xét lại quyền"]
    W --> K["Actuator · nftables"]
    K --> R["Readback kernel + blocked_ips"]
```

## Admission và thực thi

1. **Collector** theo dõi vị trí đọc của log, chuẩn hóa sự kiện và dùng event key để chống ghi trùng. Bảng `detector_alert_links` giữ căn cứ liên kết. Hybrid đọc bằng chứng để đánh giá. Điểm hoặc alert của AI không cấp quyền chặn và không thay thế Rule risk trong public admission.
2. **Phạm vi phiên bản** là `AUTO_BLOCK=true`, mode `AUTO`, ngưỡng **90/90** và TTL **300 giây**. Bốn luật gồm NGINX `SQLI`, `COMMAND_INJECTION` và Suricata `SID 1000002`, `SID 1000008`. Cảnh báo phải là S1, còn mới, sau mốc bật profile và ở trạng thái triage phù hợp.
3. **Bằng chứng** — NGINX SIGNED/DIRECT cần edge duy nhất, sự kiện biên và cảnh báo gắn đúng request, client IP khớp peer. Suricata SIGNED cần tương quan khớp, proof/receipt và Audit đồng thuận. Suricata DIRECT cần sidecar khóa đúng giao dịch và witness tương ứng. Worker quét lại yêu cầu còn trong cửa sổ để xử lý log đến lệch thứ tự.
4. **Chống tự khóa** — từ chối địa chỉ quản trị trong phiên đang hoạt động, khi chưa xác minh được nguồn phiên Admin, và các đích bảo vệ như loopback, VPC, link-local, TEST-NET và địa chỉ dịch vụ được bảo vệ. Quyền được kiểm lại trước khi worker thực thi.
5. **Thực thi** — worker yêu cầu actuator qua Unix socket và đọc lại kernel. TTL nằm trong lease. Luật ingress chỉ áp dụng với TCP/80 và TCP/443 trong phạm vi cấu hình. TCP/22 nằm ngoài rule DROP này. Admin có thể chặn và gỡ thủ công ở cả `AUTO` và `MANUAL` theo kiểm tra riêng của API.

Trạng thái `PENDING` xác nhận công việc đã được xếp hàng. Hãy đọc kết quả worker và DB/kernel khi cần chứng minh tác động. Bằng chứng **3/3 lease tự động**, expiry và TCP/22 còn thông đến từ môi trường cô lập. [Manifest nghiệm thu](../../release/v1/websentinel-v102-serving.json)

**Đọc mã** — [Collector](../../security-web/src/ingest.rs) · [Hybrid](../../security-web/src/hybrid.rs) · [Chính sách Auto Block](../../security-web/src/public_auto.rs) · [Quét lại bằng chứng](../../security-web/src/public_auto_requests.sql) · [Worker](../../security-web/src/firewall.rs) · [Kiểm tra phạm vi ingress](../../security-web/src/aws_firewall.rs) · [Actuator](../../security-web/deploy/aws-r48/scoped_actuator.py)

**Tự kiểm tra**

1. Điều kiện nào ngăn một cảnh báo lịch sử tạo lease sau khi khởi động bản mới?
2. Khi `firewall_actions` báo `PENDING` mà kernel trống, có thể kết luận gì?
3. Vì sao dùng cùng IPv4 cho Admin và demo chặn có thể cho kết quả khác kỳ vọng?
