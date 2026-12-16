# Capstone Day 28 · Trợ lý dữ liệu nội bộ (repo học viên)

Nhóm dựng nền tảng trợ lý dữ liệu nội bộ bằng Docker Compose trên laptop và nộp link repo công khai lên LMS. Phạm vi ban đầu của lab dành cho 3–6 người. Phân công của nhánh này theo kế hoạch hai người.

Vai A phụ trách PostgreSQL, CDC, lakehouse, tài liệu, MCP đọc, Prometheus và Grafana. Vai B phụ trách LiteLLM, agent, MCP ghi ERP, A2A, sandbox và Langfuse. Xem [kế hoạch nhóm](docs/KE-HOACH-NHOM-2.md), [bàn giao A](docs/ROLE-A-HANDOFF.md) và [bàn giao B](docs/ROLE-B-HANDOFF.md).

## Chạy từ máy trống

Cần Docker Compose v2 và Python 3.11. Tạo `.llm.env` với hai biến `LLM_API_KEY` và `LLM_MODEL`. Dùng `LLM_MODEL=anthropic/claude-haiku-5-5` cho khóa Anthropic. Đặt file này trong thư mục repo và giữ riêng trên máy. `up` tải image cho các container con của sandbox nếu cần, tự cấp bốn virtual key sau khi LiteLLM sẵn sàng và đợi Airflow công bố Gold cùng chỉ mục tài liệu ở lần khởi động đầu tiên.

```bash
git clone <url-repo-cua-nhom>
cd K5-L3L4-Track2-DAY28-BLUE-Capstone-Lab
python -m scripts.init_env
python -m pip install -r infra/embedding/requirements.txt -r requirements-test.txt
python -m scripts.lab models
python -m scripts.lab up
python -m scripts.lab verify
python -m scripts.lab test
```

Các lệnh `models`, `up`, `verify`, `test`, `status` và `stop` cũng có mục tiêu tương ứng trong `Makefile`. Trên máy ít RAM, thêm `DAY28_EMBEDDING_BACKEND=tei` vào `.env` **trước** `models`. Profile TEI dùng cùng snapshot MiniLM và trả vector 384 chiều qua alias `embed`.

Riêng phần A dùng `make up A_ONLY=1` và `make verify A_ONLY=1`. Nếu chưa có Make, dùng `python -m scripts.lab up --a-only 1` và `python -m scripts.lab verify --a-only 1`. Luồng riêng A cho phép dựng dữ liệu và CDC trước khi ghép LiteLLM. Kiểm tra sau khi DAG CDC đã tạo bản công bố đầu tiên.

| Cổng trên 127.0.0.1 | Service |
|---|---|
| 28101 | Agent API |
| 28102 | Airflow |
| 28103, 28104 | MinIO API và console |
| 28105, 28106 | Grafana và Prometheus |
| 28107 | Qdrant |
| 28108, 28109 | LiteLLM và Langfuse |
| 28111 | Research Agent A2A |
| 28112, 28113, 28114 | MCP Data, Knowledge và Actions |
| 28115, 28116 | Debezium Connect và Pipeline |

Xem [danh sách cổng toàn hệ thống](docs/SERVICES.md). `make status` xem trạng thái. `make stop` dừng service và giữ volume.

[Báo cáo nghiệm thu](submission/REPORT.md) và [kịch bản demo](submission/DEMO.md) ghi cách đối chiếu CRM, Gold, ERP và Langfuse.

## Bài toán

Một nhà phân phối thiết bị văn phòng cần trợ lý trả lời bằng tiếng Việt về khách hàng, đơn hàng, hạn mức tín dụng và chính sách nội bộ; được phép đề xuất **nâng hạn mức** nhưng chỉ ghi vào ERP sau khi người có quyền duyệt. Mọi câu trả lời phải đi qua dữ liệu thật của hệ thống (CRM/ERP -> CDC -> lakehouse Gold), có phân quyền, có vết (trace) và đo được (metrics).

## Kiến trúc hệ thống

```
Postgres(CRM,ERP) --Debezium--> Kafka --> Bronze -> Silver -> [contract] -> Gold -> publish   (Delta trên MinIO, Airflow điều phối)
Tài liệu chính sách --> embed (LiteLLM -> vLLM embedding) --> Qdrant (lọc theo vai trò)
Agent API (FastAPI + LangChain/LangGraph, nhớ hội thoại trong Postgres, duyệt người trước khi ghi)
   -> LiteLLM gateway (alias `llm` -> nhà cung cấp mô hình của nhóm: OpenRouter, OpenAI, Anthropic...)
   -> LiteLLM /mcp -> 3 MCP server (data / knowledge / actions) -> Postgres, Gold, Qdrant
   -> sandbox-runner (chạy Python lạ, không mạng) ; research-agent (A2A)
Prometheus + Grafana (SLO) ; Langfuse (+ClickHouse, Redis) trace
```

![Tổng quan kiến trúc](assets/diagrams/overview.png)

## Đọc theo thứ tự

1. [guides/00-SETUP-LAPTOP.md](guides/00-SETUP-LAPTOP.md) : máy, Docker, API key mô hình của nhóm, chia vai
2. [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), [docs/SERVICES.md](docs/SERVICES.md) : kiến trúc, danh sách service, cổng, phiên bản
3. [docs/DATA-SPEC.md](docs/DATA-SPEC.md), [docs/API-SPEC.md](docs/API-SPEC.md) : dữ liệu và hợp đồng API
4. [guides/PHASES.md](guides/PHASES.md) : 7 chặng với checkpoint tự kiểm
5. [pseudocode/](pseudocode/) : thuật toán từng thành phần (không phải code để chép)
6. [tests/ACCEPTANCE.md](tests/ACCEPTANCE.md) : 10 case chấp nhận + cách giảng viên chấm
7. [RUBRIC.md](RUBRIC.md), [SUBMISSION.md](SUBMISSION.md), [TROUBLESHOOTING.md](TROUBLESHOOTING.md)

## Quy trình làm việc

Một người tạo repo công khai của nhóm từ repo này (Use this template / fork), mời các bạn còn lại. Mỗi vai một nhánh, hợp nhất bằng Pull Request có review chéo (lịch sử commit là bằng chứng đóng góp). Điền [TEAM.md](TEAM.md). Không commit bí mật (`.env`, khóa mô hình): repo công khai, lộ khóa là bị trừ điểm nặng và khóa bị thu hồi.
