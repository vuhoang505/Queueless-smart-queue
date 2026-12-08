# Ma trận yêu cầu và trạng thái xác minh

Ngày lập: 2026-11-14.

Repository được tạo theo yêu cầu **không tạo executable, không cài dependency và không chạy sẵn**. Vì vậy cột "Đã kiểm chứng" vẫn là `Chưa` cho đến khi maintainer chạy test/build trong môi trường phù hợp. Sự hiện diện của source code không được coi là bằng chứng vận hành production.

| Phạm vi | Artifact/thiết kế dự kiến | Đã kiểm chứng |
| --- | --- | --- |
| Kiến trúc modular | `backend/app` và [architecture](architecture.md) | Chưa |
| PostgreSQL/migration | SQLAlchemy models + `backend/migrations` | Chưa |
| Auth/RBAC/tenant isolation | Core auth, dependencies, policy và tests | Chưa |
| Queue engine/state machine | Service/repository/transaction + concurrency tests | Chưa |
| Customer portal | `frontend/src` public routes/components | Chưa |
| Staff console | Staff routes, queue commands | Chưa |
| Admin/dashboard/report | Admin routes/charts/export contract | Chưa |
| Public display | Display route + WebSocket/reconnect/audio opt-in | Chưa |
| Realtime | WebSocket gateway, snapshot/version/outbox design | Chưa |
| Notification | In-app/Celery; email/push phụ thuộc cấu hình ngoài | Chưa |
| Accessibility/responsive | UI source + component/E2E checks | Chưa |
| Docker/Caddy | `docker-compose*.yml`, `infra/` | Chưa |
| Backup/restore | Script và runbook | Chưa diễn tập |

## Các giới hạn có chủ ý

- Không có `.venv`, `node_modules`, image/container hoặc file `.exe` được tạo.
- Không có test/build/migration/server nào được chạy trong phiên khởi tạo.
- Web Push cần gateway/VAPID. Email xác nhận cần SMTP và mặc định tắt. Chưa xác minh gửi thật với nhà cung cấp.
- Migration đầu tiên lấy schema từ SQLAlchemy metadata. Cần kiểm tra schema và lưu các thay đổi tiếp theo bằng revision Alembic riêng.
- Chưa có lockfile cho các dependency đã giải quyết.
- Phạm vi báo cáo theo từng chi nhánh sử dụng ngày nghiệp vụ của chi nhánh. Báo cáo gộp chọn mốc ngày hiện tại theo UTC.
- Cấu hình ưu tiên áp dụng mức mặc định theo dịch vụ khi cấp vé mới. Chưa có luồng xác minh mã ưu tiên của khách.
- Domain/TLS production, secret, retention, RPO/RTO và capacity cần quyết định của đơn vị vận hành.
- Seed chỉ dành cho development và phải bị từ chối ở production.

## Gate để chuyển trạng thái sang đã kiểm chứng

1. Review source và hợp đồng giữa frontend/backend/OpenAPI.
2. Tạo môi trường test cô lập và cố định phiên bản dependency khi chuẩn bị bản phát hành.
3. Chạy migration từ database rỗng và từ bản phát hành trước.
4. Chạy unit/integration/API/concurrency/component/E2E/security test.
5. Build image, scan dependency/container, chạy staging smoke/load/failure tests.
6. Diễn tập backup/restore và rollback.
7. Lưu report gắn với commit/image digest cụ thể.

Chỉ cập nhật bảng này khi có bằng chứng thực thi; nếu một suite bị bỏ qua phải ghi rõ lý do và rủi ro.

