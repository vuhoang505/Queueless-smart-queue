# Hợp đồng HTTP API

API nghiệp vụ mặc định dùng tiền tố `/api/v1`. Khi dịch vụ chạy ở môi trường phát triển, FastAPI phục vụ OpenAPI tại `/openapi.json` và giao diện tại `/docs`.

ID nghiệp vụ là UUID. Số hiển thị như `A042` dùng để gọi lượt. Các danh sách có phân trang nhận `page` và `page_size`. Danh sách chi nhánh công khai hiện trả toàn bộ kết quả tìm kiếm trong một trang.

Lỗi nghiệp vụ trả `{"error":{"code":"...","message":"...","details":null}}`. Lỗi validation mặc định của FastAPI dùng `detail`. Mã tra cứu request nằm ở header `X-Request-ID`. Các trạng thái thường gặp gồm 401 (phiên hoặc mã vé không hợp lệ), 403 (thiếu quyền), 404 (không tìm thấy), 409 (xung đột nghiệp vụ), 422 (dữ liệu đầu vào sai) và 429 (giới hạn lượt gọi).

## Xác thực nhân sự

| Method | Path | Sử dụng |
| --- | --- | --- |
| POST | `/auth/login` | Gửi `email` và `password`. Trả access token, refresh token và thông tin người dùng trong JSON. |
| POST | `/auth/refresh` | Gửi `refresh_token` để đổi cặp token. |
| POST | `/auth/logout` | Gửi `refresh_token` để thu hồi phiên. |
| GET | `/auth/me` | Gửi `Authorization: Bearer <access_token>`. |
| POST | `/auth/change-password` | Yêu cầu access token, `current_password` và `new_password`. Các phiên bị thu hồi sau đổi mật khẩu. |

## Khách hàng và màn hình

| Method | Path | Sử dụng |
| --- | --- | --- |
| GET | `/public/branches` | Danh sách chi nhánh hoạt động. Nhận `search`. |
| GET | `/public/branches/{branch_id}` | Chi tiết và lịch tuần của chi nhánh. |
| GET | `/public/branches/{branch_id}/services` | Dịch vụ được cấu hình tại quầy đang hoạt động. |
| GET | `/public/branches/{branch_id}/queue` | Snapshot công khai. Có thể lọc bằng `service_id`. |
| POST | `/public/branches/{branch_id}/tickets` | Gửi `service_id` trong JSON và header `Idempotency-Key`. Trả vé và `access_token`. |
| POST | `/public/branches/{branch_id}/ws-ticket` | Cấp credential ngắn hạn cho WebSocket công khai. |
| GET | `/public/tickets/{ticket_id}` | Lấy trạng thái và vị trí hàng chờ. |
| POST | `/public/tickets/{ticket_id}/cancel` | Hủy vé đang chờ nếu chính sách cho phép. |
| POST | `/public/tickets/{ticket_id}/feedback` | Gửi `rating` từ 1 đến 5 và `comment` tùy chọn sau khi hoàn thành. |
| GET | `/public/tickets/{ticket_id}/notifications` | Đọc thông báo trong ứng dụng. |
| POST | `/public/tickets/{ticket_id}/push-subscriptions` | Đăng ký subscription của trình duyệt cho vé. |

Các lệnh ở `/public/tickets/{ticket_id}` dùng header `X-Ticket-Access-Token`, với ID và mã truy cập của vé gốc. Sau khi chuyển vé, phản hồi theo dõi trả dữ liệu vé thay thế. `version` là phiên bản của vé, còn `queue_version` là phiên bản luồng chi nhánh.

Khi chi tiết chi nhánh trả `email_confirmation_available=true`, khách có thể gửi `confirmation_email` để nhận một email xác nhận. Email chỉ chứa số vé, không chứa mã truy cập. Giữ nguyên chi nhánh, dịch vụ và email khi gửi lại cùng key. Đổi dịch vụ hoặc email với cùng key trả 409. Giữ mã truy cập và key của yêu cầu cấp vé riêng tư.

## Nhân viên

Các endpoint yêu cầu Bearer token và kiểm tra phạm vi chi nhánh.

| Method | Path | Sử dụng |
| --- | --- | --- |
| GET | `/staff/branches`, `/staff/branches/{branch_id}/counters` | Chọn chi nhánh và quầy. |
| GET | `/staff/sessions/current` | Ca hiện tại và vé đang xử lý, hoặc `null`. |
| POST | `/staff/shifts` | Bắt đầu ca với `branch_id` và `counter_id`. |
| POST | `/staff/shifts/current/end` | Kết thúc ca sau khi xử lý xong vé hiện tại. |
| PUT | `/staff/counter/status` | Nhận `status` là `paused` hoặc `available`. |
| GET | `/staff/queue` | Vé thuộc hàng chờ của quầy hiện tại. |
| POST | `/staff/tickets/call-next` | Yêu cầu `Idempotency-Key`. Lần thử lại cùng key trong cùng ca dùng lại kết quả đã ghi. |
| POST | `/staff/tickets/{ticket_id}/{action}` | `recall`, `start`, `complete`, `skip`, `requeue` hoặc `transfer`. Gửi `expected_version` để phát hiện xung đột. Chuyển vé cần `target_service_id` và có thể chỉ định `target_counter_id`. |
| GET | `/staff/performance`, `/staff/history` | Thống kê ca hiện tại và lịch sử vé đã thao tác. |

## Quản trị

- `GET /admin/{resource}` và `PATCH /admin/{resource}/{id}` cho các resource `organizations`, `branches`, `services`, `counters`, `users`.
- `POST /admin/organizations`, `POST /admin/organizations/{id}/{branches|services|users}` và `POST /admin/branches/{id}/counters` tạo resource theo phạm vi.
- `/admin/branches/{id}/settings` (GET/PATCH), `/admin/branches/{id}/business-hours` (GET/PUT) và `/admin/branches/{id}/holidays` (GET/POST) cấu hình hoạt động chi nhánh.
- `GET /admin/reports/overview`, `GET /admin/dashboard` và `GET /admin/audit-logs` trả số liệu hoặc nhật ký theo quyền.
- `GET /admin/branches/{branch_id}/tickets` trả lịch sử vé theo chi nhánh, hỗ trợ lọc `ticket_status` và phân trang.
- `GET /admin/reports/export` trả file CSV/XLSX đồng bộ. Nhận `format`, khoảng ngày tối đa 366 ngày hoặc `range`, và phạm vi tổ chức/chi nhánh. Vai trò giới hạn theo chi nhánh phải chọn chi nhánh để xuất.

## Health

`GET /health/live` kiểm tra tiến trình. `GET /health/ready` kiểm tra PostgreSQL, trả 503 nếu cơ sở dữ liệu không khả dụng và báo Redis ở trạng thái `degraded` nếu kết nối Redis lỗi. Kiểm tra revision Alembic là bước triển khai riêng.
