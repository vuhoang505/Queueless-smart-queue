# QueueLess

QueueLess là nền tảng quản lý hàng chờ đa tổ chức: khách hàng lấy số trực tuyến, nhân viên vận hành quầy, quản trị viên theo dõi dữ liệu thật và màn hình công cộng cập nhật theo thời gian thực.

Repository được tổ chức dưới dạng modular monolith, gồm React/TypeScript ở frontend, FastAPI/SQLAlchemy ở backend, PostgreSQL là nguồn dữ liệu chuẩn, Redis hỗ trợ cache/pub-sub và Celery xử lý tác vụ nền.

> Lưu ý về trạng thái xác minh: mã nguồn và cấu hình được tạo mà không cài dependency, không tạo `.venv`, không khởi động dịch vụ và không chạy test theo yêu cầu của chủ dự án. Vì vậy không nên xem đây là một bản phát hành production đã được chứng nhận. Hãy thực hiện checklist trong [hướng dẫn kiểm thử](docs/testing.md) trước khi triển khai.

## Cấu trúc

```text
QueueLess/
├── backend/              FastAPI, domain services, migrations và pytest
├── frontend/             React, Vite, UI và Playwright/component tests
├── infra/                Dockerfiles, Caddy và cấu hình reverse proxy
├── docs/                 Kiến trúc, API, bảo mật và runbook
├── scripts/              Script hỗ trợ do người vận hành chủ động chạy
├── docker-compose.yml    Stack production-like
├── docker-compose.dev.yml Override phát triển cục bộ
└── .env.example          Danh sách biến môi trường, không chứa secret thật
```

## Luồng nghiệp vụ chính

- Khách không cần tài khoản có thể xem chi nhánh/dịch vụ công khai, lấy số với `Idempotency-Key`, theo dõi vé bằng access token riêng và hủy khi trạng thái cho phép.
- Nhân viên đăng nhập, mở ca tại quầy được phân quyền, gọi vé tiếp theo, gọi lại, bắt đầu/hoàn tất, bỏ qua hoặc chuyển vé.
- Quản trị viên quản lý tổ chức, chi nhánh, dịch vụ, quầy, nhân viên, lịch hoạt động, chính sách ưu tiên, báo cáo và audit log.
- Màn hình công cộng chỉ nhận dữ liệu không riêng tư, có snapshot, event version, tự kết nối lại và chỉ phát âm thanh sau thao tác đồng ý của người dùng.
- PostgreSQL chốt mọi thay đổi nghiệp vụ trong transaction; Redis không phải nguồn dữ liệu chuẩn.

## Yêu cầu môi trường

Chọn một trong hai cách:

1. Docker Desktop + Docker Compose (khuyên dùng trên Windows).
2. Python 3.12, Node.js 22, PostgreSQL 16 và Redis 7 nếu chạy trực tiếp.

Không cài package Python vào global environment. Script [setup.ps1](scripts/setup.ps1) chỉ tạo `.venv` khi chính bạn chủ động gọi.

## Bắt đầu khi bạn sẵn sàng chạy

Mở Docker Desktop. Từ thư mục dự án, chạy một lệnh PowerShell.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\dev.ps1 -Build
```

Script tạo `.env` với mật khẩu và khóa ngẫu nhiên nếu file chưa tồn tại. Nếu `.env` đã có, script dùng cấu hình hiện tại. Compose tự chạy migration trước khi khởi động backend. Khi các dịch vụ đã sẵn sàng, mở [http://localhost:5173](http://localhost:5173). Dùng `Ctrl+C` để dừng.

Khi cần chạy migration thủ công với cấu hình development, dùng `./scripts/migrate.ps1 -Development`. Tùy chọn `-CheckOnly` gọi `alembic check` để đối chiếu schema đã migrate với model.

Seed là bước tùy chọn để tạo dữ liệu demo. Đặt `QUEUELESS_SEED_ADMIN_PASSWORD` trước khi chủ động chạy lệnh sau.

```powershell
docker compose -f docker-compose.yml -f docker-compose.dev.yml exec backend python scripts/seed.py
```

Dữ liệu seed tạo tài khoản demo `admin@example.com` với mật khẩu đã cấu hình. Database đã seed trước đó giữ nguyên tài khoản hiện có.

Quy trình tạo tài khoản Super Admin đầu tiên nằm trong [hướng dẫn triển khai](docs/deployment.md#tạo-super-admin-đầu-tiên).

Địa chỉ mặc định của override phát triển:

- Frontend: `http://localhost:5173`
- API/OpenAPI: `http://localhost:8000/docs`
- Caddy gateway: `http://localhost:8080`

Đọc [hướng dẫn triển khai](docs/deployment.md) trước khi dùng Linux VPS hoặc bật HTTPS công khai.

## Bảo mật trước production

- Thay tất cả `CHANGE_ME`; dùng secret ngẫu nhiên độc lập và không đưa `.env` vào Git.
- Đặt `QUEUELESS_ENVIRONMENT=production`, `QUEUELESS_COOKIE_SECURE=true`, domain thật, CORS allowlist và trusted hosts cụ thể.
- Không publish trực tiếp cổng PostgreSQL/Redis/backend; chỉ Caddy được phép nhận lưu lượng Internet.
- Tắt seed; tạo tài khoản đầu tiên bằng quy trình quản trị có kiểm soát.
- Cấu hình backup ra storage khác máy và thử restore định kỳ.
- Chạy toàn bộ test, kiểm tra migration trên bản sao dữ liệu và rà soát dependency/CVE.
- Web Push cần gateway và cặp khóa VAPID tương ứng. Khách có thể chọn nhận email xác nhận khi đơn vị vận hành bật SMTP.

Chi tiết: [security baseline](docs/security.md) và [runbook vận hành](docs/operations-runbook.md).

## Tài liệu

- [Kiến trúc và ranh giới module](docs/architecture.md)
- [Mô hình dữ liệu](docs/data-model.md)
- [Hợp đồng API](docs/api.md)
- [Giao thức realtime](docs/realtime.md)
- [Kiểm thử](docs/testing.md)
- [Triển khai Windows/Linux](docs/deployment.md)
- [Backup và restore](docs/backup-restore.md)
- [Runbook vận hành/sự cố](docs/operations-runbook.md)
- [Bảo mật](docs/security.md)
- [Ma trận yêu cầu và trạng thái](docs/implementation-status.md)

## Nguyên tắc vận hành dữ liệu

- Thời gian lưu UTC. Giờ mở cửa và ngày nghiệp vụ được tính theo múi giờ chi nhánh.
- Số vé hiển thị (ví dụ `A001`) không phải định danh toàn cục.
- Bộ đếm tách theo chi nhánh, dịch vụ và ngày nghiệp vụ; cấp số dùng row lock.
- Mỗi thay đổi trạng thái tạo event/audit trong cùng transaction trước khi phát realtime.
- Ticket access token được trả khi tạo vé hoặc gửi lại cùng yêu cầu cấp vé bằng đúng `Idempotency-Key`. Server lưu hash và nonce.
- Redis/Pub-Sub có thể mất event. Client luôn có thể nạp snapshot và tiếp tục từ event version.

## License và trách nhiệm triển khai

Chưa có giấy phép phân phối mặc định. Chủ dự án cần bổ sung LICENSE phù hợp trước khi công bố mã nguồn. Việc đáp ứng quy định lưu trữ dữ liệu cá nhân, email/web push và chính sách địa phương thuộc về đơn vị vận hành.

