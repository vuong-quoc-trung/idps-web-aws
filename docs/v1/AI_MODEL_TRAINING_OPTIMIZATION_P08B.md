# P08B · AI model training and optimization

**NO_QUALIFIED_CANDIDATE.** Ứng viên HGB nghiên cứu trên URI100 đạt 0 FP trong 271 mẫu âm WAF Validation, nhưng Recall **84,72%** thấp hơn mục tiêu 85% và Balanced Accuracy **92,36%** thấp hơn **94,60%** của R37 trên đúng cohort đó. Giữ R37 làm đối chứng và bản đang phục vụ. Ứng viên đã khóa phục vụ nghiên cứu ngoại tuyến. [Evidence](../../release/v1/p08b-training-evidence.json) · [Candidate manifest](../../release/v1/p08b-candidate-manifest.json)

## CP1–CP2 · Quyền sử dụng, mapping và feature ABI

Giao thức P07B giữ nguyên SHA-256 `6d9931b4ecbac12a90fbcacaed2e000ec57677ee4f6aa90f730e5a94535ec1f4`. Metadata R19 → R26 → R37 khớp tọa độ, nhãn, parent và component. Tái lập đúng số mẫu từng vai trò. **Cả hai row group của Parquet gốc đều chứa tọa độ holdout đã tiếp xúc**, cùng toàn bộ tọa độ Development. Kho hiện hành thiếu bản xuất raw đã tách phần đó do Custodian cung cấp, nên nhánh ABI mới dừng trước khi đọc giá trị request. Chỉ kiểm schema, checksum và metadata lineage. Holdout không chạy suy luận.

| Split WAF | Âm | Dương | Mục đích |
|---|---:|---:|---|
| TRAIN | 367.228 | 31.791 | Fit có trọng số trên cell vector/nhãn |
| VALIDATION | 271 | 1.054 | Xếp hạng ứng viên và báo cáo Development |
| CAL_FIT | 1.765 | 1.862 | Fit Platt đơn điệu |
| CAL_OP | 349 | 741 | Chọn threshold |
| EXPOSED_HOLDOUT | 243 | 738 | Chỉ đối soát số lượng metadata |

Fallback dùng ma trận P07 Development có SHA-256 `2e5654b773792602d5295f8dc810ada98dca6d6fb7eca5ce13d571ad5c2afff3`. Kiểm đúng bốn split, 0 giao exact vector và 0 giao component giữa các split. Nguồn publisher vẫn dùng trong phạm vi phát triển đã ghi nhận. Leakage xuyên nguồn ở mức raw vẫn chưa đủ căn cứ. ABI URI100 giữ schema/order **100 float32 hữu hạn**, class `[0,1]`. TRAIN tái lập **405** vector mixed-label và **12.366** original ở minority conflict floor. Không có phép đo ABI mới do dữ liệu raw chưa được admission. [Hợp đồng URI100](../../ai-training/contracts/https-shadow-r35/schema.json) · [Giao thức cố định](../../release/v1/p08b-experiment-protocol.json)

## CP3 · Fit, lựa chọn và khóa ứng viên

| Lượt fit | Kết quả tại bước chọn |
|---|---|
| HGB screen, 80 vòng | AP **99,55%**, Balanced Accuracy tại 0,5 **85,31%** |
| MLP screen, 48 hidden units và 36 vòng | AP **98,78%**, Balanced Accuracy tại 0,5 **85,50%**. Chạm trần vòng lặp |
| HGB full fit, 140 vòng | Một full fit sau khi HGB thắng theo AP đã đăng ký |

Tổng cộng **3 fit**, seed `70437`. Ablation URI100 trùng với ABI fallback nên không chạy fit lặp. Chế độ cgroup 2 CPU, 4 GiB và giới hạn 180 phút. Phiên fit dùng khoảng **6,9 giây wall**, **8,0 giây CPU** và peak **148,8 MiB** theo systemd. Model, calibration, ABI, class order và threshold đã được đóng SHA trước khi chạy transfer và đối chứng Student.

Ứng viên dùng **raw positive-class score `> 0.914520800113678`**. Platt chỉ cung cấp probability để đo calibration. CAL_OP ghi **1/349 FP**, hay **0,29%**, và **0,74%** theo trọng số giới hạn nhóm. Recall CAL_OP **90,28%**. Hai tỷ lệ âm đáp ứng chính sách chọn ngưỡng theo điểm ước lượng. Cận trên exact 95% và giới hạn số nhóm vẫn phải được xem riêng. Không có lượt fit hoặc đổi ngưỡng sau khóa.

## CP4 · Chất lượng Development và đối chứng

| WAF VALIDATION | TP/TN/FP/FN | Recall | Precision | FPR | Accuracy | Balanced Accuracy | F1 | Brier / ECE |
|---|---|---:|---:|---:|---:|---:|---:|---|
| R37 | 948/269/2/106 | 89,94% | 99,79% | 0,74% | 91,85% | 94,60% | 94,61% | 0,02391 / 0,02250 |
| HGB nghiên cứu | 893/271/0/161 | 84,72% | 100% | 0% | 87,85% | 92,36% | 91,73% | 0,03463 / 0,03462 |

Cả hai có 1.325/1.325 vector được chấm, 0 abstain ở panel số. Exact 95% CI ứng viên cho Recall **82,41–86,84%**, FPR **0–1,35%**. Cluster-bootstrap 95% CI cho Recall **74,02–92,34%** và Balanced Accuracy **87,01–96,17%**. Khoảng bootstrap FPR 0–0% suy biến vì không có FP quan sát. Các số này có phạm vi publisher Development và Validation từng tham gia chọn họ mô hình.

Platt giảm Brier từ **0,15806** xuống **0,00637** và ECE từ **0,34911** xuống **0,02810** trên chính CAL_FIT. Đây là panel fit calibration. Cặp chỉ số Validation ở trên cho thấy calibration của ứng viên vẫn kém R37 trên panel so sánh. Exact 95% CI cho FPR tại CAL_OP là **0,007–1,586%** dù điểm ước lượng đạt phép chọn ngưỡng.

### 50 nhóm đối chứng lành tính

Giữ nguyên embargo 11 nhóm. Dùng cùng 934 fixture và kiểm sau khóa được 0 exact URI100 vector giao với Development hoặc transfer trên 618 ca có vector. Nhãn và trạng thái request trong các fixture không tham gia fit, chọn họ mô hình hay threshold.

| Phạm vi | Số request | SCORED mỗi model | Unicode ABSTAIN mỗi model | FP R37 | FP ứng viên |
|---|---:|---:|---:|---:|---:|
| SIGNED · scope hiện hành | 168 | 168 | 0 | 0 | 0 |
| DIRECT · nghiên cứu ngoại tuyến | 754 | 438 | 316 | 99 | 243 |
| EDGE_NON_API · nghiên cứu ngoại tuyến | 12 | 12 | 0 | 1 | 1 |

Direct coverage bằng **58,09%** trên fixture. FPR trong số ca direct đã chấm là **22,60%** cho R37 và **55,48%** cho ứng viên, với group-bootstrap 95% CI tương ứng **6,04–42,60%** và **33,33–77,45%**. Các abstain mang riêng lý do `UNVALIDATED_DECODED_UNICODE`. Direct và edge ngoài phạm vi scoring đang phục vụ. Signed 0/168 có exact 95% CI với cận trên **2,17%**, chưa đủ để chứng minh FPR ≤1%.

### Transfer diagnostics

Cả hai dùng đúng panel số URI100 và nhãn gốc. Chấm một lần sau khi đã khóa mô hình và threshold. Notes và SR-BH không tham gia fit hoặc chọn ngưỡng. Evidence giữ đủ bốn stratum FIT/TUNING với nghĩa vai trò chuyển nguồn, gồm confusion, CI và calibration. Bảng tóm tắt dùng stratum TUNING đã có từ hồ sơ transfer.

| Tập transfer | R37 Recall / FPR | HGB nghiên cứu Recall / FPR |
|---|---|---|
| Notes TUNING, 274 mẫu | 55,36% / 17,89% | 51,79% / 11,93% |
| SR-BH TUNING, 4.766 mẫu | 70,93% / 2,07% | 60,37% / 1,78% |

## CP5 · Parity, ONNX và tài nguyên

- **URI100** có **618/618 vector** trùng chính xác giữa Python projector và Rust trên các ca benign đã chấm. 316 ca Unicode cùng abstain ở hai model. 5/5 envelope thiếu, null hoặc sai schema/mode được Rust từ chối với `INVALID_ENVELOPE`, không sinh score. Chưa có bằng chứng hỗ trợ Unicode cho ABI mới.
- **ONNX** ghi class order `[0,1]`, đầu vào float32 × 100. Score ONNX Python và Rust sai số tối đa 0 trên 618 ca. Checkpoint và ONNX lệch tối đa **1,95 × 10⁻⁷** trên 22.495 vector số Development, 0 lệch quyết định. Test dưới/bằng/trên threshold trả `false/false/true`. Model nghiên cứu SHA-256 `70dac6fa2209c6cad77de06626b92adfc4069791b350015a24bde9d1763616f2`, lưu riêng mode 0600 ngoài Git.
- **Resource smoke** dùng 2.016 lượt score một dòng warm mỗi model, luân phiên trên cùng 168 vector signed. Cgroup 250 ms/s CPU, MemoryHigh 608 MiB và MemoryMax 768 MiB. Cả hai model 121.554 byte. R37 đo p50/p95/p99 **0,01313 / 0,01464 / 0,01665 ms**, CPU **24,33 ms**. Ứng viên đo **0,01317 / 0,01411 / 0,01595 ms**, CPU **23,85 ms**. p95 ratio **0,963×**. Phép đo sơ bộ ghi **1,015×** và được lưu trong evidence. Peak cgroup **114,87 MiB** khi giữ cả hai session. Phép đo đánh giá riêng lượt ONNX warm, không bao gồm xử lý request, IPC, tải đồng thời hay latency production.

## CP6 · Quyết định và bàn giao

Candidate bị loại vì không đạt Recall và Balanced Accuracy trên Validation, FP direct tăng trong đối chứng và Unicode vẫn abstain ở ABI giữ nguyên. Giới hạn tài nguyên và parity không bù được kết quả chất lượng. **P09 tích hợp ứng viên đang bị chặn.** P08A giữ trong lộ trình và còn thiếu panel Rule độc lập. Bước tiếp theo cần Custodian cung cấp bản raw development tách vai trò có checksum, review quyền và đối soát lineage. Cần protocol mới được duyệt trước bất kỳ lượt fit tiếp theo vì đối chứng P08B đã được mở.

Readback AWS chỉ đọc lúc **04:59:35 UTC ngày 04/12/2026** xác nhận serving `f6bd599`, PID `881845`, binary SHA-256 `a9068119bb9b976440de1fd6aa2d1c72f3fe4e50e30dc6c95424878e6aaf5146`, R37 ONNX, ABI và phép so sánh `> 0.7664756774902344`. `MANUAL`, `AUTO_BLOCK=false`, 0 lease/kernel/pending action. Không deploy hay sửa AWS. `HOLDOUT_EVALUATION_RUNS=0`. G03, G06, G07 public, G10–G11, G13 và G15 mở. [Handoff P09](../../release/v1/p09-handoff.json)
