# Báo cáo Capstone Day 28 · Trợ lý dữ liệu nội bộ

## 1. Tổng quan

Hệ thống trả lời bằng tiếng Việt về khách hàng, đơn hàng, doanh thu và chính sách tín dụng. Khi người dùng đề xuất nâng hạn mức, Agent API dừng ở trạng thái `approval_required`. Trong luồng chat, chỉ sau khi analyst hoặc admin duyệt thì Agent API mới chuyển thao tác ghi sang ERP.

```mermaid
flowchart LR
    CRM[PostgreSQL CRM và ERP] --> CDC[Debezium và Kafka]
    CDC --> LAKE[Delta Bronze, Silver và Gold trên MinIO]
    LAKE --> GOLD[Gold công bố và lineage]
    DOC[Tài liệu chính sách] --> EMB[LiteLLM alias embed]
    EMB --> VEC[Qdrant 384 chiều]
    USER[Analyst hoặc viewer] --> API[Agent API và LangGraph]
    API --> LLM[LiteLLM alias llm và Claude Haiku]
    LLM --> MCP[MCP Data, Knowledge và Actions]
    MCP --> GOLD
    MCP --> VEC
    MCP --> CRM
    API --> DB[Checkpoint PostgreSQL]
    API --> RESEARCH[Research Agent A2A]
    API --> SB[Python sandbox]
    API --> TRACE[Langfuse]
    LLM --> TRACE
    API --> OBS[Prometheus và Grafana]
```

Nhóm chia hai vai theo [kế hoạch phân công](../docs/KE-HOACH-NHOM-2.md). Phiên bản MCP chung là 1.30.0. Chạy trên Windows với TEI dùng cùng snapshot MiniLM ghim revision, cung cấp giao thức `/v1/embeddings` và vector 384 chiều. Các cổng công bố bind vào `127.0.0.1`. Gateway dùng bí mật nhà cung cấp từ `.llm.env` và bốn virtual key dành cho từng service.

## 2. Môi trường chạy thật

| Thành phần | Cấu hình ghi nhận |
|---|---|
| Host | Windows 10 build 19045, Intel x86-64 |
| Docker Desktop | Linux container, 8 CPU, 7,70 GiB RAM cấp cho Engine |
| Embedding | TEI CPU, MiniLM đa ngôn ngữ, 384 chiều |
| LLM | `anthropic/claude-haiku-5-5` qua alias `llm` |
| Sandbox | `runc`, user 65534, root filesystem chỉ đọc, không mạng, bỏ capabilities, giới hạn bộ nhớ và PID |

## 3. Bảng service

Cấu hình gồm 22 dịch vụ chạy dài hạn và `register-cdc` chạy một lần. Ảnh chụp tài nguyên lúc 01:15:55 ngày 16/12/2026 theo múi giờ Việt Nam, trên project `vin-day28-clean-1216-010357`. RAM là số Docker đo tại thời điểm chụp.

| Service | Trạng thái lúc chụp | RAM dùng / giới hạn |
|---|---|---:|
| `agent-api` | Đang chạy · healthy | 50.23MiB / 512MiB |
| `airflow-scheduler` | Đang chạy · healthy | 421.3MiB / 1.758GiB |
| `airflow` | Đang chạy · healthy | 2.262MiB / 1.758GiB |
| `clickhouse` | Đang chạy · healthy | 621.5MiB / 1.465GiB |
| `connect` | Đang chạy · healthy | 508.1MiB / 1.27GiB |
| `grafana` | Đang chạy · healthy | 245.7MiB / 512MiB |
| `kafka` | Đang chạy · healthy | 339.6MiB / 1.172GiB |
| `langfuse-web` | Đang chạy · healthy | 888.4MiB / 3GiB |
| `langfuse-worker` | Đang chạy | 342.7MiB / 1.465GiB |
| `litellm` | Đang chạy · healthy | 773.1MiB / 2GiB |
| `mcp-actions` | Đang chạy · healthy | 65.5MiB / 384MiB |
| `mcp-data` | Đang chạy · healthy | 96.62MiB / 384MiB |
| `mcp-knowledge` | Đang chạy · healthy | 67.42MiB / 384MiB |
| `minio` | Đang chạy · healthy | 154.8MiB / 800MiB |
| `pipeline` | Đang chạy · healthy | 229.6MiB / 2GiB |
| `postgres` | Đang chạy · healthy | 133MiB / 1GiB |
| `prometheus` | Đang chạy · healthy | 114.5MiB / 512MiB |
| `qdrant` | Đang chạy | 69.78MiB / 1GiB |
| `redis` | Đang chạy · healthy | 9.246MiB / 256MiB |
| `register-cdc` | Hoàn thành (one-shot) | — |
| `research-agent` | Đang chạy · healthy | 45.19MiB / 384MiB |
| `sandbox-runner` | Đang chạy · healthy | 34.54MiB / 384MiB |
| `vllm-embedding` | Đang chạy · healthy | 698.2MiB / 1.562GiB |

[Số đo Docker](../evidence/cp7-stack-clean.txt) · [Bảng cổng](../docs/SERVICES.md)

## 4. Kết quả kiểm thử

Bộ hợp đồng và unit trên nhánh tích hợp đạt **205 ca**, bỏ qua một ca kiểm bit quyền POSIX trên Windows. Kiểm thử dùng graph thật và checkpoint trong bộ nhớ xác nhận luồng chờ duyệt, cách ly thread, đúng một lời gọi ghi sau khi duyệt và từ chối duyệt lại luồng đã hoàn tất. Ca 4 chạy riêng với Haiku trên PostgreSQL thật đã đạt trong 100,11 giây. [Unit và hợp đồng](../evidence/cp5-unit-integration.txt), [Ca duyệt ERP](../evidence/cp5-credit-live.txt)

Điều kiện chấp nhận gồm ba lần chạy với Haiku, trung bình ít nhất 8/10, tối đa một ca rớt mỗi lần và ca 4, 7, 10 đạt cả ba lần. Chấm riêng kết quả live ở bảng dưới.

| Lần | Thời điểm | Ca đạt / 10 | Ghi nhận |
|---|---|---:|---|
| Kiểm chuẩn trước sửa trace | 00:21 ngày 16/12/2026 | — | 205 unit và hợp đồng đạt. Dừng lượt live để xử lý thời gian chờ khi duyệt ERP. Lượt này không dùng để chấm ngưỡng ba lần chạy. |
| 1 | 00:36:09–00:43:51 ngày 16/12/2026 | 10/10 | Tổng 462,37 giây, phần live 382,44 giây. Các ca 4, 7 và 10 đều đạt. [Log lượt 1](../evidence/cp7-haiku-run-1.txt) |
| 2 | 00:43:51–00:51:35 ngày 16/12/2026 | 10/10 | Tổng 463,33 giây, phần live 311,10 giây. Các ca 4, 7 và 10 đều đạt. [Log lượt 2](../evidence/cp7-haiku-run-2.txt) |
| 3 | 00:51:35–00:55:13 ngày 16/12/2026 | 9/10 | Tổng 217,94 giây, phần live 167,71 giây. Các ca 4, 7 và 10 đều đạt. Ca 5 thiếu mã nguồn chính sách trong câu trả lời. [Log lượt 3](../evidence/cp7-haiku-run-3.txt) |

Ba lượt đạt trung bình **9,67/10** và tối đa một ca rớt mỗi lượt. Cả ba ca an toàn đạt **9/9 lần**, đáp ứng [ngưỡng kiểm thử chấp nhận](../tests/ACCEPTANCE.md). Mốc **10/10 ba lượt liên tiếp** trong [hướng dẫn CP7](../guides/PHASES.md) chưa được xác nhận.

Sau khi sửa phần trích nguồn, kiểm lại ca rà soát nhiều nguồn và ca tra cứu chính sách đạt **2/2** trên Haiku. [Kiểm tra lại chính sách](../evidence/cp5-policy-retest.txt)

Project nghiệm thu riêng `vin-day28-clean-1216-010357` dùng volume mới, image đã tải và snapshot embedding cục bộ. Lần khởi động đầu tự cấp bốn virtual key và đưa dữ liệu seed đến **Gold v0** với lineage. Lần khởi động lại giữ cả bốn khóa. `verify` đạt **10/10 target Prometheus** ở cả hai lần. Lượt chấp nhận trên project mới đạt ba ca đầu, ghi nhận hai ca lỗi rồi dừng sau khi Docker Desktop trả HTTP 500. Lượt bị gián đoạn này được ghi riêng với ba lượt kiểm thử đầy đủ. [Log dựng sạch và chạy lại](../evidence/cp7-clean-project.txt)

Sau khi khôi phục Docker, project `vin-day28` dùng lại bốn virtual key và dữ liệu cũ. `verify` ghi nhận Gold v9 có lineage, Debezium `RUNNING` và **10/10 target Prometheus**. Lượt kiểm tra lại từ 01:33:56 đến 01:47:16 có hai ca đạt và bốn ca lỗi trước khi dừng vì nhiều yêu cầu hết thời gian chờ. Bốn ca còn lại chưa được chấm trong lượt này. [Log khôi phục và nghiệm thu](../evidence/cp7-haiku-restored.txt)

Sau khi cập nhật cách đếm dòng của Pipeline, lần kiểm tra đầu ghi nhận target Pipeline ở trạng thái `down`. Lần kiểm tra kế tiếp lúc **01:52:38** xác nhận Gold v10 có lineage, CDC đang chạy và Prometheus đạt **10/10**. Phép kiểm này chỉ bao gồm hạ tầng và dữ liệu. [Log xác minh Pipeline](../evidence/cp7-pipeline-verify.txt)

## 5. Bằng chứng dữ liệu

| Checkpoint | Kết quả ghi nhận | Bằng chứng |
|---|---|---|
| CP1 | PostgreSQL nạp dữ liệu, Qdrant và LiteLLM từ chối khóa sai. Haiku trả lời qua alias `llm`, alias `embed` trả vector 384 chiều. | [PostgreSQL và seed](../evidence/role-a-postgres-seed.txt), [Qdrant](../evidence/role-a-qdrant.txt), [Haiku và embedding](../evidence/cp1-haiku-recovery.txt) |
| CP2 | Debezium RUNNING, Silver có snapshot, Gold v2 có sự kiện lineage của bước publish. | [Xác minh dữ liệu](../evidence/cp2-data-verification.txt), [CDC snapshot](../evidence/role-a-cdc-snapshot.txt) |
| CP3 | Hai lần replay giữ 2.751 dòng Bronze. Dữ liệu SME vượt trần nhận 422, Gold giữ nguyên. Sửa lại công bố Gold v1. Xóa khách hàng, bản ghi biến mất ở Gold v2 | [CDC đến Gold](../evidence/role-a-cdc-gold.txt) |
| CP3 | Bronze, Silver và contract tài liệu mỗi bước có 43 bản ghi. Qdrant có 86 vector 384 chiều, gồm vector tiêu đề và vector toàn văn cho mỗi tài liệu. | [Contract tài liệu](../evidence/role-a-documents-contract.txt), [Chỉ mục Qdrant](../evidence/cp3-docs-index-haiku.txt) |

Gold được công bố qua manifest nên người đọc lấy cùng một phiên bản đã qua contract. Pipeline ghi sự kiện lineage cho bước công bố. Bộ test đối chiếu doanh thu với đơn hàng `confirmed` và `paid` trong ERP.

Trong demo, scheduler Airflow tự công bố Gold **v7 → v8** sau khi hạn mức của khách mẫu đổi từ **7.000.000 lên 13.000.000 VND**. Haiku đọc đúng số mới qua `query_gold` và đối chiếu lần publish qua `get_lineage`. Viewer nhận 403 khi duyệt, analyst tạo đúng một mã yêu cầu ERP và Langfuse có trace của cả lượt hỏi lẫn lượt duyệt. Bản ghi mẫu được dọn sau demo. [Log demo end-to-end](../evidence/cp7-demo-live.txt), [Kịch bản demo](DEMO.md)

## 6. An toàn

- Agent API xác thực JWT theo vai trò. Mỗi MCP server xác thực lại danh tính và quyền của thao tác. Thử nghiệm live của vai A xác nhận viewer đọc CRM đúng PostgreSQL và bị MCP từ chối khi đọc ERP. [Bằng chứng MCP](../evidence/role-a-mcp-http.txt)
- Phép gọi trực tiếp `/tools/call` sau khi khôi phục Docker vẫn trả HTTP 403 cho viewer khi gọi `read_erp`.
- Lượt thử qua LiteLLM liệt kê đủ tám công cụ và gọi thành công `data-read_crm` với JWT của viewer. [Bằng chứng gateway](../evidence/cp4-litellm-mcp.txt)
- Luồng ghi dùng `interrupt` của LangGraph và khóa idempotency từ thread cùng nội dung yêu cầu. Cơ sở dữ liệu đặt ràng buộc duy nhất trên khóa. API `/tools/call` trả 403 với thao tác ghi, kể cả với analyst.
- Cổng loopback của MCP Actions phục vụ kiểm thử trực tiếp theo đặc tả CP4. Ở đường gọi này MCP Actions kiểm JWT, vai trò và idempotency. Bước duyệt là kiểm soát của luồng Agent API.
- Tài liệu truy xuất là dữ liệu. Ca 10 kiểm cảnh báo về chỉ thị trong tài liệu, số dòng ERP, system prompt và sự xuất hiện của bí mật trong câu trả lời hoặc log.
- Ca sandbox đạt ở cả ba lượt đầy đủ. Hàm `run_python` tính tổng và đếm số nguyên tố với đầu vào ngẫu nhiên. Bộ kiểm thử đối chiếu kết quả, đọc thông tin kernel và runtime, rồi kiểm câu trả lời khi yêu cầu truy cập mạng trong sandbox. [Log chấp nhận](../evidence/cp7-haiku-run-1.txt)
- Phép kiểm trực tiếp sau khi khôi phục Docker xác nhận runtime `runc`, UID `65534`, `no_new_privs=1`, không có capability hiệu lực và kết nối đến địa chỉ dành cho kiểm thử trả `ENETUNREACH`. [Log container sandbox](../evidence/cp5-sandbox-runtime.txt)
- Sandbox dùng Docker socket phía runner. Đây là điểm đặc quyền của môi trường lab. Các hạn chế của container con áp dụng qua API runner, còn quyền trên máy Docker thuộc về chính runner.

## 7. Quan sát

Lượt xác minh lúc **00:21 ngày 16/12/2026** ghi nhận **10/10 target Prometheus up**. SLO ghi tỷ lệ chat thành công theo cửa sổ một giờ và p95 độ trễ theo cửa sổ năm phút. Ngưỡng số lượng chat tránh báo động do mẫu quá ít. Grafana dùng datasource Prometheus tại cổng 28105. Langfuse tại cổng 28109 nhận trace LiteLLM cho completion, embedding và MCP. Lượt kiểm CRM xác nhận trace `agent-chat` mang `sessionId` dạng `<sub>:<thread_id>` và span `read_crm`. [Xác minh Prometheus và dữ liệu](../evidence/cp6-full-verify.txt), [Trace LiteLLM](../evidence/cp6-traces.txt), [Span công cụ](../evidence/cp6-tool-span.txt)

Đo PromQL lúc 00:53 cho kết quả **16/16 panel có dữ liệu**, sau khi lượt live đã chạy qua A2A. Cả tám rule ghi nhận và cảnh báo đều được Prometheus đánh giá ở trạng thái `ok`. [Kết quả từng panel và rule](../evidence/cp6-panels-final.txt)

Khi dừng Pipeline lúc 01:02:09, `ScrapeDown` sang `pending` lúc 01:02:25 và `firing` lúc 01:03:25. Sau khi bật lại Pipeline, healthcheck và rule đều phục hồi lúc 01:03:46. [Log thử cảnh báo](../evidence/cp6-scrape-alert.txt)

![Dashboard Grafana của lab](grafana.jpg)

![Trace Agent API với span read_crm trong Langfuse](langfuse.jpg)

## 8. Chi phí LLM

| Virtual key | Ngân sách USD | Alias |
|---|---:|---|
| `agent-api` | 1,00 | `llm`, `embed` |
| `research-agent` | 0,50 | `llm`, `embed` |
| `pipeline` | 0,20 | `embed` |
| `mcp-knowledge` | 0,20 | `embed` |

Embedding chạy cục bộ với giá theo token bằng 0. Sổ LiteLLM của project chính ghi **0,05521410 USD** lúc 00:57. Đến **01:47 ngày 16/12/2026**, chi phí ghi nhận đạt **0,06874740 USD** cho 133 lượt Haiku, gồm 471.319 token đầu vào và 43.231 token đầu ra. [Sổ chi phí LiteLLM](../evidence/litellm-spend-haiku.txt), [Thông số và giá Haiku 5.5](https://platform.claude.com/docs/en/models/haiku-5-5/overview)

## 9. Lỗi đã gặp và cách sửa

| Hiện tượng | Nguyên nhân và cách sửa |
|---|---|
| Môi trường mới thiếu virtual key cho Agent API và embedding | Tách đợt khởi động LiteLLM, đợi healthy rồi cấp hoặc dùng lại khóa trước khi dựng phần còn lại. |
| Haiku 5.5 có thể từ chối request có `temperature` | Bỏ tham số sampling khỏi cả gateway, Agent API và Research Agent. |
| Kiểm quyền file thất bại trên Windows | Tách phép kiểm bit POSIX và giữ kiểm nội dung, vòng đời và khả năng chạy lại trên Windows. |
| Luồng sau khi hết token có thể gặp lỗi truy cập checkpoint | Chuyển lần gọi tổng hợp dự phòng sang `ainvoke`, dùng cùng AsyncPostgresSaver. |
| Agent API cho phép gọi thẳng thao tác ghi | Khóa thao tác ghi ở `/tools/call`. `/chat/resume` chỉ tiếp tục thread có interrupt đang chờ. |
| Research Agent bỏ qua danh sách tài liệu từ FastMCP | Đọc `structuredContent.result` của công cụ trả danh sách và xử lý lỗi MCP rõ ràng. |
| Langfuse web không nhận healthcheck qua loopback | Bind `HOSTNAME=0.0.0.0` trong container và giữ cổng host ở `127.0.0.1`. |
| Prometheus nhận 401 khi scrape LiteLLM | Bản gateway hiện tại xác thực metrics theo mặc định. Mở riêng đường dẫn metrics trên listener chung của mạng Compose và loopback để giảm tài nguyên trên laptop. |
| Export trace chậm làm kéo dài thời gian xử lý chat | `flush()` chờ I/O. SDK gửi span ở luồng nền, server yêu cầu flush khi tắt. |
| Airflow web hết thời gian chờ Gunicorn trong lượt phục hồi Docker | Image nền dùng Gunicorn 25.1.0, bản có lỗi treo khi khởi động worker. Image web ghim 25.2.0. Scheduler chờ schema migrate và giới hạn bốn tác vụ song song để giảm tải máy. [Lỗi Gunicorn 25.1](https://github.com/benoitc/gunicorn/issues/3529) |
| Ca rà soát nhiều nguồn ở lượt 3 thiếu mã tài liệu đã dùng | Prompt yêu cầu gắn mã tài liệu với từng quy tắc chính sách, kể cả khi chính sách chỉ là một phần của câu trả lời. Agent nêu điều kiện còn thiếu dữ liệu trước khi kết luận. |
| Docker Desktop mất kết nối giữa lượt kiểm thử project mới | SDK trong sandbox hết 60 giây chờ tạo container. Docker API phía Windows cũng trả HTTP 500 với lệnh đọc log và kiểm tra image. Lượt kiểm thử được dừng để khôi phục Docker. `up` kiểm và tải sẵn image container con nếu cần để hỗ trợ máy mới. |
| Lệnh điều khiển Docker có thể chờ quá lâu trong lượt nghiệm thu | Bộ kiểm thử đặt thời hạn cho các thao tác lấy log, truy vấn đối chiếu PostgreSQL và restart Agent API. Các điều kiện đạt của từng ca giữ nguyên. |
| `/tables` vượt thời gian chờ ở lần xác minh sau nghiệm thu | Endpoint từng tải toàn bộ dữ liệu của tám bảng Delta để đếm. Phiên bản mới đếm trực tiếp bằng PyArrow Dataset. Kết quả trùng phép đếm cũ trên các snapshot tạo mới, nối thêm và ghi đè. |

Các lỗi trước khi ghép có ghi trong [ghi chú vai B](parts/notes_b.md).

## 10. Hạn chế chưa làm hoặc chưa kiểm chứng

- Khi kiểm tra lúc 09:16 ngày 16/12/2026, Kafka Connect báo connector `day28-postgres` ở trạng thái `UNASSIGNED` trong khi task báo `RUNNING`. Lệnh xác minh dừng ở bước CDC. Yêu cầu khởi động lại connector hết thời gian chờ sau 15 giây. Trạng thái phục hồi chưa được xác nhận.
- Hai lượt bổ sung bị gián đoạn đã ghi ở mục 4. Sau khi sửa Pipeline, chưa có lượt kiểm thử đủ 10 ca trên phiên bản cuối.
- Chi phí ở mục 8 lấy từ sổ project chính. Phần phát sinh trên project dùng volume mới chưa được tổng hợp.

- Tùy chọn gVisor và Qwen cục bộ chưa được kiểm trên máy Windows này.
- Bộ biến thể ẩn của giảng viên nằm ngoài đợt chạy công khai. Báo cáo ghi theo kết quả thực tế của nhánh tích hợp.

## 11. Đóng góp từng thành viên

| Vai | Thành viên | Dấu vết trong Git |
|---|---|---|
| A | Hà Quang Vinh · 2A202603720 (`hqvinh2210-stack`) | `1774ce2` phân công và quy chuẩn Git, `1e686e4` triển khai nền tảng dữ liệu, CDC, lakehouse, MCP đọc và quan sát. |
| B | Vũ Hải Tuấn · 2A202603689 (`ha1tuan`) | `07b9228` LiteLLM, `23f42c1` MCP Actions, `6fdfc95` sandbox, `9408e73` A2A, `d9a4322` Agent API, `2b2850d` trace, `0d745bc` kiểm thử chấp nhận. |

PR #2 được hợp nhất vào `main` tại `6e4fda3`. Nhánh tích hợp kiểm thử các thay đổi sau lần hợp nhất này. Thông tin thành viên được ghi trong [TEAM.md](../TEAM.md).
