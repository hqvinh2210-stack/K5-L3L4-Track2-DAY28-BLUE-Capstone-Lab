# Gỡ rối (các lỗi đã gặp thật khi xây hệ này)

| Triệu chứng | Nguyên nhân thường gặp |
|---|---|
| Prometheus báo LiteLLM 307 | scrape `/metrics/` (có dấu `/` cuối) |
| LiteLLM không có chi phí của model | thiếu `model_info` cost khi model chưa có trong bảng giá nội bộ |
| Spend của virtual key chậm | ghi theo lô ~1 phút; test phải chờ |
| Script init Postgres không chạy lại | chỉ chạy khi volume rỗng; đổi schema = migration hoặc xóa volume |
| `/chat` trả câu rỗng | `max_tokens` thấp, mô hình dùng hết cho suy luận ẩn |
| Qdrant 401 | thiếu header `api-key`; image Qdrant không có curl nên healthcheck phải đặt ngoài |
| `docker compose up --wait` treo | có service chạy một lần thoát mã 0; tự viết script chờ sẵn sàng |
| Debezium không thấy bảng mới | thêm bảng vào publication và `table.include.list`, đăng ký lại connector |
| Airflow task fail liên tục ở contract | đúng thiết kế: 422 không retry; xem báo cáo trong `contracts/` |
| Alert độ tươi báo sai lúc nhàn rỗi | đừng đo "từ lần publish cuối"; dùng nhịp tim của bước bronze |
| Sandbox: `runsc` không có | gVisor chỉ chạy được trên Linux; macOS/Windows dùng runc + `network none`, `read_only`, `cap_drop ALL`, `no-new-privileges`, user 65534, giới hạn pids/RAM, tmpfs noexec; ghi rõ trong báo cáo (mất phần cộng gVisor, không mất điểm cơ bản) |
| sandbox-runner mount `docker.sock` | rủi ro đã biết (ai chiếm runner là điều khiển được Docker host): chỉ cho lab đơn người dùng, runner không cho người gọi chọn image/mount/mạng, ghi vào mục rủi ro của báo cáo |
| OOM khi chạy đủ 22 container | tăng RAM Docker Desktop, hạ giới hạn ClickHouse (vLLM embedding chiếm ~3,5 GiB trên CPU), chia profile |
| Image không có arm64 | `platform: linux/amd64` và ghi vào báo cáo |
| Sandbox: `exec ...: operation not permitted` (mã thoát 255) khi Docker cài qua **snap** | `dockerd` chạy dưới profile AppArmor `snap.docker.dockerd (enforce)`, nên runc phải **chuyển profile** sang `docker-default` lúc tạo container; `no_new_privs` cấm mọi chuyển đổi profile nên `execve` bị từ chối, kể cả `/bin/sh`. Kiểm chứng: `journalctl -k \| grep apparmor` thấy `DENIED operation="exec" info="no new privs" profile="snap.docker.dockerd" target="docker-default"`. `--security-opt apparmor=unconfined` **không** cứu được vì chuyển sang `unconfined` cũng là một chuyển đổi profile. Sửa triệt để: cài Docker từ kho apt chính thức (`dockerd` chạy unconfined) rồi bật lại cờ. Giải pháp tạm trên máy lab: đặt `SANDBOX_NO_NEW_PRIVILEGES=0` trong `.env` rồi tạo lại `sandbox-runner` — chỉ tắt riêng lớp này, các lớp còn lại (không mạng, FS gốc chỉ đọc, `cap_drop=ALL`, user 65534, giới hạn pids/RAM/CPU, tmpfs noexec, timeout 10 s) giữ nguyên, và **phải ghi vào mục rủi ro của báo cáo** |
