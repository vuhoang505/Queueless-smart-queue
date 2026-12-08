# Hướng dẫn kiểm thử

Các bài kiểm thử đã có trong mã nguồn và chưa được thực thi. Bộ pytest có test trạng thái vé, quyền chi nhánh và mã truy cập. Các ca PostgreSQL kiểm tra cấp/gọi vé đồng thời, thử lại yêu cầu, đưa vé trở lại hàng chờ, rollback khi ghi thông báo lỗi, chặn hủy vé bằng mã của vé khác và chống tạo email xác nhận trùng. Các danh sách dưới đây bao gồm cả kịch bản cần bổ sung hoặc chạy thủ công.

## Test pyramid

### Backend

- Unit: state machine, permission policy, timezone/business date, token hashing, wait-time calculation.
- Repository/transaction: PostgreSQL thật, constraint, row lock, rollback, outbox.
- API: validation, auth/refresh, tenant isolation, error contract, rate limit.
- Integration: Redis/Celery/WebSocket với service thật hoặc container.
- Concurrency: nhiều connection/database transaction thật, không thay bằng SQLite.

### Frontend

- Unit/component: form validation, error/loading/empty states, permission rendering, reduced motion.
- Integration: API client refresh single-flight, ticket token handling, reconnect/resync.
- E2E Playwright: mobile/desktop flows qua backend thật và database test riêng.
- Accessibility: keyboard/focus, label/name, contrast, axe và manual screen-reader smoke test.

## Môi trường test

Integration/concurrency cần `QUEUELESS_TEST_DATABASE_URL` trỏ đến database riêng có tên kết thúc bằng `_test`. Fixture tạo và dọn một schema ngẫu nhiên trong database đó. Các ca PostgreSQL cô lập gửi Redis để chỉ kiểm tra transaction. Các ca Redis/WebSocket chạy riêng trên staging.

Ví dụ quy trình do người dùng chủ động chạy:

```powershell
# Đặt QUEUELESS_TEST_DATABASE_URL trong phiên PowerShell trước khi chạy integration test.
./scripts/setup.ps1
./scripts/test.ps1 -Suite backend
./scripts/test.ps1 -Suite frontend
./scripts/test.ps1 -Suite e2e
```

CI nên tạo PostgreSQL/Redis service cô lập, chạy migration lên head, test, build frontend và lưu report/artifact. Không đánh dấu green nếu chỉ lint hoặc mock database.

## 10 tình huống bắt buộc

1. **Hai khách lấy số đồng thời:** gửi hàng chục request song song cùng branch/service nhưng key khác; sequence unique/liên tiếp theo policy, không trùng display number trong ngày.
2. **Hai nhân viên gọi đồng thời:** hai counter gọi queue có một hoặc nhiều vé; một vé chỉ được claim một lần, không có counter current ticket sai.
3. **Request cấp số lặp:** cùng idempotency key/payload trả cùng ticket; payload khác trả 409; retry sau timeout không cấp thêm.
4. **Staff ngoài branch:** dùng token hợp lệ nhưng assignment khác; 403/404 theo policy và không leak dữ liệu.
5. **Hủy vé người khác:** UUID hợp lệ + token của vé khác/thất bại; vé không đổi và attempt được rate limit/audit phù hợp.
6. **WebSocket reconnect:** ngắt giữa các event, thay đổi queue, reconnect; snapshot/version cuối giống database, không phát âm thanh duplicate.
7. **Redis tạm dừng:** command quan trọng vẫn commit hoặc trả degraded rõ ràng; sau phục hồi outbox phát/snapshot đúng, không mất lịch sử.
8. **Đóng quầy còn vé:** policy không làm mất vé; reject/transfer/requeue atomically và audit.
9. **Chuyển ngày còn vé:** sequence ngày mới bắt đầu đúng; vé cũ giữ business date/ID/lịch sử và xử lý theo policy.
10. **Rollback database:** gây lỗi sau khi tạo ticket/event nhưng trước commit; không còn bản ghi một phần, sequence/idempotency/outbox nhất quán.

## Test bảo mật tối thiểu

- Password hash không phải plaintext và verify/rehash đúng.
- Xoay refresh token, phát hiện reuse, đăng xuất và thu hồi phiên khi đổi mật khẩu.
- CORS preflight, Host/Origin sai. Bổ sung kiểm thử CSRF nếu chuyển sang xác thực bằng cookie.
- Permission matrix theo role + organization + branch + resource.
- IDOR cho ticket, report export, user, audit, WebSocket.
- PII/token không xuất hiện trong public event/log/error.
- CSV formula injection và giới hạn export.
- Rate limit login, issue ticket, ticket token guessing.

## Test migration

1. Tạo database rỗng, `upgrade head`, kiểm tra constraint/index.
2. Seed từ môi trường development có `QUEUELESS_SEED_ADMIN_PASSWORD` riêng, dài ít nhất 12 ký tự. Script từ chối `QUEUELESS_ENVIRONMENT=production`.
3. Upgrade từ version phát hành trước trên bản sao đã ẩn danh.
4. Chạy `alembic check` để phát hiện model drift.
5. Với migration destructive, dùng expand/migrate/contract và kế hoạch rollback ứng dụng; không giả định downgrade dữ liệu an toàn.

## Tiêu chí phát hành

- Tất cả test bắt buộc pass trên commit/image sẽ deploy.
- Không có vulnerability critical/high chưa được chấp thuận rủi ro.
- Migration và restore rehearsal thành công.
- E2E customer/staff/public display/admin smoke pass trên staging.
- Accessibility critical violations = 0.
- Tài liệu env/runbook tương ứng bản build.
- Kết quả test được lưu; không tuyên bố pass dựa trên suy đoán.

