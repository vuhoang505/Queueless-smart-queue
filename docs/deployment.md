# Triển khai QueueLess

Không có lệnh nào trong tài liệu này đã được tự động chạy. Hãy thử trên staging, backup và xác nhận rollback trước production.

## 1. Chuẩn bị chung

- Domain trỏ A/AAAA tới host; port 80/443 mở cho Caddy/ACME.
- Docker Engine 27+ và Compose v2.24.4+ để hỗ trợ thay cấu hình cổng trong override development.
- Tối thiểu tham khảo cho pilot: 2 vCPU, 4 GB RAM, SSD; đo tải thực tế để điều chỉnh.
- Storage backup nằm ngoài host, mã hóa và có retention.
- Web Push cần gateway. Email xác nhận dùng SMTP và mặc định tắt.

Tạo `.env` từ mẫu, sau đó thay **mọi** `CHANGE_ME`. Dùng secret manager hoặc generator mật mã; không dùng ví dụ trong tài liệu.

Production cần tối thiểu:

```dotenv
APP_DOMAIN=queue.example.com
ACME_EMAIL=ops@example.com
QUEUELESS_ENVIRONMENT=production
QUEUELESS_COOKIE_SECURE=true
QUEUELESS_CORS_ORIGINS=["https://queue.example.com"]
QUEUELESS_ALLOWED_HOSTS=["queue.example.com","127.0.0.1","backend"]
```

Compose ghép trực tiếp `POSTGRES_PASSWORD` và `REDIS_PASSWORD` vào URL kết nối. Dùng mật khẩu ngẫu nhiên dài với ký tự URL-unreserved (chữ, số và `-._~`) để cùng một giá trị dùng được cho cả dịch vụ và URL.

## 2. Windows development

Docker Desktop là đường đơn giản nhất:

```powershell
Copy-Item .env.example .env
# Chỉnh .env trước khi tiếp tục.
docker compose -f docker-compose.yml -f docker-compose.dev.yml config --quiet
docker compose -f docker-compose.yml -f docker-compose.dev.yml build
docker compose -f docker-compose.yml -f docker-compose.dev.yml up
```

Lệnh `config` khi bỏ `--quiet` có thể in secret. Override development mở cổng API, frontend và Caddy trên máy phát triển. Dùng `./scripts/migrate.ps1 -Development` nếu cần chạy migration thủ công với các file Compose này.

Nếu chạy không Docker, dùng [setup.ps1](../scripts/setup.ps1) để tạo `backend/.venv`; PostgreSQL/Redis phải có URL local. Không cài Python packages global.

## 3. Linux VPS production

Ví dụ thư mục `/opt/queueless` thuộc user triển khai riêng:

```bash
sudo install -d -m 0750 -o queueless -g queueless /opt/queueless
# Clone/copy release đã review vào /opt/queueless bằng quy trình của tổ chức.
cd /opt/queueless
cp .env.example .env
chmod 0600 .env
# Sửa .env và kiểm tra không còn CHANGE_ME.
docker compose config --quiet
docker compose build --pull
docker compose run --rm migrate alembic upgrade head
docker compose up -d
docker compose ps
```

Compose chính có service `migrate` và backend phụ thuộc migration hoàn tất. Với release quan trọng vẫn nên chạy migration riêng, quan sát kết quả rồi mới rollout.

Không publish PostgreSQL/Redis/backend ra firewall. Compose production chỉ publish Caddy 80/443. SSH giới hạn IP/key, tắt password login theo policy tổ chức.

`127.0.0.1` và `backend` phục vụ healthcheck nội bộ. Đặt `FORWARDED_ALLOW_IPS` thành địa chỉ proxy Caddy được tin cậy trong mạng triển khai để rate limit và audit nhận IP khách thay vì IP proxy. Mặc định chỉ tin loopback.

### Tạo Super Admin đầu tiên

Sau khi migration hoàn tất, nạp các biến sau vào phiên shell qua kho secret của đơn vị vận hành. Dùng `QUEUELESS_BOOTSTRAP_CONFIRM=CREATE_SUPER_ADMIN`, email thật qua `QUEUELESS_BOOTSTRAP_ADMIN_EMAIL` và mật khẩu ít nhất 16 ký tự qua `QUEUELESS_BOOTSTRAP_ADMIN_PASSWORD`. `QUEUELESS_BOOTSTRAP_ADMIN_NAME` là tùy chọn.

```bash
docker compose run --rm \
  -e QUEUELESS_BOOTSTRAP_CONFIRM \
  -e QUEUELESS_BOOTSTRAP_ADMIN_EMAIL \
  -e QUEUELESS_BOOTSTRAP_ADMIN_PASSWORD \
  -e QUEUELESS_BOOTSTRAP_ADMIN_NAME \
  backend python scripts/create_super_admin.py
```

Gỡ các biến bootstrap khỏi phiên shell sau khi tạo tài khoản. Dùng container chạy một lần để credential bootstrap không đi vào cấu hình của backend/worker thường trực.

## 4. Release an toàn

1. Chốt image/source commit và changelog.
2. CI chạy test/build/security scan trên đúng commit.
3. Backup database, xác minh checksum và khả năng đọc.
4. Rà migration: lock duration, backfill, disk headroom và backward compatibility.
5. Deploy staging; E2E customer/staff/admin/display.
6. Với migration expand/compatible, rollout app rồi backfill/contract ở release sau.
7. Production migration một lần, rollout service, kiểm tra readiness/metrics/log.
8. Smoke test thật có cleanup hợp lệ; theo dõi error/outbox/queue progression.

Không dùng `docker compose down -v` trong production vì xóa volume dữ liệu. Không tự động chạy seed.

## 5. Scale

Backend có thể scale:

```bash
docker compose up -d --scale backend=3 --scale worker=2
```

Trước khi scale:

- Caddy/service discovery phải thấy replica mới.
- WebSocket dùng Redis fan-out và snapshot/version database.
- Celery task idempotent; beat chỉ một instance (hoặc scheduler có leader lock).
- DB pool tổng = replicas × pool size + worker/report connections, không vượt `max_connections` an toàn.

## 6. Health và smoke

```bash
curl --fail --silent https://queue.example.com/health/live
curl --fail --silent https://queue.example.com/health/ready
docker compose ps
docker compose logs --since 10m backend worker caddy
```

Log có thể chứa metadata vận hành; chỉ gửi vào hệ thống được phân quyền. Không paste `.env`, header Authorization hoặc cookie vào ticket hỗ trợ.

Smoke test:

- Trang public tải và liệt kê đúng branch public.
- Lấy một ticket test bằng key duy nhất; retry cùng key không tạo vé thứ hai.
- Staff test gọi/hoàn tất theo branch được gán.
- Display nhận event và reconnect snapshot.
- Admin report phản ánh transaction test; audit có actor/action.

## 7. Rollback

- Nếu app mới lỗi nhưng schema backward compatible: deploy lại image/commit cũ, không downgrade database vội.
- Nếu migration gây lỗi dữ liệu: dừng mutation, đánh giá restore/PITR. Restore là thao tác có mất dữ liệu từ thời điểm backup; cần incident lead phê duyệt.
- Không chạy `alembic downgrade` mù quáng. Nhiều migration dữ liệu không đảo ngược an toàn.
- Giữ artifact/image release trước và file `.env`/secret version tương thích.

## 8. Nâng cấp dependency/image

Pin version major/minor hợp lý, cập nhật theo PR nhỏ, đọc breaking changes và chạy test đầy đủ. Base image hiện được pin tag cụ thể nhưng tag không bất biến tuyệt đối; production maturity cao nên pin digest sau khi có quy trình cập nhật image/scan.

## 9. Dịch vụ ngoài

Để gửi Web Push, cấu hình `VITE_VAPID_PUBLIC_KEY` cho frontend và `QUEUELESS_WEB_PUSH_GATEWAY_URL` cùng `QUEUELESS_WEB_PUSH_GATEWAY_TOKEN` cho worker. Gateway giữ khóa VAPID riêng tương ứng và gửi tới subscription được người dùng cấp phép. Worker có mạng `notification_egress` để liên lạc với nhà cung cấp. Các cổng worker vẫn nằm trong mạng Docker.

Để bật email xác nhận số vé, đặt `QUEUELESS_EMAIL_CONFIRMATION_ENABLED=true`, `QUEUELESS_SMTP_URL` và `QUEUELESS_EMAIL_FROM`. Khi có cấu hình, trang lấy số cho phép nhập email tùy chọn. Địa chỉ được lưu trong payload thông báo của database. Hạn chế quyền truy cập dữ liệu này, đặt hạn mức gửi phía SMTP và thử với hộp thư kiểm thử trước khi bật cho khách.

