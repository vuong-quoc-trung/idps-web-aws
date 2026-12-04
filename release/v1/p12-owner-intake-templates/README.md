# P12 · Bàn giao cho Data Owner và Custodian

Thư mục riêng mặc định là `~/.local/share/websentinel/research/p12`. Đặt mỗi gói trong `intake/<task>` với thư mục mode `0700`, gồm `manifest.json`, `projection.jsonl` và `corpus.age` mode `0600`. Đặt tham chiếu chống rò rỉ ở `intake/exposure.jsonl` mode `0600`. Giữ khoá giải mã Holdout ở Custodian đến P14. Kho `custody` cần nằm riêng ngoài Git và chỉ truy cập được bởi tài khoản Custodian.

| Gói | Bên cung cấp và phê duyệt | Phạm vi và dữ liệu cần bàn giao | Mẫu số |
|---|---|---|---|
| [Rule Development](rule-dev.manifest.json) | Rule Data Owner và Custodian | Hai lớp từ nguồn phát triển phòng vệ có quyền dùng cho Rule. Projection xác nhận độ phủ URI, header, body và đa method. Khai báo đơn vị chính. Episode và incident báo cáo riêng. | Owner đăng ký trước Kish hai lớp cho đơn vị chính. |
| [AI Native Development](ai-dev.manifest.json) | Student service Data Owner và Custodian | Hai lớp native, SIGNED/DIRECT, GET/POST/PUT/DELETE và tiếng Việt UTF-8. Đặc trưng tại dispatch. Tách TRAIN, VALIDATION, CAL_FIT và CAL_OP. | Owner đăng ký trước Kish hai lớp trong từng split. |
| [G03 Rule Holdout](g03-holdout.manifest.json) | Rule Data Owner và Custodian | Bằng chứng độc lập, đầy đủ HTTP theo quyền được cấp. Custodian giữ khoá riêng đến P14 và ghi lịch sử exposure. | ≥1.000 benign và ≥500 positive hiệu dụng ở đơn vị request. |
| [G06 AI Holdout](g06-holdout.manifest.json) | Student service Data Owner và Custodian | Bằng chứng native được phê duyệt để đánh giá AI độc lập có độ phủ SIGNED/DIRECT, đa method và Unicode. Custodian giữ khoá riêng đến P14. | ≥1.000 benign và ≥500 positive hiệu dụng ở đơn vị request. |

1. Điền manifest riêng theo task. Thay các giá trị `null` trong quota Development bằng ngưỡng Kish đăng ký trước. Gửi SHA-256 của manifest đã duyệt qua kênh tin cậy độc lập với tệp. Các tham chiếu phải trỏ vào hồ sơ xác nhận đúng phạm vi cấp quyền, giấy phép, thời hạn lưu, nguồn/phiên bản, đơn vị đánh giá, phê duyệt privacy, phương pháp fingerprint, lịch sử exposure và người giữ khoá.
2. Custodian dùng hai reviewer độc lập, lưu adjudication theo từng mẫu, tách nhãn nguồn và nhãn nghiên cứu, giữ mẫu chưa phân xử ngoài tập đánh giá. Chỉ dùng dữ liệu nghiên cứu được phép và đã xử lý tại nguồn theo WS-08. Projection chứa hash, enum và thời gian thu thập, theo [schema projection](../../../contracts/p12-intake-projection-v1.schema.json) và [lineage v2](../../../contracts/evaluation-lineage-v2.schema.json). Artifact mã hoá và hồ sơ bàn giao vẫn do Custodian kiểm soát. Kiểm tra nội dung nguồn và quyền giữ khoá là trách nhiệm được xác nhận qua hồ sơ Custodian.
3. Chuẩn bị [roster tham chiếu](../../../contracts/p12-exposure-reference-v1.schema.json) bằng cùng namespace và phương pháp fingerprint đã duyệt. Ghép roster WAF Development 405.061 dòng gồm TRAIN 399.019, P07B 1.086, R2 Fresh 706, R3 Fresh 1.321 và các phơi nhiễm bổ sung được xác định. Dùng ordinal từ 1 cho từng artifact. Ghi hash gốc theo registry trong CLI. Custodian xuất metadata đã được phép từ nguồn hiện hữu. Mỗi ABI AI cần có vector fingerprint đối chứng so sánh được, với số đối chứng được ghi riêng theo panel. Hồ sơ method xác nhận canonical, exact, near-band, template, các nhóm và thời gian đã được tạo nhất quán.
4. Sau khi được cấp SHA-256 đã duyệt, đặt biến môi trường `P12_APPROVAL_SHA256` cho đúng gói và chạy từ repo một lệnh tương ứng dưới đây. CLI ghi bản sao ciphertext, projection và biên nhận ở thư mục riêng mode `0600`. Khi mở đánh giá độc lập ở P14, chỉ Custodian giải mã sau khi khoá candidate và evaluator. Biên nhận ghi các gói khác còn chờ đối chiếu. Gói đến sau phải so với gói đã nạp, bất kể thứ tự.

```bash
python3 scripts/v1/p12_data_admit.py --task rule-dev --intake "$HOME/.local/share/websentinel/research/p12/intake/rule-dev" --references "$HOME/.local/share/websentinel/research/p12/intake/exposure.jsonl" --state "$HOME/.local/share/websentinel/research/p12/custody" --approval-sha256 "$P12_APPROVAL_SHA256"
python3 scripts/v1/p12_data_admit.py --task ai-dev --intake "$HOME/.local/share/websentinel/research/p12/intake/ai-dev" --references "$HOME/.local/share/websentinel/research/p12/intake/exposure.jsonl" --state "$HOME/.local/share/websentinel/research/p12/custody" --approval-sha256 "$P12_APPROVAL_SHA256"
python3 scripts/v1/p12_data_admit.py --task g03-holdout --intake "$HOME/.local/share/websentinel/research/p12/intake/g03-holdout" --references "$HOME/.local/share/websentinel/research/p12/intake/exposure.jsonl" --state "$HOME/.local/share/websentinel/research/p12/custody" --approval-sha256 "$P12_APPROVAL_SHA256"
python3 scripts/v1/p12_data_admit.py --task g06-holdout --intake "$HOME/.local/share/websentinel/research/p12/intake/g06-holdout" --references "$HOME/.local/share/websentinel/research/p12/intake/exposure.jsonl" --state "$HOME/.local/share/websentinel/research/p12/custody" --approval-sha256 "$P12_APPROVAL_SHA256"
```

CLI cần Python 3 và `jsonschema` có sẵn trong môi trường nghiên cứu. Chạy trong một cgroup chung giới hạn 2 CPU, 4 GiB và 0 swap. Các mẫu công khai trong thư mục này chỉ chứa field giữ chỗ.

### Kiểm tra hồ sơ trước khi nạp

Dùng cùng lệnh của gói, thêm `--preflight` và bỏ `--approval-sha256` nếu chỉ kiểm tra sự hiện diện và quyền thư mục/tệp. `INPUT_PRESENT_UNVALIDATED` chỉ xác nhận có đủ tệp để bắt đầu đối chiếu. Preflight không mở nội dung, không admission và không niêm phong Holdout.
