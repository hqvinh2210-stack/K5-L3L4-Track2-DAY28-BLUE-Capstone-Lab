# Phần báo cáo vai A

## Kiến trúc triển khai

PostgreSQL chứa dữ liệu mẫu và publication ba bảng. Debezium đưa bản chụp và thay đổi vào Kafka. Hai DAG Airflow gọi Pipeline cho CDC và tài liệu. Pipeline dùng DuckDB, Delta và kho S3 để chuẩn hóa, kiểm tra hợp đồng và công bố Gold. MCP Data đọc PostgreSQL và API Gold. MCP Knowledge truy vấn Qdrant qua bộ lọc quyền. Prometheus và Grafana đọc metrics qua mạng Compose.

Service `minio` dùng image Silo ghim phiên bản vì hai registry từ chối image MinIO. Endpoint S3, console và các bucket vẫn theo đặc tả. [Tài liệu container Silo](https://silo.pgsty.com/download/)

## Kiểm tra đã ghi nhận

| Hạng mục | Kết quả |
|---|---|
| PostgreSQL | WAL `logical`, pgvector 0.8.7, publication gồm ba bảng. Seed có 220 khách, 2.200 đơn và 330 yêu cầu. [Đầu ra](../../evidence/role-a-postgres-seed.txt) |
| Qdrant | Có API key trả `ok`. Thiếu API key trả HTTP 401. [Đầu ra](../../evidence/role-a-qdrant.txt) |
| CDC | Connector và task Debezium ở trạng thái RUNNING. Kafka ghi snapshot với offset cuối 220 khách, 2.200 đơn và 330 yêu cầu. [Đầu ra](../../evidence/role-a-cdc-snapshot.txt) |
| Lakehouse | Kiểm thử Kafka → Delta trên S3 → Gold thực tế. Replay giữ 2.751 dòng Bronze. Hạn mức vượt trần trả HTTP 422 và giữ Gold cũ. Sau khi sửa, Gold tăng từ bản 0 lên bản 1. Xóa khách công bố bản 2 và API trả 404 cho khách đó. [Đầu ra](../../evidence/role-a-cdc-gold.txt) |
| Tài liệu | 43 tài liệu đã đi qua Bronze, Silver và contract trên S3. Kiểm thử tìm kiếm ngữ nghĩa còn cần alias `embed` của LiteLLM. [Đầu ra](../../evidence/role-a-documents-contract.txt) |
| MCP Data | Kiểm qua Streamable HTTP với Postgres trong Docker. Viewer đọc CRM khớp tên và hạn mức trong PostgreSQL, và bị từ chối khi gọi ERP. [Đầu ra](../../evidence/role-a-mcp-http.txt) |
| Quan sát | `promtool check rules` xác nhận nạp được 8 rule. Dashboard được cấp cấu hình với 16 panel. |

Các kết quả này chỉ xác nhận những bước đã chạy. Đo RAM từng container, ảnh Grafana có dữ liệu, trace Langfuse và kết quả test qua Agent bổ sung sau khi tích hợp. Có thể chạy lại `python -m scripts.cdc_smoke` trên stack dữ liệu thử nghiệm với scheduler dừng để tái hiện kết quả CDC → Gold.
