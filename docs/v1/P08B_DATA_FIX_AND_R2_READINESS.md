# P08B Data Fix và R2 Readiness

**BLOCKED_EXTERNAL_DATA.** Owner/Data Custodian đã duyệt nguồn WAF publisher TRAIN theo hồ sơ MIT R25. Mapping và địa chỉ dòng đã được đối soát. Archive hiện có không cung cấp đơn vị đọc tách biệt cho bất kỳ dòng nào trong 405.061 dòng Development. CLI dừng trước lệnh đọc cột request. Chưa có artifact cô lập, chưa mở holdout, chưa huấn luyện. [Evidence](../../release/v1/p08b-data-fix-evidence.json) · [Dataset manifest](../../release/v1/p08b-r2-data-manifest.json)

## CP1 · Quyền, tọa độ và giới hạn định dạng

Đối chiếu SHA-256 archive nguồn `3e1f8bc6e3acfccf87218fc9e5272ff2218e808d7686c6ce461335c00a7a3fd6` với hồ sơ R25. R19 và R26 khớp tọa độ, parent, component và nhãn. Tái lập split R37 và đối chiếu số mẫu/lớp/nhóm với manifest P07 cùng checksum ma trận Development `2e5654b7…`. Có 0 giao tọa độ và 0 giao component giữa các role trong metadata. Kết quả này áp dụng cho roster, chưa phải xác minh dữ liệu raw sau xuất. [Hồ sơ quyền R25](../../ai-training/contracts/development-bulk-v1/r25-sources.json) · [CLI tách xuất](../../scripts/v1/p08b_isolate_raw_development.py)

| Role | Âm | Dương | Component |
|---|---:|---:|---:|
| TRAIN | 367.228 | 31.791 | 3.060 |
| VALIDATION | 271 | 1.054 | 354 |
| CAL_FIT | 1.765 | 1.862 | 166 |
| CAL_OP | 349 | 741 | 193 |
| EXPOSED_HOLDOUT, chỉ metadata | 243 | 738 | 319 |

| Row group | Dòng Development | Tọa độ EXPOSED_HOLDOUT | Dòng ngoài bốn role và holdout |
|---|---:|---:|---:|
| 0 | 114.920 | 980 | 932.676 |
| 1 | 290.141 | 1 | 585.743 |

Cột `method`, `url` và `protocol` có dictionary pages nén Snappy trong cả hai row group. Cả ba đều thiếu offset index và column index. PyArrow đọc cột theo row group. Phép lọc `take` sau thao tác đọc sẽ xảy ra sau khi reader đã xử lý cột. Tài liệu Parquet xác định dictionary chứa giá trị của column chunk, nên với archive này việc chọn hàng sau giải mã không đáp ứng ranh giới đã giao. CLI chỉ cho phép mở payload của row group có **toàn bộ** tọa độ thuộc allowlist và chỉ xuất nếu đủ cả bốn role. Hash nguồn là phép kiểm trên byte. Audit đọc footer và metadata lineage, không lấy giá trị request từ data pages hoặc dictionary. [Định dạng Parquet column chunk](https://parquet.apache.org/docs/file-format/data-pages/columnchunks/) · [Apache Arrow ParquetFile](https://arrow.apache.org/docs/python/generated/pyarrow.parquet.ParquetFile.html)

Lượt kiểm thật trả mã thoát **3**, `safe_rows=0`, `unsafe_required_rows=405061`, và không tạo output. Tìm theo manifest và các vị trí archive hiện có chỉ xác nhận được NPZ số P07, chưa thấy raw export tách sẵn. Bốn test trên fixture lành tính kiểm chứng từ chối trước payload read, đường đọc row group hợp lệ, sai checksum và sai tọa độ. Artifact thử nghiệm được tạo trong thư mục tạm mode `0600`. [Test intake](../../scripts/v1/test_p08b_isolate_raw_development.py)

## CP2–CP4 · Phạm vi dừng và dữ liệu đã tiếp xúc

- **CP2.** Chưa thể kiểm URI100 back-projection trên raw, canonical/near duplicate, template hoặc privacy trên artifact sản xuất từ archive. Không có artifact để báo checksum. Các kiểm định metadata được lưu để tái sử dụng sau khi nhận dữ liệu.
- **CP3.** ABI v2, kiểm đếm collision mới và Python↔Rust parity chờ đầu vào đã qua CP2. Mốc URI100 vẫn là **405 mixed-label vectors / 12.366 original minority conflict floor**. 316 ca Unicode abstain là bằng chứng cũ của URI100. Chưa có kết quả Unicode hay parity của ABI v2.
- **CP4.** Exposure ledger ghi WAF VALIDATION đã dùng để chọn model; Notes/SR-BH đã mở sau khóa; 50 workflow P07B đã chạy đối chứng P08B; WAF holdout đã tiếp xúc lịch sử và được bảo vệ trong phiên này. Fresh panel chưa được tạo vì chưa thể kiểm giao với WAF TRAIN trên URI/template như yêu cầu. Giao thức R2 được lưu dưới dạng draft có checksum và trạng thái blocked. Đề xuất ba lượt fit tối đa, kiểm đồng thời các ngưỡng chất lượng đã đăng ký, cùng một ablation trọng số theo method. Không có lượt fit nào được phép bởi draft. [Exposure ledger](../../release/v1/p08b-r2-data-manifest.json) · [Protocol R2](../../release/v1/p08b-r2-experiment-protocol.json)

## Yêu cầu bàn giao duy nhất cho Custodian

Cung cấp một Parquet Development-only từ kho có khả năng tách trước khi giải mã nội dung ngoài phạm vi. Cần **405.061 dòng**, `row_coord_id` kiểu int64 theo thứ tự tăng dần với đúng allowlist bất biến, cùng ba cột string `method`, `url`, `protocol`. Xác nhận SHA-256, quyền dùng MIT R25, quy trình tách vật lý từ cùng publisher revision, và review privacy trong custody. Lưu file ngoài Git với mode `0600`. Có thể chuyển đường dẫn và checksum qua kênh phê duyệt hiện có. Giữ raw data trong custody.

Dùng `--custodian-file` và `--custodian-sha256` của CLI với file đã phê duyệt. CLI xác minh checksum và toàn bộ cột tọa độ trước khi mở ba cột request, sau đó điền role, component và label từ roster đã khóa. Đối chiếu URI100 ở CP2 sẽ kiểm tiếp liên kết giữa nội dung và tọa độ. File intake qua kiểm tọa độ chưa đủ để xác nhận back-projection hoặc cho phép fit.

## CP5 · Runtime và bàn giao

AWS readback chỉ đọc xác nhận `f6bd599`, Security PID `881845`, binary SHA-256 `a9068119bb9b976440de1fd6aa2d1c72f3fe4e50e30dc6c95424878e6aaf5146`. R37 giữ ONNX `91fe8bad…`, ABI URI100, threshold `0.7664756774902344`, toán tử `>` và Advisory tối đa ALERT. `MANUAL`, `AUTO_BLOCK=false`, 0 lease, kernel entry và pending action. P08A được bảo lưu. P09 tiếp tục chặn ứng viên HGB đã bị loại. `HOLDOUT_EVALUATION_RUNS=0`, `NEW_MODEL_TRAINING_RUNS=0`. G03, G06, G07 public, G10–G11, G13 và G15 giữ mở. [Handoff R2](../../release/v1/p08b-r2-handoff.json)
