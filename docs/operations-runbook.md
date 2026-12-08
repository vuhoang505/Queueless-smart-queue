# Runbook vận hành

## Dashboard và cảnh báo tối thiểu

Theo dõi:

- HTTP request rate, p50/p95/p99 latency, 4xx/5xx theo route template.
- WebSocket connections, auth failure, reconnect và slow consumer.
- PostgreSQL connection pool, lock/deadlock, transaction latency, disk và replica lag nếu có.
- Redis availability/memory/eviction, Celery queue depth/retry/failure.
- Outbox oldest pending age và count.
- Ticket issued/called/completed, wait time và queue age theo branch.
- Backup age/status, certificate expiry và host resource.

Đặt alert theo SLO/baseline, tránh threshold tùy ý gây noise.

## Kiểm tra nhanh

```bash
docker compose ps
docker compose logs --since 15m backend worker beat caddy db redis
curl --fail https://queue.example.com/health/live
curl --fail https://queue.example.com/health/ready
```

Không chạy query thay đổi dữ liệu trực tiếp để "sửa nhanh". Dùng service/API hoặc migration có review/audit.

## API 5xx tăng

1. Xác định route/deploy/time bắt đầu, request ID mẫu và blast radius.
2. Kiểm tra readiness, DB pool/locks/disk, dependency và migration version.
3. Nếu liên quan release mới và schema compatible, rollback app.
4. Rate limit/maintenance cho command rủi ro nếu DB bất ổn.
5. Giữ log/metric, không log thêm body/token để debug.

## PostgreSQL không sẵn sàng

1. Backend readiness phải fail; không chuyển sang Redis làm source.
2. Kiểm tra host/disk/connection/lock và provider status.
3. Không restart lặp DB khi chưa biết nguyên nhân; có thể làm recovery lâu hơn.
4. Nếu corruption/data loss, kích hoạt [quy trình recovery](backup-restore.md#production-recovery).
5. Sau phục hồi kiểm tra migration, constraint, sequence, outbox và queue snapshot.

## Redis mất

1. Xác nhận command database vẫn commit; thông báo realtime có thể degraded.
2. Kiểm tra memory/eviction/auth/network. Không flush Redis như bước đầu tiên.
3. Phục hồi Redis; worker/outbox retry.
4. Buộc/khuyến nghị client reload snapshot; so event version.
5. Kiểm tra notification duplicate bằng idempotency unique key.

## Outbox/Celery backlog

1. Đo oldest age, loại event/task và error pattern.
2. Kiểm tra provider quota, Redis, worker health và poison message.
3. Scale worker chỉ khi downstream/DB chịu được; concurrency cao có thể làm tệ hơn.
4. Cô lập dead-letter/failed task, không retry vô hạn.
5. Khi replay, dùng event/task ID idempotent và quan sát duplicate.

## Queue không tiến triển

1. Kiểm tra branch mở, counter/staff session, service mapping và pause state.
2. Xem transaction lock/deadlock và oldest waiting ticket.
3. Kiểm tra timezone/business date/holiday policy.
4. Không sửa `status` hoặc sequence trực tiếp. Dùng command repair được review tạo event/audit.
5. Nếu cần thao tác khẩn, ghi change ticket, snapshot dữ liệu trước/sau và postmortem.

## Ticket/display lệch trạng thái

1. So snapshot API với PostgreSQL; Redis/event UI không phải căn cứ cuối.
2. Kiểm tra version gap và reconnect logs.
3. Yêu cầu display reconnect/reload snapshot.
4. Nếu DB đúng nhưng event không phát, xử lý outbox. Nếu DB sai, điều tra transaction/domain command.

## Nghi lộ credential/token

1. Cô lập nguồn, không paste secret vào chat/ticket.
2. Rotate credential liên quan; revoke refresh family/session; đổi DB/Redis password theo rollout phối hợp.
3. Tìm log/audit/access bất thường trong retention cho phép.
4. Xác định tenant/user/data bị ảnh hưởng và nghĩa vụ thông báo.
5. Xóa secret khỏi nguồn/log/artifact nếu có nhưng không coi đó là thay thế rotation.

## Certificate/HTTPS

Kiểm tra DNS, port 80/443, Caddy logs, ACME rate limit và clock. Không tắt TLS verification hoặc chuyển tạm production về HTTP. Có thể phục hồi certificate từ Caddy volume nếu đúng policy hoặc để Caddy cấp lại sau khi sửa nguyên nhân.

## Maintenance định kỳ

- Hàng ngày: health, alert, backup age, disk, failed task/outbox.
- Hàng tuần: capacity/slow query, account/role thay đổi, dependency alert.
- Hàng tháng: patch OS/image, certificate/domain, audit sampling, restore sample metadata.
- Hàng quý: restore rehearsal, incident exercise, permission review, key rotation theo policy, load test.

## Postmortem

Ghi impact, timeline UTC, detection, root/contributing causes, điều gì hoạt động/không, corrective actions có owner/deadline. Không đổ lỗi cá nhân; không đưa PII/secret vào tài liệu rộng quyền.

