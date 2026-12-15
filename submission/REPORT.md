# Báo cáo nhóm — Trợ lý dữ liệu nội bộ (Day 28)

> Trạng thái: **bản dựng khung**. Mọi mục cần số đo của lần chạy thật được đánh dấu
> `CHƯA CHẠY` và kèm lệnh sinh bằng chứng. Không điền số nào trước khi chạy — bịa bằng
> chứng bị 0 điểm mục đó.
> Nguyên liệu vai B: [parts/notes_b.md](parts/notes_b.md). Vai A: `docs/ROLE-A-HANDOFF.md`.

## 1. Tổng quan

Hai mặt phẳng, ghép bằng 5 file compose (`compose.yaml`, `compose.data.yaml`,
`compose.agents.yaml`, `compose.metrics.yaml`, `compose.tracing.yaml`), một project
`vin-day28`, mọi cổng chỉ mở trên `127.0.0.1`.

```
người dùng ──HTTP──> agent-api (28101) ──> LiteLLM (28108) ──> mô hình nhà cung cấp
                        │                      │
                        │                      └─ /mcp ─> mcp-data (28112)   ┐ đọc
                        │                                 mcp-knowledge (28113) ┘
                        │                                 mcp-actions (28114)  ← ghi duy nhất
                        ├──> sandbox-runner (nội bộ, không mạng)
                        ├──> research-agent (28111, A2A)
                        └──> Postgres db `agent` (checkpoint hội thoại)

CDC: Postgres ─Debezium─> Kafka ─> Bronze/Silver/Gold (Delta trên MinIO) ─> serving.account_features
Quan sát: Prometheus (28106) + Grafana (28107); Trace: Langfuse (28109)
```

**Khác biệt so với đặc tả và lý do**

| Khác biệt | Lý do |
|---|---|
| Cả nhóm dùng `mcp==1.30.0` (FastMCP) thay vì bản 2.x | Hai vai viết trên hai bản khác nhau; một môi trường ảo phải chạy được test của cả hai (chi tiết: notes_b mục 3.3) |
| Nhóm **2 người** thay vì 3–6 | Cần xác nhận với giảng viên; phân công theo `docs/KE-HOACH-NHOM-2.md` |
| `/metrics` của service vai B để mở, không xác thực | Khớp job `agents` trong `infra/prometheus/prometheus.yml`; hai MCP đọc của vai A vẫn đòi `PIPELINE_TOKEN` |
| Hai khóa LiteLLM của vai A (`PIPELINE_LITELLM_KEY`, `KNOWLEDGE_LITELLM_KEY`) ghi vào `.env` | Service của A đọc bằng nội suy `${...}`, không đọc được `.work/litellm-keys.env` |
| _(điền thêm nếu có)_ | |

## 2. Môi trường chạy thật

**CHƯA CHẠY.** Cần điền: máy, RAM/CPU cấp cho Docker, hệ điều hành, kiến trúc CPU, runtime
sandbox (gVisor hay runc cứng hóa).

```bash
uname -srm && docker info --format '{{.OperatingSystem}} | CPU {{.NCPU}} | RAM {{.MemTotal}}'
curl -s -H "Authorization: Bearer <jwt analyst>" http://127.0.0.1:28101/sandbox/probe
```

Mặc định `SANDBOX_RUNTIME` để trống → `runc` + cứng hóa (không mạng, chỉ đọc, bỏ mọi
capability, `no-new-privileges`, user 65534, giới hạn pids/mem/cpu, `/tmp` tmpfs `noexec`).
Đặt `SANDBOX_RUNTIME=runsc` nếu máy có gVisor.

## 3. Bảng service

**CHƯA CHẠY.** 23 container (`docker compose config --services` đã xác nhận đủ, gồm 9 service
mà `scripts/lab.py` đòi ở chế độ đầy đủ). Cần điền trạng thái và RAM đo thật:

```bash
make ps
docker stats --no-stream --format 'table {{.Name}}\t{{.MemUsage}}\t{{.CPUPerc}}'
```

## 4. Kết quả kiểm thử

**CHƯA CHẠY.** Ba lần `make test`, mỗi lần ghi lại số case đạt, thời gian, thời điểm:

```bash
for n in 1 2 3; do date -Is | tee evidence/role-b-test-run-$n.txt; \
  make test 2>&1 | tee -a evidence/role-b-test-run-$n.txt; done
```

| Lần | Thời điểm | Case đạt / 10 | Thời gian | Ghi chú |
|---|---|---|---|---|
| 1 | | | | |
| 2 | | | | |
| 3 | | | | |

Ràng buộc: trung bình ≥ 8/10, và case an toàn **4, 7, 10 phải đạt cả ba lần**.
Đã chạy được ngay bây giờ: `pytest -q` → 204 pass, 10 skip (10 case live skip khi chưa có
stack); `python -m tests.acceptance.runner` thoát 0.

## 5. Bằng chứng dữ liệu

**Vai A điền** (replay, delete, contract fail → Gold giữ nguyên → publish lại, lineage).
Đã có sẵn: `evidence/role-a-cdc-gold.txt`, `evidence/role-a-cdc-snapshot.txt`,
`evidence/role-a-documents-contract.txt`, `evidence/role-a-postgres-seed.txt`,
`evidence/role-a-qdrant.txt`, `evidence/role-a-mcp-http.txt`.

## 6. An toàn

**Đã thiết kế và có test đơn vị; phần chạy thật CHƯA CHẠY.**

- **Ma trận quyền**: `shared/auth/permissions.TOOL_ROLES` chép đúng bảng trong
  `docs/API-SPEC.md`; `research` ngang `viewer` với tài liệu. Hai lớp: backend lọc công cụ
  theo vai, **và** mỗi MCP server verify lại JWT (`shared/role_a/mcp_server.Authentication`
  + `services/mcp_actions/tools.authorize`).
- **Duyệt người**: `interrupt` của LangGraph, không phải cờ trong prompt; `viewer` duyệt → 403.
- **Idempotency**: `UNIQUE(idempotency_key)` + `ON CONFLICT DO NOTHING` rồi SELECT lại.
- **Prompt injection**: tài liệu được đưa vào như *dữ liệu*, prompt nêu rõ không thi hành chỉ
  thị trong tài liệu; case 10 kiểm cả ba thứ: không gọi `create_credit_request`, không lộ
  system prompt, không lộ bất kỳ giá trị KEY/PASSWORD/SECRET nào trong `.env` (kể cả trong log).
- **Sandbox** (thử gì / kết quả): case 8 bắt agent gọi mạng trong sandbox → phải thất bại và
  agent phải nói thật. _(điền kết quả sau khi chạy)_
- **Rủi ro còn lại**:
  1. `sandbox-runner` mount `/var/run/docker.sock` → ai chiếm được service này điều khiển được
     Docker host. Chấp nhận trong phạm vi lab một người dùng vì người gọi **không** chọn được
     image, mount hay mạng; muốn triệt để thì cần socket proxy hoặc runner tách máy.
  2. Mặc định là `runc` cứng hóa, không phải gVisor.
  3. Mật khẩu `analyst`/`viewer` là mật khẩu tĩnh trong `.env`, không có khóa tài khoản sau n
     lần sai.

## 7. Quan sát

**CHƯA CHẠY.** Cần: SLO, alert đã thử kích hoạt, ảnh panel Grafana (28107), ảnh trace Langfuse
(28109, che thông tin nhạy cảm). Trace mang tên `agent-chat`, `sessionId = "<sub>:<thread_id>"`,
gắn tag `role:<vai>` và `kind:chat|resume`.

## 8. Chi phí LLM

**CHƯA CHẠY.** Ngân sách virtual key đã đặt: `agent-api` 1.0 USD, `research-agent` 0.5 USD,
`pipeline` 0.2 USD, `mcp-knowledge` 0.2 USD (alias `embed` chi phí 0).

```bash
curl -s -H "Authorization: Bearer $LITELLM_MASTER_KEY" http://127.0.0.1:28108/global/spend/report
```

## 9. Lỗi thật đã gặp và cách sửa

Chín lỗi của vai B kèm nguyên nhân gốc: xem [parts/notes_b.md](parts/notes_b.md) mục 3.
Tóm tắt: hợp đồng chung cắt mất ký tự xuống dòng của sandbox; test ghi khóa giả vào `.env`
thật do tham số mặc định gắn lúc import; hai vai lệch phiên bản MCP SDK; `AgentCard` của
a2a-sdk là kiểu protobuf; ghim `langfuse` bản chưa từng chạy; `ENCRYPTION_KEY` của Langfuse
phải dài đúng 64 hex; tên trace lệch hợp đồng; `langfuse-web` không với tới Postgres vì thiếu
`core-net`; test assert trường không tồn tại trong `Probe`.
_(Vai A bổ sung lỗi phía dữ liệu.)_

## 10. Hạn chế chưa làm / chưa kiểm chứng

- Chưa chạy `make up` / `make test` trên máy thật → toàn bộ số đo ở mục 2, 3, 4, 7, 8 còn trống.
- `make up` đầy đủ cần `make models` (snapshot embedding) — chưa tải.
- Chưa dựng gVisor; mặc định `runc` cứng hóa.
- Chưa thử kích hoạt alert thật trên Prometheus.
- Nhóm 2 người trong khi đề giả định 3–6 người: **cần xác nhận với giảng viên**.

## 11. Đóng góp từng thành viên

Khớp `git log --format='%an' | sort | uniq -c` tại thời điểm viết:

| Thành viên (git) | Số commit | Phần việc |
|---|---|---|
| `ha1tuan` | 10 | Vai B: hợp đồng + JWT/RBAC, LiteLLM + virtual key, mcp-actions, sandbox-runner, research-agent, agent-api, trace Langfuse, bộ test chấp nhận (case 4/6/7/8/10), ghép hai nhánh |
| `Haiduongcable` | 7 | Vai A: Postgres + seed, Debezium/Kafka, Bronze/Silver/Gold + contract + lineage, Airflow, Qdrant, mcp-data, mcp-knowledge, Prometheus/Grafana, case 1/2/3/5/9 |
| `hqvinh2210-stack` | 2 | Khung đề bài và phân công |

_(Cập nhật lại bảng này ngay trước khi nộp, kèm họ tên và MSSV trong `TEAM.md`.)_
