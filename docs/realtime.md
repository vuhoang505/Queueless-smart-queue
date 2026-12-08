# Giao thức realtime

## Kết nối

Mở `/ws/{channel}?since=<version>` với một trong hai giá trị channel.

- `public:branch:<uuid>` dùng ticket do `POST /api/v1/public/branches/{branch_id}/ws-ticket` cấp.
- `staff:branch:<uuid>` dùng access token nhân sự và yêu cầu quyền tại chi nhánh.

Trình duyệt phải có `Origin` trong `QUEUELESS_CORS_ORIGINS`. Trong 5 giây đầu tiên, gửi frame xác thực `{"type":"authenticate","ticket":"..."}`. Query string chỉ chứa cursor. `since=0` bắt đầu từ snapshot hiện tại.

## Snapshot và sự kiện

Server mở đầu bằng `{"type":"authenticated","snapshot":{...}}`. Snapshot có `branch_id`, `version`, `generated_at`, `waiting_count`, `now_serving` và `recent_calls`. Khi cursor nằm ngoài khoảng phát lại, server gửi `resync_required` kèm snapshot.

Ví dụ frame sự kiện.

```json
{
  "id": "27be731d-9e6e-4b03-8908-09a5534f5c3b",
  "type": "ticket.called",
  "version": 1842,
  "occurred_at": "2026-11-14T08:30:00Z",
  "payload": {
    "ticket_id": "69f510ca-f8ea-4a57-b243-f5c1363930ef",
    "display_number": "A042",
    "status": "calling",
    "counter_id": "0832b743-70e1-43e5-9fb4-87862d15ec39",
    "ticket_version": 2
  }
}
```

Phần hàng chờ phát các thay đổi như `ticket.issued`, `ticket.called`, `ticket.recalled`, `ticket.started`, `ticket.completed`, `ticket.skipped`, `ticket.requeued`, `ticket.cancelled`, `ticket.expired`, `ticket.transferred` và `counter.status_changed`. Payload công khai giới hạn ở thông tin vận hành và ID nội bộ. Mã truy cập vé, lý do nội bộ và thông tin khách hàng được giữ ngoài payload.

Frontend dùng sự kiện để tải lại dữ liệu HTTP phù hợp. Chẳng hạn, gọi hoặc hủy một vé có thể làm thay đổi vị trí của các vé khác cùng hàng chờ. Khi kết nối lại, client dùng phiên bản sự kiện gần nhất và bỏ qua frame trùng. Màn hình công cộng chỉ đọc số và quầy sau khi người dùng bật âm thanh.

## Khi gián đoạn

PostgreSQL giữ outbox và phiên bản luồng. Redis Pub/Sub đánh thức bộ đọc, còn sự kiện được đọc theo thứ tự phiên bản từ PostgreSQL. Nếu Redis gián đoạn, kết nối tiếp tục đọc outbox định kỳ. Client có polling HTTP dự phòng và kết nối lại với thời gian chờ tăng dần.

Server gửi `ping` khoảng 20 giây một lần, client trả `pong`. Giao thức ứng dụng chưa cưỡng chế thời hạn phản hồi pong. Giới hạn kết nối theo IP và kịch bản client đọc chậm cần được kiểm chứng khi triển khai.

## Kịch bản kiểm thử

Các kịch bản cần chạy trên môi trường kiểm thử gồm xác thực/kiểm tra Origin, truy cập chéo chi nhánh, kết nối lại sau khi mất mạng, luồng nhận sự kiện trong lúc Redis dừng, và ẩn dữ liệu riêng tư khi nhiều backend cùng hoạt động. Phiên làm việc hiện tại chỉ đối chiếu giao thức với mã nguồn.
