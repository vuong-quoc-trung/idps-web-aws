# 02 · Phát hiện bằng luật và tương quan bằng chứng

[Mục lục](README.md) · [Bài tiếp theo](03-ai-v4-va-onnx.md)

**Mục tiêu** — phân biệt nguồn phát hiện, cách ghép bằng chứng của SIGNED và DIRECT, và ý nghĩa của bản ghi đến trễ.

```text
NGINX edge → Request ID, địa chỉ peer, dấu hiệu từ map
                         │
Suricata → EVE + sidecar ├→ Collector → normalized_events
                         │                 ↕
Student Audit → JSONL ──┘   security_alerts / detector_alert_links
                                           ↓
                                 API điều tra và policy
```

## Registry ở mốc v1.0.2

| Nguồn | Khai báo | Bật | Lớp quan sát |
| --- | ---: | ---: | --- |
| Suricata | 27 | 26 | HTTP Student API sau TLS. SID 1000001 tắt trong profile này. |
| NGINX | 13 | 13 | Tín hiệu tại ingress và mẫu hành vi theo cửa sổ ở proxy. |
| Student Audit | 19 | 19 | Kết quả nghiệp vụ, xác thực, truy cập và hành vi ở ứng dụng. |
| Tổng | 59 | 58 | AI V4 có biên nhận và nguồn cảnh báo riêng. |

Trạng thái declared, enabled, loaded và validated là những phép kiểm khác nhau. Báo cáo G03 cần bộ dữ liệu độc lập đúng phạm vi. [Registry](../../security-web/config/rule-inventory-v1.json) · [Kiểm kê Suricata](../v1/SURICATA_RULE_INVENTORY.md) · [Kiểm kê NGINX và Student Audit](../v1/NGINX_AND_STUDENT_AUDIT_RULE_INVENTORY.md)

## Kiểm tra luật trên nhánh phát triển sau v1.0.2

Bản đang chạy chỉ chuyển nhật ký API của Student Web cho bộ thu. Vì thế, một lần truy cập đường dẫn nhạy cảm ngoài API có thể kết thúc ở giao diện web mà không sinh cảnh báo. Bản sửa cục bộ cho `SENSITIVE_PATH_PROBE` ghi cờ nhận biết và mã yêu cầu trên tuyến `edge_non_api`. Nhật ký dùng nhãn cố định thay cho đường dẫn. Sự kiện này nằm ngoài phạm vi AI, ghép giao dịch có chữ ký và tự động chặn.

Khi đếm số đường dẫn khác nhau trả về 404, `PATH_ENUMERATION_BURST` bỏ qua nhãn đã che, kể cả khi cách viết hoa khác nhau. Chẳng hạn, 19 tuyến phân biệt và một nhãn đã che vẫn chỉ cho 19 tuyến.

[Biên bản kiểm tra cục bộ và danh sách 59 luật](../../release/v1/websentinel-v103-audit.json) tách kết quả của cảm biến, bộ thu và firewall. Một luật có thể chạy đúng trên bản ghi thử, trong khi cấu hình định tuyến không chuyển loại yêu cầu đó vào nhánh có chữ ký.

## Ghép đúng một giao dịch

- **SIGNED** dùng Request ID với proof/receipt, thế hệ sensor, `flow_id` và `tx_id`. Một flow có thể mang nhiều giao dịch HTTP. Correlator ghi tình trạng ghép vào `request_correlations`; đường chính sách đọc thêm proof/receipt từ `suricata_lua_shadow`.
- **DIRECT** đối chiếu request biên duy nhất với sidecar của cùng thế hệ, flow và transaction, witness digest, method và mã trạng thái. Sidecar quan sát tuyến nội bộ được cấu hình. Bằng chứng điều tra xuyên ba nguồn cần thêm Student Audit duy nhất cùng địa chỉ. Admission Suricata DIRECT có thể chấp nhận thiếu Audit, song từ chối xung đột và bản ghi Audit không nhất quán khi có mặt.
- **Luật NGINX gốc** gắn với request biên bằng khóa cảnh báo, nguồn, thời điểm và địa chỉ peer trùng địa chỉ client ghi nhận. Xem [bài 04](04-collector-hybrid-prevention.md) về điều kiện bổ sung khi xin quyền chặn.
- **Thứ tự ghi** phụ thuộc nguồn. Trong #642, sidecar đến sau edge **296,574 ms**. Worker xét lại theo cửa sổ của cảnh báo khi bằng chứng xuất hiện. Thời gian gần nhau chỉ mô tả thứ tự. Nó không đủ để ghép hai bản ghi.

**Đọc mã** — [Lua tạo sidecar](../../security-web/deploy/aws-r48/post-tls-evidence.lua) · [Witness DIRECT](../../security-web/deploy/aws-r48/direct_witness.py) · [Correlator](../../security-web/deploy/aws-r48/correlate.py) · [Collector](../../security-web/src/ingest.rs) · [Điều tra DIRECT](../../security-web/src/direct_attribution.rs) · [Quy tắc ghép cho Auto Block](../../security-web/src/public_auto_evidence.sql)

**Tự kiểm tra**

1. Một `flow_id` có hai `tx_id`. Điều gì ngăn việc lấy địa chỉ của giao dịch bên cạnh?
2. Vì sao một nguồn đủ cho điều tra chưa chắc đủ cho chính sách? Chiều ngược lại xuất hiện ở luật NGINX nào?
3. Cần chứng minh điều gì ngoài số lượng luật đã nạp để đánh giá chất lượng phòng vệ?
