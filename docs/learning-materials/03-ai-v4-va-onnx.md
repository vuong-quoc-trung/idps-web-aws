# 03 · AI V4, ABI 116 chiều và vận hành ONNX

[Mục lục](README.md) · [Bài tiếp theo](04-collector-hybrid-prevention.md)

**Mục tiêu** — giải thích ABI, đọc đúng bảng chất lượng và theo dõi scorer từ lúc khởi động tới biên nhận.

```text
NGINX mirror → Receiver riêng → ABI float32 → ONNX HGB → score > ngưỡng?
                                      │                        │
                                      └── vector trong RAM     ├── Receipt
                                                               └── ALERT tư vấn khi đủ điều kiện
```

## Vì sao chuyển từ R37 sang V4

- **R37** phục vụ nhánh SIGNED ở giai đoạn cũ. DIRECT lúc đó nằm ngoài đường mirror của scorer. Bộ chiếu URI100 cũ cũng có thể từ chối Unicode hợp lệ sau giải mã. Đây là hai giới hạn riêng của tuyến và ABI.
- **V3** thử ABI 57 chiều có phân tách Unicode. Bản thử bỏ nhiều tín hiệu của URI100 và dùng ngưỡng đã khóa cao hơn. WAF Validation ghi nhận recall **54,46%**. Dữ liệu này không cô lập được phần tác động riêng của từng thay đổi.
- **V4** giữ 100 chiều URI100 và thêm 16 chiều UTF-8 tách theo path/query. Input là `float32` theo thứ tự trong schema. Release-lock ghim model `v4-hgb-uri100-utf8`, ABI `idps-uri100-utf8-v4` và toán tử **`> 0.9492753148078918`**.
- **Bằng chứng chất lượng** trên WAF Validation có recall **89,47%**, accuracy **91,47%**, FPR **0,74%**. Tập Student benign Unseen DIRECT ghi **0/1.747 FP**. R3 Fresh tiếng Việt ghi **0/960 FP và 960/960 được chấm**, là tập đối chiếu đã tiếp xúc. Các mẫu số này chưa khép G06 về đánh giá độc lập.

## Parity, độ sẵn sàng và riêng tư

- Python và Rust khớp **4.155/4.155** phép chiếu hậu khóa. Hai đường ONNX khớp **5.480/5.480** điểm và quyết định. So sánh cả quyết định sát ngưỡng và vector giúp phát hiện sai thứ tự cột hoặc sai số runtime.
- Scorer chạy dưới supervisor với `Type=notify`, `NotifyAccess=main` và `WatchdogSec=3s`. Supervisor chỉ gửi `READY=1` sau inference thử và gửi `WATCHDOG=1` khi tiến trình runner còn sống và qua kiểm tra bảo vệ. Readback v1.0.2 ghi PID scorer `1010578` và **0** lần restart.
- Mirror tắt body. Receiver giữ vector trong RAM để inference. Receipt/outbox dùng định danh, trạng thái và kết quả tối thiểu. Lần kiểm v1.0.2 tìm thấy **0 vector và 0 khóa nhạy cảm** trong **751** receipt SQLite. Quyền AI dừng ở Advisory. Xem [bài 04](04-collector-hybrid-prevention.md).

**Đọc mã và số liệu** — [Schema](../../ai-training/contracts/https-model-vnext-v4/schema.json) · [Release lock](../../ai-training/contracts/https-model-vnext-v4/release-lock.json) · [Python projector](../../ai-training/contracts/https-model-vnext-v4/projector_v4.py) · [Rust projector](../../ai-training/contracts/https-model-vnext-v3/rust/src/main.rs) · [ONNX runtime V4](../../ai-training/contracts/https-model-r36/v4_runtime.py) · [Supervisor](../../security-web/deploy/aws-r47/cloud_profile.py) · [Báo cáo đối chiếu](../v1/AI_DETECTION_ROOT_CAUSE_AND_FIX.md)

**Tải mô hình** — chạy `./scripts/download-ai-v4-model.sh` từ thư mục gốc repo. Xem [hướng dẫn tải và checksum](../../README.md#tải-mô-hình-ai-v4).

**Tự kiểm tra**

1. Khi phép so là `>`, score bằng ngưỡng được phân loại thế nào?
2. 0 FP trên tập benign và 0 vector trong SQLite trả lời hai câu hỏi khác nhau thế nào?
3. Một unit đã `active` nhưng Collector đọc journal cũ. Cần thêm phép kiểm đầu cuối nào?
