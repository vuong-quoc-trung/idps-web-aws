# WebSentinel V1 · Tóm tắt luật NGINX và Student Audit

Registry V1 có **13 luật NGINX** và **19 luật Student Audit**. Cùng với 27 SID Suricata, tổng danh mục là **59 định danh**. Mức S1–S3 bên dưới lấy từ danh mục đang công bố qua `/api/rules`. Đây là mức nghiêm trọng của tín hiệu, còn quyền thực thi do policy và cấu hình runtime quyết định. Baseline AWS `32193d3` chạy `MANUAL`, `AUTO_BLOCK=false`. [Registry](../../security-web/config/rule-inventory-v1.json) · [Serving manifest](../../release/v1/p05-final-system-serving.json)

## NGINX · 13 luật

| Mã luật | Mức | Nhóm | Tín hiệu phát hiện |
|---|---|---|---|
| `SQLI` | S1 | Edge | Dấu hiệu chèn truy vấn SQL trong dữ liệu request được edge quan sát. |
| `XSS` | S2 | Edge | Dấu hiệu chèn nội dung script qua dữ liệu request. |
| `PATH_TRAVERSAL` | S2 | Edge | Dấu hiệu duyệt đường dẫn hoặc dò tệp nhạy cảm. |
| `COMMAND_INJECTION` | S1 | Edge | Dấu hiệu chèn lệnh hệ điều hành. |
| `SCANNER_UA` | S3 | Edge | User-Agent có dấu hiệu thuộc công cụ quét tự động. |
| `AUTH_BRUTE_FORCE` | S2 | Edge | Nhiều lần xác thực thất bại lặp lại. |
| `HTTP_REQUEST_BURST` | S2 | Hành vi proxy | Lượng request HTTP tăng dồn theo cửa sổ quan sát. |
| `HTTP_REJECTION_BURST` | S2 | Hành vi proxy | Nhiều phản hồi từ chối trong thời gian ngắn. |
| `LARGE_RESPONSE_BURST` | S2 | Hành vi proxy | Nhiều phản hồi API có kích thước lớn trong cùng cửa sổ. |
| `GATEWAY_ERROR_BURST` | S2 | Hành vi proxy | Nhiều lỗi gateway hoặc upstream lặp lại. |
| `UNEXPECTED_HTTP_METHOD` | S2 | Hành vi proxy | Phương thức HTTP thuộc nhóm bất thường đã khai báo. |
| `SENSITIVE_PATH_PROBE` | S2 | Hành vi proxy | Đường dẫn nhạy cảm. Bản sửa trên nhánh phát triển bổ sung cờ ngoài API và giữ kín đường dẫn. |
| `PATH_ENUMERATION_BURST` | S2 | Hành vi proxy | Nhiều đường dẫn phân biệt trả về 404. Bản sửa trên nhánh phát triển loại nhãn đã che bất kể chữ hoa hay thường. |

NGINX dựa trên metadata tại edge, trạng thái HTTP và số liệu proxy. Cohort AWS #238–#250 ghi nhận 5 cảnh báo NGINX thuộc 4 mã `SQLI`, `XSS`, `PATH_TRAVERSAL` và `COMMAND_INJECTION`. Đây là bằng chứng quan sát của cohort. [Danh mục API](../../security-web/src/main.rs) · [Luật proxy](../../security-web/src/nginx_detection.rs) · [Bằng chứng cohort](../../release/v1/p05-final-system-serving.json)

## Student Audit · 19 luật

| Mã luật | Mức | Tín hiệu phát hiện |
|---|---|---|
| `APP-1001` | S2 | Nhiều lần xác thực thất bại. |
| `APP-1002` | S2 | Vi phạm quyền truy cập API lặp lại. |
| `APP-1003` | S2 | Dò nhiều endpoint nhạy cảm hoặc bị từ chối. |
| `APP-1004` | S2 | Lượng request ứng dụng tăng dồn. |
| `APP-1005` | S2 | Nhiều request thất bại lặp lại trên cùng endpoint. |
| `APP-1006` | S2 | Đăng nhập thành công sau chuỗi lần đăng nhập thất bại. |
| `APP-1007` | S2 | Lỗi máy chủ lặp lại trên cùng endpoint. |
| `APP-1008` | S2 | Truy cập dữ liệu nhạy cảm dồn dập. |
| `APP-1009` | S2 | Thay đổi dữ liệu liên tiếp trong thời gian ngắn. |
| `APP-1010` | S3 | Dò phương thức HTTP trên ứng dụng. |
| `APP-1011` | S2 | Dấu hiệu password spraying qua các lần đăng nhập thất bại trên nhiều tài khoản. |
| `APP-1012` | S2 | Dấu hiệu BOLA/IDOR từ các lần ứng dụng từ chối truy cập đối tượng. |
| `APP-1013` | S1 | Ứng dụng từ chối request ghi chứa trường bị cấm, dấu hiệu mass assignment. |
| `APP-1014` | S1 | Ứng dụng từ chối thao tác thay đổi đặc quyền trái phép. |
| `APP-1015` | S2 | Tái sử dụng phiên không hợp lệ hoặc đã bị thu hồi. |
| `APP-1016` | S2 | Thao tác bị ứng dụng từ chối do vi phạm quy trình nghiệp vụ. |
| `APP-1017` | S2 | Vi phạm giới hạn tần suất do ứng dụng xác nhận, xảy ra lặp lại. |
| `APP-1018` | S2 | Kiểm tra CSRF thất bại lặp lại. |
| `APP-1019` | S2 | Sử dụng mã khôi phục không hợp lệ lặp lại. |

`APP-1001`–`APP-1010` dựa trên sự kiện audit và kết quả nghiệp vụ. `APP-1011`–`APP-1019` dùng lý do bảo mật do ứng dụng phát, kết hợp định danh khi hợp đồng cho phép. Cả 19 luật ở chế độ `ALERT_ONLY`. [Danh mục Student Audit](../../security-web/src/application_detection.rs) · [Tín hiệu bảo mật ứng dụng](../../security-web/src/security_detection.rs)

Đăng ký trong danh mục, điều kiện áp dụng, cảnh báo quan sát được và nghiệm thu độc lập là các trạng thái riêng. G03 vẫn mở. [Ma trận kiểm chứng](../../release/v1/p03-final-rule-matrix.json) · [Tóm tắt luật Suricata](SURICATA_RULE_INVENTORY.md)

## P05 · Đối soát chất lượng trên e2eca6f

Baseline compile giữ 13 NGINX và 19 Student Audit. NGINX journal regression giữ 4/4 event đã lọc với 0 alert trên ba control lành tính và 1 alert đúng oracle trên probe metadata. Student Audit replay giữ 8/8 event lành tính và 0 alert. Candidate `f6bd599` giữ 32 định danh và chỉ sửa việc cập nhật Request ID của episode trong hai detector Student Audit. Revision triển khai của nhóm Audit đổi theo checksum mã nguồn. Candidate đã qua test cục bộ và vẫn chờ cổng triển khai. Các trạng thái per-rule và bằng chứng trước đây giữ ranh giới riêng. [Báo cáo chất lượng](RULE_QUALITY_OPTIMIZATION_REPORT.md) · [Ma trận revision và evidence](../../release/v1/p05-rule-quality-evidence.json)
