# Capstone Day 28 · Trợ lý dữ liệu nội bộ (repo học viên)

Nhóm dựng nền tảng trợ lý dữ liệu nội bộ bằng Docker Compose trên laptop và nộp link repo công khai lên LMS. Phạm vi ban đầu của lab dành cho 3–6 người. Phân công của nhánh này theo kế hoạch hai người.

Vai A triển khai PostgreSQL, CDC, lakehouse, tài liệu, MCP đọc, Prometheus và Grafana. Xem [phân công nhóm](docs/KE-HOACH-NHOM-2.md) và [hợp đồng bàn giao cho B](docs/ROLE-A-HANDOFF.md).

## Chạy từ máy trống

Cần Docker Compose v2, Python 3.11+ và GNU Make. Trên Windows có thể dùng các lệnh Python tương đương ở dưới.

```bash
git clone <url-repo-cua-nhom>
cd K5-L3L4-Track2-DAY28-BLUE-Capstone-Lab
python -m scripts.init_env
python -m pip install -r infra/embedding/requirements.txt
make models
# Điền .llm.env và virtual key theo hướng dẫn bàn giao B, sau khi tích hợp service B.
make up
make verify
make test
```

Riêng phần A dùng `make up A_ONLY=1` và `make verify A_ONLY=1`. Nếu chưa có Make, dùng `python -m scripts.lab up --a-only 1` và `python -m scripts.lab verify --a-only 1`. Luồng riêng A cho phép dựng dữ liệu và CDC trước khi ghép LiteLLM. Kiểm tra sau khi DAG CDC đã tạo bản công bố đầu tiên.

| Cổng trên 127.0.0.1 | Service |
|---|---|
| 28102 | Airflow |
| 28103, 28104 | MinIO API và console |
| 28105, 28106 | Grafana và Prometheus |
| 28107 | Qdrant |
| 28112, 28113 | MCP Data và MCP Knowledge |
| 28115, 28116 | Debezium Connect và Pipeline |

Xem [danh sách cổng toàn hệ thống](docs/SERVICES.md). `make status` xem trạng thái. `make stop` dừng service và giữ volume.

## Bài toán

Một nhà phân phối thiết bị văn phòng cần trợ lý trả lời bằng tiếng Việt về khách hàng, đơn hàng, hạn mức tín dụng và chính sách nội bộ; được phép đề xuất **nâng hạn mức** nhưng chỉ ghi vào ERP sau khi người có quyền duyệt. Mọi câu trả lời phải đi qua dữ liệu thật của hệ thống (CRM/ERP -> CDC -> lakehouse Gold), có phân quyền, có vết (trace) và đo được (metrics).

## Hệ thống cần dựng (22 container, ~9 GiB RAM đo thực tế)

```
Postgres(CRM,ERP) --Debezium--> Kafka --> Bronze -> Silver -> [contract] -> Gold -> publish   (Delta trên MinIO, Airflow điều phối)
Tài liệu chính sách --> embed (LiteLLM -> vLLM embedding) --> Qdrant (lọc theo vai trò)
Agent API (FastAPI + LangChain/LangGraph, nhớ hội thoại trong Postgres, duyệt người trước khi ghi)
   -> LiteLLM gateway (alias `llm` -> nhà cung cấp mô hình của nhóm: OpenRouter, OpenAI, Anthropic...) -> 3 MCP server (data / knowledge / actions) -> Postgres, Gold, Qdrant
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
