# Kiến trúc QueueLess

## 1. Mục tiêu và nguyên tắc

QueueLess là modular monolith: triển khai như một backend thống nhất nhưng domain được tách thành module rõ ràng. Cách này giữ transaction cấp số/gọi số đơn giản, đồng thời cho phép tách notification, reporting hoặc realtime thành service riêng khi lưu lượng yêu cầu.

Các bất biến cốt lõi:

1. PostgreSQL là nguồn dữ liệu chuẩn duy nhất.
2. Mọi thay đổi trạng thái quan trọng được commit trong database trước khi publish.
3. Redis chỉ tăng hiệu năng, phân phối tín hiệu tạm thời và làm broker cho Celery; mất Redis không được làm sai dữ liệu hàng chờ.
4. Mọi truy cập dữ liệu nghiệp vụ đều bị giới hạn bởi organization/branch và quyền tài nguyên.
5. Số hiển thị của vé không phải định danh; API dùng UUID, khách dùng token ngẫu nhiên riêng.
6. Client realtime phải tải lại snapshot khi phát hiện event version bị đứt quãng.

## 2. Sơ đồ thành phần

```text
Browser / Public Display
          │ HTTPS / WSS
          ▼
        Caddy ───────────────► Frontend static (Nginx)
          │
          ▼
      FastAPI application
      ├── API controllers
      ├── Authentication / authorization
      ├── Domain services / state machine
      ├── Repositories / Unit of Work
      ├── WebSocket gateway
      ├── Reporting / export
      └── Audit + transactional outbox
          │                 │
          ▼                 ▼
     PostgreSQL          Redis
          ▲                 │
          │                 ▼
          └──────────── Celery workers ──► Email/Web Push (optional)
```

## 3. Ranh giới backend

| Lớp | Trách nhiệm | Không được làm |
| --- | --- | --- |
| API/controller | Parse request, dependency auth, ánh xạ lỗi domain thành HTTP | Chứa thuật toán cấp/gọi số |
| Schema | Kiểm tra dữ liệu vào/ra, hợp đồng serialization | Truy cập database |
| Service/domain | State machine, bất biến, transaction orchestration | Phụ thuộc HTTP hoặc trả `Response` |
| Repository | Query có tenant scope, lock, persistence | Quyết định chính sách nghiệp vụ |
| Model | Mapping SQLAlchemy, constraint | Rò rỉ trực tiếp qua API |
| Realtime | Xác thực socket, subscription, snapshot/event envelope | Dùng Redis như event store |
| Worker | Thông báo, chuyển tiếp outbox và hết hạn vé | Chuyển trạng thái không idempotent ngoài service |

Dependency injection cung cấp database session, principal, permission checker, Redis client và settings. Repository phải nhận tenant scope từ principal/service; không dựa vào tham số organization do client tự khai báo.

## 4. Transaction cấp vé

Luồng chuẩn trong một transaction:

1. Xác thực chi nhánh/dịch vụ đang hoạt động và giới hạn vé.
2. Tra bảng idempotency theo scope + key; nếu request hash trùng, trả kết quả cũ; nếu payload khác, trả conflict.
3. Tính `business_date` theo timezone và quy tắc chuyển ngày của chi nhánh.
4. `SELECT ... FOR UPDATE` bản ghi sequence `(branch_id, service_id, business_date)`; tạo an toàn nếu chưa có.
5. Tăng sequence, tạo UUID vé và token truy cập có entropy cao; chỉ lưu hash token.
6. Ghi `ticket_event`, `audit_log` phù hợp và `outbox_event` trong cùng transaction.
7. Lưu response idempotency và commit.
8. Sau commit, publisher phát tín hiệu. Nếu publish thất bại, outbox dispatcher sẽ thử lại.

Unique constraint của sequence là lớp phòng vệ cuối cùng. Retry transaction chỉ áp dụng cho lỗi serialization/deadlock có giới hạn và jitter.

## 5. Transaction gọi số

Khi nhân viên gọi số:

1. Xác minh staff session đang mở, quầy thuộc branch và quầy phục vụ dịch vụ tương ứng.
2. Lock counter/staff session để một quầy không có hai vé hiện hành.
3. Query vé ứng viên với trạng thái `waiting`, tenant/branch/service scope và thứ tự ưu tiên ổn định; dùng `FOR UPDATE SKIP LOCKED`.
4. State machine chuyển `waiting -> called`, ghi counter/staff, timestamps, event/audit/outbox.
5. Commit rồi mới publish/notify.

`SKIP LOCKED` cho phép nhiều quầy gọi đồng thời mà không chọn cùng vé. Nếu không còn vé hợp lệ, trả kết quả domain `queue_empty`, không biến thành lỗi 500.

## 6. State machine vé

```text
waiting ──► called ──► serving ──► completed
   │          │           │
   │          ├──────────► skipped
   │          └──────────► waiting (chuyển/gọi lại theo chính sách)
   ├─────────► cancelled
   └─────────► expired
```

Mỗi command kiểm tra cả trạng thái nguồn lẫn actor/counter hiện hành. `recalled` nên là event tăng call count, không nhất thiết là trạng thái riêng. Chuyển dịch vụ/quầy phải lưu event từ/đến, giữ nguyên UUID và lịch sử; có thể cấp lại display number theo chính sách nhưng không thay định danh.

## 7. Multi-tenancy và quyền

- Super Admin: scope toàn hệ thống nhưng mọi hành động quản trị vẫn audit.
- Organization Admin: toàn bộ tài nguyên trong một organization.
- Branch Manager: các branch được gán.
- Staff: branch/counter/service trong assignment và staff session hiện tại.
- Customer: chỉ vé chứng minh bằng ticket access token.
- Public Display: chỉ snapshot/event đã lọc cho display channel cụ thể.

Permission gồm action (`ticket.call`, `branch.manage`, `report.read`) và resource scope. API không trả lỗi khác biệt giúp dò UUID ngoài scope; dùng 404 hoặc lỗi quyền thống nhất theo chính sách.

## 8. Realtime và outbox

Mỗi chi nhánh có `stream_version` tăng dần trong database. Payload công khai chứa thông tin vận hành và ID nội bộ, không chứa email, số điện thoại, người thao tác hoặc mã truy cập vé.

Publisher phát tín hiệu sau commit. Worker quét các event chưa đánh dấu publish và thử lại. Có thể phát trùng tín hiệu khi publisher và worker chạy cùng lúc. WebSocket dùng tín hiệu Redis để đọc outbox theo thứ tự và tiếp tục đọc định kỳ từ PostgreSQL khi Redis gián đoạn.

## 9. Notification

Các thay đổi về vé ghi thông báo với `dedupe_key` duy nhất. Worker áp dụng retry giới hạn và cập nhật `pending/sent/failed`. Thông báo trong ứng dụng đọc từ database. Web Push cần gateway cấu hình riêng. Email xác nhận được tạo cùng transaction cấp vé khi khách cung cấp địa chỉ và tính năng được bật.

Không gửi notification trực tiếp trong transaction API vì dịch vụ ngoài chậm hoặc lỗi không được làm rollback nghiệp vụ hàng chờ.

## 10. Reporting

Báo cáo đọc PostgreSQL, lọc theo phạm vi quản trị và nhóm theo ngày nghiệp vụ. Xuất CSV/Excel đồng bộ trong request, tối đa 366 ngày. Khi dữ liệu lớn, có thể xem xét streaming hoặc tác vụ xuất nền.

## 11. Khả năng chịu lỗi

| Sự cố | Hành vi mong đợi |
| --- | --- |
| Redis mất | API nghiệp vụ vẫn commit; cache bypass; realtime/worker chậm; outbox retry |
| Worker dừng | Notification tích lũy có kiểm soát; command chính vẫn hoạt động |
| WebSocket mất | Exponential backoff + jitter, tải snapshot, so version |
| Một backend chết | Caddy chuyển request sang replica khỏe nếu scale; transaction DB bảo vệ cạnh tranh |
| PostgreSQL mất | Readiness fail, không chấp nhận command; không fallback sang Redis |
| Chuyển ngày còn vé | Giữ vé cũ/lịch sử; sequence ngày mới độc lập; policy xử lý vé tồn bằng job idempotent |

## 12. Khả năng mở rộng

Backend stateless ngoài connection WebSocket; refresh/session/outbox nằm ở database. Có thể scale backend và worker. Redis Pub/Sub phân phối giữa instance nhưng không thay snapshot. Khi cần tách service, ưu tiên notification/reporting trước; queue engine và transaction database nên ở cùng ranh giới cho đến khi có lý do đo được.

