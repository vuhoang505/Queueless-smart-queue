import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { staffApi } from "@/services/endpoints";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EmptyState, ErrorState, PageLoader } from "@/components/ui/feedback";
import { formatDateTime } from "@/lib/utils";

export function StaffHistoryPage() {
  const [page, setPage] = useState(1);
  const history = useQuery({ queryKey: ["staff-history", page], queryFn: () => staffApi.history(page) });
  if (history.isLoading) return <PageLoader />;
  if (history.isError) return <ErrorState error={history.error} retry={() => void history.refetch()} />;
  return <div><h1 className="text-3xl font-extrabold">Lịch sử xử lý</h1><p className="mt-2 text-muted-foreground">Các lượt bạn đã thao tác trong phạm vi được phân quyền.</p><Card className="mt-7"><CardHeader><CardTitle>{history.data?.total ?? 0} lượt</CardTitle></CardHeader><CardContent>{!history.data?.items.length ? <EmptyState /> : <div className="overflow-x-auto"><table className="w-full min-w-[600px] text-left text-sm"><thead className="text-muted-foreground"><tr><th className="pb-3">Số</th><th className="pb-3">Dịch vụ</th><th className="pb-3">Trạng thái</th><th className="pb-3">Thời gian</th></tr></thead><tbody className="divide-y">{history.data.items.map((item) => <tr key={item.id}><td className="py-3 font-extrabold">{item.display_number}</td><td>{item.service_name}</td><td><Badge>{item.status}</Badge></td><td>{formatDateTime(item.completed_at || item.called_at || item.issued_at)}</td></tr>)}</tbody></table></div>}</CardContent></Card><div className="mt-4 flex justify-end gap-2"><Button variant="outline" disabled={page === 1} onClick={() => setPage((value) => value - 1)}>Trang trước</Button><Button variant="outline" disabled={(history.data?.items.length ?? 0) < 25} onClick={() => setPage((value) => value + 1)}>Trang sau</Button></div></div>;
}
