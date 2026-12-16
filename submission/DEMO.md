# Kịch bản demo · Capstone Day 28

Dùng stack đã qua `python -m scripts.lab verify`. Tài khoản thử và khóa đọc từ `.env` cục bộ. Dùng một khách hàng seed dành cho demo hoặc một tài khoản thử mới để tránh sửa dữ liệu của người khác.

| Bước | Thao tác | Kết quả trình chiếu |
|---|---|---|
| 1 | Ghi lại hạn mức và `gold_version`. Điều chỉnh hạn mức trong CRM trong trần phân khúc. | Debezium nhận thay đổi. DAG `day28_cdc` công bố phiên bản Gold mới. `GET /facts/<id>` trả đúng hạn mức mới. |
| 2 | Hỏi Agent API về hạn mức vừa thay đổi và phiên bản công bố. | Chat trả số mới, tên công cụ đọc và version khớp với Gold. |
| 3 | Yêu cầu tăng hạn mức bằng VND với mã khách hàng và lý do cụ thể. | Nhận `approval_required`. Dòng ERP vẫn chưa xuất hiện. |
| 4 | Gọi resume bằng viewer rồi bằng analyst. | Viewer nhận 403. Analyst duyệt và ERP có đúng một dòng `submitted` với mã trả về trong chat. |
| 5 | Mở Langfuse và tìm phiên `analyst:<thread_id>` của lượt hỏi. | Trace `agent-chat` hiện các span model và công cụ. Mở dashboard Grafana để xem target và chỉ số. |

Cổng demo gồm Agent API `28101`, Airflow `28102`, Grafana `28105`, Langfuse `28109` và Pipeline `28116`. Xem [API Spec](../docs/API-SPEC.md) cho cấu trúc request. Ca 4 trong bộ chấp nhận thực hiện thêm replay và từ chối duyệt.
