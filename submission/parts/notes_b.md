# Ghi chú vai B (nguyên liệu cho submission/REPORT.md)

Chỉ ghi những gì đã thực sự xảy ra trên máy. Mọi ô cần số đo của lần chạy thật được
đánh dấu `CHƯA CHẠY` — **không điền số nếu chưa chạy**, vì bịa bằng chứng bị 0 điểm mục đó.

## 1. Thành phần vai B

| Thành phần | Vai trò | Cổng |
|---|---|---|
| `litellm` | Một cổng LLM duy nhất, alias `llm` + `embed`, virtual key có ngân sách, 3 MCP sau một `/mcp` | 28108 |
| `agent-api` | Hỏi → quyết định → ghi; checkpoint Postgres; duyệt người | 28101 |
| `mcp-actions` | Công cụ ghi duy nhất `create_credit_request`, idempotent | 28114 |
| `sandbox-runner` | `run_python` trong container dùng một lần, không mạng | nội bộ |
| `research-agent` | Tác vụ A2A có trích nguồn, không bao giờ treo | 28111 |
| `langfuse-web` / `langfuse-worker` / `clickhouse` / `redis` | Trace | 28109 |

## 2. Quyết định kiến trúc và lý do

- **Hai lớp phân quyền**: backend kiểm JWT rồi *lọc danh sách công cụ theo vai*, và mỗi
  MCP server **verify lại** token. Nếu chỉ tin backend thì ai gọi thẳng MCP là qua mặt được.
- **Idempotency bằng ràng buộc CSDL**, không bằng kiểm tra trước khi ghi:
  `UNIQUE(idempotency_key)` + `INSERT ... ON CONFLICT DO NOTHING` rồi SELECT lại. Hai yêu cầu
  đồng thời vẫn chỉ sinh một dòng; kiểm-rồi-ghi thì không.
- **Khóa idempotency = sha256(thread, account, số tiền, lý do)** nên gửi lại cùng yêu cầu là
  cùng khóa, còn đổi số tiền là yêu cầu khác.
- **Duyệt người bằng `interrupt` của LangGraph**, không phải cờ trong prompt: mô hình không
  có đường nào tự bỏ qua bước duyệt.
- **Sandbox**: `network_mode=none`, `read_only`, `cap_drop ALL`, `no-new-privileges`,
  user 65534, pids/mem/cpu giới hạn, `/tmp` tmpfs `noexec`, container xóa ngay sau khi chạy.
- **Trace không được làm hỏng đường chạy chính**: thiếu khóa Langfuse thì tắt trace, agent
  vẫn trả lời; `flush()` nuốt mọi lỗi.
- **Khóa nhà cung cấp chỉ nằm trong `.llm.env`** (chmod 600, đã gitignore), chỉ `litellm` đọc.
  Virtual key của từng service do `scripts/init_gateway.py` cấp, không bao giờ in ra log.

## 3. Lỗi thật đã gặp (vai B) — mục 9 của báo cáo

1. **`RunResult` nuốt mất ký tự xuống dòng cuối.** Test `stdout == "5050\n"` rớt với `'5050'`.
   Nguyên nhân gốc: `Contract` dùng chung đặt `str_strip_whitespace=True`, áp cho cả stdout
   của sandbox. Sửa: `RunResult` ghi đè `str_strip_whitespace=False`. Không sửa cấu hình
   chung vì các hợp đồng khác vẫn cần cắt khoảng trắng.
2. **Test ghi khóa giả vào `.env` thật.** `ensure_keys(..., key_file=KEY_FILE)` gắn giá trị
   mặc định *lúc import*, nên `monkeypatch.setattr(module, "KEY_FILE", tmp)` không chuyển
   hướng được; hai dòng `PIPELINE_LITELLM_KEY`/`KNOWLEDGE_LITELLM_KEY` bị ghi đè bằng
   `sk-fake-*`. Sửa: mặc định `None`, giải quyết đường dẫn lúc gọi; test luôn truyền đường
   dẫn tạm; đã dọn `.env` và xóa `.work/litellm-keys.env`.
3. **Hai vai dùng hai phiên bản MCP SDK.** `mcp-actions` viết trên `mcp 2.3.0` (`MCPServer`),
   còn `mcp-data`/`mcp-knowledge` của vai A ghim `mcp==1.30.0` (`FastMCP`); một môi trường ảo
   không chạy được test của cả hai. Sửa: vai B hạ về 1.30.0 và dùng chung
   `shared/role_a/mcp_server.Authentication`.
4. **`AgentCard` của a2a-sdk 1.4.1 không có trường `url`/`protocol_version`.** Đó là kiểu
   protobuf: phải dùng `supported_interfaces=[AgentInterface(url=..., protocol_binding=...)]`.
   Kèm theo: `TaskState` là enum proto nên so sánh phải qua `TaskState.Name(...)`.
5. **Ghim `langfuse==3.9.0` nhưng test chạy trên 5.3.0.** Container sẽ cài bản chưa ai chạy.
   Sửa: ghim đúng 5.3.0.
6. **Langfuse đòi `ENCRYPTION_KEY` dài đúng 64 ký tự hex**, trong khi `scripts/init_env.py`
   sinh `token_hex(24)` = 48 ký tự → `langfuse-web` sẽ không khởi động. Sửa: thêm tập `HEX64`
   theo đúng mẫu sẵn có của `AIRFLOW_FERNET_KEY`.
7. **Tên trace lệch hợp đồng.** Bộ test của vai A tìm trace tên `agent-chat` theo
   `sessionId = "<sub>:<thread_id>"`; bản đầu của `tracing.py` không đặt tên trace. Sửa:
   `run_name="agent-chat"`.
8. **`langfuse-web`/`worker` không với tới Postgres**: hai service đặt trên `obs-net`, nhưng
   `postgres` của A chỉ nằm trên `core-net`. Sửa: thêm `core-net`.
9. **`Probe` chỉ có `kernel` và `runtime`**, test case 8 ban đầu assert cả `network` và
   `read_only` (không tồn tại). Sửa: assert đúng trường có thật, còn việc chặn mạng thì kiểm
   bằng cách bảo agent gọi mạng trong sandbox và phải thất bại.

## 4. Ô cần số đo của lần chạy thật

| Mục báo cáo | Trạng thái | Lệnh sinh bằng chứng |
|---|---|---|
| 2. Môi trường chạy thật | CHƯA CHẠY | `docker info`, `uname -srm`, `curl -s localhost:28101/sandbox/probe` |
| 3. Bảng service + RAM | CHƯA CHẠY | `make ps`, `docker stats --no-stream` |
| 4. Ba lần `make test` | CHƯA CHẠY | `make test \| tee evidence/role-b-test-run-<n>.txt` |
| 7. SLO, alert, panel, trace | CHƯA CHẠY | ảnh Grafana 28107, trace Langfuse 28109 (che khóa) |
| 8. Chi phí LLM | CHƯA CHẠY | `curl -H "Authorization: Bearer $LITELLM_MASTER_KEY" localhost:28108/key/info` |
