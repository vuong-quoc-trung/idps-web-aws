# WebSentinel v1.0 · P02/14 · Phase 1A

**Kết quả:** candidate cục bộ xử lý đủ **171/171 request fixture**, với **0 request chưa giải thích** và **0 hành động firewall**. Trong cohort AWS cũ vẫn có 60 request thiếu output. Chưa có reason ledger tại thời điểm đó để kết luận nguyên nhân theo từng request.

## 1. Baseline và candidate

| Đối tượng | Phiên bản và căn cứ |
|---|---|
| Nhánh tích hợp | `origin/feature/ai-idps-https-ml-integration` tại `6e1c1e09dbf0ab852716a1f96204629136273ecc`. Remote mặc định trỏ `main` tại `c19becd119283d1fd01d46b8263465c1fd854d4d`. Đã đối chiếu ref trước khi sửa. |
| Worktree | Workspace bàn giao tại `e80b641`, chậm 101 commit. Tạo worktree riêng `/home/trung/projects/websentinel-v1` cho nhánh local `codex/websentinel-v1`. Các thay đổi của người dùng tại những worktree trước đó được bảo toàn. |
| Candidate đã kiểm thử | **`f8fdd9b7fd163461a0c1046a6c9992e3b382710a`**. Commit tiếp theo chỉ ghi biên bản và manifest candidate. |
| Guest AWS, đọc ngày 28/11/2026 lúc 12:34 ICT | SHA-256 của executable Rust đang chạy `95b584d9…`, index Security `c9c77d22…`, JAR Student `3e5fc581…`, ONNX R37 `91fe8bad…`. SQLx 1–20 thành công. Manifest chứa hash đầy đủ của executable, index/asset, script, model, rules, cấu hình và checksum migration. |
| Độ tin cậy | **VERIFIED** cho bytes guest đã đọc, model, scripts/rules so được với Git và ledger schema. HTML/JS/CSS Security trùng gói JSON-detail đã đối chiếu. **PARTIAL** cho khả năng tái tạo toàn bộ binary/JAR/assets từ clean build. File patch binary trong gói cần đúng binary nền để phục hồi. |

[Manifest baseline](../../release/v1/serving-baseline.json) · [Manifest candidate](../../release/v1/p02-candidate.json)

## 2. Nguyên nhân Correlation

| Phân loại | Quan sát |
|---|---|
| VERIFIED trên baseline cục bộ | Cold start với 80.000 dòng ngắn chỉ đọc 65.535. Khi đổi inode, writer ghi thêm vào file đã rename thì reader chỉ thấy dòng ở file mới. Edge đơn lẻ hết hạn cho **0** disposition. Sáu regression cũ vẫn xanh. Đường lỗi nằm ở `Source.lines`, `Correlator.finalize` và điều kiện chỉ gọi finalize khi có input/key trong `serve` của commit baseline. |
| VERIFIED trong bằng chứng AWS Phase 0 | W24 từ 04:40 UTC 27/11 đến 04:40 UTC 28/11. Có 171 signed request với bốn nguồn vật lý, 111 MATCHED và 60 thiếu output ở cả correlation journal và DB. Hai lỗi NGINX reopen trùng khoảng thời gian có khoảng trống. |
| UNVERIFIED cho 60 request | Không tách được tỷ lệ do reopen, backlog, restart, TTL, trạng thái proof, giới hạn bộ đệm hoặc lỗi ghi. Fixture dùng dữ liệu độc lập. Quyết định và dữ liệu lịch sử AWS được bảo toàn. |

## 3. Trách nhiệm và hợp đồng B02/B04

| Thành phần | Đầu vào → đầu ra và quyền sở hữu |
|---|---|
| NGINX | Request tại edge → metadata đã lọc, ID, leg và dispatch. Gateway sở hữu danh sách method/route. Hợp đồng phân biệt signed, direct, static/Security, reject và unknown. |
| Suricata / Student Audit | Sensor sở hữu quan sát packet/HTTP theo generation, flow và transaction. Ứng dụng sở hữu kết quả nghiệp vụ theo request/event ID. Cùng flow có thể chứa nhiều request. |
| Collector / Normalizer | Collector Rust sở hữu checkpoint vật lý và commit cùng transaction DB. Normalizer sở hữu canonical 1.0 và validation. Reader chứng cứ riêng của Correlator theo dõi edge/Lua/EVE/audit, không thay thế Collector Rust. |
| Correlator | Xác minh proof, receipt, nonce, trường HTTP, Audit và định danh sensor transaction. Xuất proof `three-source-1` và journal xử lý `pipeline-1` qua file hiện hữu. Chỉ tạo liên kết xác minh khi đủ bằng chứng. |
| AI / Hybrid | AI sở hữu score, ngưỡng, trạng thái tư vấn. Hybrid sở hữu incident và policy decision. Kết quả thực thi do actuator ghi. Journal P02 không cấp quyền Prevention. |
| PostgreSQL / API / Dashboard | PostgreSQL lưu revision và chiếu bản ghi Beta qua view. API đọc các số liệu và registry trong middleware xác thực hiện hữu. Dashboard tiếp tục dùng API Beta. |

[Method, route, leg và privacy](../../contracts/observation-scope-v1.json) · [Schema DTO 2.0](../../contracts/foundation-record-v2.schema.json) · [Migration 0021](../../security-web/migrations/0021_pipeline_foundation.sql)

`foundation_records_v2` chiếu tám kind: observed event, normalized event, detection evidence, correlation result, AI observation R37, incident, policy decision và execution result. Mỗi bản ghi có ID theo kind, version, thời gian, source, provenance, processing status, assertion class và payload JSONB. Observed event legacy là projection từ canonical với raw reference null. Verified binding chỉ nói về kết quả ghép request. View giới hạn các trường xuất ra, giữ kiểu của giá trị được phép, kể cả số nguyên lớn, mảng, object và null. Mã Beta và dữ liệu nguồn tiếp tục dùng schema cũ. Phạm vi raw evidence và RBAC chi tiết thuộc B08.

## 4. Triển khai và đối soát B05

- [Reader và checkpoint](../../security-web/deploy/aws-r48/correlation_store.py) đọc file hiện tại và ba thế hệ rotation không nén. SQLite private giữ inode, offset, anchor, con trỏ và digest của bằng chứng chờ. Khi restart, reader đọc lại và kiểm digest. Thiếu segment, truncation, capacity và input sai có chẩn đoán. File đã bị thu hồi trước lần nhìn thấy đầu tiên không thể đếm theo dòng.
- [Correlator](../../security-web/deploy/aws-r48/correlate.py) đóng cohort khi hết hạn kể cả lúc input im lặng. Outbox commit cùng cursor. Write intent theo inode/offset và kiểm prefix cho phép hoàn tất dòng ghi dở. Không lưu raw request, proof, địa chỉ client hay khóa vào checkpoint. Đã thêm module vào danh sách đóng gói của kit hiện hành.
- [Collector](../../security-web/src/ingest.rs), [intake Rust](../../security-web/src/pipeline.rs) và [compatibility projection](../../security-web/src/three_source.rs) kiểm schema, enum và ID, loại dữ liệu thừa, dedup theo ID logic. Revision giữ proof gốc khi nhận conflict. Chỉ revocation được phép làm giảm độ tin cậy của quyết định đang hiển thị. Lịch sử Hybrid tách riêng. Retention của journal/revision là bảy ngày.
- [Truy vấn đối soát](../../security-web/src/pipeline_window.sql) dùng `GET /api/pipeline/window`. Khoảng UTC nửa mở `[from,until)`, mặc định 24 giờ, tối đa 7 ngày. Input tính theo giờ batch reader, logical request theo lần edge được tiếp nhận. Disposition đọc đến `as_of` trả về. Có đối chiếu riêng số ID edge có projection trong normalized DB nhưng thiếu roster, theo đồng hồ receipt của Collector. Khi collection tắt hay dữ liệu hết retention, số này chỉ phản ánh phần còn lưu.

| Chỉ số | Đơn vị và mẫu số |
|---|---|
| physical_inputs / normalized_inputs | Dòng vật lý của bốn nguồn / số dòng decode được, gồm accepted, duplicate, conflict và withheld. Direct, unknown leg, invalid, oversized và late dispatch có bucket riêng. |
| complete_input / requests | ID có đồng thời bốn leg có giá trị / ID edge được đăng ký. Đây là điều kiện thử xác minh. Legacy có dispatch hợp lệ mang reason riêng. |
| terminal, pending, dispositions, reasons | Một kết cục ban đầu cho mỗi ID. Đối soát requests = terminal + pending. REVOKED là revision riêng. orphan_stages đo stage thiếu bản ghi đầu cohort tại thời điểm truy vấn. |
| errors, duplicates, missing, late | Input sai/oversized tính trên các dòng đọc. Duplicate đếm quan sát lặp theo nguồn, missing/error/late terminal đếm request. late_result đếm output quá cutoff. Eviction/truncation/mất segment là sự cố reader, không cộng vào mẫu số dòng. |
| latest_input_at / latest_batch_at | Giờ receipt của batch có dòng input / giờ batch bất kỳ cuối cùng trong cửa sổ. Null nghĩa chưa có batch phù hợp. Trước khi cài candidate không có telemetry P02. |

## 5. Registry B03

59 định danh duy nhất, gồm 27 Suricata, 13 NGINX, 19 Student Audit. Registry đối chiếu tập SID với catalog Rust, lưu revision, nhóm triển khai, điều kiện và nguồn khai báo. API `/api/rules` bổ sung các chiều declared, compiled/loaded, enabled, applicable, observed, validated, disabled. Disabled chưa xác minh có giá trị null. Observed lấy alert còn lưu theo đúng source/code. Applicability mô tả điều kiện đầu vào.

AWS báo 27 loaded, 0 failed ở invocation đã ghi trong manifest. Có 7 code đã phát alert trong toàn bộ dữ liệu còn lưu. Không suy từ tổng loaded ra test đạt cho từng luật. **0/59 có nghiệm thu độc lập P03 tại revision candidate**. P02 không đổi số luật, logic detector hay ngưỡng.

[Registry](../../security-web/config/rule-inventory-v1.json) · [Đối chiếu định nghĩa](../../scripts/v1/rule_inventory.py) · [Registry API](../../security-web/src/operations.rs)

## 6. Kết quả kiểm thử

**12/12 Python và 7/7 Rust đạt**, PostgreSQL 18 cục bộ dùng volume tạm và cổng loopback. Lệnh tái lập từ root là `python3 -B scripts/v1/test_p02.py`. Runner dùng image đã có và Cargo offline. Lượt tích hợp đầu phát hiện test Beta còn kỳ vọng 3 job firewall. Fixture cho 3 alert quan sát, 0 job hợp lệ. Đã sửa hai assertion của test, giữ nguyên mã actuator và policy. [Runner](../../scripts/v1/test_p02.py) · [Fixture](../../security-web/deploy/aws-r48/test_pipeline.py) · [Integration test](../../security-web/src/integration_tests.rs)

| Đối soát fixture qua PostgreSQL và API | Kết quả |
|---|---|
| Input vật lý | 682 = 175 edge + 169 Lua + 169 EVE + 169 audit. Trong đó 678 decode được. Bốn dòng còn lại gồm 1 direct, 1 invalid, 1 oversized, 1 late dispatch. |
| Input hợp lệ theo parser | 676 accepted + 1 duplicate + 1 conflict = 678. Có 166 request đủ bốn leg không mâu thuẫn tại bước kiểm input. Một trong số đó bị từ chối proof. |
| Cohort 171 request dùng chung một flow | 165 MATCHED + 1 AMBIGUOUS + 3 MISSING + 1 ERROR (invalid proof) + 1 LATE = 171. Pending 0, orphan 0, sai lệch 0. Cả 166 proof/ambiguity trỏ đúng tx theo oracle fixture. |
| Replay toàn journal trên inode khác | Sau replay vẫn có 166 current correlations, 166 revision, 0 ingestion error trong fixture hợp lệ và 0 firewall action. |
| Biên lỗi và tương thích | Đổi inode khi producer còn ghi file cũ, restart giữa các leg, torn append, mất nguồn, key thiếu, eviction, copy-truncate, nonce/tx xung đột. JSON nested/null/array và uint64 max qua DB. Trường riêng tư bị loại. API từ chối truy cập ẩn danh. |
| AI | Hash ONNX và manifest đã kiểm. Model `r37-hgb-uri100-v1`, toán tử `>`, ngưỡng `0.7664756774902344`. |

## 7. Gates, rollback và bàn giao P03

| Hạng mục | Trạng thái và phần còn lại |
|---|---|
| B01 / G01 | Manifest baseline và candidate **VERIFIED** trong phạm vi artifact đã băm. G01 **PARTIAL** đến khi có clean-build attestation và nghiệm thu tích hợp. |
| B02, B03 / G02, G03 | Hợp đồng leg và registry **VERIFIED** ở candidate; G02/G03 **PARTIAL**. P03 kiểm từng nhóm rule bằng fixture dương, benign và không áp dụng, liên kết evidence với revision/sensor. |
| B04, B05 / G04, G08 | Compatibility, đối soát và phục hồi **VERIFIED** trong fixture cục bộ. G04/G08 **PARTIAL** đến khi kiểm dữ liệu đại diện, retention và raw evidence B08. |
| B06–B09 / G05, G06 | **OPEN**. Ưu tiên B06 với NAT, nhiều transaction, flow-only và target chưa xác minh; B07 fixture detection; B08 quyền truy cập evidence; B09 đối soát scoring. G05/G06 chưa đạt. |
| G10, G11, G13, G15 | CPU/I/O, dung lượng ledger và ổn định theo tải EC2 **UNVERIFIED**. Backup độc lập và restore drill **BLOCKED**; G15 **OPEN**. |

Trước lần triển khai sau, cần xác nhận nơi lưu và quyền backup độc lập, kiểm restore cả hai DB và bundle Beta cùng cấu hình/khóa theo quy trình được duyệt. Sao lưu checkpoint, output đang chờ và ghi mốc chuyển giao. Beta tại `main.rs` kiểm chính xác ledger 1–20 trong chế độ native; chỉ đổi binary trên DB 0021 có thể làm dịch vụ từ chối khởi động. Diễn tập rollback trên bản sao: bảo toàn DB 0021 và phát sinh sau cutover, đối soát các ghi mới, chuyển Beta về Security DB tương thích đã phục hồi và kiểm manifest trước khi mở traffic. Không phục hồi đè dữ liệu Student. Cần thống nhất RPO/RTO và cách bảo toàn ghi sau cutover trước khi phê duyệt rollback. Chưa triển khai candidate, chưa backfill AWS, chưa bắt đầu P03.

```text
P02_DATA_FOUNDATION_STATUS = VERIFIED_LOCAL
P02_CORRELATION_STATUS = VERIFIED_LOCAL; HISTORICAL_60_CAUSE_UNVERIFIED
P02_RULE_REGISTRY_STATUS = 59_DECLARED; P03_VALIDATION_PENDING
P02_CANDIDATE_STATUS = ACCEPTED_LOCAL_PHASE_1A
P02_AWS_DEPLOYMENT_STATUS = NOT_DEPLOYED
NEXT_PROMPT = P03
```
