# P11 · Engineering closure, recovery và retention

P10 đã phát hành AWS ở commit bde167d. P11 đóng WS-01 và WS-15 trong phạm vi có bằng chứng. Retention live vẫn BLOCKED. Lượt này không huấn luyện hay đánh giá holdout.

## CP1 · Checklist và cấu hình cuối

Checklist có 22 hạng mục gốc và WS-23 cho fixture APP-1012 từng phụ thuộc socket của bản phục hồi EC2. WS-23 đã chạy trên PostgreSQL sandbox, không có mã runtime cần triển khai. Master Plan ghi lộ trình P11 → P12 → P08A + P08B-R3 → P09B → P13 → P14. Mỗi bằng chứng gắn commit, hash, ruleset và cấu hình. Thay đổi có ảnh hưởng sau này cần kiểm chứng lại. [Checklist](WEBSENTINEL_V1_MASTER_CLOSURE_CHECKLIST.md) · [Master Plan](../../WEBSENTINEL_V1_MASTER_PLAN.md)

## CP2 · Regression và cgroup chung

| Test trước đây ngoài lượt chạy | Phạm vi đã kiểm |
|---|---|
| offline_engine_batch_to_viewer | 27 định danh trong EVE metadata tổng hợp qua ingest hai lần, đối chiếu severity và Viewer API. Bằng chứng batch native có sẵn từ P05. |
| post_tls_harness_metadata_survives_replay | Sáu HTTP record theo schema producer, 2 SIGNED và 4 DIRECT. Không tạo alert hoặc suy diễn client. Sidecar thật đối chiếu riêng ở CP3. |
| external_njs_suricata_batch | Verifier chạy trên receipt ký cục bộ của catalog fixture, kiểm thiếu bằng chứng, replay và xung đột. |
| r35_observed_https_policy | Receipt tổng hợp theo contract cũ đi qua chính sách, gồm trạng thái suy giảm. R37 hiện hành có regression native riêng. |
| p03_final_actor_group_on_restored_copy | Test chạy trên PostgreSQL 18 khôi phục từ dump cô lập, xác nhận APP-1012 giữ actor group và không có IP client. |

**161 Rust test duy nhất** đạt. Crate Hybrid chạy 160 ca bao gồm các module của binary chính. Ca actor phục hồi chạy riêng. 48 frontend và 35 Python đạt. Các process regression, research, frontend và PostgreSQL cùng nằm dưới một cgroup 2 CPU, 4 GiB, không swap. Peak khoảng 1,66 CPU trên cửa sổ 1 giây, peak RAM và OOM được ghim trong evidence. Batch EVE dương bản địa được kế thừa từ P05 đúng SHA rules gốc. Phạm vi synthetic được ghi riêng. [Regression evidence](../../release/v1/p11-regression-evidence.json)

## CP3 · Phát hành P10

Candidate là binary SHA-256 fc0da81d013cec079eb08fb68887cd717b343b199190a3e84e1690328378a605, commit bde167d223292bc2b127898efcbdb96ac4f9b819. Snapshot p09a-7022ee3 có binary, registry đã ghim, manifest và drop-in, kiểm checksum trước restart. Chỉ Security Web restart. Registry được nhúng cùng binary và có bản metadata checksum bên cạnh artifact. Rollback tại /var/backups/websentinel-p11-p10/bde167d/rollback.py. Timer đã disarm 11:54:10 UTC, rollback thủ công vẫn ở chế độ sẵn sàng.

Cohort 11:52:37.190–11:53:07.122 UTC có 36/36 gửi, phản hồi và đối soát. 32/32 Student API khớp edge, sidecar và Audit. 22/22 SIGNED có score, 10 DIRECT ngoài scoring, 4 trang tĩnh được xác nhận phía client và nằm ngoài API funnel. Có 0 mất không giải thích, 0 duplicate, 0 liên kết sai trong cohort. Read-only SQL trên EC2 xác nhận CONFLICTING_EDGE_SCOPE và UNKNOWN_SCOPE theo dữ liệu thử cô lập. Chromium ghi 0 lỗi console, mở Drawer 5 tab và Related Activity, đối chiếu **59/59 revision**, 58 enabled. Hai website HTTPS 200, 4/4 asset cũ khớp và 0 journald lỗi mức err sau cutover. [Serving manifest và cohort](../../release/v1/p11-acceptance-manifest.json)

## CP4 · Độ phủ và giới hạn HTTP

Observation Coverage là 32/32 trong phạm vi Student API. Accounting Coverage là 36/36 trên roster client. Scoring Coverage là 22/22 trong SIGNED eligible. Mép không thuộc API vẫn có disposition đối soát phía client. Phần synthetic xác nhận metadata EDGE_NON_API được nhận diện khi producer cung cấp. Không có lỗi mất dữ liệu cần bổ sung logging ngoài scope, nên không tạo bản vá runtime CP4.

Kiểm Suricata 8.0.3 bằng dump-config và NGINX bằng cấu hình đã mở rộng. Readback phân biệt explicit override với mặc định theo phiên bản hoặc giá trị kế thừa. Giá trị cụ thể nằm trong tệp operator mode 0600, SHA-256 trong hợp đồng. Chính sách log lọc trường và quarantine oversized riêng. Không suy ra truncation mỗi giao dịch từ trường null. [Hợp đồng dữ liệu](../../release/v1/p11-input-data-contract.json) · [Nguồn Suricata 8.0.3](https://raw.githubusercontent.com/OISF/suricata/suricata-8.0.3/src/app-layer-htp.h) · [Tài liệu NGINX](https://nginx.org/en/docs/http/ngx_http_core_module.html)

## CP5–CP6 · Recovery và SQLite legacy

Backup root-only trên EC2 có 19 thành phần kiểm checksum, bao phủ hai DB, ứng dụng, model, config, manifest và ruleset/registry. Sandbox dùng socket Unix riêng, phục hồi Security 1–22 và Student V1–V2, kiểm artifact. **2,67 giây** là thời gian diễn tập phục hồi DB và kiểm artifact cùng EC2. Hai dump có khoảng cutoff riêng. RPO nhất quán và RTO khôi phục đầy đủ sau mất host chưa xác minh. Systemd và private escrow còn ở dạng reference. Backup cùng root volume. G13 giữ mở tới full DR P13. [Recovery evidence](../../release/v1/p11-recovery-evidence.json)

SQLite còn **977** receipt vector, trong đó **726** đủ tuổi theo metadata và **251** chưa đủ tuổi hoặc chưa thể xác nhận. Có 0 pending outbox ở thời điểm đọc. Bản sao RAM riêng trên EC2 đã cắt thử 726, VACUUM còn 0 free page, so sánh nguyên vẹn 314 dòng giữ lại và restore thành công. Fixture tổng hợp thử rotation và journal partial tail. Chưa chứng minh các khóa replay dự kiến cắt đã nghỉ trên hệ live. Giữ nguyên 977 receipt, chưa tạo bản sao pre-cut hoặc chạy VACUUM live. Không xác nhận đã xóa dữ liệu khỏi các bản sao ngoài phạm vi kiểm kê. 22 receipt mới trong cohort có 0 vector và 0 khóa nhạy cảm ở các trường đã kiểm. [Retention evidence](../../release/v1/p11-retention-evidence.json)

## CP7–CP8 · Handoff

Đã ghi yêu cầu cho Rule Development, AI Native Development, G03 Holdout và G06 Holdout. Mỗi gate độc lập còn thiếu ít nhất 1.000 benign và 500 positive hiệu dụng. Privacy-by-Design, quyền riêng theo task, provenance, adjudication và chống rò rỉ giữ trong handoff. Chưa bắt đầu P12. [Handoff P12](../../release/v1/p12-data-admission-handoff.json)

Readback cuối giữ 8/8 dịch vụ, Security PID 932929 và scorer PID 918328. R37 giữ SHA-256, toán tử >, ngưỡng 0.7664756774902344 và quyền Advisory tối đa ALERT. 59/58 registry, MANUAL, AUTO_BLOCK=false, 0 lease, kernel entry và pending job. G03, G06, G07 public, G10–G11, G13 và G15 vẫn mở. [Manifest cuối P11](../../release/v1/p11-acceptance-manifest.json)
