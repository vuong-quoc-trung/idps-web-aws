# P05 · Ma trận bằng chứng điều tra

Mốc đối chiếu `ab6e391` → `32193d3`. Cohort #238–#250 ngày 03/12/2026 gồm 8 cảnh báo Suricata trên 7 giao dịch direct và 5 cảnh báo NGINX. NGINX và Student Audit mỗi nguồn ghi 7 Request ID phù hợp khi đối soát chỉ đọc. AI vắng theo thiết kế trong cohort direct này. Dữ liệu AI signed được nghiệm thu riêng. [Ma trận luật](SURICATA_RULE_INVENTORY.md) · [Contract phạm vi](../../contracts/observation-scope-v1.json)

| Ký hiệu | Ý nghĩa |
|---|---|
| `R` | Trường bắt buộc nếu producer đã nhận diện đúng loại sự kiện |
| `C` | Tùy điều kiện, nguồn và bằng chứng còn lưu |
| `—` | `NOT_APPLICABLE` cho quan sát gốc của nguồn |
| Hiển thị | `COLLECTED_AND_DISPLAYED` |
| Chưa chiếu | `COLLECTED_NOT_PROJECTED` |
| Chưa đối chiếu | `COLLECTED_NOT_CORRELATED` |
| Ngoài phạm vi | `OUTSIDE_OBSERVATION_SCOPE` |
| Đã lọc | `REDACTED_BY_POLICY` |
| Thiếu | `MISSING` |
| Chưa xác minh | `UNVERIFIED` |

| Trường | Suricata | NGINX | Student Audit | AI R37 |
|---|---|---|---|---|
| Alert/Event ID, thời gian, nguồn | R · Hiển thị alert và Event ID trong JSON chuẩn hóa | R · Hiển thị alert/event edge | R · Hiển thị audit event hoặc alert tổng hợp | R · Quan sát theo Request ID, thời gian và model |
| Rule ID, revision | R · SID hiển thị. C · Revision mới từ EVE; lịch sử #250 có revision 1 trong EVE nhưng chưa lưu vào bản chuẩn hóa cũ | C · Mã luật nếu có phát hiện; revision của nhóm nằm trong registry | C · Mã luật nếu có phát hiện; revision của nhóm nằm trong registry | — với bản ghi AI; phiên bản model hiển thị riêng |
| Category, severity, kết quả Detection | R · Category và severity cảnh báo từ dữ liệu detector | C · Category, severity và kết quả rule | C · Alert rule hoặc outcome nghiệp vụ | C · Kết quả tư vấn và ngưỡng |
| IP nguồn/đích mạng và port | C · Tuple quan sát tại sensor, nội bộ sau TLS | C · Tuple của edge khi được thu thập | C · Peer, địa chỉ/port servlet khi nguồn ghi; không dùng peer làm client | — ở model; có thể xem tại bằng chứng liên kết |
| Client IP và căn cứ xác minh | C · Signed theo contract hiện hữu. Direct mới có thể `VERIFIED` trong phạm vi điều tra; lịch sử thiếu dấu xác minh là `UNVERIFIED`. | C · Client edge quan sát; verified khi signed bundle đầy đủ | C · Client app quan sát; verified khi signed bundle đầy đủ | C · Provenance từ NGINX; nhãn verified chỉ theo proof |
| Network và application protocol | C · TCP native, HTTP xác định từ sidecar cùng transaction | C · Proto/phiên bản HTTP nếu có | C · Giao thức servlet, HTTP ứng dụng | — ở model; HTTP method từ nguồn có thẩm quyền |
| Observation point, sensor/source identity | R · Sensor generation. C · Signed hoặc direct sau TLS | R · Edge/source instance | R · Instance Student Audit | R · Model/receipt provenance. Edge/sensor chỉ qua evidence |
| Flow ID, Transaction ID | C · Dùng chuỗi chính xác. TX `0` hợp lệ | — ở edge gốc; chỉ xuất hiện trong signed evidence | — ở audit gốc; chỉ xuất hiện trong signed evidence | C · Khóa sensor khi có correlation |
| HTTP method | C · Direct #250 từ sidecar qua cùng generation/flow/tx. Trước sửa đã thu thập nhưng chưa chiếu | R · HTTP log đã parse | R · Audit HTTP đã parse | C · Metadata từ dữ liệu đầu vào/edge |
| URI hoặc route đã lọc | C · Nhánh signed có nhãn được duyệt; direct `REDACTED_BY_POLICY` | C · Route đã lọc; target và giá trị query không xuất | C · Route đã lọc; đối tượng và định danh nhạy cảm được hạn chế | C · Route đã lọc khi có; không xuất URI100 thô |
| Content-Type | C · Nhóm MIME giới hạn của request/response. Trước sửa có ở sidecar nhưng chưa chuẩn hóa; bản cũ báo lý do thiếu | C · Chưa thu thập trong contract log edge hiện tại | C · Chưa thu thập trong contract Student Audit hiện tại | — |
| Query presence | C · Boolean từ sidecar mới; giá trị tham số đã lọc. Bản chuẩn hóa cũ báo lý do thiếu | C · Có tín hiệu nhóm đã duyệt; không xuất giá trị query | — | C · Chỉ chiếu dữ liệu nghiên cứu được duyệt |
| HTTP response status | C · #250 là 401 qua sidecar; thiếu nếu sensor không thấy response | R · Status edge đối với HTTP đã log | R · Status nghiệp vụ nếu nhánh audit có phát bản ghi | C · Status từ nguồn, tách inference status |
| Request ID | C · Direct xuất Request ID trong bằng chứng liên kết khi edge, sensor và Audit đồng thuận. Lịch sử thiếu dấu xác minh giữ nguyên phạm vi sensor. | R · ID do edge sinh | C · ID từ đường edge nếu có | R · ID của input/receipt |
| Correlation status và reason | C · Exact sensor, flow context, conflict, missing hoặc outside scope. Tách signed cross-source | C · Signed disposition nếu đủ nguồn; direct ngoài phạm vi signed | C · Signed disposition nếu đủ nguồn | C · Giữ lifecycle và correlation tách nhau |
| Linked evidence | C · Sidecar và cảnh báo khác cùng sensor transaction. NGINX/Student theo hợp đồng signed hoặc dấu xác minh direct, hiển thị riêng theo nguồn. | C · Signed proof kèm trường hợp không có bằng chứng | C · Signed proof kèm trường hợp tổng hợp/thiếu bằng chứng | C · Signed proof khi contract đạt |
| AI eligibility, score, receipt | C · Direct ngoài phạm vi. Signed khi runtime có bằng chứng liên kết | C · Trường eligibility tại edge. Score/receipt thuộc scorer | C · Chỉ enrichment có liên kết được phê duyệt | R · Trạng thái inference. C · Score/receipt; threshold giữ độ chính xác |
| Hybrid decision và reason | C · Nguồn phát hiện hiển thị riêng. Direct hiển thị quyết định đã lưu khi liên kết xác minh thành công và bản ghi Hybrid tồn tại. #250 chưa đủ bằng chứng liên kết. | C · Quyết định đã lưu theo Request ID; độc lập với tình trạng R37 | C · Quyết định đã lưu nếu có Request ID hợp lệ | C · Hiển thị quyết định đã lưu và tư vấn tách riêng |
| Prevention action và execution | C · Chỉ bản ghi action đã lưu. Direct không cung cấp IP cho form chặn | C · Lịch sử theo alert/verified request | C · Lịch sử theo alert/verified request | C · Lịch sử đã lưu; AI chỉ tư vấn |
| Hoạt động liên quan | C · Bắt đầu theo Client IP đã xác minh để điều tra khi bằng chứng direct đạt. Địa chỉ loopback ở lại trong tuple mạng của sensor. | C · Theo địa chỉ quan sát/verified, tách với exact transaction | C · Nếu bản ghi có địa chỉ hợp lệ, loại aggregate subject | C · Theo IP có provenance |
| Raw payload, password, cookie, token, Authorization, CSRF/HMAC | Đã lọc. Native EVE không bật payload, sidecar theo allowlist | Đã lọc khỏi projection. Log edge chỉ giữ metadata được duyệt | Đã lọc khỏi API điều tra | Đã lọc khỏi receipt công khai/API |

## Phạm vi sử dụng

Lookup HTTP tại sensor yêu cầu một bản ghi cùng generation, Flow ID, Transaction ID và socket TCP. Hai chiều của socket được chấp nhận để hỗ trợ alert sinh ở phía phản hồi. Cửa sổ ±5 phút giới hạn chi phí truy vấn, còn định danh và socket quyết định liên kết. Nhiều ứng viên hoặc socket mâu thuẫn chuyển sang trạng thái conflict. Dữ liệu cũ giữ nguyên trong DB. Không backfill revision, URL hoặc Content-Type.

Nhánh direct mới yêu cầu một quan sát edge có dấu xác minh khớp một quan sát sensor và một audit event từ instance đã đăng ký, cùng Request ID, phương thức, mã phản hồi và Client IP theo các nguồn có thẩm quyền. DTO `direct_request_evidence` có phạm vi `INVESTIGATION_ONLY`. Request ID riêng ở sensor và digest không xuất qua API khi thiếu căn cứ. Related Activity dùng IP đã xác minh để lọc ngữ cảnh. Signed Correlator và các cột cấp quyền Prevention giữ hợp đồng riêng.

Hai mẫu #250 và #263 có GET, 401 và TX `0`. #250 thiếu nhóm MIME trong chuẩn hóa lịch sử. #263 lưu nhóm `OTHER_OR_ABSENT`. Cả hai trả `DIRECT_WITNESS_NOT_RETAINED`. Cửa sổ cũ vẫn hữu ích để xem metadata sensor và không được gán ngược bằng chứng mới.

[Nguồn projection](../../security-web/src/investigation.rs) · [Truy vấn chi tiết](../../security-web/src/alert_detail.sql) · [Bàn giao AWS](../../release/v1/p05-final-system-serving.json)
