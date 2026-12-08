# Mô hình dữ liệu

Migration Alembic là định nghĩa thực thi cuối cùng. Tài liệu này mô tả mục đích và constraint cần duy trì khi sửa schema.

## Bảng nghiệp vụ chính

| Bảng | Mục đích | Constraint/index quan trọng |
| --- | --- | --- |
| `organizations` | Tenant gốc | slug/code unique, trạng thái |
| `branches` | Chi nhánh và timezone | unique `(organization_id, code)`, timezone IANA |
| `services` | Dịch vụ và prefix số | unique theo organization/branch policy, duration > 0 |
| `counters` | Quầy phục vụ | unique `(branch_id, code)` |
| `counter_services` | N-N quầy/dịch vụ | PK/unique `(counter_id, service_id)` |
| `users` | Tài khoản nhân sự/quản trị | email chuẩn hóa unique, password hash, disabled/locked timestamps |
| `roles` | Vai trò hệ thống/tổ chức | unique scope + name |
| `user_roles` | Gán vai trò với scope | unique user/role/org/branch scope, FK nhất quán |
| `staff_sessions` | Ca làm việc tại quầy | một session mở cho staff/counter theo policy, `ended_at >= started_at` |
| `business_hours` | Giờ mở theo weekday | check phút/giờ hợp lệ, timezone lấy từ branch |
| `holidays` | Ngày nghỉ/override | unique branch/date, override giờ tùy chọn |
| `ticket_sequences` | Bộ đếm mỗi ngày nghiệp vụ | unique `(branch_id, service_id, business_date)`, `last_value >= 0` |
| `tickets` | Aggregate vé | UUID PK; index queue; display number không global unique |
| `ticket_events` | Lịch sử append-only | unique `(ticket_id, version)`, event id UUID |
| `notifications` | Hộp thư in-app và delivery state | recipient scope, event/channel unique |
| `feedback` | Đánh giá sau hoàn tất | unique ticket; score giới hạn |
| `audit_logs` | Dấu vết bảo mật | actor, action, target, request id, metadata đã lọc secret |

## Bảng hạ tầng ứng dụng đề xuất

| Bảng | Mục đích |
| --- | --- |
| `refresh_sessions` | Hash refresh token, family, rotation/revocation, device metadata tối thiểu |
| `idempotency_records` | Scope/key, request hash, status và response đã tạo |
| `outbox_events` | Event commit cùng transaction để publish/retry |
| `push_subscriptions` | Vé sở hữu, hash endpoint để chống trùng, trạng thái và JSONB chứa endpoint cùng khóa của subscription |
| `staff_assignments` | Giới hạn staff theo branch/counter/service |
| `priority_rules` | Quy tắc ưu tiên có version/hiệu lực |
| `report_exports` | Trạng thái file export và thời hạn truy cập |

## Ticket

Các trường tối thiểu:

- `id`: UUID dùng nội bộ/API đã kiểm soát.
- `organization_id`, `branch_id`, `service_id`: scope bất biến hoặc được audit khi chuyển.
- `business_date`, `sequence_number`, `display_number`.
- `status`, `priority`, `priority_reason`.
- `access_token_hash`: không bao giờ trả lại sau lần tạo.
- `counter_id`, `staff_session_id` khi được gọi/phục vụ.
- `version`: optimistic/event stream version.
- `issued_at`, `called_at`, `service_started_at`, `completed_at`, `cancelled_at`, `expires_at` theo UTC.
- `created_at`, `updated_at` theo UTC.

Index queue gợi ý:

```sql
CREATE INDEX ix_tickets_waiting_queue
ON tickets (branch_id, service_id, status, priority DESC, issued_at, sequence_number)
WHERE status = 'waiting';
```

Constraint/trigger không thay state machine nhưng phải chặn dữ liệu hiển nhiên sai, ví dụ sequence dương và timestamp hoàn tất không trước timestamp phát hành.

## Token và dữ liệu nhạy cảm

- Password dùng Argon2id và lưu chuỗi PHC đầy đủ.
- Refresh token và ticket access token phải có entropy từ CSPRNG; database chỉ lưu digest/HMAC có secret server.
- Không lưu JWT access token.
- Endpoint và khóa Web Push hiện không được mã hóa ở tầng ứng dụng. Hạn chế quyền đọc database và backup chứa các bản ghi này.
- Audit metadata dùng allowlist; không serialize nguyên request/headers.

## Xóa và lưu trữ

Không cascade xóa lịch sử vé/audit do thao tác UI thông thường. Dùng `disabled_at`/`archived_at` cho master data. Chính sách retention phải được phê duyệt theo quy định địa phương; job purge phải tạo audit, chạy theo batch và không xóa dữ liệu đang bị legal hold.

