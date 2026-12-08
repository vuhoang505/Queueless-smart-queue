import { useCallback, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, ErrorState, PageLoader } from "@/components/ui/feedback";
import { Select } from "@/components/ui/input";
import { PageHeading } from "@/components/admin/page-heading";
import { useRealtime } from "@/hooks/use-realtime";
import { formatDateTime } from "@/lib/utils";
import { adminApi, publicApi } from "@/services/endpoints";
import { useAuthStore } from "@/stores/auth";
import type { TicketStatus } from "@/types/api";

const labels: Record<TicketStatus, string> = {
  waiting: "Đang chờ",
  calling: "Đang gọi",
  serving: "Đang phục vụ",
  completed: "Hoàn thành",
  skipped: "Đã bỏ qua",
  cancelled: "Đã hủy",
  expired: "Hết hạn",
  transferred: "Đã chuyển",
};

export function QueuePage() {
  const client = useQueryClient();
  const accessToken = useAuthStore((state) => state.accessToken);
  const [selectedBranch, selectBranch] = useState("");
  const [page, setPage] = useState(1);
  const [status, setStatus] = useState<TicketStatus | "">("");
  const branches = useQuery({ queryKey: ["admin-branches"], queryFn: adminApi.branches });
  const branch = branches.data?.items.find((item) => item.id === selectedBranch) ?? branches.data?.items[0];
  const branchId = branch?.id ?? "";
  const live = Boolean(branch?.active);
  const history = useQuery({
    queryKey: ["admin-ticket-history", branchId, page, status],
    queryFn: () => adminApi.tickets(branchId, page, status),
    enabled: !!branchId,
    refetchInterval: live ? 30_000 : false,
  });
  const queue = useQuery({
    queryKey: ["admin-queue-snapshot", branchId],
    queryFn: () => publicApi.queueSnapshot(branchId),
    enabled: live,
    refetchInterval: 30_000,
  });
  const getTicket = useCallback(async () => {
    if (!accessToken) throw new Error("Phiên đăng nhập chưa sẵn sàng");
    return accessToken;
  }, [accessToken]);
  const connection = useRealtime({
    channel: `staff:branch:${branchId}`,
    getTicket,
    sinceVersion: queue.data?.version,
    enabled: live && !!accessToken,
    onEvent: () => {
      void client.invalidateQueries({ queryKey: ["admin-queue-snapshot", branchId] });
      void client.invalidateQueries({ queryKey: ["admin-ticket-history", branchId] });
    },
  });

  if (branches.isLoading) return <PageLoader />;
  if (branches.isError) return <ErrorState error={branches.error} retry={() => void branches.refetch()} />;
  if (!branch) return <EmptyState title="Chưa có chi nhánh được phân quyền" />;

  function time(value?: string | null) {
    return formatDateTime(value, branch?.timezone);
  }

  return (
    <div>
      <PageHeading eyebrow="VẬN HÀNH" title="Hàng chờ và lịch sử vé" description={branch.name} actions={
        <Select aria-label="Chi nhánh" className="w-52" value={branchId} onChange={(event) => {
          selectBranch(event.target.value);
          setPage(1);
        }}>
          {branches.data?.items.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
        </Select>
      } />

      {live && <Card className="mt-6">
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <CardTitle>Tình hình hiện tại</CardTitle>
            <Badge>{connection === "connected" ? "Đang cập nhật trực tiếp" : "Đồng bộ định kỳ"}</Badge>
          </div>
        </CardHeader>
        <CardContent>
          {queue.isLoading ? <PageLoader /> : queue.isError ? <ErrorState error={queue.error} retry={() => void queue.refetch()} /> : <>
            <p className="mb-4 text-sm font-semibold">{queue.data?.waiting_count ?? 0} vé đang chờ</p>
            {queue.data?.now_serving.length ? (
              <ul className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
                {queue.data.now_serving.map((ticket) => (
                  <li key={ticket.id} className="rounded-xl border p-3">
                    <p className="text-xl font-bold">{ticket.display_number}</p>
                    <p className="text-sm text-muted-foreground">{ticket.counter_name ?? "Chưa gán quầy"} · {labels[ticket.status]}</p>
                  </li>
                ))}
              </ul>
            ) : <p className="text-sm text-muted-foreground">Chưa có vé đang được gọi hoặc phục vụ.</p>}
          </>}
        </CardContent>
      </Card>}

      <Card className="mt-6">
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <CardTitle>Lịch sử vé</CardTitle>
            <Select aria-label="Lọc theo trạng thái vé" className="w-44" value={status} onChange={(event) => {
              setStatus(event.target.value as TicketStatus | "");
              setPage(1);
            }}>
              <option value="">Mọi trạng thái</option>
              {Object.entries(labels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            </Select>
          </div>
        </CardHeader>
        <CardContent>
          {history.isLoading ? <PageLoader /> : history.isError ? <ErrorState error={history.error} retry={() => void history.refetch()} /> : !history.data?.items.length ? (
            <EmptyState title="Không có vé phù hợp" />
          ) : (
            <>
              <div className="overflow-x-auto">
                <table className="w-full min-w-[680px] text-left text-sm">
                  <thead><tr>{["Số vé", "Dịch vụ", "Quầy", "Trạng thái", "Đã cấp", "Hoàn thành"].map((heading) => <th className="p-2" scope="col" key={heading}>{heading}</th>)}</tr></thead>
                  <tbody className="divide-y">
                    {history.data.items.map((ticket) => (
                      <tr key={ticket.id}>
                        <td className="p-2 font-bold">{ticket.display_number}</td>
                        <td className="p-2">{ticket.service_name}</td>
                        <td className="p-2">{ticket.counter_name ?? "—"}</td>
                        <td className="p-2"><Badge>{labels[ticket.status]}</Badge></td>
                        <td className="p-2">{time(ticket.issued_at)}</td>
                        <td className="p-2">{time(ticket.completed_at)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
                <span className="text-sm text-muted-foreground">{history.data.total} vé · Trang {page}</span>
                <div className="flex gap-2">
                  <Button variant="outline" disabled={page === 1} onClick={() => setPage(page - 1)}>Trang trước</Button>
                  <Button variant="outline" disabled={page * history.data.page_size >= history.data.total} onClick={() => setPage(page + 1)}>Trang sau</Button>
                </div>
              </div>
            </>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
