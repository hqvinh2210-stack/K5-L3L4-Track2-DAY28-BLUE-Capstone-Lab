# Nhật ký vai A

- Phiên bản DuckDB đã ghim bỏ `fetchone()` trên relation. Chuyển các kiểm tra SQL sang cursor để lấy số dòng vi phạm.
- Arrow đọc lại timestamp từ Delta với timezone `UTC`, trong khi DuckDB trả tên tương đương. Chuẩn hóa schema trước khi so sánh để replay giữ nguyên phiên bản.
- Quay từ chối image MinIO và Docker Hub không cung cấp image đó. Dùng image Silo tương thích S3 với cùng tên service, cổng, biến mật khẩu và bucket.
- Lần truy vấn PostgreSQL đầu tiên trùng lúc tiến trình init tắt máy chủ tạm. Truy vấn lại sau khi `pg_isready` xác nhận máy chủ nhận kết nối.
- Máy Docker Desktop báo khoảng 8 GiB RAM cấp cho engine. Full stack theo lab cần tối thiểu 12 GiB. Các kiểm tra cục bộ và theo cụm được ghi riêng với kết quả nghiệm thu toàn hệ thống.
