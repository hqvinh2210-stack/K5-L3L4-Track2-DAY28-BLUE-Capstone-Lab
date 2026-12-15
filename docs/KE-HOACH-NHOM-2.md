# Capstone Day 28 · Kế hoạch làm việc cho hai người

## 1. Kế hoạch chia việc

[Đề bài](../README.md) dự kiến 3–6 người. Phương án dưới đây giữ đủ CP1–CP7 và 10 ca kiểm thử cho hai người. Nhóm cần xác nhận với giảng viên về sĩ số trước khi nộp. Repo gốc chỉ có đặc tả và mã giả. Các đường dẫn triển khai, kiểu Python và quy tắc Git dưới đây là đề xuất cho nhóm. Khi có khác biệt, ưu tiên [API](API-SPEC.md), [dữ liệu](DATA-SPEC.md), [service](SERVICES.md) và [kiểm thử chấp nhận](../tests/ACCEPTANCE.md).

**A phụ trách từ dữ liệu nguồn đến công cụ đọc. B phụ trách từ câu hỏi đến quyết định và thao tác ghi.** Mỗi đường dẫn có một người sửa và người còn lại review. Hai người cùng chốt giao diện trước khi viết phần triển khai.

### 1.1. Quyền sửa file và đầu ra bàn giao

Các tên file trong cùng một ô thuộc thư mục ghi đầu ô. Chủ service quản lý cả `Dockerfile`, dependencies, cấu hình, kiểm thử đơn vị và endpoint metrics của service đó.

| Chủ | Module và file dự kiến | Đầu vào | Đầu ra và nơi sử dụng |
|---|---|---|---|
| A | `Makefile`, `compose.yaml`, `compose.data.yaml`, `.env.example`, `.gitignore`, `scripts/init_env.py`, `scripts/wait_ready.py` | Danh sách service, tên biến, cổng, điều kiện sẵn sàng do hai bên chốt | Project `vin-day28`, mạng, volume, giới hạn RAM, cổng host chỉ trên `127.0.0.1`. Cung cấp `make models/up/verify/status/stop/test`. Chạy lại `up` an toàn, chấp nhận `register-cdc` kết thúc mã 0. |
| A | `infra/postgres/` (`001_roles.sql`, `002_sources.sql`, `migrations/`), `infra/minio/`, `infra/qdrant/`, `infra/embedding/` | Biến môi trường, schema CRM/ERP, mô hình cục bộ | DB và quyền cho từng service, ba bucket, Qdrant có API key, `vllm-embedding` 384 chiều cho LiteLLM. Tạo DB `agent` và role `agent_state` cho B. |
| A | `seed/generate.py`, `seed/policies/`, `infra/cdc/connector.json`, `infra/cdc/register.py` | Seed cố định, bộ chính sách tiếng Việt | Cùng seed cho cùng checksum. Tối thiểu 200 khách, 2.000 đơn, 300 yêu cầu, 40 tài liệu có phân quyền và mẫu chứa chỉ thị độc. Publication `day28_publication` → Debezium → 3 topic `vin.*`. |
| A | `services/pipeline/` (`api.py`, `bronze.py`, `silver.py`, `checks.py`, `gold.py`, `publish.py`, `lineage.py`), `data_contracts/silver.yaml`, `airflow/dags/cdc.py` | Sự kiện Kafka, `airflow_run_id`, ít nhất 15 kiểm tra SQL | DAG mỗi phút → Delta trên MinIO → `account_facts`, `region_summary`, `serving.account_features`, manifest và lineage. API Gold đã công bố cho MCP. Vi phạm → 422, cách ly dữ liệu, không retry, giữ Gold cũ. |
| A | `services/pipeline/documents.py`, `airflow/dags/documents.py`, `services/mcp_knowledge/tools.py` | JSON chính sách, alias `embed` của B, JWT người gọi | DAG mỗi 10 phút → Qdrant `docs`. Cung cấp `search_documents`, `get_document` cho agent và research. Lọc quyền trong truy vấn, kể cả khi lấy theo ID. |
| A | `services/mcp_data/tools.py`, `services/mcp_data/pipeline_client.py` | JWT, bộ lọc, Postgres chỉ đọc, pipeline dùng `PIPELINE_TOKEN` | `describe_dataset`, `read_crm`, `read_erp`, `query_gold`, `get_lineage` qua `/mcp`. B nhận dữ liệu có cấu trúc và đúng phiên bản Gold. |
| B | `compose.agents.yaml`, `infra/litellm/config.yaml`, `scripts/init_gateway.py`, `shared/auth/` (`jwt.py`, `permissions.py`) | DB LiteLLM, embedding của A, `LLM_MODEL`, khóa nhà cung cấp, JWT | Alias `llm` và `embed`, virtual key riêng, gateway `/mcp` chuyển JWT tới 3 server. Thư viện xác thực và ma trận quyền cho cả A và B. |
| B | `services/mcp_actions/` (`tools.py`, `repository.py`) | Lệnh đã duyệt, JWT, khóa chống ghi trùng, bảng ERP của A | `create_credit_request` → một dòng `submitted` và kết quả có mã `R-<số>`. Gửi lại cùng khóa trả cùng mã. Thay đổi đi qua CDC của A. |
| B | `services/agent_api/` (`routes.py`, `agent.py`, `mcp_client.py`, `approval.py`, `memory.py`, `prompt.py`, `tracing.py`) | Đăng nhập, câu hỏi, thread, quyết định duyệt, kết quả tool | Đủ endpoint trong API-SPEC. Trả lời tiếng Việt hoặc tạm dừng chờ duyệt, lưu checkpoint Postgres qua restart, ghi trace từng lượt. B quản lý bảng checkpoint trong DB `agent`. |
| B | `services/research_agent/` (`card.py`, `executor.py`), `services/sandbox_runner/` (`api.py`, `runner.py`) | Câu hỏi qua A2A hoặc mã Python qua `POST /run`, token riêng từng service | `ask_research_agent` trả câu trả lời có nguồn hoặc trạng thái lỗi. `run_python` trả kết quả, runtime và lỗi thật từ container tạm được cô lập theo API-SPEC. |
| A | `compose.metrics.yaml`, `infra/prometheus/`, `infra/grafana/` | Metrics đúng tên và nhãn của cả hai bên | 10/10 target hoạt động, SLO có ngưỡng lưu lượng, Grafana ≥ 12 panel có dữ liệu. Kiểm tra nhịp Bronze khi nguồn nhàn rỗi. |
| B | `compose.tracing.yaml`, `infra/langfuse/`, `tests/acceptance/runner.py` | ClickHouse, Redis, Langfuse, trace từ agent và LiteLLM, test của A và B | Trace `agent-chat` có span tool và session `<sub>:<thread_id>`. Runner tự tìm các file test và trả mã khác 0 khi có lỗi. |

### 1.2. Thứ tự ghép và điều kiện qua từng mốc

Có thể viết trước bằng dữ liệu mẫu. Chỉ đánh dấu đạt [checkpoint](../guides/PHASES.md) khi đã chạy thật theo thứ tự.

| Mốc | A làm song song | B làm song song | Kiểm tra chung trước khi chuyển mốc |
|---|---|---|---|
| CP0 | Tạo khung Compose gốc, Makefile, lớp `Contract`, schema đọc và mẫu Gold/tài liệu | Chuẩn bị schema ghi/chat, JWT và mẫu kết quả ghi. Nhận hai file Compose của B sau PR nền của A | Ghép PR khung của A trước, rồi PR hợp đồng của B. Hai người kiểm tra tên service, biến, trường JSON, quyền, mã lỗi và đọc thử fixture của nhau trước khi tách nhánh tính năng. |
| CP1 | Dựng Postgres, MinIO, Qdrant, embedding | Dựng LiteLLM, cấp virtual key, thử hai alias | Một lượt chat thật, embedding đủ 384 phần tử, key sai bị từ chối. |
| CP2 | Sinh dữ liệu và đăng ký CDC | Viết MCP Actions, kiểm thử quyền và ghi trùng trên DB thử | Kiểm checksum, snapshot 3 topic và sự kiện sau khi đổi hạn mức. |
| CP3–4 | Dựng hai DAG và hai MCP đọc. Dùng mẫu embedding khi chờ gateway | Nối gateway, A2A, viết agent với mẫu tool của A | CP3 kiểm replay, delete, vượt trần, sửa nguồn, tìm tài liệu. CP4 kiểm danh sách tool, viewer bị chặn ở cả hai lớp, gửi trùng chỉ một dòng, agent card công khai. |
| CP5 | Đối chiếu kết quả bằng SQL, Gold, tài liệu gốc | Ghép agent thật, duyệt, bộ nhớ, sandbox và A2A | Chạy đủ 10 ca thủ công. Kiểm tra thêm người dùng khác không đọc được thread và đường gọi tool trực tiếp không bỏ qua duyệt. |
| CP6 | Thử tắt rồi bật pipeline, kiểm cảnh báo và dashboard | Đối chiếu trace, span, session và log đã ẩn bí mật | Cảnh báo bật rồi hết, không báo sai khi nguồn đứng yên. Có trace agent và LiteLLM. |
| CP7 | Chạy từ bản clone sạch, kiểm `make up` lần hai, demo đổi CRM → Gold tăng version | Chạy `make test` ba lần, demo hỏi → duyệt → ERP → trace | Mục tiêu 10/10 cả ba lần. Các ca 4, 7, 10 phải đạt cả ba. Lưu kết quả thật từng lần, kể cả lỗi. |

### 1.3. Chia test, bằng chứng và báo cáo

| Chủ | Phạm vi kiểm thử | File bàn giao |
|---|---|---|
| A | `tests/acceptance/test_reads.py` cho ca 1 CRM, 2 Gold và lineage, 3 chính sách, 5 rà soát, 9 nghiên cứu. `tests/support/truth.py` cung cấp truy vấn đối chiếu độc lập và đếm dòng ERP cho B. | `evidence/cp1-core.txt`, CP2, CP3, CP6, ảnh Grafana, `README.md`, `TEAM.md`, `submission/parts/data.md` cho mục 1–3, 5 và số liệu SLO. |
| B | `tests/acceptance/test_agent.py` cho ca 4 duyệt và ghi trùng, 6 restart, 7 từ chối, 8 sandbox, 10 chỉ thị độc. `tests/support/client.py` cho A đăng nhập, gọi chat và lấy trace. | Bằng chứng CP4, CP5, CP7, ba log `evidence/test-<utc>-<run_id>.txt`, ảnh Langfuse. B ghép `submission/REPORT.md` theo mẫu, bổ sung mục 4, 6–11 từ số đo và nhật ký của hai người. |

Mỗi ca gọi `POST /chat` thật, kiểm danh sách tool, đối chiếu câu trả lời với SQL hoặc `/tools/call` độc lập và kiểm tác dụng phụ trong Postgres/Langfuse. Không gắn cứng khách hàng, số tiền hay câu trả lời. Chạy tuần tự các ca có ghi dữ liệu hoặc restart. Mỗi người ghi lỗi thực tế, cách sửa và giới hạn trong `submission/parts/notes_a.md` hoặc `notes_b.md`. B kiểm đủ [11 mục báo cáo](../REPORT_TEMPLATE.md) và [hồ sơ nộp](../SUBMISSION.md).

## 2. Quy chuẩn viết hàm và Git workflow

### 2.1. Tên và kiểu dữ liệu

- Dùng tiếng Anh cho định danh. File Python, package, hàm, biến và khóa JSON dùng `snake_case`. Class dùng `PascalCase`, hằng số và biến môi trường dùng `UPPER_SNAKE_CASE`. Tên service Compose giữ dấu gạch ngang như `mcp-data`, package tương ứng là `mcp_data`. Không đổi tên endpoint, tool hay metric đã quy định.
- Đặt tên hàm theo động từ và đối tượng, ví dụ `read_crm`, `publish_gold`, `verify_token`. Dùng `is_` hoặc `has_` cho hàm kiểm tra trả `bool`. Một hàm thực hiện một tác vụ. Tách HTTP, nghiệp vụ và truy vấn DB thành các hàm riêng.
- Mọi hàm phải có type hints cho tham số và kết quả, kể cả `-> None`. Trường có thể thiếu phải có mặc định rõ như `region: str | None = None`. Dùng `list[T]`, `Literal`, `Enum` hoặc model cụ thể. Cấm `Any`, `dict` và `list` không ghi kiểu ở giao diện giữa hai bên.
- Dùng Python 3.11 làm mức cú pháp chung cho DAG, test và thư viện dùng chung. Pipeline dùng runtime 3.12 theo đặc tả. Mã UTF-8, LF, thụt 4 dấu cách, Ruff thống nhất 100 cột. A đặt `* text=auto eol=lf` trong `.gitattributes` ở CP0 cho các file văn bản mới, tránh diff toàn file trên Windows. B chịu trách nhiệm `pyproject.toml` cho Ruff và mypy. Mỗi service có file khóa phụ thuộc riêng.
- Docstring mỗi tool nêu khi nào dùng, tham số, quyền, dữ liệu trả về, lỗi và tác dụng ghi nếu có. Lấy danh tính từ Bearer token đã kiểm tra. Không nhận `role`, `sub` hay quyết định duyệt từ tham số do mô hình tự tạo.

### 2.2. Hợp đồng trao đổi giữa A và B

Đề xuất dùng Pydantic v2 tại biên HTTP/MCP. Gửi JSON qua mạng, kiểm kiểu khi nhận bằng `model_validate`, xuất bằng `model_dump(mode="json")`. Dùng `TypedDict` cho cấu trúc nội bộ cố định khi cần. Không truyền ORM, DataFrame hay kết nối DB qua ranh giới service.

| File duy nhất định nghĩa kiểu | Người sửa | Bên sử dụng |
|---|---|---|
| `shared/contracts/base.py`, `gold.py`, `documents.py`, `pipeline.py` | A | Pipeline, MCP đọc, client và test của B |
| `shared/contracts/identity.py`, `credit.py`, `chat.py`, `sandbox.py`, `research.py` | B | Cả ba MCP, agent, runner và test của A |
| `tests/fixtures/reads/`, `tests/contracts/test_reads.py` | A | B giả lập dữ liệu đọc trước CP3 |
| `tests/fixtures/agent/`, `tests/contracts/test_agent.py` | B | A giả lập xác thực, embedding, chat và kết quả ghi trước CP4 |

Ví dụ hợp đồng tối thiểu cho một lượt đọc Gold và một lượt ghi. Tách các lớp vào file tương ứng theo bảng trên.

```python
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)


class AccountFacts(Contract):
    account_id: str = Field(pattern=r"^C-[0-9]+$")
    credit_vnd: int = Field(ge=0)
    confirmed_count: int = Field(ge=0)
    confirmed_total_vnd: int = Field(ge=0)
    open_request_count: int = Field(ge=0)
    gold_version: int = Field(ge=0)


class CreditIntent(Contract):
    account_id: str = Field(pattern=r"^C-[0-9]+$")
    requested_vnd: int = Field(gt=0, le=5_000_000_000)
    reason: str = Field(min_length=1)


class CreditCommand(CreditIntent):
    idempotency_key: str = Field(min_length=8, max_length=80)


class CreditResult(Contract):
    request_id: str = Field(pattern=r"^R-[0-9]+$")
    status: Literal["submitted", "approved", "rejected"]
    created: bool
    idempotent_replay: bool
```

**Các điểm ghép cần khóa từ CP0**

| Luồng | Quy ước hai bên cùng kiểm tra |
|---|---|
| Airflow → pipeline | `POST /steps/{step}` nhận `{"airflow_run_id": "..."}`, thành công luôn có `changed: bool`. Bronze trả `false` khi không có sự kiện mới. Lỗi contract trả 422 kèm `message`, `failed`. |
| B → MCP Data của A → pipeline | Hàm nội bộ `async def fetch_facts(account_id: str) -> AccountFacts` gọi `GET /facts/{account_id}`. `query_gold` giữ tham số `view, account_id?` và trả `{gold_version, rows}`. Dùng `GET /gold/region_summary` cho tổng hợp vùng. Với `account_facts` thiếu ID, đề xuất A bổ sung `GET /gold/account_facts` nội bộ để đọc danh sách. Pipeline chỉ trả bản đã công bố, không trộn hai phiên bản. Khi xóa khách phải đồng bộ cả bảng serving. |
| A → LiteLLM của B → A | `async def embed_texts(texts: list[str]) -> list[list[float]]` gọi `POST /v1/embeddings` với alias `embed`. Mỗi đầu vào có đúng một vector 384 chiều, giữ nguyên thứ tự. Payload Qdrant ánh xạ `id` nguồn sang `doc_id` và giữ `title, category, min_role, content`. |
| JWT của B → các MCP | `def verify_token(token: str) -> Claims` kiểm HS256, issuer `vin-day28`, hạn và vai trò. Backend và từng MCP tự kiểm JWT và quyền theo API-SPEC. Role `research` chưa có thứ bậc tài liệu trong đề. Đề xuất chỉ đọc tài liệu mức `viewer` và đặt chính sách trần phân khúc ở mức này. |
| Agent → MCP Actions → ERP | `def make_idempotency_key(thread_key: str, intent: CreditIntent) -> str` lấy SHA-256 của mảng JSON chuẩn hóa gồm thread key, mã khách, số tiền và lý do. Chỉ sau duyệt mới gọi tool với bốn trường của `CreditCommand` ở cấp ngoài cùng. DB có `UNIQUE(idempotency_key)`. Thử gửi đồng thời hai lần, kiểm cùng ID, một dòng, cờ `created` và `idempotent_replay` đối nhau. |
| Agent → test | `POST /chat` và `/chat/resume` trả `thread_id, status, answer, tool_calls, denied_tools` và `interrupt` khi chờ duyệt. Dùng tên tool ngắn. Thread và session trace dùng `<sub>:<thread_id>`. Chỉ analyst/admin được resume. Viewer bị 403, từ chối duyệt không ghi ERP. |

Tiền VND dùng số nguyên, thời gian trao đổi dùng UTC ISO 8601, giữ `source_ms` dạng mili giây theo đặc tả. Nhóm chọn tính doanh thu và số đơn xác nhận cho cả `confirmed` và `paid`, đếm yêu cầu mở ở trạng thái `submitted`. Áp dụng cùng định nghĩa cho SQL kiểm tra trên Silver, Gold, serving và câu trả lời. Giới hạn 5 tỷ của **yêu cầu nâng hạn mức** khác với trần **hạn mức hiện tại** theo phân khúc.

### 2.3. Nhánh, pull request và xử lý xung đột

1. **Một người sửa mỗi file dùng chung.** A quản lý Compose gốc, Makefile, biến mẫu, migration nguồn và README. B quản lý runner, cấu hình Python và báo cáo cuối. A ghép file Compose gốc và bốn file thành phần bằng danh sách `-f` cố định trong Makefile. B chỉ khai báo service của mình trong hai file riêng. A tạo sẵn các file khung hợp lệ ở CP0 rồi chuyển quyền sửa cho B. Không cùng sửa một danh sách import hay danh sách test thủ công.
2. **Mỗi nhánh làm một việc.** Tách từ `main` mới nhất theo `codex/<a|b>/cp<n>-<mo-ta>`, ví dụ `codex/a/cp3-gold` và `codex/b/cp4-actions`. Không push trực tiếp lên `main`, không cùng đẩy lên một nhánh. Commit nhỏ theo `type(scope): mô tả`, ví dụ `feat(pipeline): công bố phiên bản Gold`.
3. **Đổi hợp đồng bằng PR riêng.** Người cần thay đổi gửi ví dụ JSON cũ/mới và danh sách bên dùng. Chủ schema cập nhật model, fixture hợp lệ và fixture lỗi trong cùng PR. Vì model cấm trường thừa, ghép phía nhận hỗ trợ cả hai dạng trước, sau đó đổi phía gửi. Chỉ bỏ dạng cũ khi cả hai đã chuyển và test đạt. Giữ nguyên API bắt buộc của lab.
4. **Review chéo trước khi ghép.** A duyệt B và ngược lại. PR ghi phạm vi file, đầu vào/đầu ra thay đổi, lệnh đã chạy, kết quả và bằng chứng đã che bí mật. Cần một phê duyệt và kiểm tra đạt. Dùng merge commit để giữ lịch sử, không squash hay force-push. Sau khi PR đầu ghép, nhánh thứ hai cập nhật `main` và chạy lại kiểm thử liên quan.
5. **Khi Git báo conflict**, tác giả PR dừng ghép, dùng `git status` và `git diff --name-only --diff-filter=U`. Chủ file quyết định nội dung cuối cùng cùng tác giả. Nếu cần sửa file của người kia, tách thay đổi sang PR của chủ file. Không chọn hàng loạt `ours` hoặc `theirs`. Sau khi xử lý, kiểm tra diff, chạy lại test rồi mới commit và xin review lại.

Ví dụ thao tác của A sau khi PR nền đã ghép. B làm tương tự với tên nhánh và đường dẫn của mình.

```bash
git switch main
git pull --ff-only origin main
git switch -c codex/a/cp3-gold
# Sau khi viết code và test
git add -- services/pipeline/gold.py tests/unit/pipeline/test_gold.py
git diff --cached --check
git diff --cached
git commit -m "feat(pipeline): tính doanh thu theo khách hàng"
git fetch origin
git merge origin/main
git push -u origin codex/a/cp3-gold
```

**Điều kiện để ghép PR**

- [ ] Kiểm tra đúng phạm vi file. Chạy `ruff check`, `ruff format --check`, `mypy` trên module đã sửa và `pytest tests/contracts` cùng unit test liên quan. Chỉ format file do mình quản lý.
- [ ] Nếu sửa Compose, chạy `docker compose -f compose.yaml -f compose.data.yaml -f compose.agents.yaml -f compose.metrics.yaml -f compose.tracing.yaml config --quiet` với cấu hình cục bộ. Chạy `make verify` cho các mốc đã dựng và `make test` khi đã ghép đủ hệ thống.
- [ ] Kiểm tra diff và log. Chỉ commit `.env.example` với tên biến trống. Không đưa `.env`, `.llm.env`, token, khóa, model tải về hay volume vào Git. A bổ sung `models/` vào `.gitignore` trước lần tải đầu tiên.
- [ ] Người còn lại xác nhận kết quả và khả năng tương thích. Bằng chứng ghi thời điểm và mã lần chạy. Giữ lịch sử commit và review của cả hai theo [rubric](../RUBRIC.md).
