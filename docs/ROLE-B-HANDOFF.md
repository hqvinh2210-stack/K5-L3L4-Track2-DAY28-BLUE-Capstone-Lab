# Bàn giao vai B

Đối ứng với [bàn giao vai A](ROLE-A-HANDOFF.md). Vai B sở hữu `compose.agents.yaml`,
`compose.tracing.yaml`, `infra/litellm/`, `infra/langfuse/`, `scripts/init_gateway.py`,
`shared/auth/`, `shared/contracts/{identity,credit,chat,sandbox,research}.py`,
`services/{agent_api,mcp_actions,research_agent,sandbox_runner}`, `tests/acceptance/runner.py`,
`tests/acceptance/test_agent.py`, `tests/support/client.py`, `pyproject.toml`.

## Quyết định khi ghép

| Việc | Quyết định |
|---|---|
| Phiên bản MCP SDK | Cả nhóm dùng `mcp==1.30.0` (FastMCP). `mcp-actions` ban đầu viết trên `mcp 2.3.0` đã được chuyển về 1.30 để một môi trường ảo chạy được test của cả hai vai. |
| Xác thực MCP | `mcp-actions` tái sử dụng lớp `Authentication` trong `shared/role_a/mcp_server.py` làm lớp thứ nhất; `services/mcp_actions/tools.py` vẫn tự verify lại token làm lớp thứ hai (không tin backend). |
| Header chuyển tiếp | Agent API gửi virtual key ở `x-litellm-api-key`. LiteLLM dùng các header bearer riêng cho từng MCP server và chuyển tiếp JWT để server kiểm quyền. |
| `/metrics` của service B | Job `agents` scrape trong mạng nội bộ. Hai MCP đọc yêu cầu `PIPELINE_TOKEN`. LiteLLM dùng listener chung và cho phép đọc `/metrics/` trên mạng Compose hoặc loopback. Các endpoint gọi mô hình yêu cầu khóa. |
| Phạm vi lint/type | `pyproject.toml` chỉ kiểm file của B; file của A được A kiểm bằng lệnh trong bàn giao của A. |
| Tài liệu mức `research` | Bằng `viewer` (`DOCUMENT_ROLE_RANK` trong `shared/auth/permissions.py`). |

## Khóa LiteLLM

`python -m scripts.init_gateway` (chạy sau khi `litellm` healthy) cấp 4 virtual key, idempotent:

| Alias | Ngân sách | Model | Ghi vào |
|---|---|---|---|
| `agent-api` | 1.0 USD | `llm`, `embed` | `.work/litellm-keys.env` → `LITELLM_KEY_AGENT_API` |
| `research-agent` | 0.5 USD | `llm`, `embed` | `.work/litellm-keys.env` → `LITELLM_KEY_RESEARCH_AGENT` |
| `pipeline` | 0.2 USD | `embed` | `.env` → `PIPELINE_LITELLM_KEY` (vai A đọc bằng nội suy `${...}`) |
| `mcp-knowledge` | 0.2 USD | `embed` | `.env` → `KNOWLEDGE_LITELLM_KEY` |

`make up` tự gọi script cấp khóa trước khi dựng các service phụ thuộc. Script kiểm tra khóa qua `/v1/models`, giữ khóa còn hiệu lực và cấp lại khi gateway từ chối khóa cũ. Nhật ký chỉ ghi alias và trạng thái cấp.
Khóa nhà cung cấp nằm riêng trong `.llm.env` (chmod 600), chỉ `litellm` đọc.

## Service của B trong Compose

| Service | Cổng host | Mạng | Biến bắt buộc |
|---|---|---|---|
| `litellm` | 28108 | agents, core, obs, models | `LITELLM_MASTER_KEY`, `LITELLM_DB_PASSWORD`, `LLM_MODEL`, `LLM_API_KEY` |
| `agent-api` | 28101 | core, agents, obs | `JWT_SECRET`, `ANALYST_PASSWORD`, `VIEWER_PASSWORD`, `AGENT_DB_PASSWORD`, `SANDBOX_TOKEN`, `A2A_TOKEN` |
| `mcp-actions` | 28114 | core, agents, obs | `JWT_SECRET`, `APP_DB_PASSWORD` |
| `research-agent` | 28111 | agents, obs | `JWT_SECRET`, `A2A_TOKEN` |
| `sandbox-runner` | — | agents, sandbox, obs | `SANDBOX_TOKEN`; mount `/var/run/docker.sock` |

`agent-api` dùng DSN `postgresql://agent_state:${AGENT_DB_PASSWORD}@postgres:5432/agent`,
`mcp-actions` dùng `postgresql://agent_app:${APP_DB_PASSWORD}@postgres:5432/capstone`.

## Trạng thái `make up` / `make test`

`make models` tải snapshot embedding. `make up` kiểm snapshot và `.llm.env`, khởi động LiteLLM cùng phụ thuộc rồi cấp virtual key. `make test` kiểm unit và hợp đồng trước khi chạy các ca live.

| Case chấp nhận | Ai viết |
|---|---|
| 1, 2, 3, 5, 9 | vai A — `tests/acceptance/test_reads.py` |
| 4, 6, 7, 8, 10 | vai B — `tests/acceptance/test_agent.py` |

Case live chỉ chạy khi `DAY28_ACCEPTANCE=1` (do `make test` đặt); không có biến đó thì skip.

## Trace

Tên trace `agent-chat`, `sessionId = "<sub>:<thread_id>"`, tag `role:<vai>` và
`kind:chat|resume`. Thiếu `LANGFUSE_PUBLIC_KEY`/`LANGFUSE_SECRET_KEY` thì trace tắt và agent
vẫn trả lời bình thường. Langfuse tự khởi tạo org/project/khóa qua `LANGFUSE_INIT_*`,
không phải bấm tay trên UI.

## Lệnh kiểm tra phía B

```bash
python -m pip install -r services/agent_api/requirements.txt -r services/mcp_actions/requirements.txt pytest ruff mypy
ruff check . && ruff format --check .
JWT_SECRET=<bất kỳ> mypy
python -m pytest -q
```
