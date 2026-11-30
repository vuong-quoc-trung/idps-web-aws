# Field Coverage Matrix · Alert Detail

CP1 đối chiếu serving `003425e`, PostgreSQL và HTTPS ngày 30/11/2026. Mẫu cố định gồm #124, #125 và #46 (Student Audit APP-1015). Bằng chứng công bố chỉ gồm trạng thái và tên trường. Truy vấn bằng alert ID và detector link, đối chiếu bản ghi nguồn theo request ID hoặc sensor generation + flow + SID, sau đó mở ba dialog bằng tài khoản đã duyệt.

| Trường / phạm vi | Năng lực nguồn | Source → DB → API → DOM trước sửa | Nguyên nhân, khả năng sửa |
|---|---|---|---|
| #124 tuple, interface · bắt buộc khi EVE cung cấp | EVE packet alert | 1 EVE alert đúng generation/flow/SID. Canonical, DB, API và dialog có tuple và interface | Đã quan sát tại sensor |
| #124 client đã xác minh, proxy, peer HTTP, request và TX · không áp dụng cho cảnh báo này | TCP SYN, không có transaction | Link FLOW_CONTEXT, không request/tx, không request analysis. DOM hiện nhiều null chung | Giữ giới hạn bằng chứng, sửa cách giải thích |
| #125 client tại edge · bắt buộc khi có | NGINX ghi remote_addr | Edge → canonical → alert có client. API trả OBSERVED. Dialog bỏ qua giá trị chứng minh từ request MATCHED | Xem lại binding của proof, tách observed khỏi verified |
| #125 ingress tuple · có điều kiện | NGINX biết socket peer/local và port | Raw edge và canonical thiếu những key này. Config đang chạy chỉ log client_ip từ remote_addr. Parser cũng chưa đọc socket. Không có cấu hình real_ip trong nginx -T ở thời điểm kiểm tra | Bổ sung metadata socket theo lượt ghi mới. Phân loại lịch sử theo bằng chứng đã lưu |
| #125 interface, proxy/NAT trung gian · có điều kiện | Access log không quan sát interface và chuỗi NAT bên ngoài | Không thấy ở cả raw, canonical và DTO | Không suy diễn từ EVE của leg nội bộ hoặc từ peer |
| #125, #46 dữ liệu liên kết · có điều kiện | Edge và Student Audit có các góc quan sát khác nhau | Cả hai request có 1 edge + 1 audit trong DB, MATCHED có generation/flow/tx. Audit có peer. API hiện chỉ chọn canonical cùng source, UI đọc HTTP từ alert.evidence nên bỏ sót canonical khi evidence là aggregate | Chiếu observation theo nguồn và scope, kiểm tra tính duy nhất và mâu thuẫn. Tách trigger khỏi chủ thể của aggregate |
| #46 trường socket tại ứng dụng · có điều kiện | Audit ghi peer, không ghi interface hoặc local tuple | 1 dòng audit được tìm lại, canonical cùng instance có peer; API và DOM có peer. DOM chung một nhãn null ở các trường còn lại | Giữ app peer ở góc nhìn backend. Không gán cho ingress |
| HTTP metadata, AI/Hybrid, execution · theo request hoặc alert | Raw edge có method/path/status/latency/bytes; audit có outcome. AI và Hybrid có kho riêng | #125 và #46 có request_analysis. #124 không có. Bytes đã lưu chưa hiển thị ngoài JSON. Firewall có quan hệ bằng alert ID | Hiển thị metadata đã lọc và phân biệt không áp dụng với thiếu bằng chứng. Giữ execution chỉ theo FK |

## Kết quả AWS sau sửa · `2295a11`

| Mẫu | Trường có bằng chứng | Trường thiếu và cách xử lý |
|---|---|---|
| Suricata #124 · alert TCP | Một dòng EVE khớp sensor generation, flow, SID và timestamp. IP nguồn/đích, hai cổng, TCP, interface khớp DB và Detail. | Client đã xác minh, peer HTTP và proxy ở phạm vi alert là NOT_APPLICABLE. Không có request binding. |
| NGINX #125 · lịch sử | Client tại edge giữ nguyên. Proof và receipt của đúng generation/flow/TX, một edge và một audit nhất quán cho phép VERIFIED tại request. Một canonical HTTP Suricata cung cấp tuple riêng của leg nội bộ. | Socket ingress và interface NGINX là NOT_COLLECTED. Proxy là UNAVAILABLE. API và dialog giữ các giá trị lịch sử null. |
| Student Audit #46 · cảnh báo tổng hợp | Một event ứng dụng, một edge và một giao dịch sensor khớp với request kích hoạt. Method, outcome, peer ứng dụng và nguồn gốc được giữ trong detail. | Verified Client IP của chủ thể tổng hợp là UNVERIFIED. Chứng minh transaction có phạm vi TRIGGER_REQUEST. |
| NGINX #134 · sau triển khai | Source socket ingress, đích và hai cổng qua parser, DB, API và dialog. Client tại edge được kiểm bằng proof. Peer tại ứng dụng và 5-tuple/interface tại sensor nằm ở phần riêng. | Access log không cung cấp interface ingress hoặc NAT trước EC2. Không suy ra proxy từ peer. |

API xuất `investigation.network.fields` với status và reason cho từng vai trò, cùng `linked_request_evidence` theo request và JSON đã lọc. Browser đối chiếu 8 trường của alert trên từng mẫu. Với ba request có binding, EVE → PostgreSQL → API → DOM khớp thêm 6 trường của sensor. Các digest so sánh trong phiên nghiệm thu không chứa trong DTO. [Bằng chứng AWS theo alert ID](p03-final-fix-serving.json)
