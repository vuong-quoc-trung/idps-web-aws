# 07 · Bài học kỹ thuật, demo và phản biện

[Mục lục](README.md)

**Mục tiêu** — trình bày v1.0.2 theo ba tầng bằng chứng và trả lời các câu hỏi về dữ liệu, phạm vi và quyền thực thi.

```text
HTTPS lành tính (desktop và 4G) → đối chiếu request và trạng thái live
Bản ghi đã lưu (#701, #642)       → giải thích lỗi và trạng thái lịch sử
Replay metadata cô lập           → lease, kernel, SSE, gỡ chặn và expiry
```

## Kịch bản demo

1. **Kiến trúc và truy cập.** Trên máy quản trị, giữ một phiên Security Web và mở Dashboard, Nhật ký cùng IP bị chặn. Trên điện thoại 4G do nhóm kiểm soát, mở Student Web và dùng thao tác đọc bình thường với tài khoản thử nghiệm. Ghi thời điểm thao tác và đối chiếu log hoặc biên nhận tương ứng trong giao diện. Mạng 4G độc lập giúp minh họa khác điểm truy cập và kiểm kết nối lành tính.
2. **Điều tra một ca có sẵn.** Mở Drawer của #701 và #642 nếu các bản ghi còn trong thời gian giữ dữ liệu. Đối chiếu dữ liệu trực tiếp, bằng chứng liên kết, trạng thái chính sách hiện tại và lý do ngoài cửa sổ thực thi. Khi bản ghi đã hết hạn lưu giữ, dùng [manifest kiểm chứng](../../release/v1/websentinel-v102-serving.json).
3. **Minh họa hành động cô lập.** Dùng kết quả replay metadata 3/3 lease trong namespace để trình bày chặn, gỡ, expiry, tác động lên 80/443 và TCP/22. Chỉ rõ phép đo cập nhật UI dưới hai giây thuộc Chromium cô lập. Demo 4G sử dụng request thông thường. Nghiệm thu tự động chặn trên nguồn công khai thuộc G07 với phạm vi và phương án khôi phục riêng.

## Các lỗi đáng nhớ

| Hiện tượng | Bài học kỹ thuật |
| --- | --- |
| Hai cảnh báo DIRECT gặp điều kiện admission sai | JSON bỏ `ai_projection` khi `false`. Bộ chọn cũ yêu cầu khóa có mặt. Hợp đồng đọc phải xử lý cả biểu diễn vắng khóa và `false` tường minh, đồng thời giữ các điều kiện xác minh nguồn. |
| Sidecar #642 đến sau edge khoảng 297 ms | Luồng đến độc lập. Xét lại cảnh báo còn mới khi bằng chứng đầy đủ. Flow, transaction và digest xác định căn cứ ghép. |
| Scorer sinh kết quả mà API không thấy | `EnvironmentFile` của Security Web từng chọn journal R37. Kiểm từ journal tới Collector và API giúp thấy lỗi tích hợp dù scorer đã chạy. |
| Trạng thái dịch vụ chưa chứng minh inference | Supervisor chỉ phát `READY=1` sau inference thử. Watchdog theo dõi heartbeat từ supervisor khi runner còn sống và qua kiểm tra bảo vệ. |
| V3 cải thiện Unicode nhưng recall tụt mạnh | ABI 57 chiều thay đổi tập tín hiệu và ngưỡng vận hành cũng đổi. V4 giữ đủ URI100, bổ sung UTF-8 và đối chiếu parity lẫn quyết định ngưỡng. |

**Đọc mã và hồ sơ** — [Canonical JSON](../../security-web/src/events.rs) · [Chọn bằng chứng](../../security-web/src/public_auto_evidence.sql) · [Xét lại theo cửa sổ](../../security-web/src/public_auto_requests.sql) · [Supervisor](../../security-web/deploy/aws-r47/cloud_profile.py) · [AI và sai lệch journal](../v1/WEBSENTINEL_V1_FINAL_RELEASE_HANDOFF.md)

**Câu hỏi phản biện**

1. AI vượt ngưỡng có tự chặn được không? Hãy chỉ đúng quyền Advisory và nguồn luật đủ điều kiện cấp lease.
2. Vì sao browser thấy IP NGINX trong cảnh báo AI nhưng quyền tác nghiệp vẫn được kiểm riêng?
3. 48/48 request lành tính được chấm nói được gì về việc có thể chặn nhầm khách hàng khác?
4. Có thể dùng so sánh thời gian hoặc IP để suy ra hai dòng log thuộc cùng transaction không? Bằng chứng nào khóa giao dịch?
5. Cần thêm kết quả nào để khép G07 và G13 sau khi demo thành công?
