# Security baseline

Tài liệu này là checklist kỹ thuật, không thay thế penetration test hoặc đánh giá pháp lý.

## Authentication và session

- Hash password bằng Argon2id với tham số được benchmark trên hạ tầng production; tự động rehash khi policy tăng.
- Login trả thông báo chung để tránh user enumeration, rate limit theo IP + account key và audit thất bại bất thường.
- Access token sống ngắn; refresh token rotate mỗi lần dùng, lưu hash và family. Phát hiện reuse phải revoke cả family.
- Không đưa token, password, cookie, API key hoặc ticket access token vào log/audit/error trace.
- Đổi mật khẩu/revoke account làm mất hiệu lực refresh session; access token bị giới hạn bởi TTL hoặc token version.
- Cookie: `HttpOnly`, `Secure` production, `SameSite=Lax/Strict` phù hợp, path/domain tối thiểu. Mutation cookie-authenticated cần CSRF token.

## Authorization

Mỗi endpoint phải kiểm tra đồng thời:

1. Principal hợp lệ.
2. Permission/action.
3. Organization scope.
4. Branch/resource scope.
5. Trạng thái nghiệp vụ cho phép.

Query repository luôn bắt đầu từ scope server-side. Không fetch bằng UUID rồi mới "ẩn" sau khi serialize. Test IDOR phải dùng UUID hợp lệ của tenant khác.

Ticket customer access dùng token riêng đủ entropy, so sánh digest constant-time và rate limit; không cho xem/hủy chỉ nhờ biết UUID/display number.

## Input/output

- Pydantic giới hạn độ dài, enum, numeric range; từ chối field lạ ở command nhạy cảm.
- SQLAlchemy bind parameter; không nối chuỗi SQL từ input.
- Escape output theo context. React mặc định escape text; không dùng `dangerouslySetInnerHTML` cho dữ liệu người dùng.
- CSV/Excel neutralize field bắt đầu bằng `=`, `+`, `-`, `@`, tab hoặc CR.
- Upload nếu bổ sung phải allowlist MIME/magic bytes, size limit, random filename và storage tách biệt.
- Error production không lộ stack trace, SQL, path nội bộ hoặc version dependency.

## HTTP, CORS và proxy

- Chỉ HTTPS ở Internet; redirect HTTP và bật HSTS sau khi domain/certificate ổn định.
- CORS dùng origin cụ thể, không wildcard với credential.
- Trusted hosts/proxy IP được cấu hình rõ; không tin mù quáng `X-Forwarded-*` từ Internet.
- CSP mặc định nằm ở Caddy. Nếu thêm CDN/analytics phải cập nhật tối thiểu, không mở `*` hoặc `unsafe-eval`.
- WebSocket kiểm tra Origin, xác thực trước subscription, rate/connection limit và lọc payload theo audience.

## Secret management

- `.env` chỉ cho local. Production ưu tiên secret manager/platform secret hoặc file permission `0600` ngoài repository.
- Dùng secret độc lập cho JWT access, refresh, database, Redis và VAPID; rotation có kế hoạch overlap/revocation.
- Không truyền credential qua command-line nếu có thể thấy trong process list. Backup phải mã hóa trước khi rời host.
- Quét Git history trước khi publish. Nếu secret từng commit, revoke/rotate; xóa history không đủ.

## Database và Redis

- Không publish cổng 5432/6379 ra Internet. User ứng dụng không có quyền superuser/create role.
- Backup role/credential tách biệt nếu hạ tầng cho phép.
- Redis yêu cầu password trên network nội bộ; dùng ACL/TLS khi chạy ngoài Docker network tin cậy.
- Migration chạy một instance và cần backup/rollback plan. Không tự động downgrade schema trong production.
- Audit log append-oriented; hạn chế quyền sửa/xóa và theo dõi truy cập.

## Logging/observability

Log JSON có request id, route template, status, latency, actor id đã pseudonymize và tenant id; không log body/authorization/cookie. IP/user-agent có retention phù hợp quyền riêng tư.

Cảnh báo tối thiểu:

- Tăng login/refresh failure hoặc reuse detection.
- 5xx/latency, DB pool exhaustion, migration mismatch.
- Outbox backlog, Celery retry/failure, Redis disconnect.
- Queue không tiến triển bất thường, nhiều transition conflict.
- Backup thất bại hoặc chưa có backup mới.

## Threat checklist trước phát hành

- [ ] Test ngang/dọc role và IDOR ở mọi resource.
- [ ] CSRF/CORS/cookie trên domain thật.
- [ ] Rate limit qua proxy đúng IP; không bị spoof header.
- [ ] Token rotation/reuse/logout/change-password.
- [ ] WebSocket auth/origin/scope và payload privacy.
- [ ] Dependency/SBOM/container scan và image pinning.
- [ ] SAST/secret scan; không có credential mẫu dùng được.
- [ ] Backup restore diễn tập.
- [ ] Log redaction được kiểm thử bằng canary secret giả.
- [ ] Rà soát privacy/retention/consent cho feedback, notification và analytics.

## Báo cáo sự cố

Không gửi secret hay dữ liệu khách hàng qua chat/email thường. Khi nghi lộ credential: cô lập, rotate trước, giữ log bằng chứng, xác định phạm vi và thực hiện nghĩa vụ thông báo theo quy định. Xem [operations runbook](operations-runbook.md).

