import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { MailPlus, Pencil, ShieldCheck, UserRound } from "lucide-react";
import { adminApi } from "@/services/endpoints";
import { PageHeading } from "@/components/admin/page-heading";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { Input, Select } from "@/components/ui/input";
import { EmptyState, ErrorState, PageLoader } from "@/components/ui/feedback";
import { toast } from "@/stores/toast";
import { useAuthStore } from "@/stores/auth";
import type { Role, StaffUser } from "@/types/api";

const roleLabels = {
  staff: "Nhân viên",
  branch_manager: "Quản lý chi nhánh",
  organization_admin: "Quản trị tổ chức",
  super_admin: "Quản trị hệ thống",
} satisfies Record<Role, string>;

export function UsersPage() {
  const client = useQueryClient();
  const currentOrganizationId = useAuthStore((state) => state.user?.organization_id);
  const currentUserId = useAuthStore((state) => state.user?.id);
  const [editing, setEditing] = useState<StaffUser>();
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState({ email: "", full_name: "", password: "", role: "staff", branch_id: "", organization_id: currentOrganizationId ?? "" });
  const users = useQuery({ queryKey: ["admin-users"], queryFn: adminApi.users });
  const branches = useQuery({ queryKey: ["admin-branches"], queryFn: adminApi.branches });
  const organizations = useQuery({ queryKey: ["organizations"], queryFn: adminApi.organizations, enabled: !currentOrganizationId });
  const selectedOrganizationId = currentOrganizationId ?? form.organization_id;
  const visibleBranches = branches.data?.items.filter((branch) => !selectedOrganizationId || !branch.organization_id || branch.organization_id === selectedOrganizationId);
  const invite = useMutation({ mutationFn: () => adminApi.inviteUser(selectedOrganizationId, { email: form.email, full_name: form.full_name, password: form.password, role: form.role, branch_id: form.branch_id || undefined }), onSuccess: () => { setOpen(false); setForm({ email: "", full_name: "", password: "", role: "staff", branch_id: "", organization_id: currentOrganizationId ?? "" }); toast({ type: "success", title: "Đã tạo tài khoản", description: "Hãy chuyển mật khẩu tạm thời cho nhân viên qua kênh an toàn." }); void client.invalidateQueries({ queryKey: ["admin-users"] }); } });
  const update = useMutation({
    mutationFn: (user: StaffUser) => adminApi.updateUser(user.id, {
      full_name: user.full_name,
      active: user.active,
      roles: user.roles,
      branch_ids: user.branch_ids,
    }),
    onSuccess: () => {
      setEditing(undefined);
      toast({ type: "success", title: "Đã cập nhật tài khoản" });
      void client.invalidateQueries({ queryKey: ["admin-users"] });
    },
  });
  if (users.isLoading) return <PageLoader />;
  if (users.isError) return <ErrorState error={users.error} />;
  return <div><PageHeading eyebrow="NHÂN SỰ & PHÂN QUYỀN" title="Nhân viên" description="Vai trò chỉ cấp quyền; quyền truy cập dữ liệu còn được giới hạn theo tổ chức và chi nhánh." actions={<Button onClick={() => setOpen(true)}><MailPlus className="size-4" />Thêm nhân viên</Button>} /><Card className="mt-7"><CardContent className="pt-5">{!users.data?.items.length ? <EmptyState title="Chưa có nhân viên" /> : <div className="divide-y">{users.data.items.map((user) => <div key={user.id} className="flex flex-wrap items-center gap-4 py-4"><span className="grid size-11 place-items-center rounded-full bg-muted"><UserRound className="size-5" /></span><div className="min-w-56 flex-1"><p className="font-bold">{user.full_name}</p><p className="text-sm text-muted-foreground">{user.email}</p></div><div className="flex flex-wrap gap-1">{user.roles.map((role) => <Badge key={role}><ShieldCheck className="mr-1 size-3" />{roleLabels[role]}</Badge>)}</div><Badge className={user.active ? "bg-emerald-500/10 text-emerald-600" : "bg-red-500/10 text-red-600"}>{user.active ? "Đang hoạt động" : "Đã khóa"}</Badge>{user.organization_id && user.id !== currentUserId && !user.roles.includes("super_admin") && <Button variant="ghost" size="icon" aria-label={`Sửa ${user.full_name}`} onClick={() => { update.reset(); setEditing(user); }}><Pencil className="size-4" /></Button>}</div>)}</div>}</CardContent></Card><Dialog open={open} onOpenChange={setOpen}><DialogContent><DialogTitle>Thêm nhân viên</DialogTitle><DialogDescription>Tạo mật khẩu tạm thời tối thiểu 12 ký tự và chuyển riêng cho nhân viên qua kênh an toàn.</DialogDescription><form className="mt-5 space-y-4" onSubmit={(e) => { e.preventDefault(); invite.mutate(); }}>{!currentOrganizationId && <label className="block text-sm font-semibold">Tổ chức<Select className="mt-2" required value={form.organization_id} onChange={(e) => setForm({ ...form, organization_id: e.target.value, branch_id: "" })}><option value="">Chọn tổ chức</option>{organizations.data?.items.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</Select></label>}<label className="block text-sm font-semibold">Họ và tên<Input className="mt-2" required value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} /></label><label className="block text-sm font-semibold">Email<Input className="mt-2" type="email" required value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} /></label><label className="block text-sm font-semibold">Mật khẩu tạm thời<Input className="mt-2" type="password" autoComplete="new-password" minLength={12} maxLength={256} required value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} /></label><label className="block text-sm font-semibold">Vai trò<Select className="mt-2" value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value, branch_id: e.target.value === "organization_admin" ? "" : form.branch_id })}><option value="staff">Nhân viên</option><option value="branch_manager">Quản lý chi nhánh</option><option value="organization_admin">Quản trị tổ chức</option></Select></label><label className="block text-sm font-semibold">Chi nhánh<Select className="mt-2" required={form.role !== "organization_admin"} value={form.branch_id} onChange={(e) => setForm({ ...form, branch_id: e.target.value })}><option value="">{form.role === "organization_admin" ? "Toàn tổ chức" : "Chọn chi nhánh"}</option>{visibleBranches?.map((branch) => <option key={branch.id} value={branch.id}>{branch.name}</option>)}</Select></label>{invite.isError && <p className="text-sm text-red-600">{invite.error.message}</p>}<Button type="submit" className="w-full" disabled={!selectedOrganizationId} loading={invite.isPending}>Tạo tài khoản</Button></form></DialogContent></Dialog>
    <Dialog open={!!editing} onOpenChange={(open) => !open && !update.isPending && setEditing(undefined)}>
      <DialogContent>
        <DialogTitle>Sửa tài khoản</DialogTitle>
        <DialogDescription>{editing?.email}</DialogDescription>
        {editing && <form className="mt-4 space-y-4" onSubmit={(event) => { event.preventDefault(); update.mutate(editing); }}>
          <label className="block text-sm font-semibold">Họ và tên<Input className="mt-2" required minLength={2} maxLength={160} value={editing.full_name} onChange={(event) => setEditing({ ...editing, full_name: event.target.value })} /></label>
          <label className="flex items-center gap-2"><input type="checkbox" checked={editing.active} onChange={(event) => setEditing({ ...editing, active: event.target.checked })} />Cho phép đăng nhập</label>
          <fieldset className="grid gap-2 rounded-xl border p-3">
            <legend className="text-sm font-semibold">Vai trò</legend>
            {(["staff", "branch_manager", "organization_admin"] as const).map((role) => (
              <label key={role} className="flex items-center gap-2 text-sm">
                <input type="checkbox" checked={editing.roles.includes(role)} onChange={(event) => setEditing({ ...editing, roles: event.target.checked ? [...editing.roles, role] : editing.roles.filter((item) => item !== role) })} />
                {roleLabels[role]}
              </label>
            ))}
          </fieldset>
          {editing.roles.some((role) => role === "staff" || role === "branch_manager") && <fieldset className="grid max-h-40 gap-2 overflow-y-auto rounded-xl border p-3">
            <legend className="text-sm font-semibold">Chi nhánh được phân quyền</legend>
            {branches.data?.items.filter((branch) => branch.organization_id === editing.organization_id).map((branch) => (
              <label key={branch.id} className="flex items-center gap-2 text-sm">
                <input type="checkbox" checked={editing.branch_ids.includes(branch.id)} onChange={(event) => setEditing({ ...editing, branch_ids: event.target.checked ? [...editing.branch_ids, branch.id] : editing.branch_ids.filter((id) => id !== branch.id) })} />
                {branch.name}
              </label>
            ))}
          </fieldset>}
          {update.isError && <p role="alert" className="text-sm text-red-600">{update.error.message}</p>}
          <Button type="submit" className="w-full" loading={update.isPending} disabled={!editing.roles.length || (!editing.branch_ids.length && editing.roles.some((role) => role === "staff" || role === "branch_manager"))}>Lưu tài khoản</Button>
        </form>}
      </DialogContent>
    </Dialog>
  </div>;
}
