import { useMemo, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useNavigate, useParams } from "react-router-dom";
import { ArrowLeft, Clock3, MapPin, Ticket, Timer, Users } from "lucide-react";
import { publicApi } from "@/services/endpoints";
import { newIdempotencyKey } from "@/lib/utils";
import { useTicketStore } from "@/stores/tickets";
import { toast } from "@/stores/toast";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { EmptyState, ErrorState, PageLoader } from "@/components/ui/feedback";
import { PageTransition } from "@/components/page-transition";
import type { Service } from "@/types/api";

export function BranchPage() {
  const { branchId = "" } = useParams();
  const navigate = useNavigate();
  const saveTicket = useTicketStore((state) => state.save);
  const [selected, setSelected] = useState<Service>();
  const [search, setSearch] = useState("");
  const [email, setEmail] = useState("");
  const key = useMemo(() => newIdempotencyKey(), [selected?.id]);
  const branch = useQuery({ queryKey: ["public-branch", branchId], queryFn: () => publicApi.branch(branchId), enabled: !!branchId });
  const services = useQuery({ queryKey: ["public-services", branchId], queryFn: () => publicApi.services(branchId), enabled: !!branchId });
  const issue = useMutation({ mutationFn: () => publicApi.issueTicket(branchId, selected!.id, key, branch.data?.email_confirmation_available ? email.trim() || undefined : undefined), onSuccess: (ticket) => {
    saveTicket({ ticketId: ticket.id, accessToken: ticket.access_token, displayNumber: ticket.display_number, branchName: branch.data?.name ?? "Chi nhánh", savedAt: new Date().toISOString() });
    toast({ type: "success", title: `Đã cấp số ${ticket.display_number}`, description: "Vé đã được lưu trên thiết bị này." });
    navigate(`/ve/${ticket.id}`, { replace: true });
  }});
  if (branch.isLoading || services.isLoading) return <PageLoader />;
  if (branch.isError || services.isError) return <ErrorState error={branch.error ?? services.error} retry={() => { void branch.refetch(); void services.refetch(); }} />;
  const term = search.trim().toLocaleLowerCase("vi");
  const matchingServices = (services.data ?? []).filter((service) =>
    service.active && `${service.name} ${service.prefix}`.toLocaleLowerCase("vi").includes(term),
  );
  return <PageTransition><Button variant="ghost" onClick={() => navigate(-1)}><ArrowLeft className="size-4" />Quay lại</Button><section className="mt-5 rounded-3xl border bg-card/75 p-6 shadow-sm sm:p-8"><div className="flex flex-wrap items-start justify-between gap-4"><div><Badge className={branch.data?.is_open ? "bg-emerald-500/10 text-emerald-600" : "bg-red-500/10 text-red-600"}>{branch.data?.is_open ? "Đang nhận khách" : "Tạm đóng"}</Badge><h1 className="mt-3 text-3xl font-extrabold">{branch.data?.name}</h1><p className="mt-3 flex gap-2 text-muted-foreground"><MapPin className="mt-0.5 size-5 shrink-0" />{branch.data?.address}</p><p className="mt-2 flex gap-2 text-sm text-muted-foreground"><Clock3 className="size-4" />Hôm nay: {branch.data?.today_hours || "Chưa cập nhật"}</p></div><div className="grid size-16 place-items-center rounded-2xl bg-gradient-to-br from-indigo-500 to-cyan-400 text-white"><Ticket className="size-8" /></div></div></section>
    <section className="py-9"><h2 className="text-2xl font-bold">Bạn cần dịch vụ nào?</h2><Input className="mt-4 max-w-md" type="search" aria-label="Tìm dịch vụ" placeholder="Tìm theo tên hoặc tiền tố" value={search} onChange={(event) => setSearch(event.target.value)} />{!services.data?.length ? <div className="mt-5"><EmptyState title="Chưa có dịch vụ khả dụng" description="Vui lòng quay lại sau hoặc liên hệ chi nhánh." /></div> : !matchingServices.length ? <div className="mt-5"><EmptyState title="Không tìm thấy dịch vụ phù hợp" /></div> : <div className="mt-5 grid gap-4 md:grid-cols-2">{matchingServices.map((service) => <button key={service.id} disabled={!branch.data?.is_open} onClick={() => setSelected(service)} className="group rounded-2xl border bg-card p-5 text-left transition hover:-translate-y-0.5 hover:border-primary/50 hover:shadow-lg disabled:cursor-not-allowed disabled:opacity-50"><div className="flex items-start justify-between gap-3"><div><span className="inline-flex rounded-lg bg-primary/10 px-2 py-1 text-xs font-extrabold text-primary">{service.prefix}</span><h3 className="mt-2 text-lg font-bold">{service.name}</h3></div><span className="grid size-10 place-items-center rounded-xl bg-muted group-hover:bg-primary group-hover:text-primary-foreground"><Ticket className="size-5" /></span></div>{service.description && <p className="mt-2 text-sm text-muted-foreground">{service.description}</p>}<div className="mt-4 flex flex-wrap gap-4 border-t pt-4 text-sm"><span className="flex items-center gap-1.5"><Users className="size-4 text-primary" />{service.waiting_count ?? 0} người đang chờ</span><span className="flex items-center gap-1.5"><Timer className="size-4 text-primary" />~{Math.max(service.estimated_service_minutes * (service.waiting_count ?? 0), 0)} phút</span></div></button>)}</div>}</section>
    <Dialog open={!!selected} onOpenChange={(open) => !open && !issue.isPending && setSelected(undefined)}><DialogContent><DialogTitle>Xác nhận lấy số</DialogTitle><DialogDescription>Bạn đang chọn dịch vụ <strong className="text-foreground">{selected?.name}</strong> tại {branch.data?.name}.</DialogDescription><form id="issue-ticket" onSubmit={(event) => { event.preventDefault(); if (!issue.isPending) issue.mutate(); }}>{branch.data?.email_confirmation_available && <label className="mt-4 block text-sm font-semibold">Email nhận xác nhận (không bắt buộc)<Input className="mt-2" type="email" autoComplete="email" maxLength={254} value={email} onChange={(event) => setEmail(event.target.value)} disabled={issue.isPending} /><span className="mt-1 block text-sm font-normal text-muted-foreground">Chỉ dùng địa chỉ của bạn để nhận một email xác nhận số vé.</span></label>}</form><div className="my-5 rounded-2xl bg-muted/70 p-4"><div className="flex justify-between text-sm"><span>Đang chờ</span><strong>{selected?.waiting_count ?? 0} người</strong></div><div className="mt-2 flex justify-between text-sm"><span>Thời gian ước tính</span><strong>~{(selected?.waiting_count ?? 0) * (selected?.estimated_service_minutes ?? 0)} phút</strong></div></div>{issue.isError && <p role="alert" className="mb-4 rounded-xl bg-red-500/10 p-3 text-sm text-red-600">{issue.error.message}</p>}<div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end"><Button variant="outline" disabled={issue.isPending} onClick={() => setSelected(undefined)}>Chọn lại</Button><Button type="submit" form="issue-ticket" loading={issue.isPending}>Xác nhận lấy số</Button></div></DialogContent></Dialog></PageTransition>;
}
