import { Link } from "react-router-dom";
import { ArrowRight, Building2, Plus, TicketCheck } from "lucide-react";
import { useTicketStore } from "@/stores/tickets";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/feedback";
import { formatDateTime } from "@/lib/utils";

export function MyTicketsPage() {
  const tickets = useTicketStore((state) => state.tickets);
  return <div><div className="flex flex-wrap items-end justify-between gap-4"><div><p className="text-sm font-semibold text-primary">ĐÃ LƯU TRÊN THIẾT BỊ</p><h1 className="mt-1 text-3xl font-extrabold">Vé của tôi</h1><p className="mt-2 text-muted-foreground">Mã truy cập chỉ được lưu trong trình duyệt hiện tại; cần Internet để đồng bộ trạng thái mới nhất.</p></div><Button asChild><Link to="/"><Plus className="size-4" />Lấy số mới</Link></Button></div>{!tickets.length ? <div className="mt-8"><EmptyState title="Chưa có vé nào" description="Sau khi lấy số, mã vé sẽ được lưu trên thiết bị này để bạn mở lại nhanh chóng." action={<Button asChild><Link to="/">Tìm chi nhánh</Link></Button>} /></div> : <div className="mt-7 grid gap-4 md:grid-cols-2">{tickets.map((ticket) => <Card key={ticket.ticketId} className="p-5"><div className="flex items-start justify-between"><div className="grid size-11 place-items-center rounded-xl bg-primary/10 text-primary"><TicketCheck /></div><span className="text-3xl font-extrabold tracking-tight">{ticket.displayNumber}</span></div><p className="mt-4 flex items-center gap-2 font-semibold"><Building2 className="size-4 text-muted-foreground" />{ticket.branchName}</p><p className="mt-1 text-xs text-muted-foreground">Đã lưu {formatDateTime(ticket.savedAt)}</p><Button asChild variant="outline" className="mt-5 w-full"><Link to={`/ve/${ticket.ticketId}`}>Theo dõi vé<ArrowRight className="size-4" /></Link></Button></Card>)}</div>}</div>;
}
