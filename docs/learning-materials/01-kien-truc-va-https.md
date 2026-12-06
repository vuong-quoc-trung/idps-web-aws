# 01 · Kiến trúc tổng thể và luồng HTTPS

[Mục lục](README.md) · [Bài tiếp theo](02-phat-hien-bang-luat.md)

**Mục tiêu** — giải thích điểm kết thúc TLS, lý do tồn tại hai nhánh Student API và vai trò của tám dịch vụ.

```mermaid
flowchart LR
    Browser["Trình duyệt"] --> Edge["NGINX · TLS ingress"]
    Edge -->|SIGNED| Proof["Gateway · proof và receipt"]
    Edge -->|DIRECT| Relay["Relay HTTP nội bộ"]
    Proof --> Student["Student Web · Spring Boot"]
    Relay --> Student
    Proof -. "HTTP sau TLS" .-> Sensor["Suricata"]
    Relay -. "HTTP sau TLS" .-> Sensor
    Edge -. "Mirror API SIGNED/DIRECT" .-> Score["Scorer V4"]
    Student --> StudentDB["PostgreSQL · Student DB"]
    Student -. "Audit JSONL" .-> Security["Security Web · Rust/Axum"]
    Edge -. "Log biên" .-> Security
    Sensor --> Link["Correlator"]
    Link --> Security
    Score --> Security
    Security --> SecDB["PostgreSQL · Security DB"]
    Edge -->|"vhost Security HTTPS"| Security
```

## Nhánh và ranh giới dữ liệu

- **SIGNED** dùng phạm vi route/method của gateway. Chứng cứ ký và biên nhận cho phép tương quan giao dịch sau TLS. Tên nhánh mô tả đường quan sát, tách biệt với trạng thái đăng nhập Student.
- **DIRECT** phục vụ Student API ngoài tuyến ký. Sensor nhận HTTP từ relay nội bộ. Bằng chứng đi kèm được xác minh theo hợp đồng DIRECT của từng chức năng, xem [bài 02](02-phat-hien-bang-luat.md).
- Hai nhánh Student API đều có đường mirror riêng cho V4 ở v1.0.2. Mirror tắt body và phục vụ scoring ngoài đường xử lý chính. Request tĩnh và vhost Security có đường riêng. Marker lịch sử `ai_projection` vẫn biểu thị dispatch của tuyến ký cũ.
- PostgreSQL 18 chứa Security DB với ledger **1–22** và Student DB có Flyway **V1–V2**. Việc ghi sự kiện cho SOC được tách khỏi lưu trữ dữ liệu nghiệp vụ Student. [Migration Security](../../security-web/migrations/) · [Migration Student](../../student-web/backend/src/main/resources/db/migration/)

| Vai trò | Unit |
| --- | --- |
| TLS ingress, định tuyến và log biên | `nginx` |
| Hai cơ sở dữ liệu | `postgresql@18-main` |
| Student Java | `websentinel-r47-student` |
| Security Rust và frontend | `websentinel-r47-security` |
| Suy luận AI | `websentinel-r47-scorer` |
| Thu bằng chứng Suricata sau TLS | `websentinel-r48-sensor` |
| Ghép bằng chứng xuyên nguồn | `websentinel-r48-correlator` |
| Actuator bảo vệ ingress | `websentinel-aws-prevention` |

**Đọc mã và bằng chứng** — [Gateway](../../security-web/deploy/aws-r48/gateway.py) · [Topology Post-TLS](../../security-web/deploy/aws-r48/post_tls.py) · [Mirror V4 cho DIRECT](../../security-web/deploy/aws-r48/ai_v4_gateway.py) · [Java Audit](../../student-web/backend/src/main/java/com/pbl4/studentweb/accesslog/service/SecurityAuditService.java) · [Readback tám unit](../../release/v1/websentinel-v1-final-evidence.json)

**Tự kiểm tra**

1. Một request SIGNED có thể trả 401 vì sao? Chữ ký tuyến và quyền người dùng được kiểm ở hai lớp nào?
2. Khi scorer ngừng hoạt động, thành phần nào vẫn phục vụ request Student và bằng chứng nào sẽ thiếu?
3. Vì sao Sensor Post-TLS quan sát được mẫu HTTP mà IP nguồn quan sát có thể là loopback?
