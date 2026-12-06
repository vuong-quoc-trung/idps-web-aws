# WebSentinel v1.0.2

WebSentinel giám sát HTTPS của Student Web và tập trung bằng chứng điều tra ở Security Web. NGINX, Suricata Post-TLS và Student Audit cung cấp tín hiệu phát hiện. Mô hình AI V4 chấm điểm trên hai nhánh Student API và chỉ có quyền tư vấn. Prevention dùng chính sách riêng với phạm vi thực thi giới hạn.

- [Học liệu tiếng Việt](docs/learning-materials/README.md) — bảy bài từ kiến trúc request đến demo và phản biện.
- [Bàn giao vận hành v1.0.2](docs/v1/WEBSENTINEL_V1_FINAL_RELEASE_HANDOFF.md) — cấu hình đã nghiệm thu, rollback, gỡ chặn và lưu giữ WS-09.
- [Manifest và bằng chứng v1.0.2](release/v1/websentinel-v102-serving.json) — mã nguồn, checksum, phạm vi kiểm thử và các gate còn mở.
- [Chỉ mục lịch sử nghiên cứu](docs/PROJECT_INDEX.md) — các mốc AI-IDPS và AWS staging đời trước.

## Tải mô hình AI V4

ONNX được lưu trong GitHub Release Assets để giữ lịch sử Git gọn và có một bản tải cố định kèm checksum.

```bash
./scripts/download-ai-v4-model.sh
```

Script xác minh SHA-256 của ONNX và manifest trước khi lưu vào
`~/.local/share/websentinel/models/v4-hgb-uri100-utf8/` theo mặc định. Có thể
truyền thư mục đích làm tham số. Script ưu tiên `gh` và dùng `curl` khi tải công khai.

- [Tải ONNX](https://github.com/vuong-quoc-trung/idps-web-aws/releases/download/v1.0.2/websentinel-ai-v4-hgb-uri100-utf8.onnx)
- [Manifest](https://github.com/vuong-quoc-trung/idps-web-aws/releases/download/v1.0.2/websentinel-ai-v4-hgb-uri100-utf8.manifest.json) và [checksum](https://github.com/vuong-quoc-trung/idps-web-aws/releases/download/v1.0.2/websentinel-ai-v4-hgb-uri100-utf8.sha256)
