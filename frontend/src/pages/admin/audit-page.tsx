import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Activity, ShieldCheck } from "lucide-react";
import { adminApi } from "@/services/endpoints";
import { PageHeading } from "@/components/admin/page-heading";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EmptyState, ErrorState, PageLoader } from "@/components/ui/feedback";
import { formatDateTime } from "@/lib/utils";

export function AuditPage() {
  const [page, setPage] = useState(1);
  const logs = useQuery({ queryKey: ["audit-logs", page], queryFn: () => adminApi.auditLogs(page) });
  if (logs.isLoading) return <PageLoader />;
  if (logs.isError) return <ErrorState error={logs.error} />;
  return <div><PageHeading eyebrow="BẢO MẬT & TRUY VẾT" title="Nhật ký hệ thống" description="Các thao tác quan trọng được ghi bất biến phía máy chủ; dữ liệu nhạy cảm không hiển thị tại đây." /><Card className="mt-7"><CardContent className="pt-5">{!logs.data?.items.length ? <EmptyState title="Chưa có sự kiện" /> : <div className="divide-y">{logs.data.items.map((log) => <div key={log.id} className="flex items-start gap-3 py-4"><span className="grid size-10 shrink-0 place-items-center rounded-xl bg-primary/10 text-primary"><Activity className="size-5" /></span><div className="min-w-0 flex-1"><div className="flex flex-wrap items-center gap-2"><p className="font-semibold">{log.action}</p><Badge>{log.resource_type}</Badge></div><p className="mt-1 text-sm text-muted-foreground">{log.actor_name || (log.actor_user_id ? `Người dùng ${log.actor_user_id.slice(0, 8)}` : "Hệ thống")} · {formatDateTime(log.created_at)}</p></div><ShieldCheck className="size-4 text-emerald-500" /></div>)}</div>}</CardContent></Card><div className="mt-4 flex justify-end gap-2"><Button variant="outline" disabled={page === 1} onClick={() => setPage((v) => v - 1)}>Trang trước</Button><Button variant="outline" disabled={(logs.data?.items.length ?? 0) < 50} onClick={() => setPage((v) => v + 1)}>Trang sau</Button></div></div>;
}
