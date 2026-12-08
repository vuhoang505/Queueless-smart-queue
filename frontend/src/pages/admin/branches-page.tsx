import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { MapPin, Pencil, Plus } from "lucide-react";
import { adminApi } from "@/services/endpoints";
import type { Branch } from "@/types/api";
import { PageHeading } from "@/components/admin/page-heading";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { Input, Select } from "@/components/ui/input";
import { EmptyState, ErrorState, PageLoader } from "@/components/ui/feedback";
import { toast } from "@/stores/toast";
import { useAuthStore } from "@/stores/auth";

const emptyForm = { name: "", address: "", timezone: "Asia/Ho_Chi_Minh", phone: "" };
export function BranchesPage() {
  const client = useQueryClient();
  const currentOrganizationId = useAuthStore((state) => state.user?.organization_id);
  const canCreateBranch = useAuthStore((state) => state.user?.roles.some((role) => role === "organization_admin" || role === "super_admin") ?? false);
  const [editing, setEditing] = useState<Branch | null>();
  const [organizationId, setOrganizationId] = useState(currentOrganizationId ?? "");
  const [form, setForm] = useState(emptyForm);
  const branches = useQuery({ queryKey: ["admin-branches"], queryFn: adminApi.branches });
  const organizations = useQuery({ queryKey: ["organizations"], queryFn: adminApi.organizations, enabled: !currentOrganizationId });
  useEffect(() => { setForm(editing ? { name: editing.name, address: editing.address, timezone: editing.timezone, phone: editing.phone ?? "" } : emptyForm); setOrganizationId(editing?.organization_id ?? currentOrganizationId ?? organizations.data?.items[0]?.id ?? ""); }, [editing, currentOrganizationId, organizations.data]);
  const save = useMutation({ mutationFn: () => editing ? adminApi.updateBranch(editing.id, form) : adminApi.createBranch(organizationId, { ...form, active: true }), onSuccess: () => { setEditing(undefined); toast({ type: "success", title: "Đã lưu chi nhánh" }); void client.invalidateQueries({ queryKey: ["admin-branches"] }); } });
  if (branches.isLoading) return <PageLoader />;
  if (branches.isError) return <ErrorState error={branches.error} retry={() => void branches.refetch()} />;
  return <div><PageHeading eyebrow="CẤU HÌNH HỆ THỐNG" title="Chi nhánh" description="Quản lý địa điểm, trạng thái và múi giờ hoạt động." actions={canCreateBranch ? <Button onClick={() => setEditing(null)}><Plus className="size-4" />Thêm chi nhánh</Button> : undefined} /><Card className="mt-7"><CardContent className="pt-5">{!branches.data?.items.length ? <EmptyState title="Chưa có chi nhánh" /> : <div className="divide-y">{branches.data.items.map((branch) => <div key={branch.id} className="flex flex-wrap items-center gap-4 py-4"><span className="grid size-11 place-items-center rounded-xl bg-primary/10 text-primary"><MapPin className="size-5" /></span><div className="min-w-52 flex-1"><p className="font-bold">{branch.name}</p><p className="mt-1 text-sm text-muted-foreground">{branch.address}</p></div><Badge className={branch.active ? "bg-emerald-500/10 text-emerald-600" : "bg-zinc-500/10"}>{branch.active ? "Hoạt động" : "Đã tắt"}</Badge><Button variant="ghost" size="icon" onClick={() => setEditing(branch)} aria-label={`Sửa ${branch.name}`}><Pencil className="size-4" /></Button></div>)}</div>}</CardContent></Card><Dialog open={editing !== undefined} onOpenChange={(open) => !open && setEditing(undefined)}><DialogContent><DialogTitle>{editing ? "Sửa chi nhánh" : "Thêm chi nhánh"}</DialogTitle><DialogDescription>Thông tin này được hiển thị trên cổng khách hàng.</DialogDescription><form className="mt-5 space-y-4" onSubmit={(event) => { event.preventDefault(); save.mutate(); }}>{!currentOrganizationId && <label className="block text-sm font-semibold">Tổ chức<Select className="mt-2" required disabled={!!editing} value={organizationId} onChange={(e) => setOrganizationId(e.target.value)}><option value="">Chọn tổ chức</option>{organizations.data?.items.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</Select></label>}<label className="block text-sm font-semibold">Tên chi nhánh<Input className="mt-2" required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></label><label className="block text-sm font-semibold">Địa chỉ<Input className="mt-2" required value={form.address} onChange={(e) => setForm({ ...form, address: e.target.value })} /></label><label className="block text-sm font-semibold">Số điện thoại<Input className="mt-2" value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} /></label><label className="block text-sm font-semibold">Múi giờ<Input className="mt-2" required value={form.timezone} onChange={(e) => setForm({ ...form, timezone: e.target.value })} /></label>{save.isError && <p className="text-sm text-red-600">{save.error.message}</p>}<Button type="submit" className="w-full" disabled={!editing && !organizationId} loading={save.isPending}>Lưu chi nhánh</Button></form></DialogContent></Dialog></div>;
}
