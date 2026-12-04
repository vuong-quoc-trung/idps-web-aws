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

# P03/14 · Phase 1B · 28/11/2026

**Candidate `07d39bf3f02d1f85c8d0daf6d1668629de85c847` đạt các oracle tích hợp cục bộ đã chạy.** Có thể phân biệt request thiếu input AI, input chưa có kết quả và score dưới ngưỡng trên dữ liệu có instrument P03. Còn thiếu tập kiểm thử engine có nhãn theo SID và quyền sử dụng dữ liệu độc lập đại diện AWS. Chưa chốt Phase 1 đạt toàn bộ phạm vi. AWS tiếp tục phục vụ Beta.

[Manifest build và test](../../release/v1/p03-candidate.json) · [Ma trận 59 luật](../../release/v1/p03-rule-matrix.json) · [Runner Phase 1](../../scripts/v1/test_p03.py)

### 1. Baseline và review P02

Trước khi sửa, worktree V1 sạch tại `77c393d` trên `codex/websentinel-v1`, cả 19 checksum của manifest P02 khớp. Ngày 28/11 lúc 16:42 ICT, đọc qua SSM cho SHA executable Rust đang chạy `95b584d9…` và model `91fe8bad…` khớp baseline. Giá trị migration thành công lớn nhất là 20. Đây là đối chiếu mục tiêu của P03; hash đầy đủ của lần kiểm trước nằm trong manifest serving. Không sửa các worktree khác.

| Kiểm tra | Phát hiện, xử lý và bằng chứng |
|---|---|
| Cursor, restart, outbox | Lệnh append được journal trước khi ghi, cursor và outbox commit cùng transaction. Tìm thấy nhánh khôi phục có thể seek quá EOF nếu copy-truncate giữ inode. Candidate bỏ offset cũ khi file ngắn hơn, giao lại dòng qua outbox có ID logic. Test P02 bao phủ torn append + rename, copy-truncate input, replay, missing, conflict, mất segment và capacity. Tổ hợp mất điện thật cùng lỗi filesystem chưa diễn tập. |
| Cohort, revision, retention | 171 ID/682 dòng qua Collector, PostgreSQL và API giữ nguyên oracle P02: 165 MATCHED, 1 AMBIGUOUS, 3 MISSING, 1 ERROR, 1 LATE. Replay giữ 166 revision, không phát sinh action. Mẫu số dòng, request và revision riêng. Retention 7 ngày; chưa có đo đỉnh dung lượng SQLite/outbox hay backlog DB trên EC2. Khoảng thời gian trước khi bật telemetry không có mẫu số marker. |
| DTO v2 | View P02 ghi `OBSERVED` cho dòng dựng lại từ normalized. Migration 0022 giữ ID, kiểu JSON và ABI; chuyển dòng này sang `processing_status=PROJECTED`, `assertion_class=DERIVED`. Test trực tiếp trên PostgreSQL kiểm đồng thời hai cột, uint64, object, array và null. |
| Hai assertion firewall | **PASS – giữ kỳ vọng 0.** Policy Beta cấu hình `ENFORCEMENT_MODE=OFF`, `AUTO_BLOCK=false`, profile staging kiểm hai cờ trong `refresh.verify_host`. Policy yêu cầu automatic capability và client đủ bằng chứng trước khi enqueue. Fixture chỉ có alert mạng, không có capability hay transaction chứng minh client. Ba alert phải lưu, số job trước/sau xử lý phải bằng 0. Test nhóm sensor và cohort kiểm cả ranh giới này. |
| Lịch sử AWS | 60/171 ID trong W24 thiếu output lịch sử vẫn **UNVERIFIED về nguyên nhân theo ID**. Không backfill hoặc thay đổi quyết định lịch sử. |

[Checkpoint và outbox](../../security-web/deploy/aws-r48/correlation_store.py) · [Policy/profile Beta](../../security-web/deploy/aws-r48/refresh.py) · [Regression firewall, attribution và cohort](../../security-web/src/integration_tests.rs)

### 2. Nghiệm thu B01–B09 và các gate

| Backlog | Kết quả trên candidate | Gate liên quan |
|---|---|---|
| B01 | Manifest nối Git tree, toolchain, lockfiles, binary, hai dist, JAR, rules, model, config nguồn và migration. | G01 PASS trong phạm vi local. G15 chưa mở. |
| B02 | Kiểm contract signed/direct/unknown, giữ leg khai báo ở canonical NGINX mới. Static/reject không tự nhập vào cohort Student. | G02 PARTIAL cho phạm vi quan sát AWS. |
| B03 | 59 ID/revision, load/compile, applicability, observation và kiểm chứng riêng. | G03 PARTIAL. |
| B04 | Test legacy/v2, kiểu nested, null, số lớn, provenance của projection và API cũ. | G04 PASS trên fixture. |
| B05 | Kiểm restart/rotation/replay, expiry, lỗi ghi và disposition. | G04 PASS trên fixture. G11 còn thiếu soak. |
| B06 | Attribution có basis và điểm quan sát, chặn mapped-loopback, phân biệt context của flow và exact transaction. | G05 PASS cho oracle local, AWS UNVERIFIED. |
| B07 | Đã chạy validator theo nhóm. Từng ID có ranh giới đã kiểm và khoảng trống trong matrix. | G03 còn mở cho kiểm chứng theo producer. |
| B08 | Detail API đã có DTO điều tra typed, provenance, redaction và lịch sử action theo alert. Không có kho raw độc lập đã duyệt. | G08 PARTIAL, G12 kiểm được RBAC của các API được thử. |
| B09 | Marker trước inference, journal bền, storage theo model và funnel theo cohort. Contract lineage sẵn cho hồ sơ đánh giá được duyệt. | G06 PASS về phép đếm fixture. Chất lượng AWS UNVERIFIED. |

G07/G09 chỉ kiểm hồi quy trong phạm vi hiển thị và không phát sinh action trái quyền. G10/G11 chưa nghiệm thu tải hoặc ổn định trên EC2. G13 BLOCKED cho production. G14 đã cập nhật manifest và handoff. G15 BLOCKED cho phát hành.

### 3. Client IP, evidence và quyền đọc

Detail API phân biệt IP quan sát, verified client, network source/destination, peer, proxy, port, protocol, interface, observation point, status và basis. Giá trị phía sau NAT chỉ mô tả địa chỉ nhìn thấy tại điểm đo. `FLOW_CONTEXT` cho trạng thái NOT_APPLICABLE ở cấp alert. Join giao dịch đòi đúng generation, flow, tx và proof MATCHED đúng hạn. Hai nguồn chứng minh khác IP cho kết quả CONFLICT. Backend chuẩn hóa IPv4-mapped IPv6 trước khi kiểm loopback/proxy. UI dùng attribution của detail API; dữ liệu flow chỉ nằm trong mục ngữ cảnh. Chế độ manual vẫn có thể mở form trống. Không có đường mới từ API này sang actuator. AI receipt không có IP, Hybrid tiếp tục dùng ranh giới trust hiện hữu. [Resolver sensor](../../security-web/src/suricata_origin.rs) · [DTO attribution](../../security-web/src/investigation.rs) · [Detail UI](../../security-web/frontend/src/AlertDetail.tsx)

`GET /api/alerts/{id}` giữ trường cũ và thêm `investigation`. Nội dung bao gồm normalized JSON khi có canonical đã lưu hay duy nhất một liên kết nguồn hợp lệ, detection JSON đã lọc, metadata HTTP/Student có sẵn, rule code, correlation, model, policy reason và execution history. Các payload lớn có dạng text JSON cho client cần tránh làm tròn số JavaScript. Source evidence projection ghi rõ xuất xứ. Khi không có raw reference, API trả UNAVAILABLE. Không suy ra EXPIRED nếu không có tombstone chứng minh. Dữ liệu nhạy cảm được lọc tại boundary đang phục vụ; string extension không thuộc contract được thay bằng null. RBAC sử dụng middleware hiện hữu. Các test gồm viewer, anonymous, redaction và payload chứa trường nhạy cảm; đây là bằng chứng theo fixture. [SQL điều tra](../../security-web/src/alert_detail.sql) · [Handler](../../security-web/src/main.rs) · [Redaction](../../security-web/src/events.rs)

### 4. Detection

- Suricata 8.0.3 nạp đúng file 27 SID, 0 failed, 0 skipped. PCAP cô lập gồm một ARP bình thường, 0 alert. Kết quả này xác minh nạp và control ngoài scope. Chưa có positive/near-negative PCAP độc lập được duyệt cho từng SID. [PCAP](../../release/v1/fixtures/benign-arp.pcap)
- W24 có 19 alert ở cả raw EVE và DB cho SYN trong khi có 171 HTTP EVE. SYN quan sát được ở điểm bắt mạng. Các luật HTTP cần đúng protocol, transaction và trường còn hiển thị sau TLS/proxy. Nhiều request đi direct hoặc kết thúc tại edge. Chưa có nhãn độc lập để xác định tỷ lệ bỏ sót; cũng chưa có căn cứ quy chênh lệch cho lỗi ingest chung.
- Bốn tín hiệu NGINX đã đi trọn đường từ fixture log NGINX qua parser, DB, list API và detail API; dòng benign không sinh alert. Các luật proxy và 19 App được kiểm theo nhóm ở ranh giới ghi trong ma trận. Số liệu này không xác nhận NGINX thật đã phát từng tín hiệu hay Spring đã phát từng business reason đúng ở mọi route. SCANNER_UA thiếu trường UA trong access format AWS đã kiểm. Không đổi threshold, không kích hoạt luật mới. [Ma trận cùng test symbol và lý do cho từng ID](../../release/v1/p03-rule-matrix.json)

### 5. Funnel và điều kiện dữ liệu P04

`GET /api/ai/funnel?from=…&until=…&version=…` yêu cầu xác thực. Cửa sổ nửa mở UTC tối đa bảy ngày, mặc định 24h. Total là request ID phân biệt của NGINX còn lưu theo receipt time. Eligible lấy tín hiệu projection, direct có bằng chứng là out-of-scope; leg cũ thiếu dữ liệu là unknown. Phân rã kết quả lấy theo eligible và model digest tại thời điểm truy vấn. LATE là receipt dưới trạng thái abstain vượt cutoff; score bằng threshold thuộc below-or-equal. API trả số DB receipt được phản ánh trong phép tổng hợp. Đây không phải phép đo trình duyệt đã nhận từng dòng. [SQL funnel](../../security-web/src/ai_funnel.sql)

Fixture có 9 request = 7 eligible + 1 direct + 1 unknown. 7 có marker, 6 có receipt DB/API: 2 SCORED (1 above, 1 below-or-equal), 1 ABSTAIN, 1 CONFLICT, 1 ERROR, 1 LATE. ID còn lại có input nhưng MISSING kết quả. Receipt cùng ID ở model khác tạo bản ghi riêng; replay nguyên bản không nhân đôi. Marker lưu trước inference vào SQLite outbox, chỉ xuất ID/model/time, không chứa URI. Beta không có marker độc lập: kết quả đã lưu là bằng chứng input tối thiểu, còn thiếu cả hai chỉ chứng minh thiếu evidence. Model R37, ONNX, URI100, ngưỡng và quyền advisory giữ nguyên. [Receiver](../../ai-training/contracts/https-model-r36/serve.py) · [Storage và intake](../../security-web/src/https_research.rs) · [Schema additive](../../security-web/migrations/0022_model_receipts.sql)

Hồ sơ đánh giá độc lập có schema cho sample ID, hash artifact, cửa sổ thu thập, nhóm chống leakage, quyền sử dụng, nhãn và tham chiếu quyết định adjudication. INDETERMINATE phải EXCLUDED. Fixture kỹ thuật chưa phải panel độc lập đại diện AWS. Chưa có phê duyệt nguồn AWS có đủ feature và nhãn kiểm định, cũng chưa đo được coverage theo nhóm route/thời gian trên dữ liệu có quyền sử dụng. Không suy nhãn từ rule, HTTP status hoặc R37; không báo Recall/FPR AWS. [Contract lineage](../../contracts/evaluation-lineage-v1.schema.json)

### 6. Integration, build và phục hồi

| Kiểm tra | Bằng chứng và giới hạn |
|---|---|
| Integration | Hai lượt toàn Phase 1. Lượt đầu 12 Python + 46 Rust; lượt hai 12 Python + 47 Rust, đều đạt. Sau điều chỉnh cuối về provenance ở view, chạy riêng 3 regression bị ảnh hưởng, đều đạt. Chạy riêng regression auth-counter và 4 hàm test receiver/journal, đều đạt. Cohort không có sai lệch không giải thích được. |
| Student và frontend | Maven package offline, 118/118 test Student đạt, gồm PostgreSQL transaction, nghiệp vụ, phân quyền, attribution và audit. Hai frontend build offline; Security frontend 19/19 test đạt. Chưa có browser acceptance cho toàn bộ màn hình ở commit này. |
| Clean build | Rust release build từ archive Git sạch của `07d39bf`, binary SHA-256 `8af57883e962c3f6340f47c79158413438fd5cdc2536da58880321c281216606`. JAR và assets build từ archive sạch `453eec5`; subtree Student và Security frontend đồng nhất với SHA cuối. Manifest có 20 hash output và hash đầu vào. Attestation local chưa ký, chưa chứng minh hai builder tái tạo byte giống hệt. |
| Bundle Beta | Đối chiếu bytes local trùng 9 SHA serving gồm Rust executable, JAR, hai index, hai cặp JS/CSS và logo. Cache nằm trên máy dev; chưa có bundle phục hồi bất biến, được duyệt ngoài root volume. |
| Restore | PostgreSQL 18 tách mạng. Fixture schema Student V1–2 và Security 1–20 trước cutover, rồi Security 1–22 có ghi mới. Phục hồi cả hai DB. Trên bản sao rollback, giữ ghi mới tương thích Beta, giữ nguyên DB archive chứa bảng chỉ có ở candidate, đối chiếu chính xác version/checksum/success 1–20. Bước restore/archive/rollback đo **3,692 s**, mất 0 dòng fixture đã đánh dấu. Chỉ số này loại thời gian chuẩn bị/dừng traffic, không phải RPO/RTO AWS. Checkpoint và pending output được kiểm riêng qua test restart/torn append. Chưa diễn tập nguyên stack Beta phục vụ lại sau restore production-size. [Rehearsal](../../scripts/v1/rehearse_restore.py) |
| AWS | Không deploy, restart, scan, cấp quyền, tạo resource hay sửa DB. Backup độc lập và quyền restore ngoài volume vẫn chưa xác minh. Chủ dự án cần cung cấp đích backup đã duyệt, quyền ghi/đọc restore tối thiểu, RPO/RTO và phê duyệt cutover. |

### 7. Quality review và issue register

PASS cho những oracle nêu trên. Lỗi phân loại projection, xung đột receipt giữa model, thiếu marker và mapped-loopback đã được sửa. Không có bằng chứng hệ thống production đạt detection coverage, FPR, RPO hoặc RTO mục tiêu. Các mục mở dưới đây có tiêu chí đóng riêng.

| ID / mức độ | Thành phần, nguyên nhân và bằng chứng | Ảnh hưởng | Việc cần làm, phụ thuộc và tiêu chí đóng |
|---|---|---|---|
| P03-01 · CRITICAL / BLOCKED deployment | Backup production. Bằng chứng Phase 0/P02 cho thấy dump cùng volume, không có snapshot độc lập được xác nhận. | Mất volume có thể mất cả DB và đường rollback. | Chủ dự án/SRE cấp đích, quyền và RPO/RTO. Khôi phục cả hai DB, bundle, checkpoint trên môi trường tách biệt; đối soát ghi sau cutover, đo RPO/RTO ở quy mô thật. Giữ cấm deploy đến khi đạt. |
| P03-02 · HIGH / UNVERIFIED | Detection. Có ruleset và negative control ngoài scope, thiếu corpus đã duyệt gắn nhãn theo revision và capture point. Matrix chỉ rõ bằng chứng còn thiếu. | G03 chưa chứng minh độ bao phủ thật; thiếu dữ liệu tham chiếu khi đánh giá baseline detection. | Chủ dữ liệu cấp fixture/PCAP offline có provenance; chạy theo nhóm, ánh xạ SID → engine → DB → API và đối chiếu positive, benign, thiếu trường. |
| P03-03 · HIGH / BLOCKED data | Independent evaluation. Contract có sẵn nhưng chưa có panel AWS được phép sử dụng, hash và nhãn độc lập. | Không thể công nhận dataset đại diện, đo domain shift có nhãn hoặc nghiệm thu model trên AWS. | Chủ dữ liệu duyệt nguồn, thời hạn, người adjudicate và quyền dùng. Chốt batch đầu có lineage hợp lệ, nhãn, phân bố theo route/thời gian và split không trùng group. Sau đó mới mở P04. |
| P03-04 · WARNING | Vận hành. Retention theo thời gian và giới hạn service chưa chứng minh được headroom khi backlog kéo dài; số liệu fixture nhỏ. | Full disk có thể làm chậm input và outbox. | Đo peak bytes/rate, độ trễ và recovery ở replay giới hạn trên bản sao có quota tương đương. Đối soát không mất ID và đạt ngân sách tài nguyên đã thống nhất. |
| P03-05 · UNVERIFIED | Evidence legacy. Không có raw reference/tombstone cho nhiều record, marker P03 chưa chạy AWS; 60 outcome lịch sử thiếu reason. | Không thể phân biệt đã hết retention với chưa từng lưu nếu thiếu bằng chứng đó. | Giữ UNAVAILABLE theo record. Chỉ dùng EXPIRED khi có tombstone hoặc audit retention chứng minh; phê duyệt capture tối thiểu nếu điều tra cần raw. |

**Handoff:** chỉ cần xử lý corpus kiểm thử theo các ô trống và duyệt batch dữ liệu độc lập đầu tiên. Toàn bộ fixture đã đạt, manifest và code candidate có thể tái sử dụng. Diễn tập backup production là luồng riêng của SRE. Không cần chạy lại toàn bộ Phase 1 để xử lý ba issue trên.

```text
P03_P02_REVIEW_STATUS = PASS_LOCAL_WITH_RETENTION_WARNING
P03_CLIENT_IP_ATTRIBUTION_STATUS = PASS_SCOPED_LOCAL
P03_DETECTION_VALIDATION_STATUS = PARTIAL_59_ACCOUNTED
P03_EVIDENCE_STATUS = PASS_LOCAL_TYPED_AND_REDACTED; LEGACY_RAW_UNAVAILABLE
P03_AI_FUNNEL_STATUS = PASS_LOCAL; HISTORICAL_INPUT_PARTIAL
P03_INTEGRATION_STATUS = PASS_SCOPED_LOCAL
P03_CLEAN_BUILD_STATUS = PASS_LOCAL_ATTESTED
P03_BACKUP_ROLLBACK_STATUS = PASS_FIXTURE_DB_RESTORE; BLOCKED_PRODUCTION_RECOVERY
P03_DEPLOYMENT_READINESS = BLOCKED
P03_AWS_DEPLOYMENT_STATUS = NOT_DEPLOYED
PHASE_1_LOCAL_STATUS = PARTIAL_ACCEPTANCE
PHASE_1_AWS_STATUS = BETA_SERVING; CANDIDATE_UNVERIFIED
PHASE_2_DATA_READINESS = BLOCKED_PENDING_APPROVED_INDEPENDENT_BATCH
OPEN_CRITICAL_ISSUES = 1
OPEN_HIGH_ISSUES = 2
NEXT_PROMPT = P03_FIX_REQUIRED
```

# P03-F1 · Production Backup & Recovery Readiness · 29/11/2026

**P03-01 (CRITICAL) và G13 vẫn BLOCKED.** Đã khởi động Beta từ artifact đúng hash trên hai DB phục hồi cục bộ. Chưa xác nhận có generation mã hóa dùng được sau khi mất root volume. Không sao lưu hay chuyển dữ liệu production trong F1.

### Hiện trạng xác minh

| Phạm vi | Bằng chứng và kết quả |
|---|---|
| AWS lúc 09:39 ICT, Singapore | EC2 đang chạy, một volume gp3 40 GiB được mã hóa, DeleteOnTermination bật. `DescribeSnapshots` với owner=self và đúng volume trong vùng trả 0. Hai unit Security/Student active; SHA executable Security khớp manifest Beta. |
| Guest, metadata dưới các thư mục WebSentinel của `/var/backups` | 24 file dump, gồm 12 Student, 12 Security, tổng 7.112.549 byte. Tất cả cùng device với root. Cặp mới nhất có mtime 23:02 ICT ngày 26/11, cách thời điểm kiểm **58 giờ 37 phút**. Mtime chỉ cho biết tuổi file. Chưa chứng minh cutoff giao dịch hoặc khả năng đọc/restore các dump production. |
| Storage và quyền | EC2/SSM cho phép kiểm metadata. `ListBuckets`, `ListBackupVaults` và `DescribeFileSystems` đều AccessDenied. Không xác định được số lượng kho qua các API này. Không có đích đã duyệt, principal restore hay khóa giải mã có thể kiểm độc lập trong hồ sơ dự án. Không thử PUT, thay IAM, tạo snapshot hoặc transfer thật để thăm dò. |
| Ledger, config và journal | SHA-384 theo đúng thứ tự cả 20 SQLx migration cùng trạng thái success khớp manifest. Flyway V1/V2 thành công với checksum lần lượt −1490783736 và 1660702612. Hash NGINX site, sensor YAML và Python correlator khớp baseline. File correlation journal hiện hành 0 byte lúc stat; file rotation, DB hoặc outbox có thể vẫn chứa dữ liệu. Beta chưa dùng checkpoint candidate P02. |

### Hai phương án cần phê duyệt

1. **Ưu tiên kho backup sẵn có do tổ chức quản lý**, độc lập với EC2 và root volume. Chủ kho cần xác nhận địa điểm, quota, mã hóa, khóa khôi phục, immutable generation và đường phục hồi khi EC2 mất. Writer chỉ thêm generation mới; restore role đọc version và giải mã, quản trị retention tách riêng. Chi phí AWS storage tăng thêm có thể bằng 0 nếu quota đã trả đủ. Phí truyền ra, vận hành và lưu trữ vượt quota cần báo giá theo đích. Ưu điểm là có thể dùng quy trình có sẵn; nhược điểm là băng thông và thời gian lấy khóa chưa được đo.
2. **Prefix trong S3 Standard bucket hiện hữu đã được chủ sở hữu duyệt** cùng vùng, với mã hóa theo chính sách tổ chức, Block Public Access và giới hạn bất biến/xóa theo retention. Writer cần quyền PutObject đúng prefix và quyền mã hóa tương ứng; restore role cần đọc đúng object/version, list theo prefix nếu cần, cùng quyền decrypt. Dùng quyền quản trị retention độc lập. Giá công khai Singapore kiểm ngày 29/11 là **0,025 USD/GB-tháng** ở bậc đầu, **0,005 USD/1.000 PUT** và **0,0004 USD/1.000 GET**. Ví dụ 10 GB-tháng + 1.000 PUT + 100 GET khoảng **0,255 USD/tháng**, trước thuế, KMS, transfer và restore compute. Đây là ví dụ quy mô, chưa phải dự toán cho production. Ưu điểm là version và checksum quản lý theo object; phải xác nhận bucket, key, quyền và chi phí trước khi dùng. [AWS Singapore Price List](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonS3/current/ap-southeast-1/index.json) · [AWS S3 Pricing](https://aws.amazon.com/s3/pricing/)

**Mục tiêu đề xuất, chờ phê duyệt:** RPO ≤24 giờ, RTO ≤2 giờ. Đề xuất chạy mỗi 12 giờ để có cửa sổ retry, giữ 7 generation ngày và 4 generation tuần; cảnh báo khi tuổi cutoff hoàn chỉnh đạt 18 giờ và báo vi phạm tại 24 giờ. Chỉ tính generation đã xác minh ở đích độc lập. Owner cần duyệt retention phù hợp dữ liệu Student, ngân sách, người trực xử lý và tần suất diễn tập.

### Recovery package và kết quả diễn tập

[Contract recovery package](../../release/v1/recovery-package-v1.json) khóa tham chiếu manifest Beta/candidate, tám nhóm thành phần, metadata bắt buộc cho mỗi generation/member, điều kiện capture nhất quán, publish, verify và restore. Cấu hình effective, phụ thuộc runtime, model/rules, các DB, log cursor, outbox, journal/rotation và key escrow đều thuộc inventory. Trước capture thật phải chốt watermark chung cho DB và writer, kiểm checksum bản mã, xác thực manifest, thử lấy khóa bằng restore role rồi đối soát plaintext ở môi trường phục hồi cô lập. Catalog chứa metadata nhạy cảm thuộc gói được mã hóa. File trong Git là hợp đồng; generation có payload chưa được tạo.

| Bài kiểm tra cục bộ | Kết quả |
|---|---|
| PostgreSQL Student & Security | PG18 tạm dùng dữ liệu tổng hợp. Tạo Student qua đúng JAR/Flyway Beta. Kiểm SHA-256 khi đọc lại từng dump trước pg_restore trong transaction. Ledger Student phục hồi khớp cả hai version/checksum/success trên AWS. Ledger Security của bản sao rollback khớp 1–20. Bản archive 1–22 giữ marker chỉ có ở candidate; bản rollback vẫn có ghi tương thích Beta phát sinh sau cutover. 0 dòng fixture được đánh dấu bị mất. |
| Truy xuất bundle và smoke hai web | 9 file local trong manifest P03 được chép vào thư mục mới và so SHA với baseline trước khi chạy. Rust Beta khởi động với kiểm tra ledger exact, đăng nhập tài khoản tổng hợp và đọc API alerts. JAR Beta khởi động với Student DB đã restore và trả CSRF hợp lệ. Hai index cùng JS/CSS được tải qua loopback và so hash. Student static dùng file server local. Chưa kiểm public TLS/NGINX, systemd và phục hồi toàn hosting sau mất máy. Cache dev có thể bị thu hồi. [DB rehearsal](../../scripts/v1/rehearse_restore.py) · [Beta smoke](../../scripts/v1/beta_recovery_smoke.py) |
| Checkpoint và output pending | Fixture đóng writer sau commit trước flush, kiểm digest file sau copy sang vị trí mới. Phục hồi đúng **8/8** dòng outbox, một MATCHED, pending còn 0. Regression crash giữa append và rotation cũng đạt. **Hạn chế mới:** khi inode đổi có **4 tham chiếu input cũ** được ghi SOURCE_LOST dù bytes copy trùng. Việc đã phục hồi outbox không chứng minh tiếp tục được các request còn đang ghép. [Journal rehearsal](../../scripts/v1/check_recovered_journal.py) |
| Thời gian | Lượt cuối đo **8,974 giây** từ bước dump/restore cuối đến hết kiểm tra hai web; **20,520 giây** kể từ khởi tạo lab, gồm cả tạo schema và fixture, chưa gồm dọn container. Journal fixture riêng khoảng 0,003 giây. RPO quan sát chỉ là **0 dòng fixture đã commit bị mất tại cutoff tĩnh**; chưa đo RPO theo thời gian dưới tải ghi liên tục. RPO/RTO production đều UNVERIFIED. |

**Điều kiện đóng:** chủ dự án chọn đích và xác nhận quyền dùng dữ liệu, vùng, quota/chi phí, retention, key custodian, restore role, RPO/RTO và cửa sổ nhất quán. SRE phải khôi phục bằng generation ngoài volume trong điều kiện mất host, đối soát cả hai ledger, toàn bộ bundle, ghi sau cutover, action history và request đang chờ, rồi đo tới khi cả hai web hoạt động. Với candidate cần capture ở mốc đã drain và đối soát pending refs bằng 0, hoặc chứng minh quy trình ánh xạ lại generation/inode qua digest và offset dưới kiểm soát. Giữ nguyên archive và fail closed khi không khớp. Đến thời điểm này chỉ có diễn tập synthetic. Quyết định triển khai là gate riêng của chủ dự án.

```text
P03_F1_BACKUP_STATUS = LOCAL_DUMPS_VERIFIED; PRODUCTION_RECOVERY_COPY_UNVERIFIED
P03_F1_OFF_VOLUME_STATUS = BLOCKED_PENDING_APPROVED_DESTINATION
P03_F1_RESTORE_STATUS = PASS_SYNTHETIC_DB_AND_WEB_SMOKE; PRODUCTION_BLOCKED
P03_F1_ROLLBACK_STATUS = PASS_SYNTHETIC_BETA_DB; PORTABLE_INFLIGHT_EVIDENCE_PARTIAL
P03_F1_RPO_RTO_STATUS = TARGETS_PROPOSED; PRODUCTION_UNMEASURED
P03_01_CRITICAL_STATUS = OPEN_BLOCKED
G13_STATUS = BLOCKED
AWS_DEPLOYMENT_READINESS = BLOCKED; BETA_SERVING
REQUIRED_OWNER_DECISIONS = DESTINATION_DATA_RIGHTS; WRITE_RESTORE_KEY_ROLES; BUDGET_RETENTION; RPO_RTO_CAPTURE_WINDOW
NEXT_PROMPT = P03_F1_OWNER_DECISION
```

# P03-F2 · Detection và khả năng tích hợp AWS · 29/11/2026

**Candidate `8d764ea06c9dbf489c9faa7d05783bc4f710bb1c` trên `codex/websentinel-v1`, xuất phát từ `7f82237`.** 24/59 định danh đã có fixture dương kiểm đến API chi tiết trong phạm vi nêu dưới đây. Chỉ một định danh trong số đó đã đi từ NGINX thật đến API trên cùng cohort. G03 còn PARTIAL. AWS tiếp tục phục vụ Beta. [Ma trận F2, 59 dòng](../../release/v1/p03-f2-rule-matrix.json) · [Manifest, hash build, test và readback AWS](../../release/v1/p03-f2-candidate.json)

### Lỗi đã sửa và phạm vi kiểm chứng

| Thành phần | Nguyên nhân và thay đổi | Bằng chứng cục bộ |
|---|---|---|
| Student Audit, Client IP | APP-1012 nhóm theo actor. Trước F2, đường INSERT lấy IP của sự kiện cuối, kể cả khi các quan sát thuộc nhiều IP. Candidate lưu IP chủ thể là null. Danh sách, tìm kiếm, Tổng quan, liên kết theo IP và chi tiết bỏ qua IP gán nhầm ở bản ghi cũ. Chi tiết trả `NOT_APPLICABLE / ACTOR_GROUP`. Quan sát riêng của từng request vẫn giữ provenance. | Fixture một actor qua nhiều IP, replay, tới muộn và bản ghi theo cách lưu của Beta. Kiểm trường DB mới, API viewer, lọc, IP tổng hợp và số action. [Detector](../../security-web/src/security_detection.rs) · [Investigation](../../security-web/src/investigation.rs) |
| API điều tra | Trường `rule_id` từng được tách lại từ tên hoặc event key theo mẫu không nhận mã APP. Detail nay dùng mã chuẩn của DB cho nguồn ứng dụng/NGINX, giữ định dạng SID cũ của Suricata. | Đối chiếu rule ID, evidence có kiểu và số sự kiện tại API cho từng luật Student. [Truy vấn chi tiết](../../security-web/src/alert_detail.sql) · [Oracle API](../../security-web/src/integration_tests.rs) |
| NGINX | Format R48 đang phục vụ thiếu đầu vào cho SCANNER_UA. Candidate phân loại tại NGINX và chỉ đưa cờ vào journal. Collector nhận cờ từ bản ghi edge, giữ category và severity của detector. Ma trận revision của nhóm edge nay bao gồm producer và parser. | NGINX thật dùng maps và log format candidate, 4 GET lành tính trên loopback. Một phân loại mong đợi, ba đối chứng. Đọc lại 8 dòng cho 4 normalized event, đúng 1 cảnh báo đúng request qua API, 0 action và không có chuỗi UA trong journal. Các biến phục vụ signed-leg được thay bằng giá trị của fixture direct. [Producer fixture](../../scripts/v1/check_edge_capture.py) · [Cohort đã ghi](../../release/v1/fixtures/benign-edge.jsonl) |

### Detection Validation

| Phạm vi | Đã xác minh ở candidate | Giới hạn |
|---|---|---|
| Suricata · 27 SID | Engine 8.0.3 nạp đúng ruleset, 27 loaded, 0 failed, 0 skipped. PCAP tổng hợp offline có một GET và response HTTP 200. EVE ghi 1 HTTP transaction và 1 flow cùng flow ID, 0 alert. Đối chứng này bổ sung cho ARP của P03. | Một giao dịch bình thường chưa kiểm các điều kiện dương hoặc cận âm của từng SID. 26 luật yêu cầu HTTP và 1 luật quan sát packet/flow. Sự hiện diện của ingress và leg HTTP trên Beta chỉ xác nhận vị trí capture. Phân bố cảnh báo còn phụ thuộc lưu lượng ở từng vị trí và retention. [Replay và oracle](../../scripts/v1/check_benign_capture.py) |
| NGINX · 13 | 1 từ producer cục bộ tới API. 4 từ cờ đầu vào đã tin cậy tới API. 8 còn lại có kiểm tra parser, predicate hoặc counter/DB theo ma trận. | Chưa có cùng cohort qua toàn bộ gateway production và API cho 12 mã còn lại. Bằng chứng local của producer dùng binary NGINX 1.28.3 cùng phiên bản với AWS nhưng SHA executable khác. |
| Student Audit · 19 | 10 mã dùng lại audit fixture hiện có và kiểm thêm API. 9 mã quyết định bảo mật đã qua file canonical → collector → PostgreSQL → API. Cohort của nhóm 9 có 50 quan sát hợp lệ, gồm 9 control cùng HTTP status nhưng thiếu quyết định của server. Replay cùng bytes không tăng số normalized row. | Các mẫu canonical là fixture. Cần thu cùng cohort từ Java exporter để nghiệm thu đường nghiệp vụ thực tế cho từng nhóm. [Fixture ứng dụng](../../security-web/src/foundation_tests.rs) · [Fixture quyết định](../../security-web/src/security_detection.rs) |
| AWS Beta · observed | Lúc 10:13 ICT, 7/59 mã khác nhau có bản ghi trong toàn bộ lịch sử còn lưu, gồm 1 Suricata, 4 NGINX và 2 Student. Invocation đang chạy báo 27 luật nạp thành công. | Số ID xuất hiện không đo recall, FPR hoặc số luật hoạt động trên candidate. AWS chưa chạy candidate. |

### AWS Integration và rollback

| Đối chiếu chỉ đọc | Kết quả và tác động |
|---|---|
| Ingress và service | Trong vùng Singapore, bộ lọc tên dự án trả một EC2 đang chạy. NGINX, sensor, correlator, scorer, Student, Security và timer rotation đều active. Bảy SHA đối chiếu khớp baseline, gồm site NGINX, cấu hình/ruleset sensor, gateway, correlator, Security binary và ONNX. Site include đúng maps có hash của Beta. Chỉ có một vị trí cần thêm cờ vào log format. Đã tính hash delta site và kiểm phép đảo trong bộ nhớ. |
| Rotation, quyền và tài nguyên | Có active log cùng ba segment ở edge và hook USR1 trong config. User correlator có quyền đọc bốn input và quyền ghi thư mục proof theo kiểm tra quyền đường dẫn. Unit giới hạn ghi tại proof, RAM 96 MiB, CPU 10%, file 64 MiB. Beta chưa có module checkpoint P02. Fixture correlator dưới giới hạn address space 96 MiB và file 64 MiB dùng peak RSS 29.212 KiB. Chưa đo sustained load hoặc peak backlog trong cgroup AWS. |
| DB, AI và binary | Security PG 18.6 có đúng toàn bộ version/checksum thành công 1–20. Candidate cần ledger 1–22. Ba đối tượng `model_receipts`, `pipeline_journal` và `foundation_records_v2` chưa có trên Beta. Funnel và RBAC đã kiểm cục bộ. R37, ONNX, threshold và Advisory giữ nguyên. Binary release build từ Git archive sạch có SHA-256 `682c8f18a20b3ee6bbea97d729871a4f4c2a3d2bee42c7d832021dd1f81b9dbe`. Hai phía cùng x86-64, binary cần symbol GLIBC tối đa 2.39, guest có glibc 2.43. Khả năng khởi động cả stack trên AWS vẫn UNVERIFIED. |
| Lab AWS | Có namespace dành cho peer Firewall và dấu vết transient unit R53. Không tìm thấy instance Phase 1 qua bộ lọc tên dự án hoặc unit lab Phase 1 đang chạy. Phạm vi cấp phép cho candidate, DB và journal riêng chưa được xác nhận. Không dùng namespace Firewall để chạy thử. [Vai trò namespace](../../security-web/deploy/aws-r48/scoped_actuator.py) |

**Trình tự đưa candidate lên AWS sớm.**

1. Khi có lab đã duyệt trên hạ tầng hiện hữu, stage đúng manifest vào thư mục riêng. Dùng DB tổng hợp 1–22, socket/log/key/checkpoint riêng, loopback cô lập, giới hạn tài nguyên và actuator OFF. Kiểm hash, effective permissions và cấu hình NGINX của lab. Chạy một cohort lành tính, đối soát producer/DB/API, rotation/restart, identity và funnel theo model. Dừng nếu sai SHA, số liệu không khớp hoặc chạm serving path.
2. Trước cutover Beta, đóng G13 theo P03-F1, xác nhận generation đã phục hồi độc lập, có bundle Beta và xác lập watermark chung. Trong cửa sổ được duyệt, quiesce writer, drain outbox và pending proof còn hiệu lực, xác nhận cursor theo từng input. Giữ DB cũ và bản archive dữ liệu sau cutover. Dùng DB candidate đã kiểm ledger, bundle versioned, cấu hình service tối thiểu và delta site đã đối chiếu. Không chạy lại bộ cài R48 khởi tạo journal. Thực hiện cutover sau khi chủ dự án duyệt.
3. Nếu smoke hoặc đối soát thất bại, dừng nhận ghi trong cửa sổ được duyệt, giữ archive 1–22 và journal mới. Đối soát ghi phát sinh vào **bản sao rollback** có ledger chính xác 1–20, phục hồi checkpoint tại watermark đã xác nhận, kiểm Beta/Student trên bản sao rồi mới chuyển route. Nếu chưa chứng minh bảo toàn ghi hoặc pending input, giữ gate BLOCKED. Thay binary đơn lẻ không đáp ứng điều kiện phục hồi.

### Regression, issue register và handoff

- **Local Verified.** Archive của candidate đạt 33/33 test Rust được chọn trên PostgreSQL tạm, gồm privacy, API, attribution, các detector, funnel và RBAC. 12/12 test Python correlator đạt. Cohort 171 request có 165 MATCHED, 3 MISSING, 1 AMBIGUOUS, 1 ERROR, 1 LATE, 0 chưa giải thích. Manifest ghi tên test và hash artifact. Frontend và Student dùng lại artifact đã đối chiếu hash và source subtree P03.
- **Rollback Verified trong fixture.** Đã chạy chính binary release F2 với ledger 1–22 và Beta với bản rollback 1–20. Cả hai trả API alerts sau đăng nhập. Mỗi binary chủ động từ chối ledger của phiên bản kia. Hai ledger giữ nguyên sau kiểm tra. Hai DB restore được, Student trả CSRF hợp lệ, ghi tương thích Beta sau cutover và marker riêng candidate còn đủ. Từ đầu lab đến hết kiểm tra mất 22,784 s, trong đó đoạn restore và smoke cuối mất 11,490 s. RPO/RTO production chưa đo. [Diễn tập](../../scripts/v1/rehearse_restore.py)
- **P03-01 · CRITICAL / OPEN.** Còn thiếu đích backup độc lập đã duyệt và generation phục hồi thật. Fixture đổi inode cứu được 8/8 dòng outbox nhưng vẫn ghi 4 tham chiếu input SOURCE_LOST. Điều kiện đóng giữ theo F1. G13 và cutover production BLOCKED.
- **P03-02 · HIGH / PARTIAL.** Còn thiếu corpus dương/cận âm theo revision và observation point, cùng một số đường producer → API. Đóng từng hàng khi có positive đúng mã, near-negative, kiểm dedup và liên kết trong cùng cohort. G03 PARTIAL.
- **P03-03 · HIGH / BLOCKED.** Batch AWS có provenance và nhãn độc lập vẫn chờ chủ dữ liệu. P03-04 về headroom và P03-05 về raw evidence lịch sử tiếp tục mở. G02/G04/G05/G08 có thêm bằng chứng cục bộ. G06 chưa nghiệm thu chất lượng AWS.
- **F2-01 · CLOSED LOCAL** cho attribution và metadata detail. **F2-02 · CLOSED LOCAL** cho classification bị thiếu ở journal. Cả hai chờ xác minh runtime candidate. **F2-03 · BLOCKED AWS VALIDATION** cho lab được cấp phép. Chủ dự án/SRE xác nhận đường stage, DB riêng, quyền chạy và trần tài nguyên. Đóng sau smoke trên AWS bằng đúng manifest. Bước kế tiếp chỉ gồm nghiệm thu cô lập và các ô Detection còn thiếu.

```text
DETECTION_STATUS = PARTIAL_59_ACCOUNTED_24_POSITIVE_TO_DETAIL_API
PHASE_1_LOCAL_STATUS = VERIFIED_SCOPED_FIXTURES_AND_BINARY_ROLLBACK
AWS_COMPATIBILITY_STATUS = PARTIAL_BETA_READBACK_VERIFIED
AWS_DEPLOYMENT_READINESS = BLOCKED_G13_AND_OWNER_APPROVAL
AWS_VALIDATION_STATUS = BETA_VERIFIED_CANDIDATE_UNVERIFIED
OPEN_ISSUES = P03-01,P03-02,P03-03,P03-04,P03-05,F2-03
NEXT_PROMPT = P03_AWS_ISOLATED_ACCEPTANCE_AND_DETECTION_GAPS
```

# P03-FINAL · AWS-first · 30/11/2026

### 1. CP1 · Khôi phục tham chiếu nguồn

[Portable checkpoint](../../scripts/v1/portable_checkpoint.py) dùng cho bản sao đã dừng writer và rotation. Manifest của generation được bảo vệ cùng gói recovery, ghi hash checkpoint và từng segment, loại nguồn, slot rotation và dev/inode. Rebind kiểm toàn bộ trước khi đổi cursor, pending input và write intent trong một transaction. Sai bytes, thiếu generation hoặc ánh xạ không duy nhất làm thủ tục dừng. Restart thông thường tiếp tục dùng checkpoint gốc. Với cutover có kế hoạch phải drain hoặc quiesce, giữ nguyên input, cursor và output tại watermark. SQLite của candidate chưa tồn tại trên Beta.

Fixture phục hồi 8/8 output đúng một lần, 0 tham chiếu mất khi generation khớp. Với request đang thiếu audit, sau đổi inode chỉ phát MATCHED khi audit thật đến. Sửa bytes khiến rebind từ chối. Regression mất nguồn thật vẫn đạt. [Diễn tập](../../scripts/v1/check_recovered_journal.py). Binary ứng dụng F2 đã đối chiếu lại SHA. CP1 chỉ thêm công cụ recovery chạy offline. 60 request lịch sử vẫn UNVERIFIED.

### 2. Sửa hiển thị và checkpoint code

CP1 recovery ở `e501181`. Alert Detail trước đây bỏ qua một số trường network DTO và lặp Interface. Commit `003425e` dùng cổng, giao thức, điểm quan sát, đích mạng và Client IP đã xác minh từ DTO, giữ fallback cho dữ liệu cũ. TypeScript và Vite build offline thành công.

### 3. CP2 · Rollback và cutover AWS

PostgreSQL 18.6 trên EC2. Dump transaction-consistent tại chỗ, kiểm SHA-256, restore bản sao Security, migrate 1–22, ghi marker tương thích và marker riêng candidate. Restore lại archive đầy đủ, so số hàng và digest nội dung cả 36 bảng. Sau rollback còn marker tương thích và dữ liệu trước cutover của 32 bảng khớp. Đã giữ archive và bản sao trước cutover trên EC2. G13 ngoài root volume vẫn BLOCKED cho Stable.

Đợt cutover dừng ingress và chờ trọn cửa sổ bằng chứng, kiểm hết outbox scorer, ngừng writer, dump mới, restore và so 32 bảng trước migration thật. Candidate dùng checkpoint tại EOF đã quiesce, process identity và giới hạn service hiện hành. Beta binary, config và manifest được giữ lại. Unit cutover trả thành công, thời gian 75,354 s gồm drain. Security health, CSRF Student, TLS của hai site, scorer socket và exact ledger đều qua. Student DB vẫn Flyway V1–2.

### 4. Version phục vụ

Backend build sạch F2 `8d764ea` có SHA-256 `682c8f18a20b3ee6bbea97d729871a4f4c2a3d2bee42c7d832021dd1f81b9dbe`. Candidate tích hợp `003425e` dùng cùng backend tree chức năng, bổ sung recovery offline và frontend mới. Runtime readback kiểm executable qua PID, service path, index HTTPS cùng asset JS/CSS của cả hai site, hash module Python, ruleset, ONNX và ledger. Không thể quy một SHA duy nhất cho toàn bộ artifact Beta được giữ lại. [Manifest cuối](../../release/v1/p03-final-serving.json)

### 5. CP3 · Nghiệm thu xuyên suốt

| Phạm vi AWS | Bằng chứng |
|---|---|
| Cohort 13:32:45–13:32:55 ICT, 30/11 | 8 request NGINX đủ điều kiện, 8 audit, 8 EVE và 8 Lua. Pipeline ghi 32 input, 8 bộ đủ bằng chứng, 8 MATCHED cho 8 bộ generation/flow/tx phân biệt. 0 pending, orphan và request chưa giải thích. Đối chiếu theo đúng tập Request ID tại DB. 12 regression trên EC2 với file tạm kiểm restart, rotation, replay, missing, late và conflict; các trường hợp lỗi này thuộc fixture. |
| Attribution, evidence và Detection | Một GET lành tính qua ingress tạo SCANNER_UA dự kiến. Journal thật chỉ ghi cờ; đúng request và rule trong DB/API. APP-1002 lịch sử giữ đúng mã và JSON dạng object. Serving không có APP-1012 trong lịch sử lưu. Test cùng logic detector/detail chạy trong transaction trên bản restore 1–22 của EC2, 5 IP cùng actor, không tạo Client IP, rollback sau kiểm. Đây là bằng chứng component AWS cho APP-1012. [Ma trận](../../release/v1/p03-final-rule-matrix.json) |
| AI và Hybrid | DB, API funnel và marker độc lập cùng ghi 8 eligible, 8 input, 8 scored, 8 persisted và 8 dưới ngưỡng. 8 quyết định Hybrid có reason, gồm 7 LOG_ONLY và 1 ALERT. 0 action Firewall trong cửa sổ. R37 Advisory, chưa có đo recall/FPR. |
| Website | Hai tài khoản admin đăng nhập, kiểm session, đăng xuất. API từ chối phiên sau logout và truy cập Security ẩn danh với 401. Student đọc hai trang catalog, Firefox mở danh sách sinh viên. Security mở đủ 8 mục điều hướng, tìm theo rule, phân trang và đọc detail. Tại cửa sổ 24h đã cố định từ API, PostgreSQL/API/DOM đều có 32 alert. ID trang đầu không trùng, đúng thứ tự API. Một detail Suricata đối chiếu DB/DOM cùng SID, thời gian, nguồn và basis. 50 dòng AI trên màn hình đúng thứ tự, thời gian địa phương, score, threshold và Hybrid theo API. Chưa cấp tài khoản STAFF/STUDENT/viewer để kiểm toàn bộ ma trận RBAC production. |
| Tài nguyên | Mẫu thụ động 10,805 s, PID ổn định. Security RSS cuối 37.544 KiB, CPU 0,498 CPU-s. Correlator 25.396 KiB, CPU 0,067 CPU-s. Đĩa trống 30.390 MiB, SQLite checkpoint 102.400 byte, journal hiện hành 182 byte, outbox rỗng tại thời điểm đo. Latency edge của 8 request từ 14 đến 629 ms. P03-04 còn mở. |

Kiểm SSE trên client thật ghi nhận 2 kết nối, 2 frame resync và 1 alert mới đúng ID trong DB. Sau ngắt và kết nối lại, danh sách DOM có đúng một hàng cho ID này, không có ID trùng trên trang. Đây là lượt kiểm lại tập trung trên trình duyệt. Tỷ lệ mất frame khi tải cao chưa được đo.

### 6. Issue register và release gates

| Phạm vi | Trạng thái sau cutover |
|---|---|
| F2-01, F2-02, F2-03 | Đã xử lý attribution theo actor, mã luật detail, cờ UA ở producer. EC2 hiện tại đã nghiệm thu candidate. Mức chứng minh của APP-1012 là component trên bản restore, chờ quan sát tự nhiên trên serving. |
| P03-01 / G13 | CRITICAL cho Stable. Chủ dự án miễn off-volume riêng cho cutover này. Khả năng khôi phục sau mất host, RPO và RTO production còn BLOCKED. |
| P03-02 / G03 | HIGH · PARTIAL. 59 rule có trạng thái theo revision. Engine nạp 27 SID, lịch sử còn 8 mã có quan sát. Chưa đủ corpus để xác minh dương/cận âm từng SID. |
| P03-03 / G06 | HIGH cho đánh giá chất lượng · BLOCKED cho dataset độc lập. Runtime parity có thể bắt đầu P04 bằng marker, receipt và cohort có provenance. |
| P03-04 / G10–G11 | WARNING · OPEN. Chờ quan sát dài hạn và headroom ở backlog đại diện. |
| P03-05 / G08 | UNVERIFIED đối với bằng chứng Beta lịch sử. Không tái dựng 60 request. |
| G01/G02/G04/G05/G08/G09/G12/G14 | Có bằng chứng kiến trúc, attribution, điều tra, RBAC và UI trong phạm vi nêu trên. Chưa nghiệm thu các vai trò ngoài 2 admin và người dùng ẩn danh, mọi màn hình, mọi nguồn raw hoặc toàn bộ bảo mật. |
| G07/G15 | Chưa nghiệm thu Prevention và chưa phát hành Stable. |

### 7. CP4 · Bàn giao

Lần đọc cuối **13:43:15 ICT, 30/11/2026** xác nhận PID serving, Security ledger 1–22, Student V1–2 và cả 7 unit được kiểm đang active. Dump đúng trước cutover, bản restore chính xác 1–20, archive sau migration khi diễn tập, artifact và config Beta vẫn ở EC2. Đã dọn hai DB diễn tập tạm. Đường rollback đã kiểm nằm trong gói riêng trên EC2 (`deploy.py revert`): quiesce, archive toàn bộ 1–22 rồi gỡ riêng đối tượng candidate và hai dòng ledger, phục hồi cấu hình dịch vụ, kiểm lại Beta. Khi vận hành phải đối chiếu watermark, ghi mới và kiểm checksum gói trước khi thực hiện. Việc rollback production thực sự chưa được kích hoạt. Không sao chép DB hoặc secret về Git.

CP1 recovery → CP2 bản sao DB và cutover → CP3 cohort và trình duyệt → CP4 readback đều có bằng chứng riêng trong manifest. Master Plan gốc không có bản tại candidate worktree; lần này dùng các tiêu chí đã chốt trong P03-F2 và yêu cầu P03-FINAL, giữ nguyên workspace cũ. Đủ điều kiện sang P04 để phân tích parity của R37. Chất lượng phát hiện thực tế tiếp tục chờ dữ liệu có nhãn.

```text
CP1_STATUS = VERIFIED_PORTABLE_RECOVERY_FAIL_CLOSED
CP2_STATUS = AWS_DRILL_AND_CUTOVER_VERIFIED
CP3_STATUS = AWS_SCOPED_FUNCTIONAL_ACCEPTANCE
CP4_STATUS = AWS_SERVING_READBACK_VERIFIED
PHASE_1_DATA_FOUNDATION_STATUS = AWS_VERIFIED_SCOPED
PHASE_1_CORRELATION_STATUS = AWS_8_OF_8_ACCOUNTED
PHASE_1_DETECTION_STATUS = PARTIAL_59_ACCOUNTED_G03_OPEN
PHASE_1_ATTRIBUTION_STATUS = VERIFIED_SCOPED_SERVING_AND_RESTORED_COPY
PHASE_1_EVIDENCE_STATUS = VERIFIED_TYPED_SCOPED_LEGACY_PARTIAL
PHASE_1_AI_FUNNEL_STATUS = AWS_8_INPUT_8_SCORED_8_PERSISTED
STUDENT_WEB_FUNCTIONAL_STATUS = AWS_ADMIN_SMOKE_VERIFIED
SECURITY_WEB_FUNCTIONAL_STATUS = AWS_ADMIN_SMOKE_VERIFIED
REALTIME_SSE_STATUS = AWS_BROWSER_EVENT_AND_RECONNECT_VERIFIED
DATA_DISPLAY_CONSISTENCY_STATUS = AWS_VERIFIED_FOR_SAMPLED_WINDOWS_AND_ROWS
AWS_DEPLOYMENT_STATUS = CANDIDATE_SERVING
AWS_RUNTIME_STATUS = VERIFIED_AT_READBACK
FINAL_SERVING_VERSION_VERIFIED = YES
REGRESSION_STATUS = PASS_SCOPED
PHASE_1_REMAINING_FUNCTIONAL_ISSUES = NO_KNOWN_FOUNDATION_BLOCKER_IN_ACCEPTED_SCOPE
OPEN_ISSUES = P03-01,P03-02,P03-03,P03-04,P03-05
PHASE_1_FINAL_STATUS = FOUNDATION_ACCEPTED
PHASE_2_READINESS = READY_FOR_RUNTIME_PARITY_ONLY
NEXT_PROMPT = P04_AI_ROOT_CAUSE_ANALYSIS_AND_RUNTIME_PARITY
```

## P03-FINAL-FIX · AWS data completeness · 30/11/2026

### 1. Nguyên nhân của #124, #125 và Student Audit

#124 là TCP SYN Burst. Một bản ghi EVE có đủ 5-tuple và interface nhưng thiếu transaction HTTP. Link lưu trong DB là `FLOW_CONTEXT`. #125 có một edge, một audit, một transaction sensor và kết quả `MATCHED`; API cũ dừng ở `SOURCE_REPORTED_ADDRESS`. NGINX lúc đó chỉ ghi địa chỉ client vào access log. Cổng và địa chỉ socket ingress của #125 vì thế vẫn thiếu. #46 là cảnh báo Student Audit tổng hợp theo cửa sổ. Bằng chứng của request kích hoạt có phạm vi hẹp hơn chủ thể của cả cảnh báo. [Field Coverage Matrix](../../release/v1/p03-final-fix-field-coverage.md)

### 2. Các bản sửa từ nguồn đến Dashboard

NGINX hiện ghi socket peer/local, hai cổng và phiên bản HTTP qua biến nội bộ. Collector đọc metadata vào canonical hiện hữu. Định danh request và cơ chế dedup được giữ nguyên. Detail API bổ sung status và reason theo trường, projection riêng cho edge, audit, sensor và JSON giữ chính xác ID lớn. Join cần `MATCHED` đúng hạn, bằng chứng hai chiều, duy nhất edge/audit, đúng generation/flow/TX. Tuple sensor cần thêm một canonical HTTP khớp trong thời hạn correlator. Alert Detail trình bày các điểm quan sát, metadata HTTP, byte count và phạm vi trigger. Tìm kiếm theo mã luật giờ trả về cùng alert dù người dùng nhập chữ thường. [SQL detail](../../security-web/src/alert_detail.sql) · [Resolver](../../security-web/src/investigation.rs) · [Giao diện](../../security-web/frontend/src/AlertDetail.tsx)

### 3. Attribution và Prevention Safety Review

#125 và #134 đạt `VERIFIED / SIGNED_REQUEST_TRANSACTION` ở địa chỉ client của request tại edge. Danh tính người dùng và địa chỉ trước NAT nằm ngoài phạm vi chứng minh. #124 giữ `NOT_APPLICABLE / FLOW_CONTEXT`. #46 giữ client của cảnh báo tổng hợp ở mức quan sát. Review `AlertDetail`, `block_ip` và `firewall` xác nhận prefill còn cần cờ xác minh sẵn có của alert cùng địa chỉ trùng DTO, và backend có bước kiểm riêng khi yêu cầu chặn. Kết quả kiểm tra trên tiến trình đang chạy là `AUTO_BLOCK=false`. G07 tiếp tục mở cho nghiệm thu thực thi. [Điểm vào API](../../security-web/src/main.rs) · [Kiểm tra đối tượng](../../security-web/src/firewall.rs)

### 4. Nghiệm thu dữ liệu và regression

| Phiên bản và phạm vi | Kết quả |
|---|---|
| `42e3d80`, cohort AWS 11:00 UTC trước bổ sung projection sensor | 8 dòng edge, 8 request riêng, 8 transaction riêng, 8 MATCHED, đủ 8 input, 8 SCORED dưới hoặc bằng ngưỡng, 8 quyết định advisory và 0 action firewall. Search/filter, pagination, dashboard, Student login/catalog/logout và SSE qua trình duyệt đạt. SSE nhận đúng một dòng #133 trong danh sách. |
| `2295a11`, cohort AWS [11:39:38, 11:39:48) UTC | Một GET lành tính sinh #134, 1/1 input → MATCHED → SCORED → DB → API. Hybrid ghi ALERT, không có firewall action trong cửa sổ. Ngưỡng R37 vẫn là 0.7664756774902344. |
| `2295a11`, EVE/access/audit → PostgreSQL → HTTPS → Firefox | #124, #125, #46 và #134 có giá trị và trạng thái khớp. Kiểm tra 8 trường mạng mỗi alert. Với #46, #125, #134, kiểm thêm 6 trường sensor mỗi transaction. #124 không xuất hiện projection request. |
| Local, các phần bị ảnh hưởng | 8 ca Rust đầu, 12 ca correlator/pipeline và 8 ca frontend. Sau sửa search và guard transaction, 7 ca Rust liên quan đạt. Test mới kiểm cả tx khác, trùng, sai receipt, trễ, mâu thuẫn, replay, ID 64-bit và lọc dữ liệu. Một fixture ban đầu tạo EVE sau thời điểm decision quá dung sai. Đã chỉnh timestamp fixture về thời điểm quan sát và kiểm lại qua ingest, PostgreSQL và API. |

Khi chọn alert mới theo thời gian, dùng biên giây tương ứng với độ phân giải `occurred_at` của NGINX. Funnel dùng thời gian collector nhận dữ liệu. Đăng nhập admin và truy cập ẩn danh được kiểm trên AWS; viewer và các trường hợp trust âm được kiểm trong PostgreSQL cô lập. [Regression](../../security-web/src/integration_tests.rs) · [Số liệu, thời gian và phạm vi theo bản](../../release/v1/p03-final-fix-serving.json)

### 5. Phiên bản đang phục vụ và rollback

EC2 trả về PID **490096** lúc **11:40:17 UTC**, chạy `/opt/websentinel-v1/2295a11/security/pbl4-security-demo`. SHA-256 binary là `887e112c3985c02daa782a21efe7f5b5f676bc3c785d31cb3f2118360f556645`. HTML, JS, CSS của hai website qua HTTPS khớp artifact. Đã kiểm config NGINX trước reload, định dạng log hiệu lực, model, các service và outbox bằng 0 tại điểm đọc. Security DB ở 1–22, Student ở V1–V2, bản rollback cũ ở 1–20. Bản sửa này tương thích trên 1–22. Bundle và lệnh chuyển về `42e3d80` đã lưu trên EC2. Diễn tập phục hồi dữ liệu thuộc P03-FINAL. G13 vẫn cần backup độc lập ngoài root volume. [Serving manifest](../../release/v1/p03-final-fix-serving.json)

Kiểm tra bàn giao lúc **06:43:16 ngày 01/12/2026 (giờ Việt Nam)** xác nhận cùng PID, binary, config NGINX, systemd drop-in và hash HTML qua HTTPS của cả hai website. Sáu service cùng timer rotation đều active.

### 6. Issue Register và điều kiện chuyển P04

| Issue | Trạng thái và tiêu chí |
|---|---|
| FIX-01 · đủ dữ liệu và phạm vi attribution | CLOSED trong các mẫu AWS ở trên. Socket ingress có ở request mới. Proof hợp lệ được sử dụng, network-only và aggregate giữ đúng phạm vi. |
| FIX-02 · tìm theo mã luật | CLOSED. Trên bản cuối, truy vấn theo `scanner_ua` trả về 6 cảnh báo NGINX mang đúng rule code, gồm #134. |
| FIX-03 · tuple của transaction Suricata đã lưu | CLOSED. Ba transaction đối chiếu đủ sáu trường tới DOM. Fixture nhiều tx trong cùng flow và hai observation cùng tx đều giữ đúng ranh giới. |
| P03-01, P03-02, P03-03, P03-04 | OPEN cho backup độc lập, corpus detector, nhãn AI độc lập và vận hành dài hạn. G03, G06, G07, G10–G11, G13, G15 tiếp tục mở. |
| P03-05 | UNVERIFIED đối với 60 request lịch sử thiếu output. Chưa có chứng cứ để quy nguyên nhân hoặc tái dựng. |

P04 có thể dùng cohort, binding, biên nhận và phiên bản model đã xác minh để phân tích runtime parity. Đánh giá Recall/FPR cần nhãn độc lập. [Checkpoint và bằng chứng máy đọc](../../release/v1/p03-final-fix-serving.json)

```text
CP1_STATUS = VERIFIED_SOURCE_DB_API_DOM
CP2_STATUS = VERIFIED_ON_AWS
CP3_STATUS = VERIFIED_SCOPED_REGRESSION_AND_READ_ONLY_POLICY_REVIEW
CP4_STATUS = AWS_VERIFIED
ALERT_124_ROOT_CAUSE = NETWORK_ONLY_FLOW_CONTEXT_NO_HTTP_TRANSACTION
ALERT_125_ROOT_CAUSE = LEGACY_EDGE_SOCKET_NOT_COLLECTED_AND_SIGNED_REQUEST_EVIDENCE_OMITTED
DATA_COLLECTION_COMPLETENESS_STATUS = ACCEPTED_FOR_DECLARED_SOURCE_SCOPE
DATA_ENRICHMENT_STATUS = AWS_VERIFIED_EXACT_TRANSACTION
ALERT_DETAIL_COMPLETENESS_STATUS = AWS_VERIFIED_FOUR_SAMPLES
CLIENT_IP_ATTRIBUTION_STATUS = AWS_VERIFIED_WITH_SOURCE_AND_REQUEST_SCOPE
PREVENTION_SAFETY_REVIEW_STATUS = READ_ONLY_REVIEW_COMPLETE_G07_OPEN
AWS_DEPLOYMENT_STATUS = DEPLOYED_AND_VERIFIED
FINAL_SERVING_VERSION_VERIFIED = YES
FINAL_SERVING_COMMIT = 2295a11da4f9f99233e02496a41df499a391b374
REMAINING_FIXABLE_FOUNDATION_ISSUES = 0_KNOWN_WITHIN_SCOPE
P03_FINAL_FIX_STATUS = ACCEPTED
PHASE_1_FINAL_STATUS = FOUNDATION_ACCEPTED
PHASE_2_READINESS = READY_FOR_RUNTIME_PARITY_ONLY
NEXT_PROMPT = P04_AI_ROOT_CAUSE_ANALYSIS_AND_RUNTIME_PARITY
```

## P04-PREVENTION-FINAL

**02/12/2026 · READY_FOR_OWNER_ACCEPTANCE.** EC2 đang phục vụ backend `2c1d801`, chế độ `MANUAL`, `AUTO_BLOCK=false`. Đã nghiệm thu vòng đời chặn trên peer riêng qua cùng API, worker và actuator đang phục vụ. Quyền Auto Ban hiện tại là **0/59 luật**. [Manifest và bằng chứng AWS](../../release/v1/p04-serving.json)

### 1. Vì sao EVE chủ yếu có SID 1000001

Từ 09:48 UTC ngày 01/12 đến trước 09:48 UTC ngày 02/12, bốn segment EVE còn lưu có 50 alert, tất cả là SID 1000001. Normalizer, PostgreSQL, API phân trang và Dashboard cùng trả 50. Tập ID của giao diện khớp API. Suricata báo nạp 27/27, 0 failed/skipped. Không ghi nhận lỗi ingest, lỗi engine trong journal đã đọc hoặc dòng JSON hỏng trong các segment. Bộ lọc ingress chỉ thu SYN. Sau TLS, 26 SID HTTP chỉ có thể đánh giá transaction mà sensor nhìn thấy trên leg nội bộ. EVE ghi 0 transaction HTTP trong cửa sổ này. Sau đó, một request kiểm thử lành tính có sensor receipt và xuất hiện trên giao diện. Hai thời điểm này giải thích được phân bố quan sát. Chưa thể kết luận tỷ lệ packet drop vì sensor tắt thống kê, hay chất lượng của từng SID HTTP vì thiếu corpus phù hợp. G03 tiếp tục mở. [Đối soát theo cửa sổ UTC](../../release/v1/p04-detection-health.json) · [Ma trận 59 luật](../../release/v1/p03-final-rule-matrix.json)

### 2. Các lỗi đã sửa

| Checkpoint | Phát hiện, sửa chữa và bằng chứng |
|---|---|
| CP1 · `abcbe0d` | Đối soát EVE → DOM trên bản đang phục vụ. Không phát hiện alert mất giữa các tầng trong cửa sổ trên. Ruleset giữ nguyên SHA. |
| CP2 · `d04c152` | Proposal từng phụ thuộc AI legacy sẵn sàng và vượt ngưỡng. Tách quyền hành động của Rule khỏi AI, kiểm thời gian, phiên bản model và bằng chứng transaction khi ghép sensor. Regression phát hiện nhánh correlation mơ hồ cần giữ `ABSTAIN`; đã sửa và kiểm lại. [Hybrid](../../security-web/src/hybrid.rs) · [R37 Advisory](../../security-web/src/https_research.rs) |
| CP3 · `114f9c2` | UI, API, worker và actuator từng giới hạn TTL ở 300 giây. Đồng bộ dải TTL thủ công AWS, lưu hạn gốc vào audit, trả HTTP 409 cho block trùng, dùng lại UNBLOCK đang chờ của cùng admin. Bổ sung veto cho phiên admin ở cả lúc tiếp nhận và lúc xử lý, cùng kiểm tra peer quản trị tại actuator. Sửa giá trị action liên kết khi Unblock thành công. [Worker](../../security-web/src/firewall.rs) · [Xác thực](../../security-web/src/auth.rs) · [Actuator](../../security-web/deploy/aws-r48/scoped_actuator.py) |
| CP4 · `2c1d801` | Bộ đếm denial trước đây có thể gộp nhiều người dùng cùng IP NAT. Đã ràng buộc hành vi với cùng phiên audit có HMAC và kiểm bằng chứng riêng cho từng request. Duyệt và giao việc phải kiểm lại target cùng policy hiện hành. Fixture PostgreSQL bao gồm hai phiên cùng IP, edge chưa ký và sensor receipt xung đột. Chỉ triển khai lại backend cho sửa đổi này. [Hybrid và fixture NAT](../../security-web/src/hybrid.rs) |

### 3. Policy thực tế và quyền theo nhóm luật

Rule chọn **MAX** trên trọng số severity của các luật có liên kết request hợp lệ. Điểm S1–S5 lần lượt là 90, 70, 45, 20, 20. Điểm mô tả rủi ro bằng `min(100, rule_risk + legacy_ai_adjustment + behavior_adjustment)`. Hai adjustment mặc định tối đa 10 điểm mỗi loại. Legacy AI phải đúng contract và worker phải sẵn sàng. R37 được đọc riêng theo request, tối đa ALERT. Score thấp, thiếu, lỗi, trễ hoặc xung đột giữ nguyên quyền đánh giá của Rule. Mốc REVIEW áp dụng cho **rule_risk ≥ 70**. PROPOSE_BLOCK còn cần correlation MATCHED đúng hạn, bằng chứng denial của ít nhất ba request cùng phiên, request đủ mới, target được duyệt và vượt kiểm tra bảo vệ. Admin vẫn phải duyệt. Trên AWS danh sách client được duyệt rỗng, sensor post-proxy chưa có trust cho enforcement. Request #204 trên binary cuối có risk 45, MATCHED, SCORED, kết quả ALERT và target null. [Kết quả API sau triển khai](../../release/v1/p04-serving.json)

| Nhóm | Quyền hiện tại và căn cứ |
|---|---|
| Suricata SID 1000002 và NGINX SQLI | Hai ứng viên trong policy mặc định. Với SID còn thiếu bằng chứng producer đúng revision trên điểm quan sát. Với NGINX đã kiểm từ tín hiệu edge tới API nhưng còn thiếu nghiệm thu producer cho phép hành động. Cả hai thiếu chuỗi chứng minh target tới đường thực thi công khai. |
| Suricata SID 1000001 và 25 SID còn lại | Alert hoặc dữ liệu điều tra. SYN burst là quan sát mạng. Việc nạp thành công một SID không xác nhận nguyên nhân, client hoặc quyền chặn. |
| 12 luật NGINX còn lại, 19 Student Audit, R37/Hybrid | Rule cung cấp tín hiệu theo phạm vi. AI chỉ tư vấn. Hybrid có thể đưa proposal nếu đủ điều kiện. Không nhóm nào có quyền tự cấp action. |

Manual AWS nhận IPv4 đơn lẻ trong phạm vi actuator. TTL mặc định 60 giây, hợp lệ 60–86.400 giây. Thời hạn code dành cho Auto Ban là 900 giây, độc lập với tuổi bằng chứng được phép xét. Không có lease AUTO trên AWS. Profile đang chạy yêu cầu `MANUAL` và `AUTO_BLOCK=false`; post-proxy cũng kiểm tra hai điều kiện này khi khởi động. Không dùng việc đổi một biến để chứng nhận khả năng Auto Ban. [Admission](../../security-web/src/aws_firewall.rs) · [Chính sách capture](../../security-web/src/suricata_origin.rs) · [Lease tự động](../../security-web/src/prevention.rs)

### 4. Block, Unblock, TTL và ranh giới an toàn

| Ca nghiệm thu trên EC2 | Kết quả quan sát |
|---|---|
| Request #17 · TTL 60 giây | HTTPS của peer riêng trả 200 trước Block, timeout trong lease. Block trùng trả 409. Khởi động lại Security Web vẫn thấy DB và kernel khớp. Đến hạn, lease rời danh sách active, peer trở lại HTTP 200. Hai TTL ngoài biên 59 và 86.401 trả 400. |
| #18 và #19 · TTL 86.400 giây, sau đó Unblock | Audit ghi đúng hạn 24 giờ. Kernel có phần tử và HTTPS timeout. Unblock được worker xác nhận, DB và kernel đồng bộ, HTTPS trở lại 200 ngay trong bài thử. |
| #20 và #21 · binary cuối | Kiểm lại Manual Block 900 giây và Unblock qua API. Kernel và kết nối thay đổi theo cả hai chiều. Tất cả 5 action bắt đầu từ API, đều thành công và chỉ tác động peer namespace. Lần đọc cuối có 0 active DB, 0 kernel entry, 0 pending job và 0 proposal đang chờ. |

Actuator giữ nguyên inode namespace và fingerprint của bảng nftables khi chuyển phiên bản. Địa chỉ loopback, nội bộ, host, gateway, proxy, EIP và safelist được bảo vệ. IMDS xác nhận VPC `172.31.0.0/16`. NGINX ghi đè thông tin socket peer dành cho veto của phiên admin, Rust chỉ nhận qua kết nối loopback tới backend. Khi nguồn admin không rõ, yêu cầu public Block bị từ chối. Actuator kiểm thêm peer SSH đang kết nối và peer HTTPS outbound, gồm đường quản trị SSM. Bằng chứng gồm regression và effective configuration. Không sử dụng địa chỉ quản trị, IP của người dùng hay IP bên thứ ba làm mục tiêu. Bài thử kernel chỉ xác minh HTTPS từ peer riêng. [Biên nhận từng action](../../release/v1/p04-serving.json)

### 5. Phiên bản đang phục vụ và khả năng phục hồi

Tại **10:29:59 UTC**, Security PID `690303` chạy executable của `2c1d801`, SHA-256 `5c0fc9775bcf6d91bf34a62ce55e1b0dede662fbb2d5a3792c05a7a3e846dd94`. Frontend và actuator đến từ `114f9c2`. Đã đối chiếu HTML/asset ngoài HTTPS cho cả hai website, đăng nhập/đăng xuất Student Web, trang Prevention và audit của admin, Alert Detail, SSE resync và `alert.created` lên DOM. Kiểm lại Alert Detail, SSE resync, AI, Hybrid và form TTL sau lần thay backend cuối. Cả tám service trong manifest đang active. Ledger Security 1–22, Student V1–V2. R37 URI100 giữ SHA-256 `91fe8bad280f7c103adc3601579e350fccd1e3b0de65d43c062aec5b34e60aff` và threshold `0.7664756774902344`. [Readback, SHA, test và timestamp](../../release/v1/p04-serving.json)

Regression tập trung gồm 41 test Rust/PostgreSQL, 3 test actuator và 19 test frontend trước cutover đầu. Sau sửa NAT và kiểm lại proposal, chạy 16 test Rust liên quan, gồm fixture NAT mới. Các lượt có test trùng nhau. Không có migration trong P04. Đã kiểm sự hiện diện của hai script khôi phục component cùng cấu hình trước thay đổi trên guest. Nếu cần quay lại bản tiền P04, khôi phục binary cuối trước, sau đó khôi phục bộ component CP3. Giữ kênh quản trị độc lập và kiểm lại DB, kernel, HTTPS cùng các lease đang hoạt động. G13 vẫn mở cho bản sao độc lập và diễn tập phục hồi. [Manifest và thứ tự rollback](../../release/v1/p04-serving.json)

### 6. Issue Register và quyết định bàn giao

| Issue / gate | Trạng thái | Tiêu chí còn lại |
|---|---|---|
| P04-01 · G03 | PARTIAL | Đối soát SID đã xong trong cửa sổ công bố. Cần corpus có nhãn đúng revision và điểm quan sát để nghiệm thu thêm rule. Packet drop hiện UNVERIFIED. |
| P04-02 · Rule-only, TTL, bảo vệ admin, NAT | CLOSED trong phạm vi đã kiểm | Các test, commit và action trong CP2–CP4 ở trên. |
| P04-03 · G07 public HTTPS | OWNER_VERIFICATION_REQUIRED | Owner dùng một kết nối thử công khai riêng do mình kiểm soát và một đường quản trị độc lập. Ghi nhận HTTPS trước/trong/sau Block, Unblock và TTL, đối chiếu DB, kernel, audit cùng tính liên tục của đường quản trị. |
| P04-04 · G07 Auto Ban | BLOCKED, 0 luật được phép | Nghiệm thu producer và attribution tới target cho ít nhất một rule đã nằm trong policy. Cần đường thực thi tự động phù hợp được phê duyệt và kiểm chứng trên AWS với cơ chế dừng và khôi phục. Bằng chứng public Manual chỉ đóng phần Manual. |
| G06, G10–G11, G13, G15 | OPEN | Giữ nguyên giới hạn về nhãn AI, tải/độ ổn định, bản sao độc lập/khôi phục và Stable Release. |

Owner có thể nhận phạm vi Manual hiện tại để chuyển giao UI/UX; giao diện phải duy trì riêng decision, action được cấp quyền, kết quả worker và kernel quan sát. Nếu Owner yêu cầu Auto Ban công khai trước khi nhận bàn giao, G07 tiếp tục chặn điều kiện đó. Thứ tự phase mới đã được bổ sung vào bản Master Plan trên nhánh v1. [Master Plan, mục 18](../../WEBSENTINEL_V1_MASTER_PLAN.md#18-proposed-master-engineering-plan)

```text
CP1_STATUS = AWS_VERIFIED_FIXED_WINDOW
CP2_STATUS = RULE_ONLY_AND_ADVISORY_VERIFIED
CP3_STATUS = AWS_VERIFIED_PRIVATE_PEER
CP4_STATUS = AWS_DEPLOYED_VERIFIED_PUBLIC_GATE_OPEN

SURICATA_SINGLE_SID_ROOT_CAUSE = SYN_ONLY_INGRESS_AND_ZERO_HTTP_TRANSACTIONS_IN_WINDOW
DETECTION_HEALTH_STATUS = SCOPED_VERIFIED_G03_OPEN
RULE_ONLY_DECISION_STATUS = VERIFIED_INDEPENDENT_OF_AI
HYBRID_POLICY_STATUS = VERIFIED_SCOPED_V2_1
AI_ADVISORY_STATUS = R37_ADVISORY_ONLY
CLIENT_ATTRIBUTION_STATUS = VERIFIED_FOR_SAMPLED_TRANSACTION_PUBLIC_AUTO_TARGET_UNVERIFIED

BLOCK_UNBLOCK_STATUS = AWS_PRIVATE_HTTPS_VERIFIED
TTL_STATUS = MANUAL_60_EXPIRY_AND_86400_ADMISSION_VERIFIED_AUTO_900_INACTIVE
PREVENTION_SAFETY_STATUS = SCOPED_VERIFIED_G07_OPEN
KERNEL_ENFORCEMENT_STATUS = AWS_PRIVATE_NAMESPACE_VERIFIED
PUBLIC_ENFORCEMENT_STATUS = OWNER_VERIFICATION_REQUIRED
AUTO_BLOCK_EFFECTIVE_STATUS = FALSE_ZERO_AUTHORIZED_RULES

AWS_DEPLOYMENT_STATUS = DEPLOYED_AND_VERIFIED
FINAL_SERVING_VERSION_VERIFIED = TRUE
FINAL_SERVING_COMMIT = 2c1d8013ba9c1528e079f0422f5417b8f47ada56

REMAINING_ISSUES = P04-01_P04-03_P04-04_AND_PRIOR_RELEASE_GATES
PHASE_PREVENTION_FINAL_STATUS = READY_FOR_OWNER_ACCEPTANCE
OWNER_ACCEPTANCE_REQUIRED = YES_PUBLIC_HTTPS_AND_MANUAL_SCOPE_HANDOFF
UI_UX_PHASE_READINESS = READY_AFTER_OWNER_ACCEPTS_MANUAL_SCOPE
NEXT_PROMPT = OWNER_ACCEPTANCE_P04
```

## P04-FINAL-FIX · nghiệm thu AWS ngày 02/12/2026

**Candidate đang phục vụ là d7e236a.** Detection và Unified Evidence được nghiệm thu trong các phạm vi dưới đây. Prevention thủ công có bằng chứng kernel trên peer riêng. AUTO_BLOCK đang tắt do chưa có quyền tự động đã nghiệm thu. [Serving manifest](../../release/v1/p04-final-fix-serving.json)

### 1. Phân bố cảnh báo và mẫu số Suricata

Từ 09:48 UTC ngày 01/12 đến trước 09:48 UTC ngày 02/12, NGINX và Student Audit đều có **0 request Student API** ở log nguồn và PostgreSQL. Tổng, eligible và out-of-scope đều bằng 0. EVE và DB ghi 50 cảnh báo TCP SID 1000001, 0 HTTP. Capture ingress chỉ lấy SYN tới dịch vụ công khai. HTTP giải mã thuộc leg Student nội bộ đã cấu hình. Tỷ lệ coverage của cửa sổ này không xác định. Hai cohort sau triển khai lần lượt có **3/3 và 1/1** request eligible, đúng một giao dịch EVE và một kết quả MATCHED mỗi request, 0 thiếu, 0 ngoài phạm vi. Proxy dùng User-Agent cố định trên leg này, xác minh 4/4 EVE. Tín hiệu UA gốc thuộc điểm quan sát NGINX. Đây là giới hạn áp dụng cho nhóm luật UA.

Sensor trước đó tắt thống kê. CP1 bật tổng AF_PACKET có cả giá trị 0, lấy mẫu 60 giây và thêm rotation cho stats.log. Sau restart sensor, mẫu 15:52:35 UTC ghi 463 kernel packets, 0 kernel drops, 13 HTTP flows cộng dồn của generation. Mất gói trong cửa sổ cũ vẫn UNVERIFIED. [Cohort gốc và thống kê](../../release/v1/p04-fix-detection.json)

### 2. Validation 59 luật

| Nguồn | Phạm vi đã kiểm | Giới hạn |
|---|---|---|
| Suricata · 27 loaded | Ba PCAP tổng hợp có provenance, Suricata 8.0.3. Hai fixture metadata HTTP sinh đúng hai SID và severity đã định, control có HTTP và 0 alert. EVE qua collector, PostgreSQL, API quyền viewer và AlertDetail trong browser cục bộ. TCP SID 1000001 có bằng chứng AWS trước đó. | Hai luật HTTP đạt ENGINE_VALIDATED và PIPELINE_VALIDATED trong fixture. 24 luật HTTP còn lại thiếu dương tính cùng revision. Corpus độc lập còn thiếu. |
| NGINX · 13 compiled | SCANNER_UA có producer → API → DOM và SSE trên AWS. Có 5 định danh từng quan sát. Bằng chứng fixture của các luật khác giữ nguyên theo tầng trong matrix. | Một kiểm thử lành tính kiểm tra đúng phạm vi UA. |
| Student Audit · 19 compiled | 19 fixture canonical đã qua collector → DB → API, hai định danh có quan sát giữ lại. Ghi log Java của bốn request mới đã được đối chiếu tới DB. | Nghiệm thu hợp đồng producer theo request chưa đủ để xác nhận điều kiện kích hoạt từng luật. |

Registry phục vụ trả 27/13/19, có 0 luật được phép Auto Ban. Ruleset, severity và ngưỡng giữ nguyên. G03 còn mở. [Rule Validation Matrix](../../release/v1/p03-final-rule-matrix.json)

### 3. Producer, schema và pipeline

Java exporter ghi ba giá trị socket thành literal null. Candidate lấy remote port và local address/port từ servlet trước forwarded-header filter, giữ peer thật và schema 1.0. Chỉ sáu class thay đổi trong 494 entry của JAR. Bản ghi #3471 vẫn có null lịch sử đúng nghĩa. API cũ cũng truy vấn cảnh báo liên quan theo IP, cho phép các request khác nhau xuất hiện cạnh nhau. Projection mới ràng buộc proof/receipt hiện hành, generation, flow, TX, đúng nguồn và đủ tính duy nhất. Bằng chứng mâu thuẫn không cấp liên kết điều tra đã xác minh. Hybrid trước đây trả cả proposal ngoài request khi dùng bộ lọc ID, nay lọc proposal và projection theo đúng request.

### 4. Unified Evidence và dữ liệu mới

Ở lần triển khai đầu, ba request có đủ ba nguồn, kết quả SCORED và persisted/API, gồm NGINX #208 và Student #3482–3484. Trên bản cuối, một request mới nối đúng Suricata HTTP #3519, Student #3520 và NGINX #210. Hash của tuple servlet và sensor đối chiếu từ log gốc tới HTTPS. Browser đối chiếu các trường display, TX dạng text, signed client, provenance, model/version, score/threshold, Rule và Hybrid ALERT. Execution History của giao dịch này rỗng. TCP #205 giữ FLOW_CONTEXT và không có Verified Client IP. NGINX lịch sử #204 còn proof. Student Alert #46 chỉ có chứng cứ cho request kích hoạt; Client IP của chủ thể tổng hợp vẫn UNVERIFIED ở API và DOM. [Field Coverage Matrix](../../release/v1/p03-final-fix-field-coverage.md)

### 5. Prevention và Issue Register

| Issue | Trạng thái thực tế | Điều kiện đóng |
|---|---|---|
| P04-01 / G03 · chất lượng luật | PARTIAL. Đã đóng thiếu mẫu số và thiếu telemetry cho các generation mới. | Corpus độc lập có quyền sử dụng, dương và đối chứng, revision và observation point phù hợp. |
| P04-03 / G07 · HTTPS công khai | BLOCKED. P04 có 5/5 action Manual thành công trên peer namespace. Lần này HTTPS peer trả 200, API/DB/kernel khớp trạng thái rỗng. | Owner dùng kết nối thử công khai do mình kiểm soát và đường khôi phục độc lập, giám sát Block/Unblock/expiry. |
| P04-04 / G07 · Auto Ban | BLOCKED. Profile MANUAL, 0/59 rule đủ quyền. Harness canary cũ yêu cầu socket, peer và attestation khác. EC2 hiện tại thiếu attestation đó. Fixture kiểm tra duplicate, lỗi, expiry, RBAC và phục hồi. TTL tự động 900 giây mới có bằng chứng contract. | Cần ít nhất một rule được duyệt với producer-to-target đã xác minh và actuator AUTO có quyền trong phạm vi kiểm soát. Chạy vòng đời 900 giây và xác minh khôi phục trước khi xét phạm vi công khai. |
| P04-FIX · socket, ghép bằng chứng, Hybrid filter | CLOSED trong phạm vi fixture và cohort AWS đã ghi | Các commit CP2/CP4 có trong manifest. |

Rule-only tiếp tục đánh giá độc lập. Hybrid chọn MAX trên trọng số Rule liên kết. R37 URI100 chỉ Advisory, tối đa ALERT, threshold 0.7664756774902344. TTL Manual 60–86.400 giây. Tại readback cuối lúc 16:08:54 UTC có 0 pending action/proposal, 0 lease DB còn hiệu lực, 0 phần tử kernel. [Bằng chứng CP3](../../release/v1/p04-fix-prevention.json)

### 6. Phiên bản AWS và regression

Lúc 15:53:17 UTC, Security PID 714381 chạy binary SHA-256 `341c40d3ed3bf68b4cf20e9027861540c62eca5217be4ae2ed87e36d82d70a30`. Student PID 713097 mở đúng inode JAR SHA-256 `696a0e21517d0e176eb93cc03b51cbcbdee2237038e97050d75d0927f1811aaa` từ CP2. Lần deploy cuối chỉ thay Security binary/assets. Hai website khớp hash HTTPS, tám service active, ledger Security 1–22, Student V1–V2. Manifest chứa effective config, model, ruleset và thứ tự khôi phục hai bộ drop-in. Đã kiểm tra Student login/logout, bốn API từ chối truy cập ẩn danh, SSE resync và alert.created. Regression có 11 test Java, 19 frontend và các nhóm Rust/PostgreSQL 14, 15, 13 test có chồng lặp. Các lượt có hai harness được ghi riêng theo tên test trong manifest.

### 7. Bàn giao

Owner có thể chấp nhận phạm vi Manual đã kiểm trên peer riêng để chuyển UI/UX, hoặc giữ G07 là điều kiện cho tới khi nghiệm thu công khai. Chưa có quyết định nhận phạm vi này. G06, G10, G11, G13 và G15 giữ trạng thái mở theo các bằng chứng chất lượng AI độc lập, tải/ổn định, khôi phục ngoài host và Stable Release.

```text
CP1_STATUS = ACCEPTED_SCOPED
CP2_STATUS = ACCEPTED_SCOPED
CP3_STATUS = PARTIAL
CP4_STATUS = ACCEPTED_SCOPED

SURICATA_SINGLE_SID_ROOT_CAUSE = PUBLIC_SYN_ONLY_AND_ZERO_ELIGIBLE_STUDENT_REQUESTS_IN_ORIGINAL_WINDOW
SURICATA_HTTP_COVERAGE_STATUS = AWS_3_OF_3_AND_1_OF_1_EXACT_NATIVE_HTTP
SURICATA_PACKET_LOSS_VISIBILITY = CURRENT_GENERATION_VERIFIED_HISTORICAL_UNVERIFIED
SURICATA_RULE_VALIDATION_STATUS = 27_LOADED_2_HTTP_ENGINE_PIPELINE_DOM_VALIDATED_OFFLINE_G03_OPEN
NGINX_RULE_VALIDATION_STATUS = 13_COMPILED_1_AWS_PRODUCER_TO_DOM_SCOPED
STUDENT_RULE_VALIDATION_STATUS = 19_COMPILED_19_DOWNSTREAM_FIXTURES_PRODUCER_VALIDATION_PENDING
DETECTION_PIPELINE_STATUS = ACCEPTED_SCOPED

STUDENT_AUDIT_PRODUCER_STATUS = SERVING_JAR_AND_FRESH_JSONL_VERIFIED
STUDENT_AUDIT_SCHEMA_STATUS = ADDITIVE_1_0_SOCKET_FIELDS_VERIFIED
LEGACY_LOG_COMPATIBILITY_STATUS = VERIFIED_ON_RETAINED_RECORDS

SURICATA_DETAIL_STATUS = ACCEPTED_SCOPED_HTTP_AND_FLOW_CONTEXT
NGINX_DETAIL_STATUS = ACCEPTED_SCOPED
STUDENT_AUDIT_DETAIL_STATUS = ACCEPTED_SCOPED
AI_DETAIL_STATUS = ACCEPTED_SCOPED_R37
UNIFIED_EVIDENCE_STATUS = ACCEPTED_SCOPED
CLIENT_ATTRIBUTION_STATUS = VERIFIED_FOR_SIGNED_TRANSACTIONS
FALSE_JOIN_REGRESSION_STATUS = TARGETED_REGRESSION_PASSED
FRESH_DATA_VERIFICATION_STATUS = AWS_4_OF_4_ACROSS_TWO_RELEASE_WINDOWS

RULE_ONLY_PREVENTION_STATUS = ACCEPTED_SCOPED
HYBRID_POLICY_STATUS = MAX_RULE_RISK_VERIFIED
AI_ADVISORY_STATUS = R37_MAX_ALERT
MANUAL_PREVENTION_STATUS = ACCEPTED_SCOPED_PRIVATE_AWS_PEER
AUTO_BAN_POLICY_STATUS = ZERO_OF_59_AUTHORIZED
AUTO_BAN_NAMESPACE_STATUS = BLOCKED_MANUAL_PROFILE
AUTO_BAN_PUBLIC_STATUS = BLOCKED_AUTHORIZATION_AND_PUBLIC_ACCEPTANCE
AUTO_BAN_TTL_STATUS = 900_SECONDS_CONTRACT_AWS_AUTO_EXPIRY_UNVERIFIED
PREVENTION_SAFETY_STATUS = FAIL_CLOSED_VERIFIED_SCOPED

AUTO_BLOCK_FINAL_STATE = false
AUTO_BLOCK_DISABLED_REASON = DISABLED_PENDING_AUTHORIZATION
REMAINING_PREVENTION_BLOCKERS = P04-03_PUBLIC_PATH_AND_P04-04_AUTO_AUTHORITY

AWS_DEPLOYMENT_STATUS = DEPLOYED_VERIFIED
FINAL_SERVING_VERSION_VERIFIED = TRUE
FINAL_SERVING_COMMIT = d7e236a36ba34417654a6b327407a2620fad32f0

REMAINING_FIXABLE_ISSUES = NONE_IDENTIFIED_IN_TESTED_SCOPE
REMAINING_EXTERNAL_BLOCKERS = INDEPENDENT_CORPUS_AND_AUTHORIZED_PREVENTION_ACCEPTANCE
OPEN_RELEASE_GATES = G03,G06,G07,G10,G11,G13,G15
P04_FINAL_FIX_STATUS = ACCEPTED_SCOPED
UI_UX_PHASE_READINESS = READY_AFTER_OWNER_ACCEPTS_SCOPED_PREVENTION
NEXT_PROMPT = OWNER_ACCEPTANCE_P04
```

## P04-AUTO-VERIFY-AND-CLOSURE · bàn giao ngày 03/12/2026 (UTC+7)

**Đã nghiệm thu Auto Ban cho một fixture NGINX SQLI trên peer namespace hiện hữu, bằng chính binary đang phục vụ.** Owner chấp nhận hoãn nghiệm thu HTTPS công khai. Candidate AWS là `dd9ffce02c8c8e8de41fd22b7968543f2d450ac4`. [Manifest, audit, readback và kết quả kiểm thử](../../release/v1/p04-auto-closure-serving.json)

### 1. JSON và Hybrid

| Mẫu | Kết quả trên AWS |
|---|---|
| TCP SYN #211 | Profile capture chung từng khiến JSON hiển thị post_proxy=true cả trên ingress vật lý. Projection hiện trả false tại interface ingress đã cấu hình. Verified Client IP vẫn null. Bản ghi HTTP nội bộ #3519 vẫn trả true. Dữ liệu nguồn và policy attribution được bảo toàn. |
| Alert #210 / Audit #3520 | Worker ghi ba phiên bản của quyết định. Hai phiên bản đầu còn fresh, phiên bản lúc 15:54:00 UTC có STALE sau khoảng 122 giây. Khi mở Detail, API đọc phiên bản đã lưu. Hai lý do về attribution và freshness là veto đối với proposal chặn. Hybrid vẫn là ALERT. |
| Privacy | Session HMAC có mặt trong canonical nội bộ #3520. API investigation và các chuỗi JSON lồng nhau đã lọc trường này trước khi trả cho browser. Cùng hàm projection phục vụ admin và viewer. Không ghi giá trị HMAC vào manifest. |
| Protocol / instance | #3519 ghi TCP của EVE, #3520 ghi HTTP tại servlet. NGINX #210 ghi TCP và instance local theo identity của collector khi SECURITY_SENSOR_ID không đặt. Student dùng producer instance aws-r47. Các tên thuộc những observation point khác nhau. Giữ tương thích lịch sử và khóa dedup. |
| Role | Student #3515 có phiên đăng nhập, role ADMIN, HTTP thành công, khớp DB/API. #3520 là CSRF ẩn danh, role null. |

**Backlog P05.** Hiển thị riêng giao thức mạng và giao thức ứng dụng, nhãn instance/điểm quan sát và nguyên nhân thiếu dữ liệu. Phân biệt thời gian sự kiện và thời điểm worker đánh giá lại. Hiển thị múi giờ thống nhất, giữ UTC phục vụ đối soát và gộp các section JSON lặp.

### 2. Auto Ban trên kernel

Candidate sử dụng parser metadata NGINX và PolicyEngine Rule-only. Operator đưa tín hiệu SQLI có nhãn từ thư mục root vào tiến trình đang phục vụ. Mẫu chạy qua bộ ghi action với source AUTO_PEER_TEST và không tạo security_alert. SID 1000002 nằm ngoài bài thử đã chọn. Quyền Auto Ban công khai vẫn bằng 0.

Actuator kiểm namespace inode, cặp veth và peer của socket UNIX. Kernel rule chỉ áp dụng OUTPUT của namespace ws-c2-peer, đúng cặp địa chỉ riêng và cổng TCP/443. Trong chế độ thử, AUTO_BLOCK=true, capability dành cho peer được bật và đường manual public bị khóa đối với tiến trình này. ENFORCEMENT_MODE vẫn có giá trị MANUAL để khóa đường AUTO tổng quát. Từng thao tác BLOCK kiểm safelist, địa chỉ host và peer của các phiên admin trước khi áp dụng.

| Bước | Audit và kernel | Kiểm chứng kết nối |
|---|---|---|
| Admission 900 giây | Action #22 SUCCESS. Deadline DB đúng 900 giây từ admission. Khi nạp kernel, timeout còn 898 giây do thời gian chuyển lệnh. | Peer chuyển từ HTTPS 200 sang timeout. Hai website công khai trả 200 và SSM đọc được trạng thái. |
| Replay và restart Security | Gửi lại cùng receipt và đổi PID từ 721740 sang 721965. Cùng hash binary, cùng action #22 và deadline. TTL còn lại giảm từ 896 xuống 884 giây. | Peer tiếp tục timeout, API trả DB/kernel SYNCED. |
| Unblock | #23 SUCCESS, DB và set riêng cùng rỗng. | Peer trở lại HTTPS 200. |
| Tự hết hạn | #24 SUCCESS, lease đối chứng 60 giây. Kernel xóa phần tử khi hết hạn. DB ghi inactive sau deadline 0,339 giây, trước khi tắt thử nghiệm. API đối soát DB/kernel rỗng. | Peer timeout khi lease còn hiệu lực và tự trở lại HTTPS 200. Lease #22 đã được giải phóng chủ động trước hạn. |

### 3. Vận hành và tắt thử nghiệm

Trên EC2, với cửa sổ thử được Owner phê duyệt và SSM độc lập, bật bằng `sudo /opt/websentinel-v1/dd9ffce/peer_acceptance.sh on`. Sau khi dịch vụ khởi động lại, đăng nhập Security Web từ đường quản trị riêng rồi dùng `sudo /opt/websentinel-v1/dd9ffce/peer_acceptance.sh ban`. Các lệnh `unblock` và `expiry-control` chỉ áp dụng cho peer này. Tắt và thu hồi phạm vi bằng `sudo /opt/websentinel-v1/dd9ffce/peer_acceptance.sh off`. Có timer tự disarm sau 22 phút. [Lệnh vận hành](../../security-web/deploy/aws-r48/peer_acceptance.sh)

Sau lệnh off, AWS trả AUTO_BLOCK=false, MANUAL. Receipt, socket, override runtime và bảng nft riêng đã được gỡ. Host set có 0 phần tử. DB có 0 lease active, 0 pending job và 0 proposal chờ. Lý do tắt là **DISABLED_AFTER_VERIFIED_ACCEPTANCE**, phạm vi private peer.

### 4. Serving readback và regression

Lúc **00:17:42 ngày 03/12/2026 (UTC+7)**, Security PID 722619 chạy SHA-256 `dffcf04ebdda6704d73bb4eb2c6c7a8f756f82947350177b89729e8ce297f020`. Readback bàn giao lúc 06:32:46 ngày 03/12/2026 (UTC+7) xác nhận cùng binary, tám service active, 0 lease, 0 kernel entry và 0 pending job. Ledger Security 1–22 và Student V1–V2. Assets HTTPS hai website khớp manifest trước đó. JAR Student và frontend sử dụng artifact đã nghiệm thu. Đã kiểm lại R37 SCORED, threshold 0.7664756774902344, evidence VERIFIED và Hybrid ALERT sau khi tắt thử nghiệm. Regression đạt 10 Rust/PostgreSQL và 5 actuator. [Mã worker](../../security-web/src/peer_acceptance.rs) · [Bằng chứng runtime](../../release/v1/p04-auto-closure-serving.json)

### 5. Gate và nghiệm thu 4G của Owner

G03, G06, G07 public, G10–G11, G13 và G15 tiếp tục mở. Để nghiệm thu Manual công khai, Owner giữ một phiên SSM và một phiên admin từ đường khác. Dùng một IPv4 4G do Owner kiểm soát độc quyền, đã xác minh không chung NAT với người khác hoặc đường quản trị. Ghi HTTPS 200 trước khi chặn; dùng Manual Block TTL 60 giây, ghi action ID, xác nhận timeout từ 4G và đường quản trị vẫn truy cập được. Chờ hết hạn rồi ghi HTTPS 200, DB/kernel rỗng và audit. Nếu cần thử Unblock sớm, dùng một lease riêng và đối chiếu trước/sau. Khi chưa có IP thử đáp ứng điều kiện này, G07 public tiếp tục mở.

```text
CP1_STATUS = ACCEPTED
CP2_STATUS = AWS_DEPLOYED_VERIFIED
CP3_STATUS = ACCEPTED_SCOPED
JSON_SEMANTIC_PRIVACY_STATUS = VERIFIED
HYBRID_REASON_STATUS = STORED_REEVALUATION_VERIFIED
AUTO_BAN_TESTED_RULES = NGINX_SQLI_LABELED_FIXTURE
AUTO_BAN_NAMESPACE_KERNEL_STATUS = VERIFIED_PRIVATE_PEER_ONLY
AUTO_BAN_TTL_900S_ADMISSION_STATUS = VERIFIED_DB_KERNEL_RESTART
AUTO_BAN_EXPIRY_MECHANISM_STATUS = VERIFIED_60S_NATURAL_EXPIRY
AUTO_BLOCK_FINAL_STATE = false
AUTO_BLOCK_DISABLED_REASON = DISABLED_AFTER_VERIFIED_ACCEPTANCE_PRIVATE_PEER
PUBLIC_ENFORCEMENT_STATUS = OWNER_4G_ACCEPTANCE_DEFERRED
FINAL_CANDIDATE_EVIDENCE_VALIDITY = VERIFIED_ON_SERVING_BINARY
AWS_DEPLOYMENT_STATUS = DEPLOYED_VERIFIED
FINAL_SERVING_COMMIT = dd9ffce02c8c8e8de41fd22b7968543f2d450ac4
NEXT_PROMPT = P05_UI_UX_REDESIGN
```

## P05 — Security Web UI/UX Redesign · 03/12/2026 (UTC+7)

1. **Giao diện.** Shell phong cách Fluent/SOC dùng token chung cho Đăng nhập, Tổng quan, Cảnh báo, Audit ứng dụng, AI, IP bị chặn, Nhật ký thao tác, Luật phát hiện và Trạng thái hệ thống. Hybrid nằm trong ngăn điều tra. Sáng/Tối áp dụng trước khi React hiển thị, theo lựa chọn đã lưu hoặc chế độ hệ thống ở lần đầu. Tổng quan dùng KPI, biểu đồ và số liệu pipeline từ API. Top Bar hiện profile Prevention và DB/Firewall sync. Khi status API thiếu cờ AUTO_BLOCK, giao diện hiển thị **Chưa xác minh**.
2. **Ngăn điều tra.** Cảnh báo, Audit và AI dùng chung bốn tab cho quan sát trực tiếp, bằng chứng liên kết, Hybrid/Prevention và JSON. Chromium đối chiếu #211 TCP theo flow với Verified Client IP không áp dụng, #210 có căn cứ SIGNED_REQUEST_TRANSACTION và timestamp worker độc lập, #3520 có giao thức ứng dụng HTTP và vai trò để trống, #3515 có vai trò ADMIN, #46 theo phạm vi tổng hợp và một chi tiết AI theo Request ID. Giá trị thiếu có nhãn theo trạng thái DTO. Trường null thiếu metadata dùng dấu gạch. Thời gian hiển thị UTC+7 với timestamp gốc ở chi tiết và tooltip. JSON giữ nguyên text để sao chép số 64-bit. Transaction ID bằng 0 có regression riêng. Alert Search hỗ trợ mã luật/IP và khoảng thời gian. Lọc endpoint dùng Audit ứng dụng theo hợp đồng API hiện hành.
3. **An toàn.** Admin mở form chặn thủ công qua điều kiện quyền và trạng thái hiện hữu. Prefill cần bằng chứng quy thuộc VERIFIED khớp IP ứng viên. Chromium xác nhận các preset 60, 900, 3.600 và 86.400 giây. AI lấy phiên bản, điểm và ngưỡng từ DTO, hiển thị ngưỡng R37 `0.7664756774902344`, toán tử `>` và giới hạn tư vấn ALERT. Lịch sử tách quyết định, thao tác, kết quả và xác minh hiệu lực. Danh sách hiện tại nhận thông tin đối chiếu kernel qua API. Các lượt nghiệm thu UI chỉ thao tác form và đọc trạng thái.
4. **Nghiệm thu.** Node test hiện có 19/19, Vitest mới 9/9. Chromium qua HTTPS mở cả 8 màn hình ở 1920×1080, 1366×768, 390×844 trên hai theme. Luồng bình thường có 0 lỗi console/JavaScript và 0 tràn ngang trang. Kiểm bàn phím chuyển tab, Escape và khôi phục focus. SSE tạo 2 kết nối và nhận 2 frame resync, 25 hàng trước/sau đều duy nhất. Kiểm CSV và các trạng thái loading, empty, 503 và mất kết nối trong trình duyệt. Tương phản thấp nhất của các cặp màu chữ đo được là 5,28:1 ở Sáng và 5,70:1 ở Tối. Student Web HTTP 200, Security API ẩn danh HTTP 401. Ảnh đã che nội dung điều tra và tài khoản. Bản trước có giao diện tối, bản sau có hai theme. [Ảnh trước](evidence/p05/before) · [Ảnh sau](evidence/p05/after)
5. **Serving và chuyển giao.** EC2 stage JS/CSS và bootstrap theme, sau đó thay HTML bằng đổi tên nguyên tử. Bản HTML cũ và các assets hashed cũ tạo đường rollback. Năm file qua HTTPS đều khớp SHA-256. Đo trước/sau ghi nhận cùng 8 PID active, Security PID `722619` và binary `dd9ffce`, Student JAR, R37 ONNX, Suricata ruleset, ledger Security 1–22/Student V1–V2, MANUAL và AUTO_BLOCK=false. Có 0 lease, 0 phần tử kernel và 0 action đang chờ. P05 đủ điều kiện bàn giao P06. G03, G06, G07 public, G10–G11, G13 và G15 giữ mở. [Manifest và rollback](../../release/v1/p05-ui-serving.json)

```text
CP1_STATUS = ACCEPTED
CP2_STATUS = ACCEPTED
CP3_STATUS = AWS_HTTPS_AND_BROWSER_VERIFIED
DESIGN_SYSTEM_AND_THEME_STATUS = VERIFIED_BOTH_THEMES
UNIFIED_INVESTIGATION_UI_STATUS = VERIFIED_FOUR_SOURCES
P04_PRESENTATION_BACKLOG_STATUS = VERIFIED_ON_AWS_SAMPLES
PREVENTION_AND_AI_UI_SAFETY_STATUS = VERIFIED_SCOPED
FRONTEND_TESTS_STATUS = 19_LEGACY_PLUS_9_VITEST_PASSED
AWS_ASSETS_DEPLOYED_AND_VERIFIED = TRUE
BACKEND_AND_PREVENTION_UNCHANGED = VERIFIED
FINAL_SERVING_COMMIT = daaf03faee2f3d7e405c2847c1310107af9136e7 (UI), dd9ffce02c8c8e8de41fd22b7968543f2d450ac4 (Rust)
NEXT_PROMPT = P06_AI_ROOT_CAUSE_ANALYSIS
```

## P05-UX-FINAL-REFINEMENT · 03/12/2026 (UTC+7)

- **Điều hướng và bộ lọc.** Sidebar có đúng 7 mục. Cảnh báo và Nhật ký giám sát có 4 card Suricata xanh dương, NGINX tím, Student Audit xanh lá, AI bạc/xám than. Tên nguồn, badge và biểu đồ dùng chung token màu ở cả hai theme. Bộ lọc nâng cao đóng mặc định. Card, URL, chip và kết quả cùng trạng thái bộ lọc đã áp dụng. Đường dẫn AI/Audit cũ điều hướng sang Nhật ký giám sát. CSV xuất trang hiện tại.
- **API chỉ đọc.** Nhật ký hợp nhất canonical events với biên nhận của model đang phục vụ. PostgreSQL đếm theo nguồn, sắp xếp và phân trang trong cùng snapshot. Đối soát 24 giờ trước triển khai ghi nhận 131 bản ghi (45 Suricata, 30 NGINX, 32 Student Audit, 24 AI) và 24 cảnh báo độc lập. Hai trang 25 dòng không giao nhau. Cảnh báo dùng bản ghi đã lưu và AWS có 0 AI Advisory Alert trong tập được phép hiển thị. API chi tiết, định dạng trả về cũ và middleware phân quyền tiếp tục phục vụ. Các bộ lọc hiện giới hạn theo trường được API hỗ trợ ở từng nguồn.
- **Điều tra và vận hành.** Drawer mở rộng, thích ứng theo nguồn và giữ bốn tab. #224 ưu tiên kết nối TCP. #210 ưu tiên HTTP và nhóm vai trò IP theo giá trị. #46 đưa tổng hợp hành vi lên đầu. #3520 để trống vai trò khi DTO thiếu giá trị, #3515 hiển thị ADMIN. AI dùng bảng và chi tiết rút gọn, giữ nguyên điểm, ngưỡng, trạng thái và bằng chứng liên kết. Timestamps hiển thị DD/MM/YYYY HH:mm:ss theo UTC+7 kèm UTC gốc phục vụ đối soát. Top Bar có Manual Block, Auto Ban, DB/Firewall và Realtime. Trang IP bị chặn bỏ mô tả địa chỉ kiểm thử, giữ workflow Admin và TTL mặc định 60 giây.
- **Nghiệm thu AWS.** 19 legacy test, 16 Vitest và hai ca Rust auth đạt. Chromium dùng Admin trên AWS, kiểm API ẩn danh HTTP 401 và luồng bình thường có 0 lỗi console/JavaScript. Guard viewer được kiểm trong regression của UI. Đã kiểm Sáng/Tối tại 1920×1080, 1366×768 và 390×844. Sửa tràn trang do track bảng trên viewport hẹp bằng một lượt cập nhật assets. Lượt cuối kiểm lại Drawer, 2 SSE resync, phân trang, CSV, loading/empty/error và mẫu dữ liệu thật. Student Web trả HTTP 200. [Ảnh giao diện AWS](evidence/p05-ux-final)
- **Serving và rollback.** EC2 phục vụ frontend `abcb919` và Security API `b54b871` (PID `781489`). Năm file HTTPS đều khớp SHA-256. Chỉ Security Web cần restart khi đổi binary; lượt chỉnh viewport chỉ thay assets. Runtime xác nhận 8 service active, Student JAR, Suricata ruleset, ONNX R37, ngưỡng 0.7664756774902344 và ledger Security 1–22/Student V1–V2 giữ nguyên. MANUAL, AUTO_BLOCK=false, 0 lease, 0 kernel entry, 0 tác vụ đang chờ. Đã xác minh SHA-256 của HTML và executable rollback. [Manifest và thứ tự rollback](../../release/v1/p05-ux-final-serving.json)
- **Chuyển giao.** Nghiệm thu kỹ thuật theo phạm vi trên đã đạt. Owner xem và duyệt giao diện trước khi chuyển phase. G03, G06, G07 public, G10–G11, G13 và G15 vẫn mở.

```text
CP1_STATUS = ACCEPTED
CP2_STATUS = ACCEPTED
CP3_STATUS = AWS_BROWSER_VERIFIED
SIDEBAR_7_ITEMS_STATUS = VERIFIED
UNIFIED_ALERTS_AND_LOGS_STATUS = VERIFIED_SEPARATE_DATASETS
FOUR_SOURCE_CARDS_AND_FILTER_STATUS = VERIFIED
SOURCE_SPECIFIC_INVESTIGATION_STATUS = VERIFIED_AWS_SAMPLES
AI_SIMPLIFIED_PRESENTATION_STATUS = VERIFIED_OBSERVATION_NO_ADVISORY_ALERT_FOUND
TOP_BAR_AND_IP_BLOCK_UI_STATUS = VERIFIED_EFFECTIVE_RUNTIME
BACKEND_CHANGE_SCOPE = READ_ONLY_LIST_FILTER_COUNT_STATUS
REGRESSION_STATUS = 19_LEGACY_16_VITEST_2_RUST_PASSED
AWS_DEPLOYMENT_STATUS = DEPLOYED_AND_VERIFIED
FINAL_SERVING_VERSION = abcb919 (UI), b54b871 (Rust)
P05_FINAL_TECHNICAL_STATUS = ACCEPTED
OWNER_UI_UX_ACCEPTANCE = PENDING_OWNER_REVIEW
NEXT_PROMPT = OWNER_UI_UX_ACCEPTANCE_P05
```

## P05-RELATED-ACTIVITY-FINAL · 03/12/2026 (UTC+7)

- **Drawer năm tab.** Hoạt động liên quan nằm giữa Bằng chứng liên kết và Hybrid & Prevention trên cả Cảnh báo lẫn Nhật ký giám sát. Sidebar vẫn có 7 mục. Tab mới tải khi được mở, tra cứu đúng IP quan sát hoặc client đã xác minh theo DTO, mặc định 24 giờ và hỗ trợ 1 giờ/7 ngày. Bốn card nguồn áp dụng số đếm và lọc theo cùng phạm vi. Quay lại mở đúng bản ghi trước trong một Drawer. Xem tất cả chuyển bộ lọc và snapshot sang trang tương ứng.
- **Ngữ nghĩa bằng chứng.** #226 có FLOW_CONTEXT và thiếu giao dịch HTTP liên kết, nên Bằng chứng liên kết giải thích phạm vi kết nối mạng và chỉ đến tab phù hợp. #210 giữ bằng chứng giao dịch đã xác minh. #46 hiển thị thiếu IP phù hợp để tra cứu. Nhật ký cùng IP dùng cho ngữ cảnh điều tra. Correlator, Unified Evidence, Hybrid và Prevention giữ contract hiện hữu.
- **API đọc và đối soát.** Hai API danh sách hiện hữu nhận IP chính xác cùng định danh bỏ qua theo nguồn/loại dữ liệu. So khớp trường client hoặc nguồn mạng đã lưu, loại bản ghi đang mở trước khi đếm và phân trang. Truy vấn PostgreSQL 7 ngày theo IP nguồn của #226 ghi nhận 23 cảnh báo và 467 nhật ký trước khi loại bản ghi mẫu ở từng loại. Phân trang giữ thứ tự và snapshot, hai trang không trùng. Window bị giới hạn tối đa 7 ngày. [Manifest và số liệu](../../release/v1/p05-related-activity-serving.json)
- **Nghiệm thu AWS.** 19 Node test, 22 Vitest (6 mới) và một ca Rust targeted đạt. Chromium kiểm #226, #210, Student Audit #3520 và biên nhận AI của cùng request ở Sáng/Tối, desktop 1366×768 và màn hình hẹp 390×844. Đã kiểm tải khi mở tab, kết quả rỗng, hai trang 25 dòng, response cũ, điều hướng qua loại bản ghi khác và quay lại. Luồng bình thường có 0 lỗi console, API ẩn danh trả 401 và Student Web trả 200. [Sáu ảnh AWS đã che dữ liệu](evidence/p05-related-activity)
- **Serving và rollback.** Frontend và Security API cùng candidate `e531754`. Năm SHA-256 HTTPS khớp bản build. Tám service active, Security PID `785337`. Readback xác nhận Student JAR, ruleset, R37 ONNX và ledger Security 1–22/Student V1–V2 khớp baseline. MANUAL, AUTO_BLOCK=false với 0 lease, 0 kernel entry, 0 tác vụ chờ. Đã đối chiếu HTML và binary cũ để rollback. G03, G06, G07 public, G10–G11, G13 và G15 vẫn mở.

```text
CP1_STATUS = ACCEPTED
CP2_STATUS = AWS_BROWSER_VERIFIED
INVESTIGATION_5_TABS_STATUS = VERIFIED
RELATED_ACTIVITY_STATUS = VERIFIED_FOUR_SOURCES
SAME_IP_QUERY_INTEGRITY = VERIFIED_EXACT_MATCH_SCOPE_AND_PAGINATION
LINKED_EVIDENCE_EMPTY_STATE_STATUS = VERIFIED_FLOW_CONTEXT_AND_SIGNED_REQUEST
BACKEND_CHANGE_SCOPE = EXISTING_READ_ONLY_LIST_FILTERS
REGRESSION_STATUS = 19_LEGACY_22_VITEST_1_RUST_PASSED
AWS_DEPLOYMENT_STATUS = DEPLOYED_AND_VERIFIED
FINAL_SERVING_VERSION = e531754
OWNER_UI_UX_ACCEPTANCE = PENDING_OWNER_REVIEW
NEXT_PROMPT = OWNER_UI_UX_ACCEPTANCE_P05
```

## P05 · Kiểm kê phòng vệ Suricata, 03/12/2026

- EC2 phục vụ `e531754`, `MANUAL`, `AUTO_BLOCK=false`. Hash ruleset khớp baseline. Engine nạp 27 SID, 0 failed, 0 skipped. Trong 24 giờ kết thúc lúc 16:47 UTC+7, 24 cảnh báo rev 5/S2 khớp EVE, normalized và DB. #225, #226 và #228 là các flow riêng. Bằng chứng còn lưu không đủ xác định tác nhân hoặc FPR.
- Có 24/24 request signed với HTTP sensor cùng generation/flow/transaction, 21 đủ biên nhận để MATCHED. Ba request 499 thiếu receipt và có disposition MISSING. Hai SID HTTP có fixture dương/control trên ruleset hiện tại, thêm sáu SID có kết quả lịch sử cho định nghĩa trùng từng byte. Pipeline được kiểm chứng theo SID cho một luật trên AWS và hai luật trong lab. G03 mở. [Ma trận 27 SID, số đếm và giới hạn](SURICATA_RULE_INVENTORY.md)

## P05 — Suricata Final Fix, 03/12/2026

**ACCEPTED_SCOPED**, candidate `094ab7b`, từ serving `e531754`. G03 chờ corpus độc lập và nghiệm thu coverage toàn hệ thống.

| Checkpoint | Kết quả |
|---|---|
| CP1 · SID 1000001 | Ba lượt Chromium, 27 bước hoàn tất. Ba cửa sổ EVE ghi 0, 1 và 0 cảnh báo. #231 trùng cửa sổ nhưng chưa quy thuộc được cả cụm SYN. #225/#226/#228 vẫn thiếu ground truth. Giữ rev 5, S2. |
| CP2 · engine và pipeline | Suricata 8.0.3 chạy regression có sẵn, 14 ca mở rộng + 1 ca cơ bản, không skip. 27 SID đúng rev/priority, 27 EVE native → 27 normalized → 27 alert → 27 detail của viewer, kiểm lại sau scan lần hai. Sensor áp dụng 11, ngoài phạm vi 15, chưa xác minh 1. Năm khoảng trống tín hiệu cụ thể được ghi trong ma trận. |
| CP3 · chất lượng thông tin | API pipeline bổ sung lý do chi tiết dựa trên transaction có cùng generation/flow/tx. Cả 3 request lịch sử 499 có HTTP/proof, thiếu receipt, vẫn MISSING. Trang Luật đọc bằng chứng journal của đúng invocation qua publisher chỉ đọc, đối chiếu PID, hash, độ mới. Mất chứng cứ chuyển về chưa xác minh. Engine, pipeline, quan sát thực và applicability có trường riêng. Đã sửa số lượng 24 → 27 trong EXTENDED_RULES.md. |
| CP4 · AWS | Chromium xác nhận 27 mục báo đã nạp, detail Suricata mở được, API ẩn danh 401. Năm asset HTTPS khớp build. 8 dịch vụ active, Security PID 804432. AF_PACKET ghi 462 packet và 0 kernel drop tại 11:52:33Z trong generation đang chạy. Student JAR và model R37 khớp hash trước đó. MANUAL, AUTO_BLOCK=false, 0 lease, 0 phần tử kernel, 0 action chờ. Hai ledger lần lượt 1–22 và V1–V2. |

Đã thay Security binary, index và bundle JavaScript, bổ sung publisher/timer của trạng thái sensor. Giữ bản phục hồi tại `/var/backups/websentinel-p05-suri/094ab7b/`. Để phục hồi trên EC2, dùng `sudo /var/backups/websentinel-p05-suri/094ab7b/rollback.sh manual`, sau đó đối chiếu readback với manifest tiền nhiệm. Phạm vi này không bao gồm diễn tập G13.

[Ma trận 27 SID và điều kiện đóng gap](SURICATA_RULE_INVENTORY.md) · [Oracle của từng ca và SID](../../release/v1/p05-suricata-batch.json) · [Serving, các cohort, checksum và rollback](../../release/v1/p05-suricata-final-serving.json)

**Tiếp theo:** Owner xem xét giới hạn detection và dữ liệu độc lập trước quyết định P06.

## P05 · Suricata Post-TLS Coverage, 03/12/2026

**ACCEPTED_SCOPED** trên AWS, candidate `ab6e391` từ `094ab7b`. Đường HTTPS công khai tiếp tục terminate tại NGINX. Suricata chỉ bắt HTTP của Student API được edge chuyển tiếp qua loopback.

| Checkpoint | Kết quả |
|---|---|
| CP1 · Kiến trúc | Giữ leg ký hiện hữu cho Correlator/R37. Chuyển phần còn lại của Student API qua relay NGINX Stream trên loopback, dùng module có sẵn. Relay chuyển cả hai chiều của kết nối đã được NGINX tạo, giữ nguyên peer Java và chính sách HTTP của edge. Mirror của R37 vẫn chỉ phục vụ scorer. Thêm mirror sẽ cần xử lý buffering riêng và không quan sát response của giao dịch đang phục vụ. |
| CP2 · Sensor và dữ liệu | Bỏ interface pre-TLS và tắt SID 1000001 rev 5 trên profile AWS. Catalog giữ lịch sử 27 SID. Nạp 26/0/0. Luồng HTTP ghi metadata theo allowlist vào sidecar, native EVE giữ alert đã tắt payload và app metadata. Dữ liệu proof/receipt vẫn nằm trong chain TSV hạn chế hiện hữu. Correlator chuyển tiếp theo generation/flow/tx, giữ tương thích nguồn cũ và checkpoint. |
| CP3 · Cô lập | Suricata 8.0.3, 6 oracle vô hại kiểm query, User-Agent, body JSON/form/multipart, status và response header. Hai signed `MATCHED`, bốn direct ngoài Correlator. Collector/PostgreSQL giữ 6 dòng sau hai lần scan. 12 kiểm thử Python, 5 Rust theo tên riêng, 20 Node và 22 Vitest đạt. |
| CP4 · Dữ liệu AWS | Browser thật ghi 5 request có ID. Cả 5 khớp method, trạng thái HTTP 200/204, native transaction và normalized event. Có 4 `MATCHED` và 1 direct `OUTSIDE_SIGNED_SCOPE`. Không có duplicate, trường hợp mất chưa giải thích hoặc ghép nhầm trong cohort. 4/4 signed có R37 input và receipt. Direct có 0/0. Browser thấy 26 luật nạp, 1 luật tắt. API ẩn danh trả 401. |
| CP4 · Vận hành | Security PID 811398, Suricata PID 811386, 8/8 dịch vụ active. AF_PACKET ghi 720 packet, 0 kernel drop, 28 HTTP transaction tại 13:05:22Z. Hai website HTTPS 200. Model, Student JAR, Hybrid, ledger 1–22 và V1–V2, `MANUAL`, `AUTO_BLOCK=false`, 0 lease, 0 phần tử kernel và 0 job chờ được đối chiếu. |

Security Group cho phép inbound IPv4 công khai qua TCP 80/443. Kernel có `tcp_syncookies=1`. NGINX có HTTPS, kiểm tra vhost và giới hạn body theo location. Cấu hình đối chiếu chưa thấy `limit_req` hay `limit_conn` đang áp dụng. Các lớp này tiếp tục kiểm soát truy cập và tài nguyên. Tín hiệu đếm SYN public đã rời phạm vi sensor.

| Mẫu 20 thao tác HTTPS qua edge cục bộ | Trước 12:53Z | Sau ổn định 13:05Z |
|---|---:|---:|
| CPU host trung bình trong khoảng đo | 8,97% | 9,80% |
| RAM sensor tại cuối lượt | 29,21 MiB | 23,97 MiB |
| RAM host khả dụng cuối lượt | 6,14 GiB | 6,18 GiB |
| Disk root, đọc / ghi | 0 / 29,28 MiB | 0 / 29,47 MiB |
| TTFB trung vị, signed CSRF HTTP 200 | 20,01 ms | 22,11 ms |
| TTFB trung vị, signed query HTTP 401 | 22,05 ms | 18,86 ms |
| TTFB trung vị, direct HTTP 401 | 18,77 ms | 19,48 ms |

Mỗi nhóm latency có bốn mẫu. Hai lượt đo dài khoảng 10,5 giây. Disk I/O là số liệu toàn host, cgroup chưa có số liệu I/O theo tiến trình. Số đo mô tả cohort ngắn và tải nền lúc chạy. G10/G11 tiếp tục mở.

Kiểm tra privacy trên AWS rà 28 dòng HTTP metadata, các dòng DB của cohort và API được xác thực. Canary query/header xuất hiện 0 lần trong các lớp đó. Cửa sổ AWS không sinh native alert. Sáu alert của thử nghiệm cô lập cung cấp bằng chứng kiểm cấu hình native EVE. Bằng chứng áp dụng cho dữ liệu mới và các đường đã kiểm. Log lịch sử giữ nguyên retention.

Quy mô sensor chuyển từ **11 áp dụng / 15 ngoài phạm vi / 1 chưa xác minh** sang **23 / 3 / 1**. Năm khoảng trống routing cũ có buffer tương ứng trên direct khi edge chuyển tiếp. Độ phủ phát hiện của năm SID vẫn chờ nghiệm thu độc lập. Sensor không quan sát Security Web, response tĩnh do edge sinh hoặc các yêu cầu dừng tại edge. Framing gốc trước HTTP parser của NGINX và authority bất thường của SID 1000017 còn giới hạn. Kiểm thử HTTP body phải tính đến giới hạn reassembly của libhtp.

Rollback thủ công trên EC2 dùng `sudo /var/backups/websentinel-post-tls/ab6e391/rollback.sh manual`. Đã lưu bộ baseline và xác minh timer tự động dừng sau chấp nhận triển khai. Chưa diễn tập hồi phục trên production. G03, G06, G07 public, G10–G11, G13 và G15 giữ mở. Owner xem xét trước P06.

[Manifest triển khai và số liệu](../../release/v1/p05-suricata-post-tls-serving.json) · [Ma trận 27 SID](SURICATA_RULE_INVENTORY.md) · [Triển khai và rollback](../../security-web/deploy/aws-r48/post_tls_deploy.py) · [Kiểm thử cô lập](../../security-web/deploy/aws-r48/test_post_tls.py)

## P05 · Final System Closure Before AI

**ACCEPTED_SCOPED · READY_FOR_P06** trên candidate `32193d3`. Giới hạn direct, đánh giá Detection độc lập, enforcement công khai và recovery vẫn có điều kiện đóng riêng.

| Checkpoint | Kết quả |
|---|---|
| CP1 · Cohort #238–#250 | 8 Suricata và 5 NGINX. 8 native EVE có 8 định danh cảnh báo riêng, thuộc 7 giao dịch direct. Native EVE có transaction ID và SID, phần HTTP được xuất riêng để bảo vệ nội dung. #250 khớp duy nhất sidecar theo generation/Flow ID/TX ID `0`. Method GET và status 401 đã nằm trong DB. API cũ chỉ hiển thị giao dịch có proof của nhánh signed. |
| CP2 · Projection | Dùng exact sensor identity và socket trong cửa sổ tra cứu có giới hạn. Chiếu sidecar và cảnh báo khác cùng transaction tại sensor. Nhiều ứng viên hoặc tuple mâu thuẫn chuyển sang conflict. Nhánh direct không cấp Client IP, Request ID, Hybrid hoặc quyền Prevention mới. Intake mới giữ nhóm MIME, cờ có query và revision native khi nguồn cung cấp. Không backfill DB. |
| CP3 · UI | Danh sách tách IP sensor nội bộ khỏi Client IP. Drawer giữ 5 tab, hiển thị HTTP và lý do không mở liên kết cross-source hoặc tra cứu theo IP. JSON kỹ thuật giữ định danh dạng chuỗi, tách provenance. Tab Hybrid tách Detection, rủi ro lưu theo request, AI tư vấn, thực thi và mode hiệu lực. Kiểm chứng 4 tổ hợp desktop/mobile và theme sáng/tối, điều hướng phím, Escape, không tràn ngang và 0 lỗi console không dự kiến. |
| CP4 · Tích hợp | Browser qua 7 mục Security Web, tìm/lọc, phân trang, CSV, loading, empty và lỗi giả lập trong browser. SSE nối lại với AWS sau EOF giả lập phía client. Student login/logout HTTP 204, catalog và đọc direct HTTP 200. Cohort mới 4/4 thông suốt, 3 MATCHED và 1 ngoài signed. R37 có input/receipt cho 3/3 signed; direct có 0/0. API funnel quan sát 18 request, 14 eligible, 4 ngoài phạm vi, 14 receipt khả dụng. |
| CP5 · Readback | Chỉ cập nhật binary và frontend Security Web. 8 dịch vụ active, hai website HTTPS 200. Post-TLS sensor giữ nguyên PID, ruleset 26 nạp, 0 failed/skipped, 0 drop trong mẫu. Cả hai ledger giữ nguyên. `MANUAL`, `AUTO_BLOCK=false`, 0 lease, 0 kernel entry và 0 pending job. Không có action liên kết #238–#250 hoặc ingest error mới trong cửa sổ đọc. |

**Trước và sau.** Cả 8/8 cảnh báo Suricata hiện có HTTP metadata cấp sensor. Hai SID của cùng giao dịch ở #244–#245 được liên kết với nhau trong tab bằng chứng. Direct route tiếp tục được lọc. Content-Type và cờ query của bản ghi chuẩn hóa cũ có trạng thái kèm lý do. Điều tra chỉ đọc khớp 7/7 ID sidecar với NGINX/Student Audit và ghi nhận 7 decision theo ID tại edge. Đối soát này chưa cung cấp một hợp đồng signed cho direct, nên Dashboard không hiển thị các decision đó như quyết định của cảnh báo Suricata. Viewer qua fixture đọc được chi tiết được phép, còn API AWS trả 401 khi ẩn danh. Lượt Student qua UI logout trở về trang đăng nhập. Phản hồi 401 dự kiến còn lại thuộc bootstrap phiên khi chưa đăng nhập.

**Tài nguyên.** Hai lượt 20 HTTPS request qua edge cục bộ cho CPU host 9,55% → 9,62%, RAM Security 27,40 → 26,54 MiB và ghi đĩa toàn host 30,11 → 33,27 MiB. TTFB trung vị Security homepage 8,33 → 8,81 ms, signed CSRF 22,77 → 21,25 ms, direct HTTP 401 18,29 → 18,24 ms. Không phát hiện regression rõ trong mẫu ngắn. G10/G11 cần workload dài và số liệu phân vị.

### Issue Register

| Mục | Trạng thái | Owner và điều kiện đóng |
|---|---|---|
| P05C-01 · Sidecar không được chiếu lên alert direct | ACCEPTED | App/QA. 8/8 alert lịch sử đúng scope, TX 0, không IP client giả, conflict test fail closed |
| P05C-02 · Revision và nhóm MIME/query của bản chuẩn hóa cũ | DEFERRED_WITH_REASON | Data Owner. Lịch sử hiển thị trạng thái thiếu; mọi backfill cần provenance, chính sách lưu trữ và phê duyệt riêng |
| P05C-03 · Quy thuộc chéo nguồn trên direct | DEFERRED_WITH_REASON | Security Architect. Cần hợp đồng xác minh riêng, đối chứng âm, privacy/RBAC và owner approval trước khi mở rộng |
| G03 · Chất lượng Detection độc lập và tín hiệu tầng mạng | DEFERRED_WITH_REASON | Detection Owner/SRE. Corpus độc lập, đo false positive, đánh giá quan sát ingress thay thế. SG, SYN cookies và HTTPS tiếp tục áp dụng; cấu hình hiện tại chưa có limit_req/limit_conn đã xác minh |
| G06 · Chất lượng AI | DEFERRED_WITH_REASON | AI Owner. Đối chiếu data shift và nhãn độc lập trên R37 đã freeze trước khi đề xuất thay đổi |
| G07 public · Enforcement trên đường công khai | BLOCKED_EXTERNAL | Security Owner. Cần kế hoạch và phê duyệt nghiệm thu riêng; private-peer evidence đã lưu tiếp tục áp dụng trong phạm vi cũ |
| G10/G11 · Soak và performance | DEFERRED_WITH_REASON | SRE/QA. Đo workload đại diện, phân vị và chạy dài trên RC |
| G13 · Recovery độc lập | BLOCKED_EXTERNAL | DBA/SRE và Owner. Dump cặp gần nhất thấy trên root EBS lúc 26/11 16:02Z và 0 snapshot tự sở hữu cho volume gốc. Cần nơi lưu độc lập được duyệt, kiểm checksum và restore drill cả hai DB |
| G15 · Stable release | BLOCKED_EXTERNAL | Release Owner. Cần chốt gate và ký nghiệm thu trên cùng candidate |

Rollback truy xuất được trên EC2 bằng `sudo /var/backups/websentinel-p05-closure/32193d3/rollback.sh manual`. Timer tự động đã dừng sau khi readback đạt. Chưa có restore drill trên production. R37 vẫn dùng ONNX cùng checksum, ABI URI100, ngưỡng `0.7664756774902344`, toán tử `>` và quyền advisory tối đa `ALERT`.

[Ma trận trường](P05_FIELD_COVERAGE.md) · [Serving manifest](../../release/v1/p05-final-system-serving.json) · [Handoff P06](../../release/v1/p06-handoff.json)

## P05 · Ultimate Non-AI Closure

**Bàn giao**. Candidate `4bf8fdba611d7615b6092bf087feefeacfc1794e` thay `32193d3` trên EC2. Nghiệm thu `ACCEPTED_SCOPED` lúc 16:59:09Z ngày 03/12/2026. Security binary `ac7b084767f4663a72eae4d5582b0fca9d2af2dbef73416b43f458755da24bd9`, PID 833476 tại mốc đọc lại. Security ledger 1–22, Student ledger V1–V2, 8/8 dịch vụ active, hai website HTTPS 200. [Serving manifest](../../release/v1/p05-ultimate-non-ai-serving.json)

### CP1 · Nguyên nhân và dữ liệu đã đối soát

| Cohort | Cảnh báo Suricata | Giao dịch sensor | NGINX | Student Audit |
|---|---:|---:|---:|---:|
| #238–#250 | 8 | 7 | 5 | 0 |
| #263 | 1 | 1 | 0 | 0 |
| #275–#294 | 13 | 12 | 4 | 3 |
| #334–#372 | 14 | 13 | 15 | 10 |
| Tổng | **36** | **33** | **24** | **13** |

Có 73 event key khác nhau. Cả 36 alert Suricata có một normalized native event và một HTTP sidecar cùng định danh sensor. #250 và #263 có GET, HTTP 401 và TX `0`. #250 là chuẩn hóa cũ chưa lưu nhóm Content-Type. #263 có nhóm `OTHER_OR_ABSENT`. Cả hai được ghi trước khi có dấu xác minh direct. Request ID nội bộ và cửa sổ thời gian chỉ giúp đối soát sự tồn tại của bằng chứng lịch sử.

### CP2–CP5 · Sửa quy thuộc, hiển thị và đối soát Detection

- `4940572` bổ sung dấu xác minh riêng cho từng request đi qua nhánh direct. NGINX ghi digest và ghi đè header do client gửi, Suricata tính digest từ quan sát của chính giao dịch, API yêu cầu đúng một bản ghi edge, một sensor và một Student Audit từ nguồn đã đăng ký. Phương thức, mã phản hồi và Client IP tại edge và Audit phải đồng thuận theo hợp đồng. Trường hợp thiếu, trùng ứng viên hoặc mâu thuẫn có reason riêng.
- `direct_request_evidence` dùng phạm vi `INVESTIGATION_ONLY`. Khóa nội bộ và digest được lọc khỏi DTO trình duyệt. Drawer giữ riêng tuple tại sensor và Client IP đã xác minh, mở Related Activity theo IP với phạm vi ngữ cảnh. Hybrid hiển thị quyết định đã lưu nếu có. Hai mẫu lịch sử trả `DIRECT_WITNESS_NOT_RETAINED`. Không backfill. [Contract](../../contracts/observation-scope-v1.json) · [Ma trận trường](P05_FIELD_COVERAGE.md)
- Bỏ nhãn “sensor nội bộ” và bỏ fallback loopback ở Cảnh báo, Nhật ký giám sát và CSV tương ứng. Năm tab tiếp tục dùng scope riêng. Cột kết nối ưu tiên Client IP đã xác minh từ dữ liệu hiện có của trang. Bằng chứng direct mới chỉ chiếu ở Alert Detail, nên bộ lọc chung vẫn dùng các cột IP gốc đã lập chỉ mục.
- API trả đúng 27/13/19. `78a65da` sửa revision provenance cũ của 6 mục NGINX edge. `4bf8fdb` đánh dấu 26 SID `ENABLED_IN_RUNTIME` khi có load receipt của đúng invocation và đúng ruleset. Điều kiện nhận diện, phiên bản SID và quyền action giữ nguyên. Suricata receipt gắn invocation hiện hành ghi 26 loaded, 0 failed, 0 skipped, SID 1000001 disabled. Mẫu AF_PACKET có 574 packet, 0 drop, 0 reassembly gap, 19 HTTP transaction. Journal báo đặc tính offload của `lo` lúc khởi động. Giữ G03 mở cho đánh giá độc lập và mẫu capture theo thời gian dài hơn.
- Trong 209 bản ghi Student API NGINX còn lưu của cohort mới nhất có đủ trường scanner, 0 scanner flag dương và 0 HTTP 404. Điều này giải thích vì sao không quan sát `SCANNER_UA` và không có đầu vào 404 cho `PATH_ENUMERATION_BURST` trong tập đó. `SENSITIVE_PATH_PROBE` cần quan sát nhóm path ở edge. Intake hiện hành dành cho Student API và lọc các path khác, nên lý do vắng cảnh báo của toàn bộ web ingress chưa xác minh. Student Audit có 13 cảnh báo APP-1002/1005/1018, cửa sổ 60 giây và 7 alert có định danh request kích hoạt. Giữ ngữ nghĩa aggregate ở các bản ghi còn lại. [Kiểm kê Suricata](SURICATA_RULE_INVENTORY.md) · [Kiểm kê NGINX và Student Audit](NGINX_AND_STUDENT_AUDIT_RULE_INVENTORY.md)

### CP6–CP8 · Regression, runtime và điều kiện P06

- **Regression**. 11 Rust, 12 Python Correlator, 20 Node và 22 Vitest đạt. NGINX 1.28.3 và Suricata 8.0.3 chạy harness cô lập, xác minh 4 cặp dấu direct, 2 signed `MATCHED`, 6 canary vô hại, privacy, chống giả mạo header và replay. PostgreSQL/API kiểm tra dữ liệu trùng, mâu thuẫn, TX `0`, ID 64-bit, RBAC viewer, Hybrid đã lưu và không tạo action. `238e599` sửa kỳ vọng test cũ vốn coi 10 bản ghi trùng Request ID là bằng chứng. Tìm kiếm vẫn trả 13 kết quả. API detail loại 12 ứng viên edge mơ hồ khỏi liên kết xác minh.
- **AWS HTTP pipeline riêng**. Ở bước `238e599`, 4/4 request đọc có HTTP 200 và bộ quan sát đủ. 2 signed `MATCHED`, 2 R37 input marker và 2 receipt `SCORED`. 2 direct có đúng một edge, một sensor và một audit event, cùng dấu xác minh và Client IP, nằm ngoài phạm vi signed/R37. Cả 4 có Hybrid đã lưu `LOG_ONLY` và không sinh cảnh báo qua cohort kiểm thử. Chức năng Alert Detail mới được kiểm bằng fixture cô lập. AWS browser dùng cảnh báo lịch sử, không phát sinh alert kiểm thử. Diff từ `238e599` tới `4bf8fdb` chỉ cập nhật metadata registry. API cuối đọc lại registry, Alert Detail và kết quả AI của cohort.
- **Browser**. Bảy mục Security Web, bốn Drawer lịch sử trên API 200 với năm tab và Escape, desktop 1440×900 tối và mobile 390×844 sáng, không tràn ngang hoặc lỗi JavaScript trong luồng chính. SSE nối lại sau khi ngắt cục bộ một lần, không trùng hàng. Search, pagination, CSV và trạng thái trống đã kiểm. Trên candidate cuối, browser kiểm tra Loading, Error, phục hồi và lý do không khả dụng của bản ghi lịch sử bằng can thiệp cục bộ vào một response. Security login 200, API ẩn danh 401, Student login 204 theo contract. Hai quan sát AI đã kiểm qua API với ngưỡng đủ chữ số.
- **An toàn và phần lõi**. `MANUAL`, `AUTO_BLOCK=false`, 0 active lease, 0 kernel entry, 0 pending action. JAR Student, ruleset, ledgers, model ONNX, schema URI100, ngưỡng `0.7664756774902344` và toán tử `>` giữ nguyên. AI tối đa Advisory `ALERT`. Không có lỗi trong mẫu journal/Collector 10 phút sau bản direct. Lần restart bản registry ghi một probe HTTPS 502 trong chuyển tiếp. Sau readiness, hai website đều trả 200 và API/DOM cuối đạt kiểm tra.
- **Tài nguyên và hồi phục**. Trung vị HTTPS loopback, n=5 mỗi website mỗi giai đoạn, Security 7,879 → 9,742 ms và Student 7,238 → 8,787 ms. RAM, CPU tích lũy và disk sectors lưu trong manifest với giới hạn mẫu sau restart. Rollback executable, config, Lua, assets và binary trước đã đối chiếu checksum. Cả hai timer rollback đã tắt sau nghiệm thu. Có rollback theo hai bước, registry về bản direct rồi bản direct về baseline trước. Dump cuối nhìn thấy 26/11/2026 16:02Z trên root EBS, 0 snapshot do tài khoản sở hữu. Chưa có bản backup độc lập hoặc restore drill production. G10/G11/G13 tiếp tục mở.

### Issue Register và bàn giao

| Issue | Trạng thái | Chủ trì và điều kiện đóng |
|---|---|---|
| P05C-03 · Direct cross-source | ACCEPTED_SCOPED | Security Architect. Đã xác minh luồng dữ liệu AWS mới và Alert Detail cô lập. Phạm vi chỉ điều tra. Lịch sử thiếu dấu xác minh giữ UNVERIFIED. |
| P05U-01 · Direct IP ở bộ lọc trang | CLOSED | Đã nghiệm thu trên AWS trong mục [P05 · Final Direct List Projection](#p05--final-direct-list-projection). |
| P05U-02 · NGINX non-API path và kiểm chứng ruleset | BLOCKED_EXTERNAL | Detection Owner. Cần đánh giá metadata an toàn ở edge cho scope path ngoài Student API và corpus độc lập. |
| P05U-03 · Public enforcement | BLOCKED_EXTERNAL | Owner. Nghiệm thu có giám sát và đường khôi phục độc lập theo G07. |
| P05U-04 · Backup ngoài root volume | BLOCKED_EXTERNAL | Owner/SRE. Đích độc lập được duyệt và restore drill cho cả hai DB. |
| P05U-05 · Chất lượng AI | DEFERRED_WITH_REASON | AI Lead. Rà soát provenance, leakage, parity, domain shift, coverage, calibration và đánh giá độc lập trong P06. |

Mở `G03, G06, G07 public, G10, G11, G13, G15`. Baseline Non-AI đủ để bắt đầu nghiên cứu AI theo phạm vi `READY_FOR_P06`. 73 alert lịch sử có provenance `UNKNOWN` ở cấp từng bản ghi, 4 request lành tính nghiệm thu được gắn provenance riêng và loại khỏi benchmark. P06 chưa bắt đầu. [P06 handoff](../../release/v1/p06-handoff.json)

## P05 · Final Direct List Projection

Ứng viên AWS `d978520dfaf3b06ae2a479d3541bc67ae3d51d55` đã nghiệm thu lúc `2026-12-03T17:29:04Z`. Nhánh `feat/websentinel-v1`. Thay Security binary và JavaScript/HTML. [Serving manifest, checksums và rollback](../../release/v1/p05-final-direct-list-serving.json)

### Đối soát độc lập trước và sau sửa

Cohort từ 00:08:57 đến 00:09:01 ngày 04/12/2026 ICT. Từng #385–#392 có đúng một sensor, một edge và một Student Audit. Digest và Client IP khớp theo đối soát hợp đồng. Tám phản hồi detail trước triển khai đã trả `VERIFIED`. Thiếu sót thuộc projection danh sách. #393 là cảnh báo Student Audit riêng và không được dùng làm căn cứ quy thuộc cho tám cảnh báo Suricata.

| Cảnh báo | Luật | Drawer trước sửa | Danh sách, tìm kiếm, lọc IP và CSV sau sửa | Provenance |
|---|---|---|---|---|
| #385 | SID 1000012 | VERIFIED | Khớp đúng IP từ Drawer | UNKNOWN |
| #386 | SID 1000013 | VERIFIED | Khớp đúng IP từ Drawer | UNKNOWN |
| #387 | SID 1000014 | VERIFIED | Khớp đúng IP từ Drawer | UNKNOWN |
| #388 | SID 1000016 | VERIFIED | Khớp đúng IP từ Drawer | UNKNOWN |
| #389 | SID 1000020 | VERIFIED | Khớp đúng IP từ Drawer | UNKNOWN |
| #390 | SID 1000021 | VERIFIED | Khớp đúng IP từ Drawer | UNKNOWN |
| #391 | SID 1000022 | VERIFIED | Khớp đúng IP từ Drawer | UNKNOWN |
| #392 | SID 1000025 | VERIFIED | Khớp đúng IP từ Drawer | UNKNOWN |
| #393 | APP-1005 | Student Audit, ngoài proof direct | Ngoài cohort kiểm thử Suricata | UNKNOWN |


### SQL, API và browser

- List, tìm kiếm, lọc chính xác và Related Activity dùng cùng bộ xác minh với Drawer. Lớp chỉ đọc chiếu `direct_attribution`, phạm vi `INVESTIGATION_ONLY`. IP điều tra có mặt khi proof đủ. Digest, nội dung witness và quyền Prevention không được chiếu sang danh sách. `/api/logs` và `/api/monitoring/logs` dùng cùng handler.
- PostgreSQL dùng chỉ mục hiện có cho candidate và đọc cùng snapshot cho số lượng, phân trang và projection. Mỗi lần đọc kiểm tra lại bằng chứng còn lưu. Duplicate hoặc conflict đến sau thu hồi IP cả khi client dùng mốc phân trang cũ. #250 vẫn hiển thị “Client IP chưa xác minh” và `DIRECT_WITNESS_NOT_RETAINED` trên browser. Không backfill.
- AWS browser xác nhận 8/8 trên bảng, tìm nhanh, bộ lọc IP, Related Activity và CSV. Related Activity loại #385 khi đó là Drawer đang mở. Trong cửa sổ 30 phút, lọc IP trả 39 mục log Suricata. Nhật ký giám sát, Drawer log, CSV và API ẩn danh 401 đã kiểm tra.
- Hai request đọc Student Web mới đều HTTPS 200. Một signed `MATCHED` và R37 `SCORED`. Một direct đủ chứng cứ ba nguồn và không vào funnel signed. Hai request kiểm thử có provenance riêng. Tất cả #385–#393 giữ `UNKNOWN` vì thiếu nhãn độc lập theo từng bản ghi. [P06 handoff](../../release/v1/p06-handoff.json)

### Hiệu năng, regression và runtime

- HTTPS công khai có 5 mẫu mỗi phép đo. Trung vị danh sách 53,2 → 51,3 ms. Trung vị bộ lọc IP 56,1 → 99,3 ms. Bản trước bỏ sót direct đã xác minh trong bộ lọc. Mẫu ngắn chưa đủ kết luận tải dài hạn. `EXPLAIN ANALYZE` shortlist đạt 0.509 ms cho 13 ứng viên. Bước đọc proof tám alert đạt 3.147 ms với chỉ mục hiện có. G10 tiếp tục mở.
- 10 Rust và 43 frontend regression đạt. Test gồm duplicate, conflict, dữ liệu không còn dấu xác minh, pagination sau revocation, viewer RBAC, redaction và biên Prevention. Runtime xác nhận 8/8 dịch vụ, hai website 200, ledger 1–22 / V1–V2, `MANUAL`, `AUTO_BLOCK=false`, 0 lease, 0 kernel entry, 0 pending action. Hash NGINX Post-TLS, ruleset, Student JAR và R37 khớp baseline.
- Rollback về `4bf8fdb` tại `/var/backups/websentinel-p05-direct-list/d978520/rollback.sh` với đối số `manual`. Timer đã tắt sau nghiệm thu. P05U-01 **CLOSED** và P06 **READY_FOR_P06**. Phiên nghiên cứu P06 chưa bắt đầu.


## P05 · Final UI and Audit Drawer Polish

AWS nghiệm thu `e2eca6f3ceb5acd6871f96fb8310377afa065bd7` lúc 01:03:07 ngày 04/12/2026 (UTC+7). [Serving manifest, SHA-256 và rollback](../../release/v1/p05-final-ui-audit-drawer-serving.json)

**Nguyên nhân #393.** DTO bản `d978520` trả `OBSERVED / SOURCE_REPORTED_ADDRESS` cho IP của chủ thể cảnh báo và `TRIGGER_REQUEST` cho phạm vi sự kiện chuẩn hóa. Bộ chọn IP của Drawer loại toàn bộ `TRIGGER_REQUEST`. Cùng IP và cửa sổ trên API trả 13 Suricata, 5 NGINX và 3 Student Audit, gồm bản ghi đang mở khi truy vấn chưa yêu cầu loại nó. DB xác nhận `security_alerts.src_ip` là IP nhóm đã lưu của APP-1005. #393 có một Student Audit event khớp link, POST và HTTP 403.

- Tách chủ thể nhóm khỏi request kích hoạt trong DTO `student_audit_group`. IP nhóm giữ `OBSERVED`, provenance `STORED_ALERT_GROUP_ADDRESS` và `prevention_eligible=false`. Actor group APP-1012 giữ IP nhóm rỗng. Viewer fixture kiểm tra APP-1012 vì truy vấn AWS trong phạm vi kiểm tra không tìm thấy alert đang lưu của luật này.
- Năm tab Student Audit phân biệt tổng hợp, request gắn hợp lệ, history, kết quả quyết định của request và JSON đã lọc. #393 đọc lại Hybrid `REVIEW` từ request kích hoạt. Không có biên nhận R37 đã lưu của request đó. #383 APP-1018 và #384 APP-1002 hiển thị lý do không gắn một request. Audit đơn lẻ #5863 dùng Drawer chung.
- Browser kiểm tra #392 → #393 → quay lại #392 với cùng IP, cửa sổ, filter và snapshot. API loại bản ghi đang mở. Bốn nguồn có mặt và ô AI hiển thị 0 cho chế độ cảnh báo trong lượt kiểm. Response của #393 đang chờ không ghi đè #392. Không suy luận quan hệ giao dịch từ IP chung.
- Bảng và CSV của Cảnh báo/Nhật ký giám sát hiển thị IP gọn, bỏ hậu tố xác minh. Drawer giữ trạng thái, provenance và basis. #250 vẫn “Client IP chưa xác minh”. Các Drawer Suricata, NGINX, Student Audit và AI được kiểm trên desktop/mobile, Sáng/Tối. Browser ghi 0 lỗi console hoặc JavaScript trong lượt kiểm.
- 12 Rust và 44 frontend regression đạt. AWS đọc lại 8/8 dịch vụ, hai website HTTPS 200, ledger 1–22/V1–V2, `MANUAL`, `AUTO_BLOCK=false`, 0 lease/kernel entry/action chờ. Hash R37 và ngưỡng giữ nguyên. Rollback về `d978520` có tại `/var/backups/websentinel-p05-audit-ui/e2eca6f/rollback.sh manual`. Timer đã tắt sau nghiệm thu.

P05 đã khép trong phạm vi này. [Bàn giao P06](../../release/v1/p06-handoff.json) giữ các gate còn mở và `started=false`.

## P05 · Final Rule Quality Optimization

**ACCEPTED_SCOPED.** AWS giữ `e2eca6f`. Candidate cục bộ `f6bd599` hoàn thành một vòng sửa và 18 targeted Rust regression. Cổng chất lượng độc lập vẫn thiếu dữ liệu. Registry đối soát 59 định danh, 58 enabled. Suricata nạp 26, 0 failed/skipped. Manifest lưu trạng thái từng luật theo revision và điểm quan sát. [Báo cáo chất lượng luật](RULE_QUALITY_OPTIMIZATION_REPORT.md) · [Evidence manifest](../../release/v1/p05-rule-quality-evidence.json)

| Issue | Mức độ và trạng thái | Bằng chứng, ảnh hưởng và điều kiện đóng |
|---|---|---|
| P05RQ-01 · Request ID của episode Student Audit | HIGH · CLOSED, xem đợt triển khai bên dưới | Baseline có 25/30 alert AWS lệch JSON kỹ thuật với link đã lưu. Hai detector cập nhật JSON theo event mới trong cùng episode. Candidate giữ Request ID của link gốc hoặc `null`. Fixture ban đầu đi từ 3/3 xuống 0/3 sai lệch, giữ 28 event duy nhất và 0 action. Dữ liệu lịch sử được giữ nguyên. |
| P05RQ-02 · Holdout Detection độc lập | HIGH · BLOCKED_DATA | Suricata 0/10, NGINX 0/3, Student Audit 0/8 alert trên control lành tính. Probe metadata NGINX sinh đúng 1 alert. Chưa có cặp panel dương/âm độc lập và chưa niêm phong holdout. Detection Owner cung cấp artifact theo group, nhãn, quyền sử dụng, scope và checksum. Đóng sau đánh giá độc lập một lần trên candidate đã khóa và qua gate regression/tài nguyên. |
| P05U-02 · NGINX non-API và giới hạn Post-TLS | BLOCKED_EXTERNAL | Giữ giới hạn route ở edge, framing HTTP gốc và tín hiệu TCP ingress. Final Integration cần chứng minh phạm vi và tín hiệu thay thế. Không có luật mới được duyệt ở đợt này. |

AWS đọc lại 8/8 dịch vụ, hai HTTPS 200, ledger 1–22 và V1–V2. R37 checksum/threshold/operator trùng baseline. Prevention `MANUAL`, `AUTO_BLOCK=false` và 0 lease, kernel entry, action chờ. G03, G06, G07 public, G10–G11, G13 và G15 mở. [P06 handoff](../../release/v1/p06-handoff.json) sẵn sàng cho Owner khởi động trong phạm vi phân tích R37 trên baseline frozen. `started=false`.

## P05 · RQ01 Audit Evidence Deploy

**P05RQ-01 CLOSED** với luồng cập nhật episode trên bản đang chạy. AWS nghiệm thu `f6bd599a7634880e6b1a4ed0715c5bfef0b6a7aa` lúc **09:39:13 ICT ngày 04/12/2026**. Security Web PID `881845`, SHA-256 `a9068119bb9b976440de1fd6aa2d1c72f3fe4e50e30dc6c95424878e6aaf5146`. Chỉ Security Web được restart. Registry nhúng khớp revision ở `/api/rules`, **59 declared / 58 enabled**, gồm 26 Suricata loaded, 0 failed/skipped, 13 NGINX và 19 Student Audit. [Serving manifest](../../release/v1/p05-rq01-serving.json)

- Kiểm tra độc lập xác nhận phép đọc theo khóa chính giữ link gốc trong transaction cập nhật. 18 regression gốc đạt. Fixture bổ sung trên chính release binary đối soát 90 dòng đầu vào thành 45 event duy nhất, 4 episode đúng link hoặc `null`, 0 firewall action. Cohort này chạy trên PostgreSQL cô lập. APP-1012 actor scope, viewer, redaction và attribution được kiểm trong targeted regression.
- Hash toàn bộ 30 alert `APP-*` còn lưu cùng link giống nhau trước và sau cutover. Giữ 25 bản ghi lịch sử có sai lệch theo nguyên trạng. Dùng `detector_alert_links` làm căn cứ request của các bản ghi này. Browser kiểm tra bốn Drawer 5 tab, `#392 ↔ #393`, cột Kết nối, tìm kiếm, lọc IP và CSV với 0 lỗi console. Cohort AWS mới có một signed `MATCHED` và R37 `SCORED`, một direct có đủ ba nguồn và cùng dấu xác minh, 0 alert gắn hai request này.
- AWS có 8/8 dịch vụ active, hai website HTTPS 200, API ẩn danh 401. PID các dịch vụ ngoài Security Web, hash assets, Student JAR, NGINX, ruleset và R37 khớp baseline. Ledger `1–22` và `V1–V2`. `MANUAL`, `AUTO_BLOCK=false`, 0 lease/kernel entry/job. Rollback về `e2eca6f` ở `/var/backups/websentinel-p05-rq01/f6bd599/rollback.sh manual`. Đã kiểm tra checksum bản sao và tắt timer sau nghiệm thu.
- Trung vị HTTPS n=5 là 62,4 ms trước cutover, 110,1 ms ở lượt đầu và 64,1 ms khi đo lại. RAM cgroup 46,76 → 45,68 MiB. CPU bình quân cửa sổ ngắn 4,77% → 4,56% của một core. Giữ G10/G11 mở. [Readback và số mẫu](../../release/v1/p05-rq01-serving.json)

Khi chốt P05, [P06 handoff](../../release/v1/p06-handoff.json) trỏ đúng commit AWS `f6bd599` và ghi P06 chưa bắt đầu. G03 tiếp tục `OPEN_BLOCKED_INDEPENDENT_DATA`. P07 phụ trách thiết kế và chuẩn bị bộ đánh giá độc lập cho Detection G03 và AI G06. G06, G07 public, G10–G11, G13 và G15 tiếp tục mở.

## P06 · AI Root Cause Analysis

**ACCEPTED_SCOPED.** AWS đọc lại `f6bd599` với binary, model R37, ngưỡng `0.7664756774902344` (`>`), `MANUAL` và `AUTO_BLOCK=false` khớp baseline. Cả 30 alert Student Audit lịch sử cùng link giữ checksum đã ghi, gồm 25 bản ghi có JSON lệch Request ID. [Báo cáo P06](AI_ROOT_CAUSE_ANALYSIS_P06.md) · [Evidence P06](../../release/v1/p06-rca-evidence.json)

- API funnel và SQL khớp trên bốn cửa sổ R37. Bảy ngày có 1.186 ID NGINX còn lưu, 447 eligible được chấm, 614 direct ngoài scope và 125 scope chưa rõ. R37 có 0 điểm vượt ngưỡng và 0 Advisory ALERT gắn với receipt trong cửa sổ này. Điểm cao nhất 0,244482.
- Native scorer và ORT ngoại tuyến khớp SHA AWS. 32/32 vector benign khớp Python và Rust, score checkpoint/ONNX chỉ lệch số nhỏ. Runtime từ chối decoded Unicode ở hai fixture được projector huấn luyện nhận. Không có lỗi class ordering hoặc đổi verdict ở phạm vi chung.
- WAF development holdout tái lập đúng SHA báo cáo, Recall 86,04%, Accuracy 89,40%, FPR 0,41% và Balanced Accuracy 92,82%. Kiểm role có 0 exact-vector overlap và 0 component overlap. Holdout đã được tiếp xúc lịch sử. Điểm phù hợp nguồn trên AWS và chất lượng production vẫn chưa xác minh độc lập.
- P07 chuẩn bị cohort độc lập cho G03/G06, sau đó P08A cho Rule, P08B cho AI và P09 cho tích hợp direct shadow/Hybrid. G03, G06, G07 public, G10–G11, G13 và G15 mở. [Handoff P07](../../release/v1/p07-handoff.json) chờ Owner khởi động.

## P07 · Independent Dataset and Evaluation

**ACCEPTED_SCOPED.** Đã tạo 21 ca Student Web lành tính, 42 dòng lineage cho hai gate, ma trận WAF Development ngoài Git và công cụ kiểm định ngoại tuyến. 7 test evaluator/admission đạt. Suricata Post-TLS quan sát 19/19 giao dịch API kiểm thử với 0 alert. Student Audit giữ 8 event duy nhất sau replay. R37 chấm 10/10 signed control với 0 FP, và trên WAF VALIDATION đạt Recall 89,94%, Accuracy 91,85%, FPR 0,74%. Các kết quả trên fixture và publisher có phạm vi riêng. [Báo cáo P07](INDEPENDENT_DATASET_EVALUATION_P07.md) · [Manifest](../../release/v1/p07-dataset-manifest.json) · [Evidence](../../release/v1/p07-dataset-evidence.json)

- P08A thiếu panel Rule hai lớp phù hợp. P08B sẵn sàng trong phạm vi WAF publisher Development. Cả hai thiếu cohort native độc lập, mỗi gate còn thiếu 1.000 âm và 500 dương hiệu dụng. Có CLI để Custodian nhận và niêm phong batch khi đủ quyền sử dụng, lineage, review và support. Holdout chưa niêm phong, 0 lượt đánh giá. [P08A](../../release/v1/p08a-handoff.json) · [P08B](../../release/v1/p08b-handoff.json)
- AWS đọc lại `f6bd599`, R37 frozen, `MANUAL` và `AUTO_BLOCK=false`. G03, G06, G07 public, G10–G11, G13 và G15 tiếp tục mở. P08A và P08B chưa khởi động.

## P07B · Feature and Data Readiness

**ACCEPTED_SCOPED.** Đối chiếu Parquet và checksum xác nhận WAF publisher TRAIN còn URL, method, headers và body. ABI P08B đăng ký URI/Unicode/method/query shape tại dispatch. Nhánh raw cần tái lập mapping role và loại exposed rows trước khi project. Giữ URI100 làm dự phòng. Notes/SR-BH giữ vai trò transfer diagnostic. [Báo cáo P07B](P07B_FEATURE_AND_DATA_READINESS.md) · [Protocol P08B](../../release/v1/p08b-experiment-protocol.json)

- Corpus cô lập có 1.086 request, gồm 1.081 ca theo hợp đồng nghiệp vụ/giao diện trong 58 nhóm thiết kế. Effective support 45,99 theo nhóm. 316 URI Unicode ở direct. Gateway hiện không có URI Unicode trên signed. 2.172 dòng v2, 13 test Python đạt và hai regression Rust đạt.
- Suricata quan sát 1.074/1.074 API transaction, 0 alert. R37 295/295 signed, 0 FP. Projector direct ngoài scope đo 316 Unicode abstain và 99/463 điểm vượt ngưỡng. Số liệu không dùng để kết luận FPR production.
- AWS đọc lại `f6bd599`, R37 frozen, `MANUAL`, `AUTO_BLOCK=false`, 0 lease/kernel/pending. Holdout evaluation 0. [P08B](../../release/v1/p08b-handoff.json) chờ Owner khởi động nghiên cứu. [P08A](../../release/v1/p08a-handoff.json) bảo lưu và chờ dữ liệu Rule phù hợp. Các gate độc lập và vận hành tiếp tục mở.

## P08B · AI Model Training and Optimization

**NO_QUALIFIED_CANDIDATE.** Raw coordinate lineage khớp R19–R26–R37. Cả hai row group raw cùng chứa exposed holdout nên dùng P07 URI100 Development. 3 fit cố định. HGB thắng theo AP rồi full fit. Ứng viên đã khóa ở raw `> 0.914520800113678`. WAF VALIDATION đạt Recall 84,72%, Accuracy 87,85%, FPR 0%, Balanced Accuracy 92,36%. Recall và Balanced Accuracy không đạt điều kiện chấp nhận. [Báo cáo P08B](AI_MODEL_TRAINING_OPTIMIZATION_P08B.md) · [Evidence](../../release/v1/p08b-training-evidence.json)

- 50 nhóm đối chứng sau embargo. Signed cả hai 0/168 FP. Direct offline cả hai 316 Unicode abstain, 438 scored. HGB 243 FP, R37 99 FP. ONNX và parity URI100 đạt trong phạm vi đã chấm. Local warm p95 0,963× R37 ở lượt xác nhận.
- AWS `f6bd599`, R37 frozen, `MANUAL`, `AUTO_BLOCK=false`, 0 lease/kernel/job. Không mở holdout, không deploy. P08A bảo lưu chờ dữ liệu. P09 chưa khởi động và đang bị chặn đối với ứng viên mới. [Manifest](../../release/v1/p08b-candidate-manifest.json) · [Handoff P09](../../release/v1/p09-handoff.json)

## P08B Data Fix và R2 Readiness

**BLOCKED_EXTERNAL_DATA.** Quyền MIT R25 và mapping 405.061 tọa độ WAF Development khớp. Cả hai row group hiện tại chứa 981 tọa độ holdout đã tiếp xúc và nhiều dòng ngoài phạm vi. Cột request dùng dictionary theo column chunk và không có page index. CLI từ chối trước giải mã, không tạo artifact. Chờ Custodian cung cấp WAF Development-only theo allowlist đã khóa. [Báo cáo và yêu cầu custody](P08B_DATA_FIX_AND_R2_READINESS.md) · [Evidence](../../release/v1/p08b-data-fix-evidence.json)

- CP2/CP3 chờ raw để kiểm URI100 back-projection, collision và ABI v2. Exposure ledger đã cập nhật. Fresh benign panel và khóa giao thức thực thi R2 chưa đạt. [Data manifest](../../release/v1/p08b-r2-data-manifest.json) · [Handoff R2](../../release/v1/p08b-r2-handoff.json)
- AWS `f6bd599`, R37 frozen, `MANUAL`, `AUTO_BLOCK=false`, 0 lease/kernel/job. Giữ 0 lượt đánh giá holdout và 0 lượt huấn luyện. P08A được bảo lưu, P09 vẫn chặn HGB đã bị loại. Các release gate tiếp tục mở.

## P09A · UI Hotfix

**ACCEPTED.** Bảng Cảnh báo bỏ nhãn mặc định “Mới”, giữ trạng thái triage có ý nghĩa. Phân trang dùng chung cho Cảnh báo, Nhật ký giám sát và Hoạt động liên quan, hỗ trợ Đầu/Cuối, trang liền kề, khoảng bản ghi và giữ snapshot khi chuyển trang. Bộ lọc mới về trang 1.

- Drawer dùng trạng thái AI bằng tiếng Việt theo DTO, đặt mã và định danh trong phần kỹ thuật. `NO_AI_RECEIPT` hiển thị trung tính ở #378 và #381. Hybrid tách kết quả đã lưu, cấu hình hiện tại, cơ sở và lịch sử thực thi. #383 hiển thị số liệu tổng hợp khi có và chỉ hiện request kích hoạt đã đối chiếu.
- 21 Node test, 27 Vitest và build TypeScript/Vite đạt. Chromium trên AWS xác nhận phân trang, giữ snapshot và khoảng lọc, reset bộ lọc, CSV, lịch sử #392 ↔ #393, bốn nguồn, theme Sáng/Tối trên desktop và mobile, 0 lỗi console.
- Chỉ triển khai static assets `61682b5`. Backend `f6bd599`, PID `881845`, 8 service active, hai website HTTPS 200, API ẩn danh 401, R37 frozen, `MANUAL`, `AUTO_BLOCK=false`, 0 lease/kernel/job. [Serving manifest và rollback](../../release/v1/p09a-ui-hotfix-serving.json)
- Không tìm thấy checkpoint P09A riêng trong workspace. Handoff P09 giữ nguyên `BLOCKED_NO_QUALIFIED_CANDIDATE`. Hotfix đã kết thúc và không bắt đầu thí nghiệm AI.

## P08B-R2 · Blind Custody và kiểm chứng trước fit

**BLOCKED_TECHNICAL_OR_RESOURCE.** Quyền Custodian mới giải quyết blocker tách mù. 405.061 dòng qua CLI admission, khớp chính xác URI100 P07 theo role, component và lớp. ABI v2 có 254 đặc trưng, khớp Python/Rust trên 1.089/1.089 fixture và chiếu được 316/316 ca Unicode. Giao vector xuất hiện ở cả sáu cặp split. Coverage theo mẫu số Validation đã khóa là 1.282/1.325. Protocol dừng trước fit. [Báo cáo và điều kiện tiếp tục](AI_MODEL_TRAINING_P08B_R2.md) · [Evidence](../../release/v1/p08b-r2-training-evidence.json)

- Fresh benign panel có 706 mẫu, 50 nhóm và 288 Unicode sau đối chiếu WAF TRAIN/P07B. Ngoại tuyến R37 có 0/208 FP SIGNED và 0/187 FP trên DIRECT chấm được, với 288/475 DIRECT abstain. Không có candidate ONNX, lượt fit hoặc lượt mở holdout.
- AWS đọc lại `f6bd599`, R37 frozen, `MANUAL`, `AUTO_BLOCK=false`, 0 lease/kernel/pending. P08A giữ nguyên. P09 vẫn `BLOCKED_NO_QUALIFIED_CANDIDATE`. G03, G06, G07 public, G10–G11, G13 và G15 mở. [Handoff R2](../../release/v1/p08b-r2-handoff.json) · [Handoff P09](../../release/v1/p09-handoff.json)

## P08B-R2 · ABI v2.1 Remediation

**BLOCKED_TECHNICAL_OR_RESOURCE.** ABI v2.1 giữ nguyên prefix URI100 trên 405.061 dòng, đạt 100% coverage trên bốn split, 0 giao vector ở sáu cặp và parity Python/Rust 1.103/1.103 vector. Privacy fixture phát hiện lõi URI100 vẫn cho vector khác nhau với tên giả trong free text, kể cả cặp cùng độ dài và cấu trúc. Gate đạt 4/5, 0 fit và 0 lượt đánh giá holdout. [Báo cáo](AI_MODEL_TRAINING_P08B_R2.md) · [Bằng chứng](../../release/v1/p08b-r2-training-evidence.json)

- AWS readback khớp backend `f6bd599` và cả bốn asset frontend `61682b5`. Security PID hiện tại `905527`, SHA-256 binary khớp baseline. R37, MANUAL, `AUTO_BLOCK=false` giữ nguyên trong phiên. UI Hotfix P09A đã nghiệm thu, pipeline acceptance chưa bắt đầu. [Handoff P09](../../release/v1/p09-handoff.json)

## P09A · Pipeline cục bộ và pre-fit R2

**`LOCAL_ENGINEERING_ACCEPTED`**. Đã sửa lưu vector trong SQLite, phân loại `PENDING`/`MISSING`, tách non-API có bằng chứng và chuyển mã lý do abstain. R37 chấm 300/301 SIGNED eligible, đối soát 304/304 request, 8/8 liên kết và restart/replay không làm nhân đôi outcome. **`AWS_READ_ONLY_VERIFIED`**. AWS vẫn ở `f6bd599`/`61682b5`, **`AWS_PIPELINE_ACCEPTED = NOT_DEPLOYED_IN_THIS_PHASE`**. [Báo cáo P09A](P09A_AI_INPUT_PIPELINE_ACCEPTANCE.md)

- ABI v2.1 bảo vệ 21/21 ca khóa nhạy cảm sau sửa alias. Owner chấp thuận rủi ro còn lại chỉ cho WAF MIT ngoại tuyến. Đã khóa protocol và dùng 4 lượt fit gồm một lần khôi phục báo cáo HGB. MLP giảm thiên lệch có parity đầy đủ nhưng Recall VALIDATION 62,24%, FPR 2,95% và Fresh DIRECT 5/187 FP trên mẫu số chung so với R37 0/187. Phán quyết `NO_QUALIFIED_CANDIDATE`, 0 đánh giá holdout. P09B giữ cổng privacy runtime. P08A và các release gate đang mở được bảo lưu. [Báo cáo R2](AI_MODEL_TRAINING_P08B_R2.md) · [Hồ sơ privacy](../../release/v1/p08b-r2-privacy-assessment.json) · [Handoff](../../release/v1/p09-handoff.json)

## P09A-FINAL · Nghiệm thu pipeline trên AWS

- **`AWS_ACCEPTED_SCOPED`**. Phát hành `p09a-7022ee3` từ baseline `f6bd599` với binary Security Web và hai script scorer. Release regression đạt 29/29, fixture native 304/304 đối soát. AWS 8/8 đối soát, 7/7 SIGNED được chấm, 1 DIRECT ngoài scoring. Không có cảnh báo AI hoặc duplicate trong cohort. Fixture trên EC2 kiểm riêng `PENDING`, `MISSING` và giữ lý do `ABSTAIN`. [Báo cáo](P09A_AI_INPUT_PIPELINE_ACCEPTANCE.md) · [Evidence](../../release/v1/p09a-pipeline-evidence.json)
- SQLite có 7 receipt mới với 0 vector và 0 khóa nhạy cảm trong mẫu. Outbox live đã drain. Replay hai trigger đang chạy xác nhận 0 vector trước drain. Giữ 977 receipt lịch sử trong DB riêng mode `0600`. Snapshot rollback đã xác minh trước deploy, timer tắt sau nghiệm thu. [Serving manifest](../../release/v1/p09a-acceptance-manifest.json)
- 8/8 dịch vụ active, HTTPS 200 cả hai site, 4/4 asset `61682b5` khớp. R37, registry 59/58, DB ledger và MANUAL `AUTO_BLOCK=false` giữ nguyên. P08A bảo lưu, P09B vẫn chặn và R3 chờ dữ liệu native đại diện. 0 training, 0 holdout, các release gate đang mở được giữ. [Handoff](../../release/v1/p09-handoff.json)

## P10 · Độ phủ dữ liệu và chất lượng phát hiện

- 52/52 đối soát theo roster client. 46 Student API có evidence khớp ở edge/sensor/Audit, 34/34 SIGNED được R37 chấm và 12 DIRECT ngoài scope. Sáu trang tĩnh nằm ngoài Student API funnel theo contract. AWS giữ P09A và 4/4 asset UI. [Báo cáo P10](P10_DATA_COVERAGE_AND_DETECTION_QUALITY.md) · [Evidence](../../release/v1/p10-data-coverage-evidence.json)
- Hai bản sửa local tách scope conflict khỏi marker AI và đồng bộ metadata registry. Giữ 977 SQLite receipt cũ, chỉ diễn tập retention bằng fixture. P10 chưa triển khai lên AWS.
- P08A có kết quả kỹ thuật và benign theo detector nhưng thiếu corpus hai lớp hợp quyền. R3 có panel tổng hợp mới, runner an toàn khi resume và kết luận BLOCKED_NATIVE_DATA từ ba cấu hình R2. Không fit, không mở holdout. G03 và G06 tiếp tục mở. [P08A](../../release/v1/p08a-rule-quality-evidence.json) · [R3](../../release/v1/p08b-r3-research-evidence.json)

## P11 · Engineering Closure

- P10 bde167d đã lên AWS. Snapshot rollback P09A xác minh trước restart, timer disarm sau nghiệm thu. 36/36 đối soát, 32/32 API, 22/22 SIGNED chấm được, 59/59 revision khớp. R37, Student JAR, 4/4 UI asset, ledger và Prevention giữ nguyên. [Báo cáo](P11_ENGINEERING_CLOSURE.md) · [Serving manifest](../../release/v1/p11-acceptance-manifest.json)
- 161 Rust test duy nhất, 48 frontend và 35 Python đạt. Năm test trước đây ngoài lượt chạy đã có bằng chứng theo phạm vi. Cgroup chung 2 CPU, 4 GiB, 0 swap, 0 OOM. [Checklist](WEBSENTINEL_V1_MASTER_CLOSURE_CHECKLIST.md) · [Regression](../../release/v1/p11-regression-evidence.json)
- AWS restore được hai DB trên sandbox cùng host, G13 vẫn mở. 977 receipt SQLite còn giữ vì 251 dòng chưa đủ điều kiện và replay-key retirement chưa được xác minh. P12 có handoff bốn gói, còn chờ dữ liệu được duyệt. [Recovery](../../release/v1/p11-recovery-evidence.json) · [Retention](../../release/v1/p11-retention-evidence.json) · [P12](../../release/v1/p12-data-admission-handoff.json)

## P12 · Data Admission và Retention

- WS-09 SQLite live đã được scrub và VACUUM. 977 → 0 vector, 1.040 receipt giữ nguyên khóa replay và metadata tại thời điểm đối soát. Outbox và freelist đều 0. Kiểm thử duplicate, conflict và restore trên bản sao RAM đạt. Trên AWS 3/3 request lành tính sau cutover có R37 SCORED, 0 conflict. Snapshot pre-cut 0600 vẫn chứa 977 vector, đến hạn rà soát 11/12/2026 12:55:40 UTC. [Bằng chứng retention](../../release/v1/p12-retention-closure-evidence.json)
- CLI kiểm manifest đúng quyền từng task, lineage v2, quyền riêng tư metadata, support Kish và chống giao dữ liệu giữa các panel. Chưa nhận gói nào trong bốn gói. P08A/P08B-R3 còn thiếu cả hai lớp native đủ quyền. G03 và G06 đều thiếu 1.000 benign và 500 positive hiệu dụng. [Evidence](../../release/v1/p12-admission-evidence.json) · [Mẫu tiếp nhận](../../release/v1/p12-owner-intake-templates/README.md)
- AWS giữ backend bde167d, Security/Scorer PID 932929/918328, 8/8 service active, 2 site HTTP 200, UI 61682b5 có 4/4 asset khớp. R37, 59/58 luật và Prevention MANUAL, AUTO_BLOCK=false giữ nguyên. 0 huấn luyện mới, 0 lượt đánh giá Holdout. Các gate G03, G06, G07 public, G10–G11, G13 và G15 vẫn mở. [Báo cáo P12](P12_DATA_ADMISSION.md) · [Checklist](WEBSENTINEL_V1_MASTER_CLOSURE_CHECKLIST.md)

## P12-AUTO và P13A · Tải sơ bộ, Cross-Host DR và kiểm tra dữ liệu

- WS-23 đóng theo phạm vi test-only. WS-14 có bằng chứng phục hồi ngoài EC2. Backup mã hóa 61.254.131 byte khớp 19/19 thành phần, hai DB phục hồi trên PostgreSQL 18 cô lập sau 4,632 giây cùng kiểm artifact. G13 mở cho full-service boot, cutoff phối hợp và ký gửi khóa độc lập. [Báo cáo](P12_AUTO_AND_P13A_CLOSURE.md) · [Bằng chứng DR](../../release/v1/p13a-offhost-dr-evidence.json)
- Pha đồng thời 208/208 request đối soát đủ, 0 lỗi HTTP. Soak 900/900 request trong 15 phút, 0 restart/OOM/lỗi journald trong các mẫu đo. Phiên AWS hết hạn sau soak, còn thiếu đối soát 600 API, sensor cuối cửa sổ và readback EC2 cuối phiên. Readback HTTPS đạt 2 site 200, 4/4 asset khớp. WS-21 mở do binary rebuild chưa khớp SHA phục vụ. [Bằng chứng tải](../../release/v1/p13a-preliminary-load-soak-evidence.json) · [Bằng chứng vận hành](../../release/v1/p13a-operational-evidence.json)
- Chạy 98 mẫu loopback benign, còn 6 mẫu sau so digest với bốn tập exposure. Preflight 4/4, admission và niêm phong 0/4 vì thiếu gói đạt quyền, nhãn và lineage. 0 huấn luyện và 0 đánh giá Holdout. [Bằng chứng dữ liệu](../../release/v1/p12-admission-evidence.json)
