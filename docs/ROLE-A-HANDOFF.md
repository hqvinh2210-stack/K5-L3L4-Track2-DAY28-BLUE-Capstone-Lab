# Bàn giao vai A

## Cấu hình ghép nối

Alias `llm` dùng Claude Haiku 5.5 qua Anthropic. Đặt `LLM_MODEL=anthropic/claude-haiku-5-5` trong `.env` và `LLM_API_KEY` trong `.llm.env`. Vai B nạp `.llm.env` vào LiteLLM và ánh xạ `llm` sang `os.environ/LLM_MODEL` với `api_key: os.environ/LLM_API_KEY`. [Trang cấp API key Anthropic](https://platform.claude.com/keys/api-keys) · [Mã model trên LiteLLM](https://docs.litellm.ai/blog/claude-haiku-5-5)

Hai khóa `PIPELINE_LITELLM_KEY` và `KNOWLEDGE_LITELLM_KEY` được cấp từ gateway LiteLLM của nhóm, có thể giới hạn quyền ở alias `embed`. `LANGFUSE_PUBLIC_KEY` và `LANGFUSE_SECRET_KEY` thuộc project trên Langfuse cục bộ. [LiteLLM Virtual Keys](https://docs.litellm.ai/docs/proxy/virtual_keys) · [Langfuse API Keys](https://langfuse.com/faq/all/where-are-langfuse-api-keys)

| Luồng | Cấu hình |
|---|---|
| LiteLLM → embedding | Mạng Compose `models`. Alias `embed` trỏ đến `http://vllm-embedding:8000/v1`, tên mô hình phục vụ là `embed`, kết quả 384 chiều. |
| Pipeline và MCP Knowledge → LiteLLM | Mạng `agents-net`, URL `http://litellm:4000`. Thêm virtual key riêng vào `PIPELINE_LITELLM_KEY` và `KNOWLEDGE_LITELLM_KEY` trong `.env` cục bộ. Khóa provider nằm trong `.llm.env` dành cho LiteLLM. |
| LiteLLM → MCP đọc | Streamable HTTP `http://mcp-data:8000/mcp` và `http://mcp-knowledge:8000/mcp`. Chuyển tiếp Bearer JWT của người dùng trong `Authorization`. Hai server kiểm HS256, issuer `vin-day28`, `exp/sub/role` và quyền từng tool. |
| Agent Actions → Postgres | `postgres:5432/capstone`, user `agent_app`, `APP_DB_PASSWORD`. Chỉ có SELECT trên CRM/ERP/serving và INSERT vào `erp.credit_requests`. `idempotency_key` có UNIQUE. |
| Checkpoint và dịch vụ của B → Postgres | `postgres:5432`, mạng `core-net`. DB/user `agent/agent_state`, `litellm/litellm`, `langfuse/langfuse` dùng các biến mật khẩu tương ứng trong `.env.example`. |
| Langfuse → MinIO | `http://minio:9000` từ `obs-net`, bucket `langfuse` và `artifacts`. Pipeline tạo bucket khi khởi động. |
| Prometheus → service B | Scrape `/metrics` ở cổng nội bộ 8000 cho `agent-api`, `mcp-actions`, `research-agent`, `sandbox-runner`. Kết nối ba service đầu qua `obs-net`, sandbox qua `sandbox-net`. LiteLLM ở `litellm:4000/metrics/`. Nếu B yêu cầu xác thực metrics, cập nhật scrape config cùng A. |
| Ca chấp nhận A → runner B | `tests/acceptance/test_reads.py` dùng pytest, biến `DAY28_ACCEPTANCE=1` do `make test` đặt. `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` dùng để đọc trace. Đặt `TEST_ANALYST_SUB` nếu JWT của tài khoản analyst dùng subject khác `analyst`. |

Quyền tài liệu `research` tương đương `viewer`. Kết quả MCP dùng tên tool ngắn. `query_gold` trả `{gold_version, rows}`. `search_documents` trả danh sách `{doc_id, title, category, min_role, content, score}`. `get_document` trả một bản ghi tương tự, bỏ trường `score`. Hai MCP đọc hiện có bộ kiểm JWT cục bộ để chạy thử độc lập. Khi B bàn giao `shared/auth/`, nhóm có thể tái sử dụng bộ kiểm JWT chung qua lớp `Authentication` trong `shared/role_a/mcp_server.py`.

## Vận hành dữ liệu

- `confirmed_total_vnd` và `confirmed_count` gồm đơn `confirmed` và `paid`. `open_request_count` gồm yêu cầu `submitted`. Gold và serving dùng cùng công thức.
- Pipeline chạy một worker và tuần tự hóa các bước ghi. Bronze lưu offset theo topic và partition. Bronze có thể tiếp tục Silver sau khi một bước hạ nguồn lỗi. Contract lỗi ghi cách ly và chặn Gold của đúng snapshot. Sửa nguồn sẽ tạo snapshot mới.
- API đọc cả hai bảng Delta theo phiên bản trong manifest. Postgres được cập nhật bằng một transaction trước khi ghi manifest. Nếu MinIO gặp lỗi sau khi Postgres commit, gọi lại publish để đồng bộ. Trong thời gian đó, client cần dùng API theo manifest nếu cần đúng phiên bản.
- Init PostgreSQL chỉ đọc seed khi volume trống. Dùng `DAY28_SEED` và volume riêng cho thử nghiệm seed khác. Seed chuẩn không sử dụng mã khách cố định trong test.
- Hai registry từ chối image MinIO khi kiểm tra. Service `minio` dùng [Silo tương thích S3](https://silo.pgsty.com/download/) với image ghim phiên bản, giữ nguyên endpoint 9000 và console 9001.
- Khi `PIPELINE_LITELLM_KEY` còn trống, có thể gọi thủ công các bước tài liệu đến `docs_contract`. Để kiểm tra ngữ nghĩa qua MCP cần alias thật của B.

## Lệnh kiểm tra

```bash
python -m pip install -r services/pipeline/requirements.txt -r services/mcp_data/requirements.txt pytest
python -m pytest tests/contracts tests/unit -q
make up A_ONLY=1
make verify A_ONLY=1
```

A_ONLY khởi động dữ liệu và quan sát ở phía A. Prometheus có năm target phía A, các target phía B sẽ hoạt động khi ghép service. Chạy `make verify` sau khi DAG CDC công bố Gold và Prometheus đã scrape. Để lưu bằng chứng có thể chuyển đầu ra kiểm tra vào `evidence/` và ghi thời điểm theo UTC.
