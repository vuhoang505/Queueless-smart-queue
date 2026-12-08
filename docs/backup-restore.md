# Backup và restore

## Mục tiêu

Đơn vị vận hành phải xác định RPO/RTO. Ví dụ pilot có thể chọn RPO 15 phút, RTO 2 giờ; con số này chỉ đạt được khi có WAL/PITR hoặc backup đủ thường xuyên và đã diễn tập.

Backup cần gồm:

- PostgreSQL: dữ liệu chuẩn, migration version.
- `.env`/secret/config: lưu trong secret manager, không gộp plaintext vào database backup.
- Caddy/domain/provider configuration.
- Nếu có R2/object storage/report files: lifecycle và backup riêng theo yêu cầu.

Redis không phải nguồn dữ liệu chuẩn nên persistence Redis không thay thế backup PostgreSQL.

## Logical backup thủ công

Script Windows [backup.ps1](../scripts/backup.ps1) dùng `pg_dump --format=custom` trong container và tạo SHA-256:

```powershell
./scripts/backup.ps1 -OutputDirectory D:\QueueLessBackups
```

Linux:

```bash
./scripts/backup.sh /secure/backups/queueless
```

Sau đó mã hóa và chuyển file ra host/storage khác. Checksum chỉ phát hiện corruption, không cung cấp tính bí mật/xác thực; dùng encryption/KMS và immutable retention phù hợp.

## Restore rehearsal

Không diễn tập trên production. Tạo môi trường cô lập, không cho gửi email/web push và không dùng cùng domain:

1. Xác minh checksum và nguồn backup.
2. Tạo PostgreSQL mới đúng major version tương thích.
3. Restore với `pg_restore --clean --if-exists --no-owner --no-acl --exit-on-error`.
4. Chạy migration/check schema theo release dự kiến.
5. Kiểm tra row count/bất biến, login test, queue/report/audit.
6. Ghi thời gian restore thực tế và vấn đề vào biên bản.
7. Hủy môi trường rehearsal an toàn theo quy trình dữ liệu.

Script restore yêu cầu database name xác nhận và prompt high-impact:

```powershell
./scripts/restore.ps1 -BackupFile D:\QueueLessBackups\queueless-....dump -ExpectedDatabase queueless_rehearsal
```

Đừng bỏ qua prompt bằng `-Confirm:$false` nếu chưa có change approval.

## Production recovery

1. Chỉ định incident commander và ghi timeline.
2. Chặn mutation/đưa hệ thống maintenance nếu cần; giữ bằng chứng/log.
3. Xác định recovery point, dữ liệu sẽ mất sau point và nghĩa vụ thông báo.
4. Tạo backup hiện trạng hỏng trước khi thao tác nếu còn đọc được.
5. Restore sang instance mới ưu tiên hơn ghi đè tại chỗ.
6. Validate schema/data rồi chuyển traffic có kiểm soát.
7. Rotate credential nếu sự cố liên quan xâm nhập.
8. Reconcile outbox/notification để không gửi trùng; idempotency key phải còn nhất quán.
9. Theo dõi và làm postmortem.

## Retention mẫu

- 7–14 daily logical backups.
- 4–8 weekly backups.
- PITR/WAL theo RPO.
- Bản immutable/off-site theo risk assessment.

Đây là mẫu, không phải yêu cầu pháp lý. Retention ticket/audit/backups phải phù hợp privacy/legal hold và khả năng xóa dữ liệu đã phê duyệt.

## Kiểm tra tự động cần có

- Backup mới nhất không quá ngưỡng.
- File size khác 0 và không giảm bất thường.
- Checksum/encryption/upload thành công.
- Job failure cảnh báo tới on-call.
- Restore rehearsal theo lịch (ít nhất hàng quý cho hệ thống quan trọng).
- Credential backup có rotation và quyền tối thiểu.

